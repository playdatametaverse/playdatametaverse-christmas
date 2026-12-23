"""Django provider for the Christmas tutorial. No local balances or alternate tables.

CHRISTMAS_EVENT_UUID selects the shared campaign. The optional module named by
CHRISTMAS_TUTORIAL_GATEWAY supplies game/market/tree/wallet(**kwargs), see _call.
Each service owns deduplication, window checks, lock order and its transaction,
including the conditional Participant step update on settlement/purchase/registration.
Services may raise ControlError for rejection. Return a public round dict only for
start/swap/reshuffle. Other responses are read back from the owning tables.
"""
from dataclasses import dataclass
from importlib import import_module
from math import isfinite
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import Profile
from christmas.closing import schedule
from christmas.models import Inventory, InventoryLedger, Participant, TutorialStepLog, WishNote
from points.service import grant_points, lock_wallet, wallet_balance

from .tutorial import ACTIONS, STEPS, TARGETS, require, sites, validate_action
from . import tutorial_game
from .tutorial_arcade import validate_board
from .tutorial_results import acknowledge, plays, project, record


@dataclass
class Connection:
    """Ephemeral UI only. The consumer creates one per authenticated socket."""
    player_id: str
    session_id: str
    panel: str | None = None
    current: dict | None = None
    swap_id: str | None = None
    finishing_id: str | None = None
    last_quit: tuple | None = None
    entered: bool = False


def _native_game():
    gateway = settings.CHRISTMAS_TUTORIAL_GATEWAY
    return not gateway or not callable(getattr(import_module(gateway), "game", None))


def _window(now):
    event = settings.CHRISTMAS_EVENT_UUID
    require(event, "크리스마스 행사 UUID 설정을 확인해 주세요.")
    require(settings.SNOW_ARENA_EVENT_UUID == event, "행사 설정을 확인해 주세요.")
    window = schedule(now)
    return window if window and window["open"] else None


def _participant(user_id, create=False):
    event = settings.CHRISTMAS_EVENT_UUID
    locked = Participant.objects.select_for_update()
    existing = locked.filter(event_id=event, user_id=user_id).first()
    if existing:
        return existing
    require(create, "행사 참여 정보와 운영 시간을 확인해 주세요.")
    profile = Profile.objects.select_related("cohort", "user").filter(
        pk=user_id, setup_complete=True, user__is_active=True).first()
    require(profile and profile.cohort.code != "unassigned", "참여 전 프로필과 기수를 확인해 주세요.")
    code = profile.cohort.code
    staff = profile.user.is_staff
    # DB-05 §3.1. Reuse the shared row if another login created it first.
    return locked.get_or_create(event_id=event, user_id=user_id, defaults={
        "class_group_id": profile.cohort_id, "participant_role": "OPERATOR" if staff else "STUDENT",
        "is_test": code == "test-account",
    })[0]


def _state(p, conn, now, window):
    info = project(p, window["starts"] if window else None)
    if (conn.finishing_id and info.get("completedRoundId") == conn.finishing_id
            and p.tutorial_step == "GAME01_DONE" and not info["waiting"]):
        conn.panel = "result"
        conn.finishing_id = None
    running = info.pop("runningId", None)
    if not conn.current or conn.current["id"] != running:
        conn.current = None
        if running and "GAME_RESULT" not in info["waiting"]:
            info["waiting"].append("GAME_RESULT")
    if info["waiting"]:
        conn.current = None
    stock = Inventory.objects.filter(event_id=p.event_id, user_id=p.user_id).first()
    return dict(info, serverBoard=_native_game(), step=p.tutorial_step, target=TARGETS[p.tutorial_step], sites=sites(),
                now=now.timestamp(), closesAt=(window["ends"] if window else now).timestamp(), panel=conn.panel,
                round=conn.current, shards=wallet_balance(p.user_id),
                notes=stock.note_count if stock else 0, snowballs=stock.snowball_count if stock else 0,
                bigSnowballs=stock.big_snowball_count if stock else 0)


def _guide_reward(p):
    # A participant UUID identifies one account in one event, including retries.
    grant_points(p.user, 100, reason_code="TUTORIAL_GUIDE_REWARD", request_uuid=p.pk,
                 description="꾸왕이 · 첫 소원 쪽지 구매 지원")


def enter(user_id, connection):
    if _native_game():
        tutorial_game.recover(user_id)
    now = timezone.now()
    with transaction.atomic():
        end = _window(now)
        # Before the shortcut GUIDE_TALK had no grant. Resume at the market.
        # Take the wallet lock before the participant, just like a purchase.
        resume = end and Participant.objects.select_related("user").filter(
            event_id=settings.CHRISTMAS_EVENT_UUID, user_id=user_id, tutorial_step="GUIDE_TALK").first()
        if resume:
            lock_wallet(resume.user)
        p = _participant(user_id, create=bool(end))
        if resume and p.tutorial_step == "GUIDE_TALK":
            _guide_reward(p)
        state = _state(p, connection, now, end)
        if end and p.tutorial_step != "COMPLETED":
            token = UUID(str(connection.player_id))
            if not p.tutorial_started_at:
                Participant.objects.filter(pk=p.pk, user_id=p.user_id).update(
                    tutorial_started_at=now, updated_at=now)
                record(p, 1, token, now)
            elif not TutorialStepLog.objects.filter(event_id=p.event_id, user_id=user_id,
                                                     step_code="U01", action_uuid=token).exists():
                record(p, 2, token, now)
    connection.entered = True
    return state


