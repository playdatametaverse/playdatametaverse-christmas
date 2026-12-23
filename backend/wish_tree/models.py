"""DB-05 §3.5 소원트리. 스키마는 DBA 이벤트 앱이 관리하고 여기서는 ORM으로만 접근한다."""
import uuid

from django.conf import settings
from django.db import models

from .domain import CAPACITY


class EventDefinition(models.Model):
    event_uuid = models.UUIDField(primary_key=True)

    class Meta:
        managed = False
        db_table = "event_definition"


class WishTree(models.Model):
    tree_uuid = models.UUIDField(primary_key=True, editable=False)
    event = models.ForeignKey(EventDefinition, db_column="event_uuid", on_delete=models.PROTECT)
    zone = models.ForeignKey("eventing.MapZone", db_column="zone_uuid", related_name="+", on_delete=models.PROTECT)
    tree_code = models.CharField(max_length=48)
    tree_name = models.CharField(max_length=100)
    page_capacity = models.SmallIntegerField(default=CAPACITY)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "event_wish_tree"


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
        managed = False
        db_table = "event_wish_note"


class Heart(models.Model):
    heart_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, db_column="note_uuid", related_name="hearts", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="user_uuid", related_name="+", on_delete=models.PROTECT)
    is_on = models.BooleanField(default=True)
    action_seq = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "event_wish_heart"


class Report(models.Model):
    report_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, db_column="note_uuid", related_name="reports", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="reporter_user_uuid",
                             related_name="+", on_delete=models.PROTECT)
    reason_text = models.CharField(max_length=400)
    resolved_note_action = models.ForeignKey(
        "Change", db_column="resolved_note_action_uuid", related_name="resolved_reports",
        on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "event_wish_report"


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
        managed = False
        db_table = "event_wish_note_action"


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
