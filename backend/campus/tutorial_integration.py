"""GUIDE-01~04 팀 연동 규격

CHRISTMAS_TUTORIAL_PROVIDER에 backend 기준 Python 모듈 경로를 설정한다.
run-tutorial-integration.cmd --check-tutorial 로 서비스와 게임 파일 연결을 점검한다.

모듈에서 제공할 동기 함수
    enter(user_id, connection)                 접속 시 미확정 결과를 먼저 복구한다.
    progress/game/market/tree/wallet(user_id, connection, pose, data)
        ROUTES에서 data["op"]에 해당하는 함수 하나를 호출한다.
        서버의 계정, 접속 ID, 위치를 사용한다. 접속 종료 시 quit의 pose는 None이다.
        data["id"]는 재시도에도 동일하다. 행사·계정·요청 ID별로 한 번만 확정한다.
        단계와 거리 검사는 tutorial.advance를 재사용할 수 있다.
    record_entry(user_id, connection)         실제 경계선 통과를 기록한다. 반환값은 사용하지 않는다.

enter 및 명령 응답은 snapshot의 전체 상태를 반환한다. step은 tutorial.STEPS,
sites는 {오브젝트ID: [x, y, 접근반경]}, target은 현재 목표 ID(완료 후 None)다.
now, closesAt(미설정 0), round.until(첫 교환 전 None)은 Unix 초 단위다.
round는 진행 중에만 {id, until, ...게임 공개 데이터}를 내려준다.
최초 등록 ID가 요청 ID와 다르면 registrationRequestId도 함께 반환한다.
미확정·실패는 ControlError로 알리고 재조회 시 동일 거래의 상태를 반환한다.
본문·닉네임은 트리 저장에만 사용하며 응답이나 통계에 포함하지 않는다.

GAME_SCRIPT 및 선택적 GAME_CSS는 frontend/dist 바로 아래의 파일명이다.
게임 스크립트는 window.CampusTutorialGame01의 prepare(), mount(host, hooks)를 제공한다.
prepare()는 시작 요청의 추가 필드를 반환한다. mount는 tutorial.js의 play()가 전달하는
round, remainingMs, firstSwap, reshuffle, quit, finish를 사용하고
tick, acceptFirst, requestExit, syncTime, destroy를 가진 인스턴스를 반환한다.
점수와 재화 확정은 서버에서 처리한다.
"""
from importlib import import_module
import math
import re

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .motion import ControlError
from .tutorial import STEPS, GUIDE, require


# Handlers run synchronously on the existing socket DB worker.
ROUTES = {
    "progress": ("status", "manager", "guide", "intro", "return", "notice_seen"),
    "game": ("cabinet", "start", "swap", "reshuffle", "finish", "quit"),
    "market": ("market", "buy"),
    "tree": ("tree", "write", "send"),
    "wallet": ("throw", "settle"),
}
HANDLER = {op: group for group, ops in ROUTES.items() for op in ops}
CONFIRMED = {"finish": "GAME01_DONE", "buy": "NOTE_BOUGHT", "send": "COMPLETED"}


def provider():
    name = settings.CHRISTMAS_TUTORIAL_PROVIDER
    if not name or name in {"campus.tutorial_mock", __name__}:
        raise ImproperlyConfigured("통합용 CHRISTMAS_TUTORIAL_PROVIDER 모듈을 지정해 주세요.")
    try:
        module = import_module(name)
    except ImportError as exc:
        raise ImproperlyConfigured(f"튜토리얼 연동 모듈을 불러올 수 없습니다. {exc}") from exc
    missing = [key for key in ("enter", *ROUTES, "record_entry")
               if not callable(getattr(module, key, None))]
    if missing:
        raise ImproperlyConfigured("튜토리얼 연동 함수 누락 · " + ", ".join(missing))
    return module


def assets():
    module = provider()
    script = getattr(module, "GAME_SCRIPT", "")
    style = getattr(module, "GAME_CSS", "")
    if (not isinstance(script, str) or not re.fullmatch(r"[\w-]+\.js", script) or
            script in {"tutorial-game01.js", "tutorial.js"}):
        raise ImproperlyConfigured("GAME_SCRIPT에 실제 01번 게임 연결 파일명을 지정해 주세요.")
    if style and (not isinstance(style, str) or not re.fullmatch(r"[\w-]+\.css", style) or style == "tutorial-game01.css"):
        raise ImproperlyConfigured("GAME_CSS에 실제 01번 게임 스타일 파일명을 지정해 주세요.")
    return {"gameScript": script, "gameCss": style}


def snapshot(result):
    # Never unlock based on a partial transaction response or expose a raw DB row.
    error = "튜토리얼 진행 상태를 다시 확인해 주세요."
    require(isinstance(result, dict) and result.get("step") in STEPS, error)
    required = ("step", "target", "sites", "now", "closesAt", "panel", "round",
                "shards", "notes", "snowballs", "reserve", "rewardPending", "arenaEntered")
    require(all(key in result for key in required), error)
    for key in ("shards", "notes", "snowballs", "reserve"):
        require(type(result[key]) is int and result[key] >= 0, error)
    for key in ("now", "closesAt"):
        require(type(result[key]) in (int, float) and math.isfinite(result[key]), error)
    require(all(type(result[key]) is bool for key in ("rewardPending", "arenaEntered")), error)
    sites, target = result["sites"], result["target"]
    require(isinstance(sites, dict), error)
    completed = result["step"] == "COMPLETED"
    require(target is None if completed else isinstance(target, str) and target, error)
    guide = result.get("guideId", GUIDE)
    require(isinstance(guide, str) and guide, error)
    for key in (guide, target):
        if key is None:
            continue
        site = sites.get(key)
        require(isinstance(site, (list, tuple)) and len(site) == 3 and
                all(type(n) in (int, float) and math.isfinite(n) for n in site) and site[2] > 0, error)
    game = result["round"]
    if game is not None:
        require(result["step"] == "MARKET_INTRO" and isinstance(game, dict) and game.get("id") and "until" in game and
                (game["until"] is None or type(game["until"]) in (int, float)), error)
    optional = ("registrationId", "registrationRequestId", "purchaseId", "completedRoundId",
                "guideId", "rewardNotice")
    return {key: result[key] for key in (*required, *optional) if key in result}


def dispatch(user_id, connection, pose=None, data=None):
    services = provider()
    if data is None:
        return snapshot(services.enter(user_id, connection))
    op, token = data.get("op"), data.get("id")
    if not (isinstance(op, str) and op in HANDLER and isinstance(token, str)
            and re.fullmatch(r"[0-9a-zA-Z_-]{8,64}", token)):
        raise ControlError("지원하지 않는 튜토리얼 요청입니다.")
    handler = getattr(services, HANDLER[op])
    result = snapshot(handler(user_id, connection, pose, data))
    if op in CONFIRMED:
        require(result["step"] == CONFIRMED[op], "처리 결과가 아직 확정되지 않았어요.")
    if op == "settle":
        require(not result["rewardPending"], "완료 보상 지급 대기 중입니다.")
    if op in ("start", "swap", "reshuffle"):
        require(result["round"] is not None, "게임 정보를 확인할 수 없어요.")
    return result


def record_entry(user_id, connection):
    return provider().record_entry(user_id, connection)
