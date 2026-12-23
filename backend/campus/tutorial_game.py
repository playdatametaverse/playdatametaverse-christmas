"""Campus adapter for game 01. The arcade owns the seed, replay and score."""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.utils import timezone

from christmas import arcade
from christmas.arcade_rules import MAX_INPUTS, available, fresh, random_index
from christmas.closing import schedule
from christmas.models import GamePlay, Participant, PendingResult
from eventing.models import PlatformSession
from points.models import PointLedger
from points.service import PointError, grant_points, lock_wallet

from .motion import ControlError
from .tutorial import require
from .tutorial_results import plays, record


def opening(seed):
    board = fresh(random_index(seed))
    return dict(seed=seed, board="".join(map(str, board)), first=list(available(board)))


def _close(row, at):
    window = schedule(row.started_at)
    if not row.measure_started_at and window and window["open"] and at >= window["ends"]:
        GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(
            status="CANCELLED", ended_at=window["ends"], end_reason="CANCELLED")
    else:
        arcade.interrupt(row, at)


@transaction.atomic
def handle(p, conn, data, now):
    op = data["op"]
    try:
        if op == "start":
            require(PlatformSession.objects.filter(pk=conn.session_id, user_id=p.user_id,
                                                   ended_at__isnull=True).exists())
            row = arcade.start_round(p.user, str(conn.session_id), 1, True, data["id"])
            require(Participant.objects.filter(pk=p.pk, user_id=p.user_id, tutorial_step="MARKET_INTRO").exists())
            require(not plays(p).filter(status="FINISHED").exists())
            row.evidence["campus"] = True
            plays(p).filter(pk=row.pk).update(evidence=row.evidence)
            return dict(id=str(row.pk), until=None, **opening(row.evidence["seed"]))

        query = plays(p).select_for_update().filter(pk=data["roundId"], session_id=conn.session_id)
        row = query.first()
        require(row and row.evidence.get("campus"))
        if row.status != "RUNNING" or row.evidence.get("tutorial_submission"):
            require(op == "quit")
            return
        if op == "quit":
            window = schedule(row.started_at)
            # At closing the socket leaves, but measured games finish over HTTP.
            if row.measure_started_at and window and window["open"] and now >= window["ends"]:
                return
            _close(row, now)
            return
        if op == "swap":
            arcade.measure_round(row)
            record(p, 8, row.pk, row.measure_started_at)
        else:
            require(op == "reshuffle" and row.measure_started_at)
            # This only corrects the display. Replay derives the true pauses.
            pauses = row.evidence.setdefault("reshuffles", [])
            if data["id"] not in pauses:
                require(len(pauses) < 15)
                pauses.append(data["id"])
                plays(p).filter(pk=row.pk).update(evidence=row.evidence)
        return dict(id=str(row.pk), until=row.measure_started_at.timestamp()+30+
                    .65*len(row.evidence.get("reshuffles", [])))
    except PointError as error:
        raise ControlError(str(error)) from error


def receive_result(row, data, digest, at):
    """Caller holds the play lock. Keep only the first submission until resolved."""
    arcade.check(row.play_kind == "TUTORIAL" and row.evidence["game"] == 1 and row.measure_started_at)
    if row.evidence.get("submission"):
        arcade.check(row.evidence["submission"] == digest)
        return
    arcade.check(row.status == "RUNNING")
    if row.evidence.get("tutorial_submission"):
        arcade.check(row.evidence["tutorial_submission"]["digest"] == digest)
        return
    arcade.check(set(data) == {"inputs", "value"} and type(data["value"]) is int
                 and isinstance(data["inputs"], list) and len(data["inputs"]) <= MAX_INPUTS[1]
                 and all(isinstance(move, list) and len(move) == 3 and all(type(v) is int for v in move)
                         for move in data["inputs"]))
    row.evidence["tutorial_submission"] = dict(data=data, digest=digest)
    GamePlay.objects.filter(user_id=row.user_id, pk=row.pk).update(evidence=row.evidence)
    PendingResult.objects.create(user_id=row.user_id, event_id=row.event_id, play=row, request_kind="GAME_RESULT",
                                 request_uuid=row.pk, request_hash=digest, wait_started_at=at)


def _resolve(query, code, success=True):
    query.filter(status="PENDING").update(status="DONE" if success else "FAILED",
                                          resolved_at=timezone.now(), result_code=code)


