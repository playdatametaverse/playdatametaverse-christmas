"""소원트리 규칙. DB와 HTTP에 의존하지 않는다."""
import unicodedata
from uuid import UUID

from .unicode_ranges import PICTOGRAPH, WIDE


def clusters(value):
    """쪽지, 닉네임, 신고 사유에서 결합 문자와 이모지를 한 묶음으로 센다."""
    group = ""
    pictograph_tail = joined = False
    for c in unicodedata.normalize("NFC", value):
        regional = 0x1F1E6 <= ord(c) <= 0x1F1FF
        pair = regional and len(group) == 1 and 0x1F1E6 <= ord(group) <= 0x1F1FF
        extend = (unicodedata.category(c).startswith("M") or 0x1F3FB <= ord(c) <= 0x1F3FF
                  or 0xE0020 <= ord(c) <= 0xE007F or c in "\u200c\uff9e\uff9f")
        pictograph = bool(PICTOGRAPH.match(c))
        attach = extend or c == "\u200d" or pair or (joined and pictograph)
        if group and not (group == "\r" and c == "\n") and (
                not attach or group[-1] in "\r\n" or c in "\r\n"):
            yield group
            group = ""
            pictograph_tail = False
        # Extended_Pictographic Extend* ZWJ × Extended_Pictographic
        joined = c == "\u200d" and pictograph_tail
        if not extend:
            pictograph_tail = pictograph
        group += c
    if group:
        yield group


def valid_chars(value):
    return all(unicodedata.category(c) != "Cs" and c != "\x00" for c in value)


TOPICS = {
    "WISH": ("소원", "산타에게 빌고싶은 소원은?"),
    "THANKS_1": ("감사1", "소중한 동기에게"),
    "THANKS_2": ("감사2", "수고해주신 매니저님과 강사님께"),
    "CHEER": ("응원", "올해도 잘 버텨준 나에게"),
    "NEW_YEAR": ("새해", "2027년에 바라는 나의 모습"),
}
CAPACITY = 30
TRANSITIONS = {("PUBLIC", "HIDE"): "HIDDEN", ("HIDDEN", "REPUBLISH"): "PUBLIC",
               ("PUBLIC", "DELETE"): "DELETED", ("HIDDEN", "DELETE"): "DELETED"}
MESSAGES = {
    "INVALID_INPUT": (400, "입력 내용을 확인해 주세요."),
    "INVALID_PAGE": (400, "페이지가 바뀌었어요. 최신 페이지를 확인해 주세요."),
    "INVALID_TOPIC": (400, "주제를 확인해 주세요."),
    "LOGIN_REQUIRED": (401, "로그인해 주세요."),
    "NOT_ELIGIBLE": (403, "행사 참여 대상이 아닙니다."),
    "FIRST_NOTE_REQUIRED": (403, "첫 소원을 등록하면 다른 쪽지를 읽을 수 있어요."),
    "FIRST_TOPIC_ONLY": (403, "첫 쪽지는 소원 탭에 작성해 주세요."),
    "TUTORIAL_STEP_INVALID": (403, "튜토리얼 진행 상태를 확인해 주세요. 이미 구매한 쪽지는 다시 살 필요가 없어요."),
    "OPERATOR_REQUIRED": (403, "소원트리 운영 권한이 필요합니다."),
    "BODY_ACCESS_REQUIRED": (403, "신고 대상 원문 열람 권한이 필요합니다."),
    "NOTE_NOT_FOUND": (404, "현재 볼 수 없는 쪽지예요."),
    "REQUEST_PENDING": (409, "등록 확인 중이에요. 잠시 후 결과를 확인해 주세요."),
    "REQUEST_NOT_FOUND": (404, "아직 등록 결과를 찾을 수 없어요."),
    "PAGE_FULL": (409, "빈자리가 없어요. 다음 페이지를 선택해 주세요."),
    "NO_PAPER": (409, "쪽지가 없어요. 마켓에서 구매해 주세요."),
    "WINDOW_CLOSED": (409, "현재 소원 등록 시간이 아닙니다."),
    "REQUEST_MISMATCH": (409, "기존 요청과 내용이 달라요."),
    "VERSION_CONFLICT": (409, "상태가 바뀌었습니다. 다시 확인해 주세요."),
    "INVALID_TRANSITION": (409, "이미 처리되었거나 변경할 수 없는 상태입니다."),
    "SLOT_OCCUPIED": (409, "기존 자리에 다른 쪽지가 있어 숨김을 유지합니다."),
    "TEMPORARY_FAILURE": (503, "연동 상태를 확인할 수 없어요. 잠시 후 다시 확인해 주세요."),
}


class Problem(Exception):
    def __init__(self, code="INVALID_INPUT", field=None):
        self.code = code
        self.field = field
        super().__init__(code)


def require(ok, code="INVALID_INPUT", field=None):
    if not ok:
        raise Problem(code, field)


def fields(data, *names, optional=()):
    require(isinstance(data, dict) and set(names) <= data.keys() <= set(names) | set(optional))


def text(value, field, limit, physical):
    require(isinstance(value, str) and len(value) <= physical and valid_chars(value), field=field)
    value = value.strip()
    require(value and sum(1 for _ in clusters(value)) <= limit, field=field)
    return value


def signature(value):
    if value is None:
        return None
    require(isinstance(value, str) and len(value) <= 200 and valid_chars(value) and "\r" not in value and "\n" not in value,
            field="nickname")
    if not value.strip():
        return None
    width = sum(2 if PICTOGRAPH.search(c) or WIDE.search(c) else 1 for c in clusters(value))
    require(width <= 12, field="nickname")
    return value


def topic_code(code):
    require(isinstance(code, str) and code in TOPICS, "INVALID_TOPIC")
    return code


def register_input(data):
    fields(data, "request_uuid", "topic_code", "page_no", "body", optional=("nickname",))
    try:
        rid = UUID(str(data["request_uuid"]))
    except ValueError:
        raise Problem() from None
    require(rid.version == 4 and str(rid) == str(data["request_uuid"]).lower())
    number = data["page_no"]
    require(type(number) is int and 1 <= number <= 32767, "INVALID_PAGE")
    return rid, dict(topic_code=topic_code(data["topic_code"]), page_no=number,
                     body=text(data["body"], "body", 50, 1000), nickname=signature(data.get("nickname")))
