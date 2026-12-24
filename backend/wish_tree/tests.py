"""05 §00.7 and 10 T07. No real event account or wallet is required."""
import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import NAMESPACE_URL, uuid4, uuid5

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, migrations, transaction
from django.db.migrations.loader import MigrationLoader
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import now

from eventing.models import MapFloor, MapZone

from . import urls
from .domain import Problem, signature, text
from .models import EventDefinition, Note, Receipt, Report, WishTree
from .ports import Context, RewardDelayed
from .test_schema import create_test_tables
from .services import Tree


def create_season(name):
    event_id = uuid5(NAMESPACE_URL, name)
    if apps.is_installed("christmas"):
        apps.get_model("christmas", "EventDefinition").objects.create(
            pk=event_id, event_type="CAMPAIGN", event_name="소원트리 검증")
    else:
        EventDefinition.objects.create(pk=event_id)
    return event_id


class TreeTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        # DBA 마이그레이션이 있는 환경에서는 실제 테이블로 검증한다.
        if not apps.is_installed("christmas") and "event_wish_tree" not in connection.introspection.table_names():
            with connection.schema_editor() as editor:
                create_test_tables(editor)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        cls.event = create_season("test:wish-tree")
        floor, _ = MapFloor.objects.get_or_create(code="campus", defaults={"name": "18층"})
        zone, _ = MapZone.objects.get_or_create(floor=floor, code="class3-4",
                                                defaults={"zone_type": "CLASSROOM", "name": "시그니처 홀"})
        code = "christmas-signature-tree"
        cls.tree = uuid5(cls.event, code)
        WishTree.objects.create(pk=cls.tree, event_id=cls.event, zone=zone, tree_code=code, tree_name="소원트리")

    def new_user(self):
        return get_user_model().objects.create(username=uuid4().hex).pk


