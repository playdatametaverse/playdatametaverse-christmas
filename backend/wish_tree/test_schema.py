"""DBA 앱이 없는 테스트 DB에서만 사용하는 DB-05 대역. 서비스나 마이그레이션에서 호출하지 않는다."""
from django.apps import apps
from django.db import models
from django.db.migrations.state import ProjectState
from django.db.models import Q
from django.db.models.functions import Length, Trim
from django.db.models.lookups import GreaterThan, LessThanOrEqual

from .domain import TOPICS


# 실행 중인 ORM에 인덱스·제약 이름을 등록하지 않고 격리된 모델 사본에만 적용한다.
CONSTRAINTS = {
    "wishtree": [
        models.UniqueConstraint(fields=["event", "tree_code"], name="ewish_event_code"),
        models.CheckConstraint(condition=Q(page_capacity__gte=1), name="ewish_capacity"),
    ],
    "note": [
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
    ],
    "heart": [models.UniqueConstraint(fields=["note", "user"], name="ewish_one_heart")],
    "report": [
        models.UniqueConstraint(fields=["note", "user"], name="ewish_one_report"),
        models.CheckConstraint(condition=GreaterThan(Length(Trim("reason_text")), 0), name="ewish_reason"),
    ],
    "change": [
        models.CheckConstraint(condition=Q(action__in=["DELETE", "HIDE", "KEEP", "REPUBLISH"]), name="ewish_action"),
    ],
    "receipt": [
        models.UniqueConstraint(fields=["user_uuid", "request_kind", "request_uuid"],
                                condition=Q(request_uuid__isnull=False), name="ewish_test_req"),
        models.UniqueConstraint(fields=["request_kind", "note"], condition=Q(note__isnull=False),
                                name="ewish_test_note"),
    ],
}


def create_test_tables(editor):
    state = ProjectState.from_apps(apps)
    existing = set(editor.connection.introspection.table_names())
    for name, constraints in CONSTRAINTS.items():
        state.models["wish_tree", name].options["constraints"] = constraints
    for name in ("eventdefinition", "wishtree", "note", "heart", "change", "report", "receipt"):
        model = state.apps.get_model("wish_tree", name)
        if model._meta.db_table not in existing:
            editor.create_model(model)