@transaction.atomic
def _verify(user_id, pk):
    owner = dict(user_id=user_id, event_id=settings.CHRISTMAS_EVENT_UUID)
    row = GamePlay.objects.select_for_update().get(**owner, pk=pk, play_kind="TUTORIAL")
    arcade.check(row.evidence.get("campus"))
    if row.status == "FINISHED":
        return arcade.result(row)
    pending = PendingResult.objects.filter(**owner, play_id=pk, request_kind="GAME_RESULT")
    item = pending.select_for_update().filter(status="PENDING").first()
    receipt = row.evidence.pop("tutorial_submission", None)
    arcade.check(item and receipt and item.request_hash == receipt["digest"] and row.status == "RUNNING")
    response = arcade.save_result(row, receipt["data"], item.request_hash, item.wait_started_at)
    if row.status != "FINISHED":
        row.evidence["submission"] = item.request_hash
        GamePlay.objects.filter(**owner, pk=pk).update(evidence=row.evidence)
        _resolve(pending, "INVALID_ROUND", False)
        return response
    _resolve(pending, "VERIFIED")
    GamePlay.objects.filter(**owner, pk=pk).update(reward_status="PENDING")
    PendingResult.objects.create(**owner, play_id=pk, request_kind="GAME_REWARD", request_uuid=pk)
    record(Participant.objects.get(**owner), 9, pk, row.ended_at)
    return response


@transaction.atomic
def settle(user_id, pk):
    """An external owner can supply the same ledger receipt and PAID status."""
    owner = dict(user_id=user_id, event_id=settings.CHRISTMAS_EVENT_UUID)
    query = GamePlay.objects.filter(**owner, pk=pk, play_kind="TUTORIAL", status="FINISHED")
    direct = settings.CHRISTMAS_TUTORIAL_MODE == "integration" and settings.CHRISTMAS_TUTORIAL_SETTLE
    if direct:
        lock_wallet(query.get().user)
    row = query.select_for_update().get()
    if not row.evidence.get("campus") or not row.result_saved_at:
        return False
    pending = PendingResult.objects.filter(**owner, play_id=pk, request_kind="GAME_REWARD")
    if row.reward_status != "PAID" and not pending.filter(status="PENDING").exists():
        return False
    local = direct and row.reward_status == "PENDING"
    if local:
        # DB-07 §6.3. Leave the receipt pending and release the wallet immediately.
        # Earlier free rounds belong to the game service, even during recovery.
        earlier = Q(started_at__lt=row.started_at) | Q(started_at=row.started_at, pk__lt=row.pk)
        unsettled = Q(status="RUNNING") | Q(reward_status="PENDING")
        if GamePlay.objects.filter(earlier, unsettled, **owner).exists():
            return False
    member = Participant.objects.select_for_update().get(**owner)
    if local and member.tutorial_step == "MARKET_INTRO":
        grant_points(row.user, 100, reason_code="TUTORIAL_GAME_REWARD", request_uuid=pk,
                     description="튜토리얼 01 첫 완주")
        query.update(reward_status="PAID", reward_base=100, reward_bonus=0)
        row.reward_status = "PAID"
    if row.reward_status != "PAID":
        return False
    credit = PointLedger.objects.filter(profile_id=user_id, request_uuid=pk,
        reason_code="TUTORIAL_GAME_REWARD", delta=100).first()
    if not credit:
        return False
    Participant.objects.filter(**owner, tutorial_step="MARKET_INTRO").update(
        tutorial_step="GAME01_DONE", updated_at=timezone.now())
    record(member, 10, pk, credit.created_at)
    _resolve(pending, "REWARDED")
    return True


def resolve_result(user_id, pk):
    response = _verify(user_id, pk)
    if response.status_code == 200:
        try:
            settle(user_id, pk)
        except (DatabaseError, PointError, OverflowError):
            logging.getLogger(__name__).exception("Tutorial reward deferred for %s", pk)
    return response


def recover(user_id):
    """Only recover receipts created by this adapter, never other games."""
    owner = dict(event_id=settings.CHRISTMAS_EVENT_UUID, user_id=user_id)
    # External settlement may close its receipt before campus advances the step.
    waiting = Participant.objects.filter(**owner, tutorial_step="MARKET_INTRO").values("user_id")
    receipts = PendingResult.objects.filter(
        Q(status="PENDING", request_kind__in=("GAME_RESULT", "GAME_REWARD"))
        | Q(status="DONE", request_kind="GAME_REWARD", play__reward_status="PAID", user_id__in=waiting),
        **owner, play__play_kind="TUTORIAL", play__user_id=user_id,
        play__event_id=owner["event_id"], play__evidence__campus=True)
    for kind, pk in receipts.values_list("request_kind", "play_id"):
        if kind == "GAME_RESULT":
            resolve_result(user_id, pk)
        else:
            settle(user_id, pk)
    # A dead socket cannot leave a RUNNING play blocking every future login.
    with transaction.atomic():
        for row in GamePlay.objects.select_for_update().filter(**owner, play_kind="TUTORIAL",
                status="RUNNING", evidence__campus=True):
            if row.evidence.get("tutorial_submission"):
                continue
            now = timezone.now()
            window = schedule(row.started_at)
            expired = (row.measure_started_at + timedelta(milliseconds=45000 + arcade.NETWORK_MS)
                       if row.measure_started_at else row.started_at + arcade.TUTORIAL_WAIT)
            if now > expired or (not row.measure_started_at and window and window["open"] and now >= window["ends"]):
                _close(row, now)
