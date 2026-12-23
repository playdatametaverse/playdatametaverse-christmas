"""크리스마스 시즌 행과 운영 시간 행을 넣는다. 값은 DB-05 2.5, 3.2와 같다."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5

from django.db import migrations

# UUID v5, DNS 이름공간, 이름 christmas-2026.playdatametaverse
# 서버 환경 변수 SNOW_ARENA_EVENT_UUID에도 같은 값을 넣는다.
SEASON_UUID = UUID("81205387-1315-5ef5-a0e0-349cdd5fb5cf")
KST = timezone(timedelta(hours=9))
WINDOWS = [
    (1, "PRE_OPEN", datetime(2026, 12, 22, 15, 0, tzinfo=KST), datetime(2026, 12, 22, 18, 0, tzinfo=KST), False),
    (2, "MAIN", datetime(2026, 12, 23, 9, 0, tzinfo=KST), datetime(2026, 12, 24, 18, 0, tzinfo=KST), True),
]


def add_season(apps, schema_editor):
    EventDefinition = apps.get_model("christmas", "EventDefinition")
    OpenWindow = apps.get_model("christmas", "OpenWindow")
    EventDefinition.objects.get_or_create(event_uuid=SEASON_UUID, defaults=dict(
        event_type="CAMPAIGN", event_name="2026 크리스마스 이벤트",
        starts_at=WINDOWS[0][2], ends_at=WINDOWS[-1][3]))
    for no, phase, starts_at, ends_at, is_final in WINDOWS:
        OpenWindow.objects.get_or_create(event_id=SEASON_UUID, window_no=no, defaults=dict(
            window_uuid=uuid5(SEASON_UUID, f"window-{no}"), phase=phase,
            starts_at=starts_at, ends_at=ends_at, is_final=is_final))


def remove_season(apps, schema_editor):
    apps.get_model("christmas", "OpenWindow").objects.filter(event_id=SEASON_UUID).delete()
    apps.get_model("christmas", "EventDefinition").objects.filter(event_uuid=SEASON_UUID).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("christmas", "0002_snowball_craft"),
    ]

    operations = [
        migrations.RunPython(add_season, remove_season),
    ]
