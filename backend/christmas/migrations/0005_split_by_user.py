"""계정별 테이블 7개를 user_uuid로 나눠 저장할 수 있는 구조로 바꾼다. 규칙은 DB-05 7장과 같다.

일반 PostgreSQL에서도 같은 구조를 쓴다. 실제로 나누는 일(Citus 적용)은 DB-05 7.6 절차로 따로 한다.
Django 5.2는 복합 기본키를 가리키는 외래키를 만들지 못해 기본키와 복합 외래키는 SQL로 바꾼다.
"""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q

PRIMARY_KEYS = {
    "event_participant": "participant_uuid",
    "event_inventory": "inventory_uuid",
    "event_inventory_ledger": "ledger_uuid",
    "event_market_order": "order_uuid",
    "event_game_play": "play_uuid",
    "event_tutorial_step_log": "step_log_uuid",
    "event_pending_result": "pending_uuid",
}
# (테이블, 제약 이름, 칸, 가리키는 테이블). 이름과 칸은 DB-05 7.6 mode-fk와 같다.
SAME_USER_KEYS = [
    ("event_market_order", "event_market_order_inventory_fk", "inventory_uuid", "event_inventory"),
    ("event_inventory_ledger", "event_inventory_ledger_inventory_fk", "inventory_uuid", "event_inventory"),
    ("event_inventory_ledger", "event_inventory_ledger_order_fk", "order_uuid", "event_market_order"),
    ("event_pending_result", "event_pending_result_play_fk", "play_uuid", "event_game_play"),
    ("event_pending_result", "event_pending_result_order_fk", "order_uuid", "event_market_order"),
]
# (모델, 제약 이름, 예전 칸, 조건). 새 제약은 맨 앞에 user를 더한다.
UNIQUES = [
    ("participant", "event_participant_note_unique", ["first_note"], Q(first_note__isnull=False)),
    ("marketorder", "event_order_request_unique", ["inventory", "request_uuid"], None),
    ("inventoryledger", "event_ledger_request_unique", ["inventory", "request_uuid"], Q(request_uuid__isnull=False)),
    ("inventoryledger", "event_ledger_order_unique", ["order"], Q(reason_code="PURCHASE")),
    ("inventoryledger", "event_ledger_note_unique", ["reason_code", "note"],
     Q(reason_code__in=["NOTE_USE", "TUTORIAL_NOTE_REWARD"])),
    ("inventoryledger", "event_ledger_tutorial_unique", ["inventory", "reason_code"],
     Q(reason_code="TUTORIAL_NOTE_REWARD")),
    ("inventoryledger", "event_ledger_action_unique", ["inventory", "action_uuid"], Q(action_uuid__isnull=False)),
    ("pendingresult", "event_pending_play_unique", ["request_kind", "play"], Q(play__isnull=False)),
    ("pendingresult", "event_pending_learning_unique", ["request_kind", "learning_session"],
     Q(learning_session__isnull=False)),
    ("pendingresult", "event_pending_note_unique", ["request_kind", "note"], Q(note__isnull=False)),
    ("pendingresult", "event_pending_order_unique", ["request_kind", "order"], Q(order__isnull=False)),
]


def foreign_key(to, column, **kwargs):
    kwargs.setdefault("related_name", "+")
    return models.ForeignKey(to=to, db_column=column, on_delete=django.db.models.deletion.PROTECT, **kwargs)


def primary_key(table, columns):
    return [f"ALTER TABLE {table} DROP CONSTRAINT {table}_pkey;",
            f"ALTER TABLE {table} ADD CONSTRAINT {table}_pkey PRIMARY KEY ({columns});"]


def unlinked(model, field, to, column, **kwargs):
    return migrations.AlterField(model, field, foreign_key(to, column, db_constraint=False, **kwargs))


class Migration(migrations.Migration):

    dependencies = [
        ("christmas", "0004_two_roles_no_reserve"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # 1. 주문과 이력에 계정 칸을 더하고 보유품의 계정으로 채운다.
        *(migrations.AddField(model, "user", foreign_key(settings.AUTH_USER_MODEL, "user_uuid", null=True))
          for model in ("marketorder", "inventoryledger")),
        migrations.RunSQL(
            [f"UPDATE {table} t SET user_uuid = i.user_uuid FROM event_inventory i "
             "WHERE i.inventory_uuid = t.inventory_uuid;" for table in ("event_market_order", "event_inventory_ledger")],
            migrations.RunSQL.noop),
        *(migrations.AlterField(model, "user", foreign_key(settings.AUTH_USER_MODEL, "user_uuid"))
          for model in ("marketorder", "inventoryledger")),
        # 2. 한 칸짜리 기본키를 가리키는 외래키와, 나누지 않는 테이블을 가리키는 외래키를 없앤다.
        unlinked("marketorder", "inventory", "christmas.inventory", "inventory_uuid", related_name="orders"),
        unlinked("inventoryledger", "inventory", "christmas.inventory", "inventory_uuid", related_name="ledger"),
        unlinked("inventoryledger", "order", "christmas.marketorder", "order_uuid", null=True, blank=True),
        unlinked("gameplay", "session", "eventing.platformsession", "session_uuid"),
        unlinked("pendingresult", "order", "christmas.marketorder", "order_uuid", null=True, blank=True),
        unlinked("pendingresult", "play", "christmas.gameplay", "play_uuid", null=True, blank=True),
        unlinked("pendingresult", "learning_session", "learning.learningsession", "learning_session_id",
                 null=True, blank=True),
        # 3. 기본키에 계정 칸을 넣고, 같은 계정의 행만 가리키는 외래키를 만든다.
        *(migrations.RunSQL(primary_key(table, f"user_uuid, {column}"), primary_key(table, column))
          for table, column in PRIMARY_KEYS.items()),
        *(migrations.RunSQL(
            f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY (user_uuid, {column}) "
            f"REFERENCES {target} (user_uuid, {column});",
            f"ALTER TABLE {table} DROP CONSTRAINT {name};") for table, name, column, target in SAME_USER_KEYS),
        # 4. 고유 제약에 계정 칸을 넣는다.
        *(migrations.RemoveConstraint(model, name) for model, name, _, _ in UNIQUES),
        *(migrations.AddConstraint(model, models.UniqueConstraint(
            name=name, fields=["user", *fields], condition=condition)) for model, name, fields, condition in UNIQUES),
    ]
