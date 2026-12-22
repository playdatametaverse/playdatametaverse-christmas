"""DB-05 §3.5 초기 스키마. 0002에서 사용하므로 이후 변경은 새 마이그레이션으로 한다."""
import warnings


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
    for constraint in model._meta.constraints:
        if not getattr(constraint, "fields", ()):
            continue
        fields = [model._meta.get_field(f).column for f in constraint.fields]
        if not any(k["unique"] and k["columns"] == fields for k in keys):
            raise RuntimeError(f"{name} 고유 키 확인 필요: {fields}")


def create_tables(apps, schema_editor):
    db = schema_editor.connection
    tables = set(db.introspection.table_names())
    if "event_definition" not in tables:
        warnings.warn("event_definition 미생성. DBA 적용 후 setup_wish_tree --event-uuid 로 생성하세요.")
        return
    if not db.features.supports_partial_indexes:
        raise RuntimeError("공개 자리 중복 방지를 위해 부분 고유 인덱스가 필요합니다.")
    models = [apps.get_model("wish_tree", name) for name in ("WishTree", "Note", "Heart", "Report", "Change")]
    # 기존 DBA 테이블을 덮어쓰거나 열을 변경하지 않는다.
    with db.cursor() as cursor:
        for model in models:
            if model._meta.db_table in tables:
                check_existing(db, cursor, model)
    for model in models:
        if model._meta.db_table not in tables:
            schema_editor.create_model(model)
