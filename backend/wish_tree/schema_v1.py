"""DB-05 §3.5 연동 전 기존 테이블의 필수 열과 키만 검사한다."""
from .models import Change, EventDefinition, Heart, Note, Report, WishTree


# 제약 이름은 DBA에서 정한다. 저장·동시성 처리에 필요한 고유 키의 열만 비교한다.
UNIQUE_FIELDS = {
    WishTree: (("event", "tree_code"),),
    Note: (("author", "request_uuid"), ("tree", "topic_code", "page_no", "slot_no"), ("legacy_note_ref",)),
    Heart: (("note", "user"),),
    Report: (("note", "user"),),
}


def check_existing(db, cursor, model):
    name = model._meta.db_table
    columns = {col.name for col in db.introspection.get_table_description(cursor, name)}
    missing = {f.column for f in model._meta.local_fields} - columns
    if missing:
        raise RuntimeError(f"{name} DB-05 필수 열 누락: {sorted(missing)}")
    keys = db.introspection.get_constraints(cursor, name).values()
    for field in model._meta.local_fields:
        if field.primary_key and not any(k["primary_key"] and k["columns"] == [field.column] for k in keys):
            raise RuntimeError(f"{name} 기본 키 확인 필요: {field.column}")
        if field.many_to_one:
            target = (field.related_model._meta.db_table, field.target_field.column)
            if not any(k["foreign_key"] == target and k["columns"] == [field.column] for k in keys):
                raise RuntimeError(f"{name} 외래 키 확인 필요: {field.column}")
    for fields in UNIQUE_FIELDS.get(model, ()):
        columns = {model._meta.get_field(f).column for f in fields}
        if not any(k["unique"] and set(k["columns"]) == columns for k in keys):
            raise RuntimeError(f"{name} 고유 키 확인 필요: {sorted(columns)}")


def validate_tables(db):
    models = (EventDefinition, WishTree, Note, Heart, Report, Change)
    missing = {model._meta.db_table for model in models} - set(db.introspection.table_names())
    if missing:
        raise RuntimeError("DBA 이벤트 마이그레이션을 먼저 적용하세요. 누락 테이블 " + ", ".join(sorted(missing)))
    with db.cursor() as cursor:
        for model in models:
            check_existing(db, cursor, model)
