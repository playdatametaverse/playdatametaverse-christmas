"""GUIDE-01~04 팀 연동 규격

GUIDE-01 검수 01의 비로그인 관람 경로는 임시 보류한다.
기존 로그인 및 프로필 확인을 거친 계정으로만 튜토리얼을 시작하거나 이어간다.

기본 제공자는 campus.tutorial_db이다. 시즌은 SNOW_ARENA_EVENT_UUID 또는 0003 기본값을 사용한다.
마켓은 gift_market.service, 소원트리는 기존 화면과 HTTP API, 눈덩이는 SnowSession을 사용한다.
CHRISTMAS_TUTORIAL_GATEWAY는 게임 서버 등 추가 서비스 연결 모듈 경로이다.
신규 참여자는 꾸왕이 대화 시 참여자 ID로 TUTORIAL_GUIDE_REWARD +100을 받고 바로 쪽지를 구매한다.
이전 버전에서 매대 안내를 마친 참여자만 기존 01 완주 경로를 이어간다.
이 경로에서는 CHRISTMAS_TUTORIAL_SETTLE=1(기본값)로 01 첫 완주 보상을 지급한다.
외부 정산으로 이관할 때만 서버와 복구 작업 모두 0으로 설정한다. 지급자는 판 ID를 요청 ID로
TUTORIAL_GAME_REWARD +100을 기록하고 같은 트랜잭션에서 PAID와 GAME01_DONE을 확정한다.
일반 게임 정산은 직접 지급 중인 튜토리얼 판을 제외한다.
reconcile_event --watch는 접수된 판과 보상 대기를 재처리한다. 단계별 대조에는
tutorial_results.step_counts(운영창)을 사용한다. 현재 프로필 기수가 test-account인 계정은 제외한다.
역할별 완료 수는 completion_counts(행사 ID), 미완료 계정의 마지막 단계별 수는
unfinished_counts(행사 ID)로 조회한다. 미확정 등록을 모두 처리한 뒤 미완료 수를 확정한다.
다른 제공자를 사용할 때만 CHRISTMAS_TUTORIAL_PROVIDER를 지정한다.
run-tutorial-integration.cmd --check-tutorial 로 서비스와 게임 파일 연결을 점검한다.

모듈에서 제공할 동기 함수
    enter(user_id, connection)                 접속 시 미확정 결과를 먼저 복구한다.
    progress/game/market/tree/wallet(user_id, connection, pose, data)
        ROUTES에서 data["op"]에 해당하는 함수 하나를 호출한다.
        서버의 계정, 접속 ID, 위치를 사용한다. 접속 종료 시 quit의 pose는 None이다.
        data["id"]는 공통 포인트 모듈의 UUIDv4 문자열이며 재시도에도 동일하다. 행사·계정·요청 ID별로 한 번만 확정한다.
        단계와 거리 검사는 tutorial.validate_action을 재사용할 수 있다.

enter 및 명령 응답은 snapshot의 전체 상태를 반환한다. step은 tutorial.STEPS,
sites는 {오브젝트ID: [x, y, 접근반경]}, target은 현재 목표 ID(완료 후 None)다.
now, closesAt(미설정 0), round.until(첫 교환 전 None)은 Unix 초 단위다.
round는 진행 중에만 {id, until, ...게임 공개 데이터}를 내려준다.
최초 등록 ID가 요청 ID와 다르면 registrationRequestId도 함께 반환한다.
waiting은 재처리 중인 결과 종류이다. 재접속과 대기 중에는 status로 기존 처리 결과만 다시 조회한다.
화면이 notices의 최종 결과를 표시한 뒤 notice_seen의 receipts에 [{kind, id}]를 보낸다.
본문·닉네임은 트리 저장에만 사용하며 응답이나 통계에 포함하지 않는다.

기본 GAME_SCRIPT는 실제 게임과 연결하는 tutorial-arcade.js다.
GAME_SCRIPT 및 선택적 GAME_CSS는 frontend/dist 바로 아래의 파일명이다.
게임 스크립트는 window.CampusTutorialGame01의 prepare(), mount(host, hooks)를 제공한다.
기본 게임은 serverBoard=True일 때 서버가 판을 만들고 seed, board, first, id, until을 내려준다.
첫 교환은 소켓에서 확정한다. 종료 시 게임 HTTP API로 inputs, value를 전송한 뒤 소켓으로 결과를 조회한다.
별도 game 게이트웨이를 사용하면 기존 prepare()의 board, first 연동을 유지한다.
finish의 score는 클라이언트 표시값이며 지급과 공식 순위의 근거로 사용하지 않는다.
mount는 tutorial.js의 play()가 전달하는
round, remainingMs, firstSwap, reshuffle, quit, finish를 사용하고
tick, acceptFirst, requestExit, syncTime, destroy를 가진 인스턴스를 반환한다.
점수와 재화 확정은 서버에서 처리한다.
"""
from importlib import import_module
import math
import re

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from points.service import PointError, parse_uuid4

