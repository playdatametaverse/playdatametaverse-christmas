from uuid import UUID, uuid5

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from eventing.models import MapFloor, MapZone
from wish_tree.models import EventDefinition, WishTree
from wish_tree.schema_v1 import create_tables


class Command(BaseCommand):
    help = "공통 시즌 생성 후 DB-05 소원트리 테이블과 시그니처 홀 기준 행을 준비합니다."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("--event-uuid", required=True, type=UUID)

    def handle(self, *args, **options):
        event = options["event_uuid"]
        if "event_definition" not in connection.introspection.table_names():
            raise CommandError("DBA의 event_definition 생성이 먼저 필요합니다.")
        if event.version != 5 or not EventDefinition.objects.filter(pk=event).exists():
            raise CommandError("등록된 시즌의 UUID v5를 지정하세요.")
        floor = MapFloor.objects.filter(code="campus").first()
        if not floor:
            raise CommandError("18층 campus 기준 데이터가 필요합니다.")
        with connection.schema_editor() as editor:
            create_tables(apps, editor)
        code = "christmas-signature-tree"
        with transaction.atomic():
            zone, _ = MapZone.objects.get_or_create(
                floor=floor, code="class3-4", defaults={"zone_type": "CLASSROOM", "name": "시그니처 홀"})
            tree, _ = WishTree.objects.get_or_create(
                event_id=event, tree_code=code,
                defaults={"tree_uuid": uuid5(event, code), "zone": zone, "tree_name": "소원트리"})
            if tree.zone_id != zone.pk or tree.pk != uuid5(event, code):
                raise CommandError("기존 트리의 구역 또는 UUID가 다릅니다. DBA 확인이 필요합니다.")
        self.stdout.write(f"{code} {tree.pk}")
        if "event_pending_result" not in connection.introspection.table_names():
            self.stderr.write("쪽지 등록 전 공통 event_pending_result 생성이 필요합니다.")
