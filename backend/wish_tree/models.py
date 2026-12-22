"""독립 실행용 저장소. DBA 스키마가 확정되기 전까지 공통 테이블을 만들거나 변경하지 않는다."""
import uuid
from django.db import models
from django.db.models import Q


class Note(models.Model):
    note_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    tree = models.UUIDField()
    author = models.UUIDField()
    request_uuid = models.UUIDField()
    topic_code = models.CharField(max_length=12)
    page_no = models.PositiveIntegerField()
    slot_no = models.PositiveSmallIntegerField()
    body = models.CharField(max_length=1000)
    nickname = models.CharField(max_length=200, null=True)
    visibility = models.CharField(max_length=8, default="PUBLIC")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(slot_no__range=(1, 30), page_no__gte=1), name="wt_position"),
            models.UniqueConstraint(fields=["tree", "author", "request_uuid"], name="wt_one_registration"),
            models.UniqueConstraint(fields=["tree", "topic_code", "page_no", "slot_no"],
                                    condition=Q(visibility="PUBLIC"), name="wt_public_slot"),
        ]


class Receipt(models.Model):
    tree = models.UUIDField()
    user = models.UUIDField()
    request_uuid = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    code = models.CharField(max_length=40)
    note = models.OneToOneField(Note, null=True, on_delete=models.PROTECT)
    first = models.BooleanField(null=True)
    rewarded = models.BooleanField(default=False)
    received_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tree", "user", "request_uuid"], name="wt_request")]


class Heart(models.Model):
    note = models.ForeignKey(Note, related_name="hearts", on_delete=models.CASCADE)
    user = models.UUIDField()
    is_on = models.BooleanField()
    action_seq = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["note", "user"], name="wt_one_heart")]


class Report(models.Model):
    report_uuid = models.UUIDField(primary_key=True, default=uuid.uuid4)
    note = models.ForeignKey(Note, related_name="reports", on_delete=models.CASCADE)
    user = models.UUIDField()
    reason_text = models.CharField(max_length=400)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["note", "user"], name="wt_one_report")]


class Change(models.Model):
    note = models.ForeignKey(Note, related_name="history", on_delete=models.CASCADE)
    actor = models.UUIDField()
    actor_type = models.CharField(max_length=8)
    action = models.CharField(max_length=12)
    from_visibility = models.CharField(max_length=8)
    to_visibility = models.CharField(max_length=8)
    acted_at = models.DateTimeField(auto_now_add=True)