class SchemaTests(TreeTestCase):
    def test_setup_reuses_existing_schema_without_ddl(self):
        with CaptureQueriesContext(connection) as queries:
            call_command("setup_wish_tree", event_uuid=self.event, stdout=Mock())
        for query in queries:
            self.assertNotRegex(query["sql"], r"(?i)^\s*(CREATE|ALTER|DROP|TRUNCATE)\b")
        self.assertEqual(WishTree.objects.get(event_id=self.event).pk, self.tree)

    def test_setup_refuses_missing_tables_without_creating_them(self):
        with patch.object(connection.introspection, "table_names", return_value=["event_definition"]):
            with self.assertRaisesRegex(CommandError, "event_wish_note"):
                call_command("setup_wish_tree", event_uuid=self.event)

    def test_wish_tree_does_not_manage_dba_tables(self):
        expected = {"event_definition", "event_pending_result", "event_wish_tree", "event_wish_note",
                    "event_wish_heart", "event_wish_report", "event_wish_note_action"}
        models = list(apps.get_app_config("wish_tree").get_models())
        self.assertEqual({model._meta.db_table for model in models}, expected)
        for model in models:
            self.assertFalse(model._meta.managed)
            self.assertFalse(model._meta.constraints or model._meta.indexes)
        self.assertTrue(expected.issubset(connection.introspection.table_names()))

    def test_wish_migrations_have_no_database_operations(self):
        loader = MigrationLoader(connection)
        for key in (("wish_tree", "0001_initial"), ("wish_tree", "0002_event_wish_tables")):
            for operation in loader.graph.nodes[key].operations:
                self.assertIsInstance(operation, migrations.SeparateDatabaseAndState)
                self.assertEqual(operation.database_operations, [])
        state = loader.project_state([("wish_tree", "0002_event_wish_tables")])
        self.assertFalse(any(model._meta.managed for model in state.apps.get_app_config("wish_tree").get_models()))

    def test_database_rejects_invalid_note_and_duplicate_public_slot(self):
        fields = dict(tree_id=self.tree, author_id=self.new_user(), received_at=now(),
                      topic_code="WISH", page_no=1, slot_no=1, body="소원")
        for change in (dict(body="   "), dict(body="a"*1001), dict(nickname="a"*201),
                       dict(topic_code="OTHER"), dict(page_no=0), dict(slot_no=0), dict(visibility="UNKNOWN")):
            with self.subTest(change=change), self.assertRaises(IntegrityError), transaction.atomic():
                Note.objects.create(**(fields | change), request_uuid=uuid4())
        original = Note.objects.create(**fields, request_uuid=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Note.objects.create(**fields, request_uuid=uuid4())
        Note.objects.filter(pk=original.pk).update(visibility="HIDDEN")
        Note.objects.create(**fields, request_uuid=uuid4())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Note.objects.create(**(fields | {"slot_no": 2}), request_uuid=original.request_uuid)


class CharacterLimitTests(SimpleTestCase):
    def test_combined_characters_at_body_and_report_limits(self):
        for unit in ("🙂‍↔️", "🙂‍↕️", "👨‍👩‍👧‍👦", "👍🏽", "🇰🇷", "1️⃣", "e\u0301", "ｶﾞ", "한"):
            with self.subTest(unit=unit):
                self.assertEqual(text(unit * 50, "body", 50, 1000), unit * 50)
                with self.assertRaises(Problem):
                    text(unit * 51, "body", 50, 1000)
                if len(unit) <= 4:
                    self.assertEqual(text(unit * 100, "reason_text", 100, 400), unit * 100)
                    with self.assertRaises(Problem):
                        text(unit * 100 + "!", "reason_text", 100, 400)

    def test_nickname_width(self):
        for unit in ("🙂‍↔️", "👨‍👩‍👧‍👦", "🇰🇷", "1️⃣", "가", "カ", "ｶ", "ｶﾞ", "ー", "漢"):
            with self.subTest(unit=unit):
                self.assertEqual(signature(unit * 6), unit * 6)
                with self.assertRaises(Problem):
                    signature(unit * 6 + "a")
                with self.assertRaises(Problem):
                    signature(unit * 7)
        for value in ("겨울 Day!🎄1", "e\u0301" * 12, "^$!&. A1bcDE"):
            self.assertEqual(signature(value), value)
            with self.assertRaises(Problem):
                signature(value + "!")

    def test_joiners_do_not_merge_arbitrary_characters(self):
        for value in ("a\u200db", "🙂\u200da", "🙂\u200d\u200d🙂", "🇰🇷🇯🇵"):
            with self.subTest(value=value), self.assertRaises(Problem):
                text(value, "body", 1, 1000)


class ModerationTests(TreeTestCase):
    def setUp(self):
        self.user = self.new_user()
        self.note = Note.objects.create(
            tree_id=self.tree, author_id=self.user, received_at=now(), request_uuid=uuid4(),
            topic_code="WISH", page_no=1, slot_no=1,
            body="따뜻한 겨울 보내세요.", nickname="눈꽃",
        )
        self.author = self.service(self.user)
        self.ops = self.service(self.new_user(), operator=True)

    def service(self, user, *, operator=False, can_read=True):
        received = now()
        gateway = Mock()
        gateway.participant.return_value = (can_read, "COMPLETED" if can_read else "NOTE_BOUGHT")
        ctx = Context(user, self.tree, True, operator, received - timedelta(hours=1), received + timedelta(hours=1))
        return Tree(ctx, gateway, received)

    def test_author_cannot_delete_even_with_note_id(self):
        request = RequestFactory().delete(f"/notes/{self.note.pk}/")
        request.user = SimpleNamespace(pk=self.user, is_authenticated=True)
        self.assertEqual(urls.note(request, uid=self.note.pk).status_code, 405)
        with self.assertRaisesRegex(Problem, "OPERATOR_REQUIRED"):
            self.author.change(self.note.pk, "DELETE", "0")
        self.note.refresh_from_db()
        self.assertEqual(self.note.visibility, "PUBLIC")
        self.assertFalse(self.note.history.exists())

    def test_operator_queries_reject_participants_even_with_an_id(self):
        self.author.report(self.note.pk, "본인 신고")
        for fn in (lambda: self.author.cases(None, 20), lambda: self.author.review(self.note.pk),
                   lambda: self.author.reported_body(self.note.pk)):
            with self.assertRaisesRegex(Problem, "OPERATOR_REQUIRED"):
                fn()

    def pending_ids(self):
        return [str(pk) for pk in self.note.reports.filter(resolved_note_action__isnull=True)
                .values_list("pk", flat=True)]

    def test_staff_can_read_reported_public_and_hidden_but_not_deleted(self):
        uid = self.note.pk
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            self.ops.reported_body(uid)
        self.author.report(uid, "확인 요청")
        other = Tree(replace(self.ops.ctx, tree=uuid4()), self.ops.gateway, self.ops.received)
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            other.reported_body(uid)
        for version, action in enumerate(["HIDE", "DELETE"]):
            review = self.ops.review(uid)
            self.assertEqual(review["body"], self.note.body)
            self.assertFalse({"author", "nickname", "author_id"} & review.keys())
            self.assertEqual(self.ops.reported_body(uid), {"note_uuid": uid, "body": self.note.body})
            self.ops.change(uid, action, str(version), self.pending_ids())
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            self.ops.reported_body(uid)
        self.assertNotIn("body", self.ops.review(uid))
        self.assertEqual(self.ops.cases(None, 10, "history")["items"][0]["preview"], "")

    def test_watch_requires_staff_and_only_accepts_a_revision_pair(self):
        request = RequestFactory().get("/", {"since": "2,0"})
        request.user = SimpleNamespace(pk=self.ops.ctx.user, is_authenticated=True, is_active=True, is_staff=False)
        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as factory, \
                patch.object(urls.live, "wait_for_change") as wait:
            factory.return_value.return_value.context.return_value = self.ops.ctx
            self.assertEqual(urls.changes(request).status_code, 403)
            request.user.is_staff = True
            bad = RequestFactory().get("/", {"since": "1,-1"})
            bad.user = request.user
            self.assertEqual(urls.changes(bad).status_code, 400)
            wait.assert_not_called()
            response = urls.changes(request)
            self.assertEqual((response.status_code, response.content), (204, b""))
            self.assertEqual(wait.call_args.args[1], [2, 0])

    def test_only_committed_new_reports_and_decisions_wake_operators(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL 전용 알림")
        uid = self.note.pk
        author = self.service(self.new_user())
        with self.captureOnCommitCallbacks() as callbacks:
            author.report(uid, "신고")
            author.report(uid, "중복 신고")
            with self.assertRaises(RuntimeError), transaction.atomic():
                self.ops.change(uid, "KEEP", "0", self.pending_ids())
                raise RuntimeError("rollback")
            self.ops.change(uid, "HIDE", "0", self.pending_ids())
            self.ops.change(uid, "REPUBLISH", "1")
            self.ops.change(uid, "DELETE", "2")
            self.ops.change(uid, "DELETE", "2")
        self.assertEqual(len(callbacks), 4)

    def test_keep_groups_pending_and_preserves_closed_reports(self):
        uid = self.note.pk
        self.author.report(uid, "첫 신고")
        reviewed = self.pending_ids()
        for _ in range(2):
            self.service(self.new_user()).report(uid, "추가 신고")
        self.assertEqual(self.ops.cases(None, 20, "summary")["counts"]["pending"], 1)
        self.assertEqual(self.ops.cases(None, 20)["items"][0]["pending_count"], 3)
        with self.assertRaisesRegex(Problem, "REPORTS_CHANGED"):
            self.ops.change(uid, "KEEP", "0", reviewed)
        self.assertEqual(self.note.history.count(), 0)
        self.ops.change(uid, "KEEP", "0", self.pending_ids())
        self.assertFalse(self.ops.cases(None, 20)["items"])
        self.assertEqual(self.ops.review(uid)["history"][0]["report_count"], 3)
        self.service(self.new_user()).report(uid, "다음 신고")
        row = self.ops.cases(None, 20)["items"][0]
        self.assertEqual((row["report_count"], row["pending_count"]), (4, 1))
        self.ops.change(uid, "DELETE", "1")
        self.assertEqual(self.pending_ids(), [])
        self.assertEqual([item["report_count"] for item in self.ops.review(uid)["history"]], [1, 3])

    def test_moderation_api_compares_reviewed_set_under_lock(self):
        uid = self.note.pk
        self.author.report(uid, "첫 번째")
        self.service(self.new_user()).report(uid, "두 번째")
        ids = self.pending_ids()

        def post(data):
            request = RequestFactory().post("/", {"action": "HIDE", "expected_version": "0", **data},
                                            content_type="application/json")
            request.user = SimpleNamespace(pk=self.ops.ctx.user, is_authenticated=True, is_active=True, is_staff=True)
            return urls.moderate(request, uid=uid)

        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as provider:
            provider.return_value.return_value.context.return_value = self.ops.ctx
            self.assertEqual(post({}).status_code, 400)
            for bad in (ids[:1], ids + ids, [ids[0], str(uuid4())]):
                response = post({"report_ids": bad})
                self.assertEqual(response.status_code, 409)
                self.assertEqual(json.loads(response.content)["code"], "REPORTS_CHANGED")
            self.assertEqual(post({"report_ids": ids[::-1]}).status_code, 200)
            self.assertEqual(post({"report_ids": ids}).status_code, 409)
        self.assertEqual(self.note.history.count(), 1)
        self.assertEqual(self.note.history.get().resolved_reports.count(), 2)

    def test_no_hide_or_keep_without_pending_reports(self):
        for action in ("HIDE", "KEEP"):
            with self.assertRaisesRegex(Problem, "INVALID_TRANSITION"):
                self.ops.change(self.note.pk, action, "0", [])

    def test_ops_body_checks_session_and_permissions_again_on_each_request(self):
        uid = self.note.pk
        self.author.report(uid, "검토")
        request = RequestFactory().get(f"/ops/notes/{uid}/body/")
        request.user = SimpleNamespace(pk=self.ops.ctx.user, is_authenticated=False, is_active=True, is_staff=True)
        self.assertEqual(urls.reported_body(request, uid=uid).status_code, 401)
        request.user.is_authenticated = True
        request.user.is_active = False
        self.assertEqual(urls.reported_body(request, uid=uid).status_code, 403)
        request.user.is_active = True
        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as factory:
            gateway = factory.return_value.return_value
            gateway.context.return_value = self.ops.ctx
            response = urls.reported_body(request, uid=uid)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(json.loads(response.content), {"note_uuid": str(uid), "body": self.note.body})
            request.user.is_staff = False
            self.assertEqual(urls.reported_body(request, uid=uid).status_code, 403)

    def test_stale_review_does_not_overwrite_newer_decision(self):
        uid = self.note.pk
        self.author.report(uid, "검토 요청")
        version = self.ops.review(uid)["version"]
        self.ops.change(uid, "HIDE", version, self.pending_ids())
        with self.assertRaisesRegex(Problem, "VERSION_CONFLICT"):
            self.ops.change(uid, "DELETE", version)
        self.assertEqual(self.ops.review(uid)["visibility"], "HIDDEN")
        self.assertEqual(self.note.history.count(), 1)

    def test_old_heart_request_does_not_reapply_cancelled_heart(self):
        uid = self.note.pk
        self.author.heart(uid, True, 1)
        self.author.heart(uid, False, 2)
        other = self.service(self.new_user())
        other.heart(uid, True, 1)
        state = self.author.heart(uid, True, 1)
        self.assertEqual(state, {"is_on": False, "action_seq": 2, "heart_count": 1})
        self.assertEqual(other.page("WISH", 1)["items"][0]["heart_count"], 1)

    def test_self_report_is_a_review_request_and_is_idempotent(self):
        uid = self.note.pk
        self.author.report(uid, "본인 검토 요청")
        self.author.report(uid, "중복 요청")
        self.assertEqual(Report.objects.get(note_id=uid).reason_text, "본인 검토 요청")
        self.assertTrue(self.author.detail(uid)["reported_by_me"])
        self.assertEqual(self.ops.review(uid)["visibility"], "PUBLIC")
        self.ops.change(uid, "HIDE", "0", self.pending_ids())
        self.ops.change(uid, "REPUBLISH", "1")
        self.author.report(uid, "재공개 이후")
        self.assertEqual(self.note.reports.count(), 1)

    def test_report_does_not_reveal_identity_or_auto_hide(self):
        uid = self.note.pk
        for _ in range(3):
            self.service(self.new_user()).report(uid, "검토 부탁드립니다")
        review = self.ops.review(uid)
        self.assertEqual(review["visibility"], "PUBLIC")
        self.assertFalse({"author_id", "user_id", "nickname"} & review.keys())
        self.assertEqual(len(review["reports"]), 3)
        for report in review["reports"]:
            self.assertEqual(set(report), {"report_uuid", "reason_text", "created_at", "resolved_note_action_id"})

    def test_operator_only_deletion_records_actor_and_keeps_participation(self):
        uid = self.note.pk
        self.ops.change(uid, "DELETE", "0")
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            self.author.detail(uid)
        self.assertEqual(self.ops.review(uid)["history"][0]["actor_type"], "OPERATOR")
        metrics = self.ops.metrics([self.user])
        self.assertEqual((metrics["registrations"], metrics["public"]), (1, 0))

    def test_staff_reads_all_public_topics_before_first_registration(self):
        ops = self.service(self.new_user(), operator=True, can_read=False)
        ops.gateway.wallet.return_value = dict(note_count=0, shard_balance=0, snowball_count=0,
                                               updated_at=now())
        overview = ops.overview()
        self.assertTrue(overview["can_read"])
        self.assertEqual(len(overview["topics"]), 5)
        for topic in overview["topics"]:
            self.assertTrue(topic["enabled"])
            code = topic["topic_code"]
            if code != "WISH":
                Note.objects.create(tree_id=self.tree, author_id=self.user, received_at=now(), request_uuid=uuid4(),
                                    topic_code=code, page_no=1, slot_no=1, body="공개 쪽지")
            uid = ops.page(code, None)["items"][0]["note_uuid"]
            detail = ops.detail(uid)
            self.assertTrue(detail["can_delete"])
            self.assertEqual(detail["version"], "0")
            self.assertNotIn("author_id", detail)
        self.assertNotIn("body", ops.review(self.note.pk))
        self.assertFalse(ops.overview()["tutorial_completed"])
        ops.gateway.complete_first_note.assert_not_called()
        ops.gateway.grant_reward.assert_not_called()
        self.author.report(self.note.pk, "신고")
        ops.change(self.note.pk, "HIDE", "0", self.pending_ids())
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            ops.detail(self.note.pk)

    def test_direct_deletion_requires_current_active_staff_even_for_author(self):
        uid = self.note.pk
        request = RequestFactory().post("/", {"action": "DELETE", "expected_version": "0"},
                                        content_type="application/json")
        request.user = SimpleNamespace(pk=self.user, is_authenticated=True, is_active=True, is_staff=False)
        read = RequestFactory().get("/")
        read.user = request.user
        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as provider:
            gateway = provider.return_value.return_value
            gateway.context.return_value = replace(self.author.ctx, operator=True)
            gateway.participant.return_value = (True, "COMPLETED")
            item = json.loads(urls.note(read, uid=uid).content)
            self.assertNotIn("can_delete", item)
            self.assertNotIn("version", item)
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 403)
            gateway.context.return_value = self.author.ctx
            request.user.is_staff = True
            item = json.loads(urls.note(read, uid=uid).content)
            self.assertTrue(item["is_mine"] and item["can_delete"])
            request.user.is_staff = False
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 403)
            request.user.is_staff = True
            request.user.is_active = False
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 403)
            request.user.is_active = True
            request.user.is_authenticated = False
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 401)
            request.user.is_authenticated = True
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 200)
            self.assertEqual(urls.moderate(request, uid=uid).status_code, 200)
        self.note.refresh_from_db()
        self.assertEqual(self.note.visibility, "DELETED")
        self.assertEqual(self.note.body, "따뜻한 겨울 보내세요.")
        self.assertFalse(self.note.reports.exists())
        self.assertEqual(self.note.history.count(), 1)

    def test_staff_deletes_other_note_with_version_from_detail(self):
        uid = self.note.pk
        other = self.service(self.new_user(), operator=True, can_read=False)
        detail = other.detail(uid)
        self.assertFalse(detail["is_mine"])
        self.assertNotIn("can_delete", self.author.detail(uid))
        self.author.report(uid, "검토")
        self.ops.change(uid, "HIDE", "0", self.pending_ids())
        self.ops.change(uid, "REPUBLISH", "1")
        with self.assertRaisesRegex(Problem, "VERSION_CONFLICT"):
            other.change(uid, "DELETE", detail["version"])
        other.change(uid, "DELETE", other.detail(uid)["version"])
        self.assertFalse(other.page("WISH", None)["items"])
        with self.assertRaisesRegex(Problem, "NOTE_NOT_FOUND"):
            other.detail(uid)

    def test_cutoff_blocks_new_participant_actions_but_preserves_moderation(self):
        after = Tree(self.author.ctx, self.author.gateway, self.author.ctx.closes_at)
        with self.assertRaisesRegex(Problem, "WINDOW_CLOSED"):
            after.heart(self.note.pk, True, 1)
        with self.assertRaisesRegex(Problem, "WINDOW_CLOSED"):
            after.report(self.note.pk, "검토 요청")
        self.assertFalse(self.note.hearts.exists())
        self.assertFalse(self.note.reports.exists())
        ops = Tree(self.ops.ctx, self.ops.gateway, self.ops.ctx.closes_at)
        self.author.report(self.note.pk, "검토")
        self.assertEqual(ops.change(self.note.pk, "HIDE", "0", self.pending_ids())["visibility"], "HIDDEN")

    def test_full_page_republish_and_history_pagination(self):
        uid = self.note.pk
        self.author.report(uid, "검토")
        self.ops.change(uid, "HIDE", "0", self.pending_ids())
        self.assertEqual(self.ops.cases(None, 20, "hidden")["items"][0]["note_uuid"], uid)
        Note.objects.bulk_create([
            Note(tree_id=self.tree, author_id=self.user, received_at=now(), request_uuid=uuid4(),
                 topic_code="WISH", page_no=1, slot_no=i, body="새 쪽지") for i in range(1, 31)
        ])
        result = self.ops.change(uid, "REPUBLISH", "1")
        self.assertEqual((result["page_no"], result["slot_no"]), (2, 1))
        self.assertEqual(self.ops.review(uid)["history"][0]["from_page_no"], 1)
        another = Note.objects.get(tree_id=self.tree, page_no=1, slot_no=1)
        self.ops.change(another.pk, "DELETE", "0")
        page = self.ops.cases(None, 1, "history")
        self.assertEqual(page["items"][0]["note_uuid"], another.pk)
        self.assertEqual(self.ops.cases(page["next_cursor"], 1, "history")["items"][0]["note_uuid"], uid)

    def test_occupied_slot_moves_without_overwriting(self):
        self.author.report(self.note.pk, "검토")
        self.ops.change(self.note.pk, "HIDE", "0", self.pending_ids())
        replacement = Note.objects.create(
            tree_id=self.tree, author_id=self.new_user(), received_at=now(), request_uuid=uuid4(), topic_code="WISH",
            page_no=1, slot_no=1, body="새 쪽지",
        )
        self.ops.change(self.note.pk, "REPUBLISH", "1")
        self.note.refresh_from_db()
        self.assertEqual(self.note.visibility, "PUBLIC")
        self.assertEqual(self.note.slot_no, 2)
        change = self.note.history.get(action="REPUBLISH")
        self.assertEqual((change.from_slot_no, change.to_slot_no), (1, 2))
        self.assertEqual(self.pending_ids(), [])
        self.assertEqual(self.author.page("WISH", 1)["items"][0]["note_uuid"], replacement.pk)


