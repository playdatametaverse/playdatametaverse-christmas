"""역할을 교육생·운영자 2개로 줄이고, 눈덩이 보관분을 없애고, 행사 시간을 바꾸고, 쪽지 자동 숨김 이력을 허용한다.

보관 수량, 보관 증감 이력, 예전 역할과 판정 출처는 되돌려도 복구되지 않는다.
자동 숨김 이력이 있으면 운영자 칸을 다시 필수로 만들 수 없어 되돌리기가 실패한다.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5

from django.conf import settings
from django.db import migrations, models
from django.db.models import Case, Exists, OuterRef, Q, Value, When

SEASON_UUID = UUID("81205387-1315-5ef5-a0e0-349cdd5fb5cf")
KST = timezone(timedelta(hours=9))


def recalculate_roles(apps, schema_editor):
    """관리자 권한이 있으면 운영자, 나머지는 교육생."""
    app, model = settings.AUTH_USER_MODEL.split(".")
    staff = apps.get_model(app, model).objects.filter(pk=OuterRef("user_id"), is_staff=True)
    apps.get_model("christmas", "Participant").objects.update(
        participant_role=Case(When(Exists(staff), then=Value("OPERATOR")), default=Value("STUDENT")))


def set_times(apps, season_start, main_start):
    """끝나는 시각은 12월 24일 18시로 같다."""
    apps.get_model("christmas", "EventDefinition").objects.filter(pk=SEASON_UUID).update(
        starts_at=season_start, ends_at=datetime(2026, 12, 24, 18, 0, tzinfo=KST))
    windows = apps.get_model("christmas", "OpenWindow").objects.filter(event_id=SEASON_UUID)
    windows.filter(window_no=2).update(
        starts_at=main_start, ends_at=datetime(2026, 12, 24, 18, 0, tzinfo=KST), is_final=True)
    return windows


def change_schedule(apps, schema_editor):
    """사전 참여 회차를 없애고 본 운영을 12월 24일 09:50에 연다."""
    start = datetime(2026, 12, 24, 9, 50, tzinfo=KST)
    set_times(apps, start, start).filter(window_no=1).delete()


def restore_schedule(apps, schema_editor):
    """0003이 넣은 시각으로 되돌린다."""
    start = datetime(2026, 12, 22, 15, 0, tzinfo=KST)
    set_times(apps, start, datetime(2026, 12, 23, 9, 0, tzinfo=KST)).get_or_create(
        event_id=SEASON_UUID, window_no=1, defaults=dict(
            window_uuid=uuid5(SEASON_UUID, "window-1"), phase="PRE_OPEN",
            starts_at=start, ends_at=datetime(2026, 12, 22, 18, 0, tzinfo=KST), is_final=False))


class Migration(migrations.Migration):

    dependencies = [
        ("christmas", "0003_season_seed"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(recalculate_roles, migrations.RunPython.noop),
        migrations.RunPython(change_schedule, restore_schedule),
        migrations.RemoveConstraint(model_name="participant", name="event_participant_role_valid"),
        migrations.RemoveConstraint(model_name="participant", name="event_participant_source_valid"),
        migrations.RemoveConstraint(model_name="inventory", name="event_inventory_reserve_nonneg"),
        migrations.RemoveConstraint(model_name="inventoryledger", name="event_ledger_after_range"),
        # 기본값을 먼저 둬서, 행이 있는 DB도 0003으로 되돌릴 때 칸을 다시 만들 수 있게 한다.
        migrations.AlterField(model_name="participant", name="role_source", field=models.CharField(
            choices=[("COHORT", "프로필 기수"), ("STAFF", "관리자 권한")], default="COHORT", max_length=16)),
        migrations.AlterField(model_name="inventoryledger", name="reserve_after",
                              field=models.IntegerField(default=0)),
        migrations.RemoveField(model_name="participant", name="role_source"),
        migrations.RemoveField(model_name="inventory", name="snowball_reserve"),
        migrations.RemoveField(model_name="inventoryledger", name="reserve_delta"),
        migrations.RemoveField(model_name="inventoryledger", name="reserve_after"),
        migrations.AlterField(model_name="participant", name="participant_role", field=models.CharField(
            choices=[("STUDENT", "교육생"), ("OPERATOR", "운영자")], max_length=16)),
        migrations.AddConstraint(model_name="participant", constraint=models.CheckConstraint(
            name="event_participant_role_valid", condition=Q(participant_role__in=["STUDENT", "OPERATOR"]))),
        migrations.AddConstraint(model_name="inventoryledger", constraint=models.CheckConstraint(
            name="event_ledger_after_range",
            condition=Q(note_after__gte=0, note_after__lte=100, snowball_after__gte=0, snowball_after__lte=1000,
                        big_snowball_after__gte=0, big_snowball_after__lte=25))),
        migrations.AlterField(model_name="wishnoteaction", name="action", field=models.CharField(
            choices=[("DELETE", "삭제"), ("HIDE", "숨김"), ("REPUBLISH", "재공개"), ("AUTO_HIDE", "자동 숨김")],
            max_length=16)),
        migrations.AlterField(model_name="wishnoteaction", name="operator_user", field=models.ForeignKey(
            blank=True, db_column="operator_user_uuid", null=True, on_delete=models.PROTECT, related_name="+",
            to=settings.AUTH_USER_MODEL)),
        migrations.AddConstraint(model_name="wishnoteaction", constraint=models.CheckConstraint(
            name="event_note_action_operator_valid",
            condition=Q(action="AUTO_HIDE", operator_user__isnull=True)
            | (~Q(action="AUTO_HIDE") & Q(operator_user__isnull=False)))),
    ]
