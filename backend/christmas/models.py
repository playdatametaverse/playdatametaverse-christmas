"""크리스마스 이벤트 전용 테이블. 칸과 제약의 기준은 docs/03_데이터설계_DB/DB-05.

저장 구조만 정의한다. 잠금 순서와 처리 규칙은 DB-07을 따른다.
조각 잔액과 이력은 기존 포인트 테이블을 쓰므로 여기에 없다.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Length, Trim
from django.db.models.lookups import Exact, GreaterThanOrEqual, LessThanOrEqual
from django.utils import timezone


def uuid_pk(**kwargs):
    return models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, **kwargs)


def ref(to, column, **kwargs):
    """삭제를 막는 외래키. DB 칸 이름은 설계 표준 이름으로 고정한다."""
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(to, db_column=column, on_delete=models.PROTECT, **kwargs)


def user_ref(column="user_uuid", **kwargs):
    return ref(settings.AUTH_USER_MODEL, column, **kwargs)


def same_user_ref(to, column, **kwargs):
    """같은 계정의 행을 가리킨다. DB 외래키는 계정 칸을 포함한 복합키라 마이그레이션 0005가 SQL로 만든다."""
    return ref(to, column, db_constraint=False, **kwargs)


def event_ref(**kwargs):
    return ref("christmas.EventDefinition", "event_uuid", **kwargs)


def check(name, condition):
    return models.CheckConstraint(name=name, condition=condition)


def unique(name, *fields, condition=None):
    return models.UniqueConstraint(name=name, fields=fields, condition=condition)


def not_blank(field):
    return ~Q(Exact(Trim(field), models.Value("")))


# 행사 기준 정보

class EventDefinition(models.Model):
    class EventType(models.TextChoices):
        CAMPAIGN = "CAMPAIGN", "시즌"

    # 기준 행은 고정 UUID를 직접 넣는다.
    event_uuid = models.UUIDField(primary_key=True)
    parent_event = ref("self", "parent_event_uuid", null=True, blank=True)
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    event_name = models.CharField(max_length=120)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "event_definition"


class GameDefinition(models.Model):
    game_uuid = models.UUIDField(primary_key=True)
    game_code = models.CharField(max_length=48, unique=True)
    game_name = models.CharField(max_length=120)
    is_enabled = models.BooleanField()
    is_placed = models.BooleanField()

    class Meta:
        db_table = "event_game_definition"


class OpenWindow(models.Model):
    class Phase(models.TextChoices):
        PRE_OPEN = "PRE_OPEN", "사전 참여"
        MAIN = "MAIN", "본 운영"

    window_uuid = uuid_pk()
    event = event_ref()
    window_no = models.SmallIntegerField()
    phase = models.CharField(max_length=16, choices=Phase.choices)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_final = models.BooleanField(default=False)

    class Meta:
        db_table = "event_open_window"
        constraints = [
            unique("event_window_no_unique", "event", "window_no"),
            check("event_window_no_positive", Q(window_no__gte=1)),
            check("event_window_time_order", Q(ends_at__gt=F("starts_at"))),
            check("event_window_phase_valid", Q(phase__in=["PRE_OPEN", "MAIN"])),
        ]


# 참여자

class Participant(models.Model):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "교육생"
        OPERATOR = "OPERATOR", "운영자"

    class TutorialStep(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "시작 전"
        MANAGER_TALK = "MANAGER_TALK", "수현 매니저 대화"
        GUIDE_TALK = "GUIDE_TALK", "꾸왕이 대화"
        MARKET_INTRO = "MARKET_INTRO", "매대 주인 대화"
        GAME01_DONE = "GAME01_DONE", "01 완주 보상 지급 확정"
        NOTE_BOUGHT = "NOTE_BOUGHT", "쪽지 구매"
        COMPLETED = "COMPLETED", "첫 등록"

    participant_uuid = uuid_pk()
    event = event_ref()
    user = user_ref()
    class_group = ref("eventing.ClassGroup", "class_group_uuid")
    participant_role = models.CharField(max_length=16, choices=Role.choices)
    is_test = models.BooleanField(default=False)
    tutorial_step = models.CharField(max_length=16, choices=TutorialStep.choices, default=TutorialStep.NOT_STARTED)
    tutorial_started_at = models.DateTimeField(null=True, blank=True)
    tutorial_completed_at = models.DateTimeField(null=True, blank=True)
    first_note = ref("christmas.WishNote", "first_note_uuid", null=True, blank=True)
    first_noted_at = models.DateTimeField(null=True, blank=True)
    snowfight_entered_at = models.DateTimeField(null=True, blank=True)
    snowfight_main_entered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "event_participant"
        constraints = [
            unique("event_participant_user_unique", "event", "user"),
            unique("event_participant_note_unique", "user", "first_note", condition=Q(first_note__isnull=False)),
            check("event_participant_role_valid", Q(participant_role__in=["STUDENT", "OPERATOR"])),
            check("event_participant_first_note_pair",
                  Q(first_note__isnull=True, first_noted_at__isnull=True)
                  | Q(first_note__isnull=False, first_noted_at__isnull=False)),
            check("event_participant_done_has_note",
                  Q(tutorial_completed_at__isnull=True) | Q(first_note__isnull=False)),
        ]


# 보유품과 구매

class Inventory(models.Model):
    """쪽지·눈덩이·큰 눈덩이 보유 수량. InventoryLedger를 쓸 때만 함께 바꾼다."""
    inventory_uuid = uuid_pk()
    event = event_ref()
    user = user_ref()
    note_count = models.IntegerField(default=0)
    snowball_count = models.IntegerField(default=0)
    big_snowball_count = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "event_inventory"
        constraints = [
            unique("event_inventory_user_unique", "event", "user"),
            check("event_inventory_note_range", Q(note_count__gte=0, note_count__lte=100)),
            check("event_inventory_snowball_range", Q(snowball_count__gte=0, snowball_count__lte=1000)),
            check("event_inventory_big_range", Q(big_snowball_count__gte=0, big_snowball_count__lte=100)),
        ]


class MarketOrder(models.Model):
    class Product(models.TextChoices):
        NOTE = "NOTE", "쪽지"
        BIG_SNOWBALL = "BIG_SNOWBALL", "큰 눈덩이"

    class Status(models.TextChoices):
        SUCCEEDED = "SUCCEEDED", "성공"
        REJECTED = "REJECTED", "거절"

    class RejectReason(models.TextChoices):
        INSUFFICIENT_SHARD = "INSUFFICIENT_SHARD", "조각 부족"
        LIMIT_EXCEEDED = "LIMIT_EXCEEDED", "보유 한도 초과"
        CLOSED = "CLOSED", "마감"
        NOT_ALLOWED = "NOT_ALLOWED", "허용되지 않은 단계·상품"

    order_uuid = uuid_pk()
    # 보유품의 계정과 같은 값. 계정별로 나눠 저장하는 기준이다.
    user = user_ref()
    inventory = same_user_ref(Inventory, "inventory_uuid", related_name="orders")
    request_uuid = models.UUIDField()
    product_code = models.CharField(max_length=16, choices=Product.choices)
    unit_qty = models.SmallIntegerField()
    price = models.IntegerField()
    is_tutorial = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices)
    reject_reason = models.CharField(max_length=32, choices=RejectReason.choices, null=True, blank=True)
    received_at = models.DateTimeField()
    decided_at = models.DateTimeField()

    class Meta:
        db_table = "event_market_order"
        constraints = [
            unique("event_order_request_unique", "user", "inventory", "request_uuid"),
            check("event_order_reject_reason",
                  Q(status="SUCCEEDED", reject_reason__isnull=True)
                  | Q(status="REJECTED", reject_reason__isnull=False)),
            check("event_order_amount_positive", Q(unit_qty__gt=0, price__gt=0)),
        ]


class InventoryLedger(models.Model):
    """보유품 증감 이력. 추가만 하고 고치거나 지우지 않는다."""
    class Reason(models.TextChoices):
        TUTORIAL_NOTE_REWARD = "TUTORIAL_NOTE_REWARD", "튜토리얼 등록 보상"
        PURCHASE = "PURCHASE", "구매"
        NOTE_USE = "NOTE_USE", "쪽지 등록"
        SNOWBALL_CRAFT = "SNOWBALL_CRAFT", "작은 눈덩이 제작"
        SNOWBALL_FIRE = "SNOWBALL_FIRE", "눈덩이 발사"
        BIG_SNOWBALL_FIRE = "BIG_SNOWBALL_FIRE", "큰 눈덩이 굴리기"
        ADJUSTMENT = "ADJUSTMENT", "보정"

    ledger_uuid = uuid_pk()
    user = user_ref()
    inventory = same_user_ref(Inventory, "inventory_uuid", related_name="ledger")
    reason_code = models.CharField(max_length=32, choices=Reason.choices)
    request_uuid = models.UUIDField(null=True, blank=True)
    order = same_user_ref(MarketOrder, "order_uuid", null=True, blank=True)
    note = ref("christmas.WishNote", "note_uuid", null=True, blank=True)
    action_uuid = models.UUIDField(null=True, blank=True)
    adjust_reason = models.CharField(max_length=200, null=True, blank=True)
    note_delta = models.IntegerField(default=0)
    snowball_delta = models.IntegerField(default=0)
    big_snowball_delta = models.IntegerField(default=0)
    note_after = models.IntegerField()
    snowball_after = models.IntegerField()
    big_snowball_after = models.IntegerField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_inventory_ledger"
        constraints = [
            unique("event_ledger_request_unique", "user", "inventory", "request_uuid",
                   condition=Q(request_uuid__isnull=False)),
            unique("event_ledger_order_unique", "user", "order", condition=Q(reason_code="PURCHASE")),
            unique("event_ledger_note_unique", "user", "reason_code", "note",
                   condition=Q(reason_code__in=["NOTE_USE", "TUTORIAL_NOTE_REWARD"])),
            unique("event_ledger_tutorial_unique", "user", "inventory", "reason_code",
                   condition=Q(reason_code="TUTORIAL_NOTE_REWARD")),
            unique("event_ledger_action_unique", "user", "inventory", "action_uuid",
                   condition=Q(action_uuid__isnull=False)),
            check("event_ledger_source_valid",
                  Q(reason_code="PURCHASE", order__isnull=False, note__isnull=True, action_uuid__isnull=True)
                  | Q(reason_code__in=["NOTE_USE", "TUTORIAL_NOTE_REWARD"],
                      order__isnull=True, note__isnull=False, action_uuid__isnull=True)
                  | Q(reason_code__in=["SNOWBALL_CRAFT", "SNOWBALL_FIRE", "BIG_SNOWBALL_FIRE"],
                      order__isnull=True, note__isnull=True, action_uuid__isnull=False)
                  | Q(reason_code="ADJUSTMENT", order__isnull=True, note__isnull=True, action_uuid__isnull=True)),
            check("event_ledger_adjust_reason",
                  (Q(reason_code="ADJUSTMENT", adjust_reason__isnull=False) & not_blank("adjust_reason"))
                  | (~Q(reason_code="ADJUSTMENT") & Q(adjust_reason__isnull=True))),
            check("event_ledger_after_range",
                  Q(note_after__gte=0, note_after__lte=100, snowball_after__gte=0,
                    snowball_after__lte=1000,
                    big_snowball_after__gte=0, big_snowball_after__lte=100)),
        ]


# 미니게임

class GamePlay(models.Model):
    """게임 한 판이 한 행이다."""
    class Status(models.TextChoices):
        RUNNING = "RUNNING", "진행 중"
        FINISHED = "FINISHED", "01–03 완주"
        SUCCESS = "SUCCESS", "04 해동 성공"
        FAILED = "FAILED", "04 시간 만료"
        INTERRUPTED = "INTERRUPTED", "중도포기"
        SERVICE_FAILED = "SERVICE_FAILED", "서비스 장애 중단"
        CANCELLED = "CANCELLED", "첫 교환 전 마감 취소"

    class PlayKind(models.TextChoices):
        FREE = "FREE", "자유 플레이"
        TUTORIAL = "TUTORIAL", "튜토리얼 01"

    class RewardStatus(models.TextChoices):
        NONE = "NONE", "지급 대상 아님"
        PENDING = "PENDING", "지급 대기"
        PAID = "PAID", "지급 완료"
        EXCLUDED = "EXCLUDED", "계정 자격 제외"

    play_uuid = uuid_pk()
    user = user_ref()
    # 접속 테이블은 나눠 저장하지 않아 DB 외래키를 걸 수 없다. 서버가 확인한다.
    session = ref("eventing.PlatformSession", "session_uuid", db_constraint=False)
    game = ref(GameDefinition, "game_uuid")
    # 비어 있으면 아래 튜토리얼 지급 고유 제약이 중복을 막지 못한다.
    event = event_ref()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.BigIntegerField(null=True, blank=True)
    evidence = models.JSONField(default=dict, blank=True)
    play_kind = models.CharField(max_length=16, choices=PlayKind.choices, default=PlayKind.FREE)
    start_request_uuid = models.UUIDField()
    measure_started_at = models.DateTimeField(null=True, blank=True)
    first_success_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=24, null=True, blank=True)
    score = models.IntegerField(null=True, blank=True)
    clear_time_cs = models.IntegerField(null=True, blank=True)
    result_saved_at = models.DateTimeField(null=True, blank=True)
    reward_status = models.CharField(max_length=16, choices=RewardStatus.choices, default=RewardStatus.NONE)
    reward_base = models.IntegerField(null=True, blank=True)
    reward_bonus = models.IntegerField(null=True, blank=True)
    abnormal_confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "event_game_play"
        constraints = [
            unique("event_play_request_unique", "user", "start_request_uuid"),
            # 01 완주 보상은 계정당 한 번만 지급한다.
            unique("event_play_tutorial_paid_unique", "event", "user",
                   condition=Q(play_kind="TUTORIAL", reward_status="PAID")),
            check("event_play_duration_nonneg", Q(duration_ms__gte=0)),
            check("event_play_score_nonneg", Q(score__gte=0)),
            check("event_play_clear_time_range", Q(clear_time_cs__gte=0, clear_time_cs__lte=1000)),
            check("event_play_reward_nonneg",
                  (Q(reward_base__isnull=True) | Q(reward_base__gte=0))
                  & (Q(reward_bonus__isnull=True) | Q(reward_bonus__gte=0))),
            check("event_play_reward_valid", Q(reward_status__in=["NONE", "PENDING", "PAID", "EXCLUDED"])),
        ]
        indexes = [
            models.Index(F("game"), F("score").desc(), F("ended_at"),
                         name="event_play_score_rank_idx", condition=Q(status="FINISHED")),
            models.Index(fields=["game", "clear_time_cs", "ended_at"],
                         name="event_play_time_rank_idx", condition=Q(status="SUCCESS")),
            models.Index(fields=["user", "started_at"], name="event_play_settle_idx",
                         condition=Q(reward_status="PENDING") | Q(status="RUNNING")),
        ]


# 소원 트리

class WishTree(models.Model):
    tree_uuid = models.UUIDField(primary_key=True)
    event = event_ref()
    zone = ref("eventing.MapZone", "zone_uuid")
    tree_code = models.CharField(max_length=48)
    tree_name = models.CharField(max_length=100)
    page_capacity = models.SmallIntegerField(default=30)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_wish_tree"
        constraints = [
            unique("event_tree_code_unique", "event", "tree_code"),
            check("event_tree_capacity_positive", Q(page_capacity__gte=1)),
        ]


class WishNote(models.Model):
    """작성 계정은 다른 참여자와 운영자 응답에 넣지 않는다."""
    class Topic(models.TextChoices):
        WISH = "WISH", "소원"
        THANKS_1 = "THANKS_1", "감사1"
        THANKS_2 = "THANKS_2", "감사2"
        CHEER = "CHEER", "응원"
        NEW_YEAR = "NEW_YEAR", "새해"

    class Visibility(models.TextChoices):
        PUBLIC = "PUBLIC", "공개"
        HIDDEN = "HIDDEN", "운영진 숨김"
        DELETED = "DELETED", "삭제"

    note_uuid = uuid_pk()
    tree = ref(WishTree, "tree_uuid", related_name="notes")
    topic_code = models.CharField(max_length=16, choices=Topic.choices)
    author_user = user_ref("author_user_uuid")
    body = models.TextField()
    nickname = models.TextField(null=True, blank=True)
    page_no = models.SmallIntegerField()
    slot_no = models.SmallIntegerField()
    visibility = models.CharField(max_length=16, choices=Visibility.choices, default=Visibility.PUBLIC)
    is_sample = models.BooleanField(default=False)
    abnormal_confirmed_at = models.DateTimeField(null=True, blank=True)
    request_uuid = models.UUIDField()
    received_at = models.DateTimeField()
    created_at = models.DateTimeField(default=timezone.now)
    visibility_changed_at = models.DateTimeField(null=True, blank=True)
    legacy_note_ref = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "event_wish_note"
        constraints = [
            unique("event_note_request_unique", "author_user", "request_uuid"),
            # 숨김·삭제한 쪽지는 빠지므로 자리가 반환된다.
            unique("event_note_public_slot_unique", "tree", "topic_code", "page_no", "slot_no",
                   condition=Q(visibility="PUBLIC")),
            unique("event_note_legacy_unique", "legacy_note_ref", condition=Q(legacy_note_ref__isnull=False)),
            check("event_note_topic_valid",
                  Q(topic_code__in=["WISH", "THANKS_1", "THANKS_2", "CHEER", "NEW_YEAR"])),
            check("event_note_position_positive", Q(page_no__gte=1, slot_no__gte=1)),
            check("event_note_visibility_valid", Q(visibility__in=["PUBLIC", "HIDDEN", "DELETED"])),
            # 화면 기준 글자 수는 서버가 검사하고 DB에는 넉넉한 상한만 둔다.
            check("event_note_body_length",
                  Q(GreaterThanOrEqual(Length("body"), 1)) & Q(LessThanOrEqual(Length("body"), 1000))
                  & not_blank("body")),
            check("event_note_nickname_length",
                  Q(nickname__isnull=True) | Q(LessThanOrEqual(Length("nickname"), 200))),
        ]
        indexes = [
            models.Index(fields=["tree", "topic_code", "page_no"], name="event_note_page_idx",
                         condition=Q(visibility="PUBLIC")),
        ]


class WishHeart(models.Model):
    """취소해도 행을 지우지 않고 is_on만 바꾼다."""
    heart_uuid = uuid_pk()
    note = ref(WishNote, "note_uuid", related_name="hearts")
    user = user_ref()
    is_on = models.BooleanField(default=True)
    action_seq = models.BigIntegerField()
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "event_wish_heart"
        constraints = [
            unique("event_heart_user_unique", "note", "user"),
            check("event_heart_seq_nonneg", Q(action_seq__gte=0)),
        ]


class WishReport(models.Model):
    report_uuid = uuid_pk()
    note = ref(WishNote, "note_uuid", related_name="reports")
    reporter_user = user_ref("reporter_user_uuid")
    reason_text = models.CharField(max_length=400)
    created_at = models.DateTimeField(default=timezone.now)
    # 이 신고를 닫은 처리. 비어 있으면 미처리다. 같은 쪽지의 처리인지는 서버가 검사한다.
    resolved_note_action = ref("christmas.WishNoteAction", "resolved_note_action_uuid", null=True, blank=True,
                               related_name="resolved_reports")

    class Meta:
        db_table = "event_wish_report"
        constraints = [
            unique("event_report_user_unique", "note", "reporter_user"),
            check("event_report_reason_not_blank", not_blank("reason_text")),
        ]
        indexes = [
            models.Index(fields=["note"], name="event_report_open_idx",
                         condition=Q(resolved_note_action__isnull=True)),
        ]


class WishNoteAction(models.Model):
    """운영자가 쪽지를 처리한 이력. 유지는 공개 상태를 바꾸지 않고 신고만 닫는다."""
    class Action(models.TextChoices):
        DELETE = "DELETE", "삭제"
        HIDE = "HIDE", "숨김"
        KEEP = "KEEP", "유지"
        REPUBLISH = "REPUBLISH", "재공개"

    note_action_uuid = uuid_pk()
    note = ref(WishNote, "note_uuid", related_name="actions")
    operator_user = user_ref("operator_user_uuid")
    action = models.CharField(max_length=16, choices=Action.choices)
    from_visibility = models.CharField(max_length=16, choices=WishNote.Visibility.choices)
    to_visibility = models.CharField(max_length=16, choices=WishNote.Visibility.choices)
    from_page_no = models.SmallIntegerField(null=True, blank=True)
    from_slot_no = models.SmallIntegerField(null=True, blank=True)
    to_page_no = models.SmallIntegerField(null=True, blank=True)
    to_slot_no = models.SmallIntegerField(null=True, blank=True)
    acted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_wish_note_action"


# 학습교실

class LearningRun(models.Model):
    """이 행이 있는 학습 회차가 행사 학습교실 회차다.

    보상 지급 번호는 기존 학습 회차의 settlement_uuid를 쓴다.
    """
    class EndReason(models.TextChoices):
        COMPLETED = "COMPLETED", "완료"
        USER_EXIT = "USER_EXIT", "중도 종료"
        GRACE_EXPIRED = "GRACE_EXPIRED", "30초 유예 만료"
        SESSION_REPLACED = "SESSION_REPLACED", "세션 교체"
        SESSION_EXPIRED = "SESSION_EXPIRED", "세션 만료"
        REFRESH = "REFRESH", "새로고침"
        BROWSER_CLOSED = "BROWSER_CLOSED", "브라우저 종료"
        CLOSING = "CLOSING", "마감"

    session = models.OneToOneField("learning.LearningSession", db_column="session_id", primary_key=True,
                                   on_delete=models.PROTECT, related_name="event_run")
    event = event_ref()
    # 같은 책상을 여러 명이 함께 쓰므로 고유하지 않다. 값은 맵의 책상 식별값이다.
    desk_code = models.CharField(max_length=24)
    # 30초 안에 돌아오면 비우고, 지나면 회차를 끝낸다.
    disconnected_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=24, choices=EndReason.choices, null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    reward_total = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_learning_run"
        constraints = [
            check("event_run_settled_after_end", Q(settled_at__isnull=True) | Q(ended_at__isnull=False)),
            check("event_run_reward_nonneg", Q(reward_total__gte=0)),
        ]


class LearningDailyCorrect(models.Model):
    """같은 날 같은 문제의 보상과 순위 반영을 한 번으로 제한한다."""
    daily_correct_uuid = uuid_pk()
    event = event_ref()
    user = user_ref()
    question = ref("learning.Question", "question_id")
    study_date = models.DateField()
    session = ref("learning.LearningSession", "session_id")
    answer = ref("learning.UserAnswer", "answer_id")
    received_at = models.DateTimeField()
    reward_amount = models.IntegerField()
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "event_learning_daily_correct"
        constraints = [
            unique("event_daily_question_unique", "event", "user", "question", "study_date"),
            unique("event_daily_answer_unique", "answer"),
            check("event_daily_reward_valid", Q(reward_amount__in=[0, 10, 20, 30])),
        ]
        indexes = [
            models.Index(fields=["event", "user", "study_date"], name="event_daily_date_idx"),
            models.Index(fields=["event", "user"], name="event_daily_rank_idx",
                         condition=Q(settled_at__isnull=False)),
        ]


# 튜토리얼과 요청 결과

class TutorialStepLog(models.Model):
    """통계용 행동 기록. 진행 상태는 Participant가 가진다."""
    step_log_uuid = uuid_pk()
    event = event_ref()
    user = user_ref()
    step_code = models.CharField(max_length=8)
    action_uuid = models.UUIDField()
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_tutorial_step_log"
        constraints = [unique("event_step_action_unique", "user", "step_code", "action_uuid")]


class PendingResult(models.Model):
    """요청의 최종 결과와 안내 여부."""
    class RequestKind(models.TextChoices):
        PURCHASE = "PURCHASE", "구매"
        NOTE_REGISTER = "NOTE_REGISTER", "쪽지 등록"
        GAME_RESULT = "GAME_RESULT", "게임 결과 저장"
        GAME_REWARD = "GAME_REWARD", "게임 보상"
        LEARNING_SETTLE = "LEARNING_SETTLE", "학습 정산"
        TUTORIAL_REWARD = "TUTORIAL_REWARD", "튜토리얼 보상"

    class Status(models.TextChoices):
        PENDING = "PENDING", "처리 중"
        DONE = "DONE", "확정"
        FAILED = "FAILED", "최종 실패"

    pending_uuid = uuid_pk()
    event = event_ref()
    user = user_ref()
    request_kind = models.CharField(max_length=24, choices=RequestKind.choices)
    request_uuid = models.UUIDField(null=True, blank=True)
    order = same_user_ref(MarketOrder, "order_uuid", null=True, blank=True)
    note = ref(WishNote, "note_uuid", null=True, blank=True)
    play = same_user_ref(GamePlay, "play_uuid", null=True, blank=True)
    learning_session = ref("learning.LearningSession", "learning_session_id", null=True, blank=True,
                           db_constraint=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    wait_started_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    result_code = models.CharField(max_length=32, null=True, blank=True)
    request_hash = models.CharField(max_length=64, null=True, blank=True)
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "event_pending_result"
        constraints = [
            unique("event_pending_request_unique", "user", "request_kind", "request_uuid",
                   condition=Q(request_uuid__isnull=False)),
            unique("event_pending_play_unique", "user", "request_kind", "play", condition=Q(play__isnull=False)),
            unique("event_pending_learning_unique", "user", "request_kind", "learning_session",
                   condition=Q(learning_session__isnull=False)),
            unique("event_pending_note_unique", "user", "request_kind", "note", condition=Q(note__isnull=False)),
            unique("event_pending_order_unique", "user", "request_kind", "order", condition=Q(order__isnull=False)),
            check("event_pending_has_source",
                  Q(request_uuid__isnull=False) | Q(order__isnull=False) | Q(note__isnull=False)
                  | Q(play__isnull=False) | Q(learning_session__isnull=False)),
            check("event_pending_resolved_state",
                  Q(status="PENDING", resolved_at__isnull=True)
                  | (~Q(status="PENDING") & Q(resolved_at__isnull=False))),
        ]
        indexes = [
            models.Index(fields=["user"], name="event_pending_unnotified_idx",
                         condition=Q(notified_at__isnull=True)),
        ]


# 방문과 접속

class AnonymousVisit(models.Model):
    """계정, IP 주소, 브라우저 정보를 저장하지 않는다."""
    anonymous_visit_uuid = uuid_pk()
    event = event_ref()
    visitor_uuid = models.UUIDField()
    visit_date = models.DateField()
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_anonymous_visit"
        constraints = [
            unique("event_visit_day_unique", "event", "visitor_uuid", "visit_date"),
            check("event_visit_time_order", Q(last_seen_at__gte=F("first_seen_at"))),
        ]


class SessionUse(models.Model):
    """이벤트 기능을 쓴 로그인 접속. 행사 후 삭제 대상을 고를 때 쓴다."""
    session = models.OneToOneField("eventing.PlatformSession", db_column="session_uuid", primary_key=True,
                                   on_delete=models.PROTECT, related_name="event_use")
    event = event_ref()
    first_used_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_session_use"