class RegistrationTests(TreeTestCase):
    def setUp(self):
        received = now()
        self.ctx = Context(self.new_user(), self.tree, True, False, received - timedelta(hours=1),
                           received + timedelta(hours=1))
        self.gateway = Mock()
        self.gateway.wallet.return_value = dict(note_count=1, shard_balance=0, snowball_count=0,
                                                updated_at=received)
        self.gateway.participant.return_value = (False, "NOTE_BOUGHT")
        self.gateway.reward_status.return_value = "DONE"
        self.gateway.reward_snowballs.return_value = 50
        self.gateway.complete_first_note.side_effect = self.record_first
        self.service = Tree(self.ctx, self.gateway, received)
        self.entry = dict(request_uuid=str(uuid4()), body="첫 소원", page_no=1, topic_code="WISH")

    def record_first(self, ctx, note_id):
        self.gateway.first_note_id.return_value = note_id

    def test_my_note_count_tracks_saved_notes_not_attempts_or_inventory(self):
        self.assertEqual(self.service.overview()["my_note_count"], 0)
        saved = self.service.register(self.entry)
        self.assertEqual(saved["my_note_count"], 1)
        self.assertEqual(self.service.register(self.entry)["my_note_count"], 1)
        self.gateway.wallet.return_value["note_count"] = 0
        refused = self.service.register(dict(self.entry, request_uuid=str(uuid4())))
        self.assertEqual((refused["result_code"], refused["my_note_count"]), ("NO_PAPER", 1))
        self.assertEqual(self.service.result(saved["request_uuid"])["my_note_count"], 1)

    def test_quest_count_failure_does_not_block_reading_or_registration(self):
        def unavailable(**kwargs):
            transaction.set_rollback(True)
            raise IntegrityError("count failed")

        with self.assertLogs("wish_tree.services", level="WARNING"), patch.object(
                Note.objects, "filter", side_effect=unavailable):
            self.assertIsNone(self.service.overview()["my_note_count"])
            result = self.service.register(self.entry)
            self.assertIsNone(result["my_note_count"])
            self.assertEqual(result["status"], "DONE")
        self.assertEqual(self.service.page("WISH", 1)["items"][0]["note_uuid"], result["note_uuid"])
        self.assertEqual(self.service.result(result["request_uuid"])["my_note_count"], 1)
        self.gateway.consume_note.assert_called_once()

    def test_my_note_count_spans_topics_pages_and_visibility_for_this_account(self):
        self.service.register(self.entry)  # 익명

        def add(slot, author_id=self.ctx.user, **fields):
            Note.objects.create(tree_id=self.tree, author_id=author_id,
                                topic_code="CHEER", page_no=2, slot_no=slot, received_at=now(),
                                request_uuid=uuid4(), body="힘내세요", nickname="눈꽃", **fields)

        add(1)
        add(2, visibility="HIDDEN")
        add(3, visibility="DELETED")
        add(4, author_id=self.new_user())
        add(5, is_sample=True)
        add(6, abnormal_confirmed_at=now())
        other_event = create_season("test:other-quest")
        call_command("setup_wish_tree", event_uuid=other_event, stdout=Mock())
        Note.objects.create(tree=WishTree.objects.get(event_id=other_event), author_id=self.ctx.user,
                            topic_code="WISH", page_no=1, slot_no=1, received_at=now(),
                            request_uuid=uuid4(), body="지난 행사 쪽지")
        response = self.call_api(urls.overview)
        self.assertEqual(json.loads(response.content)["my_note_count"], 4)

    def test_first_topic_only_and_no_read_until_first_registration(self):
        rejected = self.service.register(dict(self.entry, topic_code="CHEER"))
        self.assertEqual(rejected["result_code"], "FIRST_TOPIC_ONLY")
        receipt = Receipt.objects.get(request_kind="NOTE_REGISTER", user_uuid=self.ctx.user)
        self.assertEqual((receipt.status, receipt.result_code, receipt.note_id), ("DONE", "FIRST_TOPIC_ONLY", None))
        self.assertIsNotNone(receipt.resolved_at)
        self.assertFalse(Note.objects.exists())
        self.gateway.consume_note.assert_not_called()
        self.gateway.complete_first_note.assert_not_called()
        self.gateway.grant_reward.assert_not_called()
        with self.assertRaisesRegex(Problem, "FIRST_NOTE_REQUIRED"):
            self.service.detail(uuid4())

    def call_api(self, view, method="get", body=None, **kwargs):
        factory = RequestFactory()
        request = factory.get("/") if method == "get" else factory.post("/", body, content_type="application/json")
        request.user = SimpleNamespace(pk=self.ctx.user, is_authenticated=True, is_active=True, is_staff=False)
        self.gateway.context.return_value = self.ctx
        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as provider:
            provider.return_value.return_value = self.gateway
            return view(request, **kwargs)

    def test_unnotified_returns_current_state_without_content_and_ack_is_idempotent(self):
        result = self.service.register(self.entry)
        rid = result["request_uuid"]
        self.gateway.participant.return_value = (True, "COMPLETED")
        self.gateway.wallet.return_value["note_count"] = 0
        refused = self.service.register(dict(self.entry, request_uuid=str(uuid4())))
        response = self.call_api(urls.unnotified)
        self.assertIn("no-store", response["Cache-Control"])
        data = json.loads(response.content)
        self.assertTrue(data["can_read"])
        self.assertEqual(data["wallet"]["note_count"], 0)
        items = {row["request_uuid"]: row for row in data["items"]}
        self.assertEqual(items[str(rid)]["note_uuid"], str(result["note_uuid"]))
        self.assertNotIn("body", items[str(rid)])
        self.assertEqual(items[str(refused["request_uuid"])]["status"], "FAILED")
        self.assertEqual(self.call_api(urls.acknowledge, "post", {"user_uuid": "other"}, rid=rid).status_code, 400)
        self.assertEqual(self.call_api(urls.acknowledge, rid=rid).status_code, 405)
        self.assertFalse(Receipt.objects.filter(notified_at__isnull=False).exists())
        self.assertEqual(self.call_api(urls.acknowledge, "post", {}, rid=rid).status_code, 200)
        stamp = Receipt.objects.get(request_uuid=rid).notified_at
        self.assertIsNotNone(stamp)
        self.service.acknowledge(rid)
        self.assertEqual(Receipt.objects.get(request_uuid=rid).notified_at, stamp)
        self.service.acknowledge(refused["request_uuid"])
        self.assertEqual(self.service.unnotified()["items"], [])
        self.assertEqual(self.service.register(self.entry)["note_uuid"], result["note_uuid"])
        self.gateway.consume_note.assert_called_once()
        self.gateway.grant_reward.assert_called_once()

    def test_unnotified_and_ack_are_scoped_to_account_season_and_request_kind(self):
        base = dict(event_uuid=self.event, user_uuid=self.ctx.user, request_kind="NOTE_REGISTER",
                    wait_started_at=now(), resolved_at=now(), result_code="NO_PAPER", status="DONE")
        other_event = create_season("test:wish-tree:other")
        for other in (dict(user_uuid=self.new_user()), dict(event_uuid=other_event), dict(request_kind="PURCHASE")):
            row = Receipt.objects.create(request_uuid=uuid4(), **{**base, **other})
            self.assertEqual(self.call_api(urls.acknowledge, "post", {}, rid=row.request_uuid).status_code, 404)
        self.assertEqual(self.service.unnotified()["items"], [])
        self.assertFalse(Receipt.objects.filter(notified_at__isnull=False).exists())

    def test_unnotified_limits_ack_burst_and_preserves_remaining_results(self):
        for _ in range(11):
            Receipt.objects.create(event_uuid=self.event, user_uuid=self.ctx.user, request_kind="NOTE_REGISTER",
                                   request_uuid=uuid4(), wait_started_at=now(), resolved_at=now(),
                                   status="DONE", result_code="NO_PAPER")
        data = self.service.unnotified()
        self.assertTrue(data["has_more"])
        self.assertEqual(len(data["items"]), 10)
        for item in data["items"]:
            self.service.acknowledge(item["request_uuid"])
        remaining = self.service.unnotified()
        self.assertFalse(remaining["has_more"])
        self.assertEqual(len(remaining["items"]), 1)
        self.assertNotIn(remaining["items"][0], data["items"])

    def test_pending_cannot_be_acknowledged_until_resolved(self):
        row = Receipt.objects.create(event_uuid=self.event, user_uuid=self.ctx.user, request_kind="NOTE_REGISTER",
                                     request_uuid=uuid4(), wait_started_at=now(), status="PENDING")
        rid = row.request_uuid
        self.assertEqual(self.service.result(rid)["status"], "PENDING")
        self.assertEqual(self.service.unnotified()["items"], [dict(request_uuid=rid, status="PENDING")])
        self.assertEqual(self.call_api(urls.acknowledge, "post", {}, rid=rid).status_code, 409)
        row.refresh_from_db()
        self.assertIsNone(row.notified_at)
        Receipt.objects.filter(pk=row.pk).update(status="FAILED", resolved_at=now(), result_code="FINAL_FAILURE")
        self.assertEqual(json.loads(self.call_api(urls.result, rid=rid).content)["status"], "FAILED")
        self.service.acknowledge(rid)
        self.assertEqual(self.service.unnotified()["items"], [])

    def test_entry_is_disabled_without_gateway(self):
        request = RequestFactory().get("/")
        with self.settings(WISH_TREE_GATEWAY=None):
            response = urls.availability(request)
            self.assertEqual(json.loads(response.content), {"enabled": False})
            self.assertIn("no-store", response["Cache-Control"])
        with self.settings(WISH_TREE_GATEWAY="types.SimpleNamespace"):
            self.assertEqual(json.loads(urls.availability(request).content), {"enabled": True})

    def test_pre_cutoff_receipt_can_be_replayed_after_close(self):
        last = Tree(self.ctx, self.gateway, self.ctx.closes_at - timedelta(microseconds=1))
        first = last.register(self.entry)
        after = Tree(self.ctx, self.gateway, self.ctx.closes_at)
        self.assertEqual(after.register(self.entry), first)
        self.assertEqual(after.result(first["request_uuid"]), first)
        with self.assertRaisesRegex(Problem, "REQUEST_MISMATCH"):
            after.register(dict(self.entry, body="다른 글"))
        second = after.register(dict(self.entry, request_uuid=str(uuid4())))
        self.assertEqual(second["result_code"], "WINDOW_CLOSED")
        self.assertEqual(Note.objects.count(), 1)
        self.gateway.consume_note.assert_called_once()
        self.gateway.complete_first_note.assert_called_once()
        self.gateway.grant_reward.assert_called_once()

    def test_full_page_does_not_consume_or_auto_advance(self):
        Note.objects.bulk_create([
            Note(tree_id=self.ctx.tree, author_id=self.ctx.user, received_at=now(), request_uuid=uuid4(), topic_code="WISH",
                 body="기존 소원", page_no=1, slot_no=slot) for slot in range(1, 31)
        ])
        self.assertEqual(self.service.register(self.entry)["result_code"], "PAGE_FULL")
        self.gateway.consume_note.assert_not_called()
        page = self.service.page("WISH", None)
        self.assertTrue(page["has_next"])
        self.assertEqual(page["page_no"], 1)
        self.assertEqual(set(page["items"][0]), {"note_uuid", "slot_no", "heart_count"})
        second = self.service.register(dict(self.entry, request_uuid=str(uuid4()), page_no=2))
        self.assertEqual(second["slot_no"], 1)
        self.assertEqual(self.service.page("WISH", None)["page_no"], 2)
        self.gateway.consume_note.assert_called_once()

    def test_tree_capacity_and_separate_request_kinds(self):
        WishTree.objects.filter(pk=self.tree).update(page_capacity=1)
        Receipt.objects.create(event_uuid=self.event, user_uuid=self.ctx.user,
                               request_uuid=self.entry["request_uuid"], request_kind="PURCHASE",
                               wait_started_at=now(), resolved_at=now(), status="DONE")
        result = self.service.register(self.entry)
        self.assertTrue(result["first_registration"])
        self.assertEqual(self.service.page("WISH", 1)["page_capacity"], 1)
        retry = self.service.register(dict(self.entry, request_uuid=str(uuid4())))
        self.assertEqual(retry["result_code"], "PAGE_FULL")
        self.assertEqual(Receipt.objects.filter(request_kind="PURCHASE").count(), 1)

    def test_rejected_request_does_not_become_a_sale_after_purchase(self):
        self.gateway.wallet.return_value["note_count"] = 0
        result = self.service.register(self.entry)
        self.assertEqual(result["result_code"], "NO_PAPER")
        self.gateway.wallet.return_value["note_count"] = 1
        self.assertEqual(self.service.register(self.entry)["result_code"], "NO_PAPER")
        self.gateway.consume_note.assert_not_called()
        self.assertFalse(Note.objects.exists())
        self.service.register(dict(self.entry, request_uuid=str(uuid4())))
        self.gateway.consume_note.assert_called_once()

    def test_failed_consumption_rolls_back_note_and_allows_same_request_retry(self):
        self.gateway.consume_note.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.service.register(self.entry)
        self.assertFalse(Note.objects.exists())
        self.assertFalse(Receipt.objects.exists())
        self.gateway.complete_first_note.assert_not_called()
        self.gateway.consume_note.side_effect = None
        self.assertEqual(self.service.register(self.entry)["status"], "DONE")
        self.assertEqual(Note.objects.count(), 1)

    def test_delayed_reward_does_not_consume_or_complete_twice(self):
        self.gateway.grant_reward.side_effect = RewardDelayed()
        self.gateway.reward_status.return_value = "PENDING"
        first = self.service.register(self.entry)
        self.assertEqual(first["reward_status"], "PENDING")
        self.gateway.reward_status.return_value = "DONE"
        self.gateway.reward_snowballs.return_value = 50
        retry = self.service.register(self.entry)
        self.assertEqual(retry["note_uuid"], first["note_uuid"])
        self.assertEqual(retry["reward_status"], "DONE")
        self.gateway.consume_note.assert_called_once()
        self.gateway.complete_first_note.assert_called_once()
        self.gateway.grant_reward.assert_called_once()
        self.gateway.queue_reward.assert_called_once()


