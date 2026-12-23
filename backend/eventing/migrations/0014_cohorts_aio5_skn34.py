"""참가 기수에 AIO 5기를 넣고 SKN 34기를 뺀다. 운영자가 시험용 계정에 지정할 테스트 기수도 넣는다."""
from uuid import UUID

from django.db import IntegrityError, migrations, transaction

AIO_5 = ("aio-5", UUID("9d4c8f7f-bdcc-4be6-9ce9-23c111554d1b"), "AIO 5기")
SKN_34 = ("skn-34", UUID("fa054023-6ca8-46a7-9d49-87ac49be7cc6"), "SKN 34기")

TEST = ("test-account", UUID("c7550595-f879-5852-9205-ab7ad73d5cdb"), "테스트")


def add(apps, schema_editor, group):
    code, group_uuid, name = group
    apps.get_model("eventing", "ClassGroup").objects.using(schema_editor.connection.alias).get_or_create(
        code=code, defaults={"class_group_uuid": group_uuid, "name": name, "status": "ACTIVE"})


def remove_if_unused(schema_editor, group):
    """프로필이나 기록이 가리키는 기수는 지우지 않고 남긴다. 가입 선택지는 코드의 목록이 정하므로 남아도 고를 수 없다."""
    connection = schema_editor.connection
    try:
        with transaction.atomic(using=connection.alias), connection.cursor() as cursor:
            cursor.execute("DELETE FROM eventing_classgroup WHERE code = %s", [group[0]])
            # 외래키 검사는 커밋 때로 미뤄져 있으므로 여기서 바로 검사한다.
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")
    except IntegrityError:
        print(f"\n  {group[2]} 기수를 가리키는 행이 있어 기수 행을 지우지 않았습니다.")


def forwards(apps, schema_editor):
    add(apps, schema_editor, AIO_5)
    add(apps, schema_editor, TEST)
    remove_if_unused(schema_editor, SKN_34)


def backwards(apps, schema_editor):
    add(apps, schema_editor, SKN_34)
    remove_if_unused(schema_editor, AIO_5)
    remove_if_unused(schema_editor, TEST)


class Migration(migrations.Migration):
    dependencies = [
        ("eventing", "0013_cs_learning_catalog"),
        # 프로필의 기수 칸이 기수 테이블을 가리키게 된 뒤에 지워야 외래키로 확인할 수 있다.
        ("accounts", "0011_position_remove_profile_id_and_more"),
    ]
    operations = [migrations.RunPython(forwards, backwards)]