def _local(p, conn, pose, data, now, end):
    op, token = data["op"], data["id"]
    if op == "notice_seen":
        acknowledge(p, data.get("receipts"), now)
        return
    index, number = ACTIONS[op]
    if TutorialStepLog.objects.filter(event_id=p.event_id, user_id=p.user_id,
                                      step_code=f"U{number:02d}", action_uuid=token).exists():
        return
    require(end or op == "return", "운영이 마감되었어요.")
    validate_action(p.tutorial_step, op, pose, conn.panel)
    require(not conn.current)
    if op in ("manager", "guide"):
        changed = Participant.objects.filter(pk=p.pk, user_id=p.user_id, tutorial_step=STEPS[index]).update(
            tutorial_step=STEPS[index + 1], updated_at=now)
        require(changed == 1)
        p.tutorial_step = STEPS[index + 1]
    if op == "guide":
        _guide_reward(p)
    record(p, number, token, now)
    conn.panel = op if op in ("cabinet", "market", "tree", "write") else None


def _call(domain, p, conn, pose, data, now):
    """Never hold a participant lock while the service locks a wallet or inventory."""
    name = settings.CHRISTMAS_TUTORIAL_GATEWAY
    handler = getattr(import_module(name), domain, None) if name else None
    if handler is None and domain == "game":
        return tutorial_game.handle(p, conn, data, now)
    if handler is None and domain == "market":
        from event_inventory.service import InventoryError
        from gift_market import service
        from points.service import PointError
        from .motion import ControlError
        require(settings.SNOW_ARENA_EVENT_UUID == p.event_id, "행사 설정을 확인해 주세요.")
        try:
            order, _ = service.purchase(p.user, "NOTE", 1, data["id"], received_at=now, tutorial_only=True)
        except (InventoryError, PointError) as error:
            raise ControlError(str(error)) from error
        require(order.status == "SUCCEEDED" and order.is_tutorial, "쪽지 구매 결과를 확인해 주세요.")
        return
    require(callable(handler), "담당 서비스가 아직 연결되지 않았어요.")
    fields = {"start": ("board", "first"), "swap": ("roundId", "cells"), "finish": ("roundId",),
              "quit": ("roundId",), "reshuffle": ("roundId",), "send": ("topic", "body", "nickname")}
    allowed = ("op", "id", *fields.get(data["op"], ()))
    request = {key: data[key] for key in allowed if key in data}
    if data["op"] == "buy":
        request.update(product_code="NOTE", unit_qty=1)
    return handler(participant_id=p.pk, session_id=conn.session_id, connection_id=conn.player_id,
                   pose=pose, data=request, received_at=now)


def _validate_request(op, data, conn):
    if op == "start":
        require(not conn.current)
        if _native_game():
            require("board" not in data and "first" not in data, "서버에서 생성한 판만 이용할 수 있어요.")
        else:
            validate_board(data.get("board"), data.get("first"))
    elif op in ("swap", "finish", "quit", "reshuffle"):
        require(conn.current and conn.current["id"] == data.get("roundId"), "현재 진행 중인 판을 확인해 주세요.")
        if op == "swap":
            require(conn.current["until"] is None or data["id"] == conn.swap_id)
            cells = data.get("cells")
            require(isinstance(cells, list) and len(cells) == 2 and all(type(i) is int for i in cells)
                    and sorted(cells) == sorted(conn.current["first"]), "표시한 두 칸만 교환해 주세요.")
        elif op in ("finish", "reshuffle"):
            require(conn.current["until"] is not None, "첫 교환 이후에 진행해 주세요.")
    elif op == "send":
        body = data.get("body")
        require(data.get("topic") == "wish" and isinstance(body, str) and body.strip()
                and len(body) <= 50 and not any(c in body for c in "\r\n"),
                "소원을 한 줄로 1~50자 입력해 주세요.")
        require(isinstance(data.get("nickname", ""), str))


def _accept_round(p, conn, data, response):
    require(isinstance(response, dict), "게임 서버의 판 정보를 확인해 주세요.")
    query = plays(p).filter(status="RUNNING", session_id=conn.session_id)
    if data["op"] == "start":
        play = query.filter(start_request_uuid=data["id"]).first()
    else:
        play = query.filter(pk=conn.current["id"]).first()
    require(play and str(play.pk) == response.get("id"))
    if data["op"] == "start":
        board, first = response.get("board"), response.get("first")
        validate_board(board, first)
        require(play.measure_started_at is None and response.get("until") is None)
        conn.current = dict(id=str(play.pk), until=None, board=board, first=first)
        if _native_game():
            conn.current["seed"] = response["seed"]
        conn.swap_id = None
    else:
        require(play.measure_started_at)
        until = play.measure_started_at.timestamp()+30 if data["op"] == "swap" else response.get("until")
        require(type(until) in (float, int) and isfinite(until))
        conn.current = dict(conn.current, until=until)
        if data["op"] == "swap":
            conn.swap_id = data["id"]
    conn.panel = None