class ParticipationTests(TreeTestCase):
    def setUp(self):
        self.start = now()
        self.end = self.start + timedelta(hours=1)
        self.student, self.second, self.third, self.test = (self.new_user() for _ in range(4))
        self.operator = self.new_user()
        self.ctx = Context(uuid4(), self.tree, True, True, self.start, self.end)
        self.service = Tree(self.ctx, Mock(), self.start)
        self.args = dict(phase="MAIN", windows=[(self.start, self.end)], student_total=4,
                         roles={self.student: "STUDENT", self.second: "STUDENT",
                                self.third: "STUDENT", self.operator: "OPERATOR", self.test: "OPERATOR"},
                         test_accounts={self.test}, excluded_notes=set())

    def record(self, user, slot, received, visibility="PUBLIC", *, confirmed=True):
        note = Note.objects.create(tree_id=self.tree, author_id=user, received_at=received, request_uuid=uuid4(),
                                   topic_code="WISH", page_no=1, slot_no=slot, body="소원",
                                   visibility=visibility)
        if confirmed:
            Receipt.objects.create(event_uuid=self.event, user_uuid=user, request_uuid=note.request_uuid,
                                   request_kind="NOTE_REGISTER", wait_started_at=received, resolved_at=received,
                                   request_hash="test", note=note, result_code="REGISTERED", status="DONE")
        return note

    def test_participation_api_requires_operator_and_server_inputs(self):
        self.record(self.student, 1, self.start)
        request = RequestFactory().get("/", {"phase": "MAIN"})
        request.user = SimpleNamespace(pk=self.ctx.user, is_authenticated=True, is_active=True, is_staff=False)
        with self.settings(WISH_TREE_GATEWAY="test.Provider"), patch.object(urls, "import_string") as factory:
            gateway = factory.return_value.return_value
            gateway.context.return_value = replace(self.ctx, operator=False)
            self.assertEqual(urls.participation(request).status_code, 403)
            gateway.participation_inputs.assert_not_called()
            request.user.is_staff = True
            gateway.context.return_value = self.ctx
            gateway.participation_inputs.return_value = None
            self.assertEqual(urls.participation(request).status_code, 503)
            gateway.participation_inputs.return_value = {k: v for k, v in self.args.items() if k != "phase"}
            response = urls.participation(request)
            self.assertEqual(json.loads(response.content), self.service.participation(**self.args))
            self.assertNotIn(str(self.student), response.content.decode())
            for query in ("phase=MAIN&student_total=1", "phase=UNKNOWN", "phase=MAIN&phase=PRE_OPEN"):
                bad = RequestFactory().get("/?" + query)
                bad.user = request.user
                self.assertEqual(urls.participation(bad).status_code, 400)

    def test_counts_b1_notes_by_role_without_disclosing_authors(self):
        self.record(self.student, 1, self.start, "DELETED")
        self.record(self.student, 2, self.start)
        self.record(self.second, 3, self.start, "HIDDEN")
        self.record(self.third, 4, self.start)
        self.record(self.test, 5, self.start)
        self.record(self.student, 6, self.start, confirmed=False)
        self.args["excluded_notes"].add(self.record(self.student, 7, self.start).pk)
        self.record(self.student, 8, self.end)
        Note.objects.filter(pk=self.record(self.student, 9, self.start).pk).update(is_sample=True)
        Note.objects.filter(pk=self.record(self.student, 10, self.start).pk).update(legacy_note_ref="previous")
        Note.objects.filter(pk=self.record(self.student, 11, self.start).pk).update(abnormal_confirmed_at=now())
        self.record(self.operator, 12, self.start)
        rows = self.service.participation(**self.args)
        self.assertEqual(rows["STUDENT"], dict(registrations=6, authors=3, repeat_authors=1,
                                               average=2, public=4, rate_pct=75.0))
        self.assertEqual(set(rows), {"STUDENT", "OPERATOR"})
        self.assertEqual(rows["OPERATOR"]["registrations"], 1)
        self.assertIsNone(rows["OPERATOR"]["rate_pct"])

    def test_b1_does_not_require_receipts_and_rounds_average_like_postgres(self):
        for slot, user in enumerate((self.student, self.second, self.third, self.third), start=1):
            self.record(user, slot, self.start, confirmed=False)
        rows = self.service.participation(**self.args)
        self.assertEqual(rows["STUDENT"]["average"], 1.33)
        self.assertEqual(rows["STUDENT"]["authors"], 3)

    def test_phase_uses_receipt_time_and_deduplicates_across_windows(self):
        earlier = self.start - timedelta(hours=1)
        self.record(self.student, 1, earlier)
        self.record(self.student, 2, self.start)
        self.args.update(phase="PRE_OPEN", windows=[(earlier, self.start)])
        pre = self.service.participation(**self.args)["STUDENT"]
        self.assertEqual(pre["registrations"], 1)
        self.assertIsNone(pre["rate_pct"])
        self.args["windows"].append((self.start, self.end))
        together = self.service.participation(**self.args)["STUDENT"]
        self.assertEqual((together["authors"], together["repeat_authors"]), (1, 1))

    def test_no_denominator_or_window_and_non_operator(self):
        self.args["student_total"] = 0
        row = self.service.participation(**self.args)["STUDENT"]
        self.assertIsNone(row["average"])
        self.assertIsNone(row["rate_pct"])
        self.args["windows"] = []
        with self.assertRaisesRegex(Problem, "INVALID_INPUT"):
            self.service.participation(**self.args)
        ctx = Context(self.student, self.tree, True, False, self.start, self.end)
        with self.assertRaisesRegex(Problem, "OPERATOR_REQUIRED"):
            Tree(ctx, Mock(), self.start).participation(**self.args)