from .motion import ControlError
from .tutorial import STEPS, GUIDE, require


# Handlers run synchronously on the existing socket DB worker.
ROUTES = {
    "progress": ("status", "manager", "guide", "return", "notice_seen"),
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
    missing = [key for key in ("enter", *ROUTES)
               if not callable(getattr(module, key, None))]
    if missing:
        raise ImproperlyConfigured("튜토리얼 연동 함수 누락 · " + ", ".join(missing))
    return module


def assets():
    module = provider()
    script = getattr(module, "GAME_SCRIPT", "tutorial-arcade.js")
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
                "shards", "notes", "snowballs", "rewardPending")
    require(all(key in result for key in required), error)
    for key in ("shards", "notes", "snowballs"):
        require(type(result[key]) is int and result[key] >= 0, error)
    for key in ("now", "closesAt"):
        require(type(result[key]) in (int, float) and math.isfinite(result[key]), error)
    require(type(result["rewardPending"]) is bool, error)
    if "rewardSnowballs" in result:
        count = result["rewardSnowballs"]
        require(type(count) is int and 0 <= count <= 50 and not result["rewardPending"], error)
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
                (game["until"] is None or (type(game["until"]) in (int, float) and math.isfinite(game["until"]))), error)
    optional = ("registrationId", "registrationRequestId", "purchaseId", "completedRoundId", "waiting", "notices",
                "bigSnowballs", "rewardSnowballs", "serverBoard",
                "guideId", "rewardNotice")
    return {key: result[key] for key in (*required, *optional) if key in result}


def _account_provider(user_id):
    # The map and movement socket check authentication before reaching this adapter.
    require(user_id, "로그인 후 튜토리얼을 진행해 주세요.")
    return provider()


def open_connection(player_id, session_id):
    factory = getattr(provider(), "Connection", None)
    return factory(player_id, session_id) if factory else player_id


def dispatch(user_id, connection, pose=None, data=None):
    services = _account_provider(user_id)
    if data is None:
        return snapshot(services.enter(user_id, connection))
    op, token = data.get("op"), data.get("id")
    if not isinstance(op, str) or op not in HANDLER or not isinstance(token, str):
        raise ControlError("지원하지 않는 튜토리얼 요청입니다.")
    try:
        request_uuid = str(parse_uuid4(token))
    except PointError as exc:
        raise ControlError(str(exc)) from exc
    data = {**data, "id": request_uuid}
    handler = getattr(services, HANDLER[op])
    result = snapshot(handler(user_id, connection, pose, data))
    if result.get("waiting") and op != "throw":
        return result
    if op in CONFIRMED:
        require(result["step"] == CONFIRMED[op], "처리 결과가 아직 확정되지 않았어요.")
    if op == "settle":
        require(not result["rewardPending"], "완료 보상 지급 대기 중입니다.")
    if op in ("start", "swap", "reshuffle"):
        game = result["round"]
        require(game is not None, "게임 정보를 확인할 수 없어요.")
        if op != "start":
            require(game["id"] == data.get("roundId") and game["until"] is not None,
                    "게임 진행 시간을 확인할 수 없어요.")
    return result