def _fired(p, request_id):
    return InventoryLedger.objects.filter(user_id=p.user_id, inventory__event_id=p.event_id, inventory__user_id=p.user_id,
                                          reason_code="SNOWBALL_FIRE", action_uuid=request_id).exists()


def _execute(domain, user_id, conn, pose, data):
    if not conn.entered:
        enter(user_id, conn)
    op = data["op"]
    if op == "status" and _native_game():
        tutorial_game.recover(user_id)
    if op == "finish" and conn.current and data.get("roundId") == conn.current["id"]:
        conn.finishing_id = conn.current["id"]
    now = timezone.now()
    with transaction.atomic():
        end = _window(now)
        if op == "guide":
            lock_wallet(Profile.objects.select_related("user").get(pk=user_id).user)
        p = _participant(user_id)
        if op in ("status", "notice_seen", "settle"):
            if op == "notice_seen":
                _local(p, conn, pose, data, now, end)
            return _state(p, conn, now, end)
        state = _state(p, conn, now, end)
        # Confirm previous commits before evaluating a retry at a later step or after closing.
        if op == "throw" and _fired(p, data["id"]):
            return state
        if op == "quit" and conn.last_quit == (data["id"], data.get("roundId")):
            return state
        if op == "send" and data["id"] == state.get("registrationRequestId"):
            _validate_request(op, data, conn)
            note = WishNote.objects.only("body", "nickname").get(pk=p.first_note_id, author_user_id=p.user_id)
            require(note.body == data["body"].strip() and (note.nickname or "") == data.get("nickname", "").strip(),
                    "이미 다른 내용으로 처리한 요청 번호입니다.")
            return state
        if ((op in ("finish", "quit") and state.get("completedRoundId") and
             data.get("roundId") == state["completedRoundId"]) or
                (op == "buy" and data["id"] == state.get("purchaseRequestId"))):
            if op in ("finish", "quit") and state["step"] == "GAME01_DONE":
                conn.panel = state["panel"] = "result"
            return state
        if op == "start" and conn.current and plays(p).filter(
                pk=conn.current["id"], start_request_uuid=data["id"]).exists():
            if not _native_game():
                require(all(data.get(k) == conn.current[k] for k in ("board", "first")))
            return state
        if state["waiting"] and op != "throw":
            return state
        if op not in ("start", "swap", "finish", "quit", "reshuffle", "buy", "send", "throw"):
            _local(p, conn, pose, data, now, end)
            if op == "guide":
                state["shards"] = wallet_balance(user_id)
            state.update(step=p.tutorial_step, target=TARGETS[p.tutorial_step], panel=conn.panel)
            return state
        if op != "throw":
            validate_action(p.tutorial_step, op, pose, conn.panel)
            _validate_request(op, data, conn)
            if op == "swap" and conn.swap_id == data["id"]:
                return state
        if op in ("start", "swap", "throw"):
            require(end, "운영이 마감되었어요.")
        if op in ("start", "buy"):
            record(p, ACTIONS[op][1], data["id"], now)
    # Domain services must validate the current step again in their own transaction.
    reply = _call(domain, p, conn, pose, data, now)
    with transaction.atomic():
        p = _participant(user_id)
        if op == "throw":
            require(_fired(p, data["id"]), "눈덩이 사용 내역을 확인해 주세요.")
        if op in ("start", "swap", "reshuffle"):
            _accept_round(p, conn, data, reply)
        state = _state(p, conn, timezone.now(), end)
        if op == "quit":
            require(not state["round"], "판 종료 결과를 확인해 주세요.")
            conn.last_quit = (data["id"], data["roundId"])
        if op in ("finish", "quit") and state.get("completedRoundId") == data["roundId"]:
            conn.panel = state["panel"] = "result"
        if op == "buy" and state["step"] == "NOTE_BOUGHT":
            require(state.get("purchaseRequestId") == data["id"])
            conn.panel = state["panel"] = None
        if op == "send" and state["step"] == "COMPLETED":
            require(state.get("registrationRequestId") == data["id"])
            conn.panel = state["panel"] = None
        return state


def progress(user_id, connection, pose, data):
    return _execute("progress", user_id, connection, pose, data)


def game(user_id, connection, pose, data):
    return _execute("game", user_id, connection, pose, data)


def market(user_id, connection, pose, data):
    return _execute("market", user_id, connection, pose, data)


def tree(user_id, connection, pose, data):
    return _execute("tree", user_id, connection, pose, data)


def wallet(user_id, connection, pose, data):
    return _execute("wallet", user_id, connection, pose, data)
