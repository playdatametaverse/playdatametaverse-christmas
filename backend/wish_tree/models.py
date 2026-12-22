"""DB-05 §3.5 소원트리. 공통 모델은 이 앱에서 쓰는 열만 참조한다."""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Length, Trim
from django.db.models.lookups import GreaterThan, LessThanOrEqual

from .domain import CAPACITY, TOPICS


class EventDefinition(models.Model):
    event_uuid = models.UUIDField(primary_key=True)

    class Meta:
        managed = False
        db_table = "event_definition"


class WishTree(models.Model):
    tree_uuid = models.UUIDField(primary_key=True, editable=False)
    event = models.ForeignKey(EventDefinition, db_column="event_uuid", on_delete=models.PROTECT)
    zone = models.ForeignKey("eventing.MapZone", db_column="zone_uuid", on_delete=models.PROTECT)
    tree_code = models.CharField(max_length=48)
    tree_name = models.CharField(max_length=100)
    page_capacity = models.SmallIntegerField(default=CAPACITY)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "event_wish_tree"
        constraints = [
            models.UniqueConstraint(fields=["event", "tree_code"], name="ewish_event_code"),
            models.CheckConstraint(condition=Q(page_capacity__gte=1), name="ewish_capacity"),
        ]


class Note(models.Model):
    note_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    tree = models.ForeignKey(WishTree, db_column="tree_uuid", on_delete=models.PROTECT)
    topic_code = models.CharField(max_length=16)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="author_user_uuid",
                               on_delete=models.PROTECT, related_name="+")
    body = models.TextField()
    nickname = models.TextField(null=True)
    page_no = models.SmallIntegerField()
    slot_no = models.SmallIntegerField()
    visibility = models.CharField(max_length=16, default="PUBLIC")
    is_sample = models.BooleanField(default=False)
    abnormal_confirmed_at = models.DateTimeField(null=True)
    request_uuid = models.UUIDField()
    received_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    visibility_changed_at = models.DateTimeField(null=True)
    legacy_note_ref = models.CharField(max_length=64, null=True)

    class Meta:
        db_table = "event_wish_note"
        constraints = [
            models.UniqueConstraint(fields=["author", "request_uuid"], name="ewish_one_registration"),
            models.UniqueConstraint(fields=["tree", "topic_code", "page_no", "slot_no"],
                                    condition=Q(visibility="PUBLIC"), name="ewish_public_slot"),
            models.UniqueConstraint(fields=["legacy_note_ref"], condition=Q(legacy_note_ref__isnull=False),
                                    name="ewish_legacy_note"),
            models.CheckConstraint(condition=Q(topic_code__in=tuple(TOPICS)), name="ewish_topic"),
            models.CheckConstraint(condition=Q(page_no__gte=1, slot_no__gte=1), name="ewish_position"),
            models.CheckConstraint(condition=Q(visibility__in=["PUBLIC", "HIDDEN", "DELETED"]),
                                   name="ewish_visibility"),
            models.CheckConstraint(condition=GreaterThan(Length(Trim("body")), 0) &
                                   LessThanOrEqual(Length("body"), 1000), name="ewish_body"),
            models.CheckConstraint(condition=Q(nickname__isnull=True) | LessThanOrEqual(Length("nickname"), 200),
                                   name="ewish_nickname"),
        ]
        indexes = [
            models.Index(fields=["tree", "topic_code", "page_no"], condition=Q(visibility="PUBLIC"),
                         name="ewish_public_page"),
        ]


class Heart(models.Model):
    heart_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, db_column="note_uuid", related_name="hearts", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="user_uuid", related_name="+", on_delete=models.PROTECT)
    is_on = models.BooleanField(default=True)
    action_seq = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "event_wish_heart"
        constraints = [models.UniqueConstraint(fields=["note", "user"], name="ewish_one_heart")]


class Report(models.Model):
    report_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, db_column="note_uuid", related_name="reports", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="reporter_user_uuid",
                             related_name="+", on_delete=models.PROTECT)
    reason_text = models.CharField(max_length=400)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "event_wish_report"
        constraints = [
            models.UniqueConstraint(fields=["note", "user"], name="ewish_one_report"),
            models.CheckConstraint(condition=GreaterThan(Length(Trim("reason_text")), 0), name="ewish_reason"),
        ]


class Change(models.Model):
    note_action_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, db_column="note_uuid", related_name="history", on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="operator_user_uuid",
                              related_name="+", on_delete=models.PROTECT)
    action = models.CharField(max_length=16)
    from_visibility = models.CharField(max_length=16)
    to_visibility = models.CharField(max_length=16)
    from_page_no = models.SmallIntegerField(null=True)
    from_slot_no = models.SmallIntegerField(null=True)
    to_page_no = models.SmallIntegerField(null=True)
    to_slot_no = models.SmallIntegerField(null=True)
    acted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "event_wish_note_action"
        constraints = [
            models.CheckConstraint(condition=Q(action__in=["DELETE", "HIDE", "REPUBLISH"]), name="ewish_action"),
        ]


class Receipt(models.Model):
    """DB-05 §3.8 공통 결과 중 소원 등록에서 사용하는 열만 매핑한다."""
    pending_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    event_uuid = models.UUIDField()
    user_uuid = models.UUIDField()
    request_kind = models.CharField(max_length=24)
    request_uuid = models.UUIDField(null=True)
    note = models.ForeignKey(Note, db_column="note_uuid", null=True, on_delete=models.PROTECT,
                             related_name="receipts")
    status = models.CharField(max_length=16)
    wait_started_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True)
    result_code = models.CharField(max_length=32, null=True)
    request_hash = models.CharField(max_length=64, null=True)
    notified_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "event_pending_result"
        constraints = [
            models.UniqueConstraint(fields=["user_uuid", "request_kind", "request_uuid"],
                                    condition=Q(request_uuid__isnull=False), name="ewish_test_req"),
            models.UniqueConstraint(fields=["request_kind", "note"], condition=Q(note__isnull=False),
                                    name="ewish_test_note"),
        ]
