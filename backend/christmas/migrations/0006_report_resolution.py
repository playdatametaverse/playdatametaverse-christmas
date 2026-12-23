"""신고마다 어느 처리로 닫혔는지 남긴다. 쪽지 자동 숨김은 없애고 운영자의 '유지' 처리를 더한다.

운영자가 없는 자동 숨김 이력이 있으면 운영자 칸을 필수로 바꾸는 단계에서 오류로 멈춘다.
되돌리면 신고가 어느 처리로 닫혔는지는 복구되지 않는다.
"""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [("christmas", "0005_split_by_user")]

    operations = [
        migrations.RemoveConstraint("wishnoteaction", "event_note_action_operator_valid"),
        migrations.AlterField("wishnoteaction", "action", models.CharField(
            choices=[("DELETE", "삭제"), ("HIDE", "숨김"), ("KEEP", "유지"), ("REPUBLISH", "재공개")], max_length=16)),
        migrations.AlterField("wishnoteaction", "operator_user", models.ForeignKey(
            db_column="operator_user_uuid", on_delete=django.db.models.deletion.PROTECT, related_name="+",
            to=settings.AUTH_USER_MODEL)),
        migrations.AddField("wishreport", "resolved_note_action", models.ForeignKey(
            blank=True, db_column="resolved_note_action_uuid", null=True,
            on_delete=django.db.models.deletion.PROTECT, related_name="resolved_reports",
            to="christmas.wishnoteaction")),
        migrations.AddIndex("wishreport", models.Index(
            fields=["note"], name="event_report_open_idx", condition=Q(resolved_note_action__isnull=True))),
    ]
