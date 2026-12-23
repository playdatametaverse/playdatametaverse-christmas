"""실제 행사 모델과 포인트 지갑으로 소원트리 어댑터를 검증한다."""
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import Mock, patch
from uuid import uuid4

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import RequestFactory, override_settings
from django.utils.timezone import now

from . import urls
from .domain import Problem
from .services import Tree
from .tests import TreeTestCase


@skipUnless(apps.is_installed("christmas"), "DBA 행사 앱이 필요합니다.")
@override_settings(WISH_TREE_GATEWAY="wish_tree.gateway.ChristmasGateway")
class GatewayTests(TreeTestCase):
    def setUp(self):
        from christmas.models import Inventory, OpenWindow, Participant
        from eventing.models import ClassGroup
        from points.service import grant_points
        from .gateway import ChristmasGateway

        self.at = now()
        self.user = get_user_model().objects.create_user(username=uuid4().hex)
        self.member = Participant.objects.create(
            event_id=self.event, user=self.user, class_group=ClassGroup.objects.get(code="mlo-1"),
            participant_role="STUDENT", tutorial_step="NOTE_BOUGHT")
        self.stock = Inventory.objects.create(event_id=self.event, user=self.user, note_count=1, snowball_count=980)
        self.window = OpenWindow.objects.create(event_id=self.event, phase="MAIN", window_no=1,
                                                starts_at=self.at, ends_at=self.at + timedelta(hours=1))
        grant_points(self.user, 20, reason_code="TEST", request_uuid=uuid4())
        self.request = RequestFactory().get("/")
        self.request.user = self.user
        self.entry = dict(request_uuid=str(uuid4()), body="첫 소원 🎄", page_no=1, topic_code="WISH")
        self.enterContext(override_settings(SNOW_ARENA_EVENT_UUID=self.event))
        self.gateway = ChristmasGateway()
        self.ctx = self.gateway.context(self.request, self.at)
        self.tree_service = Tree(self.ctx, self.gateway, self.at)

    def test_read_and_eligibility_are_scoped_to_event(self):
        response = urls.overview(self.request)
        self.assertEqual(response.status_code, 200)
        state = self.tree_service.state()
        self.assertEqual(state["wallet"]["shard_balance"], 20)
        self.assertEqual(state["wallet"]["note_count"], 1)
        self.assertFalse(state["can_read"])
        self.member.delete()
        denied = urls.overview(self.request)
        self.assertEqual(denied.status_code, 403)
        self.assertJSONEqual(denied.content, {
            "code": "NOT_ELIGIBLE",
            "message": "행사 참여 정보를 확인할 수 없어요. 페이지를 새로고침해 주세요.",
            "retryable": False,
        })
        self.request.user.is_staff = True
        self.assertEqual(urls.overview(self.request).status_code, 200)
        self.assertTrue(self.gateway.context(self.request, self.at).operator)
        with self.settings(SNOW_ARENA_EVENT_UUID=uuid4()):
            self.assertEqual(urls.overview(self.request).status_code, 503)

    def test_event_role_does_not_grant_moderation_privileges(self):
        self.member.participant_role = "OPERATOR"
        self.member.save(update_fields=["participant_role"])
        context = self.gateway.context(self.request, self.at)
        self.assertTrue(context.eligible)
        self.assertFalse(context.operator)
        self.assertEqual(urls.cases(self.request).status_code, 403)
        self.request.user.is_staff = True
        self.assertEqual(urls.cases(self.request).status_code, 200)
        self.assertTrue(self.gateway.context(self.request, self.at).operator)

    def test_statistics_follow_staff_promotion_without_changing_affiliation(self):
        self.tree_service.register(self.entry)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        ctx = self.gateway.context(self.request, self.at)
        inputs = self.gateway.participation_inputs(ctx, "MAIN")
        rows = Tree(ctx, self.gateway, self.at).participation(phase="MAIN", **inputs)
        self.assertEqual(rows["OPERATOR"]["authors"], 1)
        self.assertEqual(rows["STUDENT"]["authors"], 0)
        self.member.refresh_from_db()
        self.assertEqual(self.member.class_group.code, "mlo-1")
        self.assertEqual(self.member.participant_role, "STUDENT")

    def test_window_boundaries_overlap_and_statistics(self):
        from christmas.models import OpenWindow

        self.tree_service.require_open()
        end = self.window.ends_at
        closed = self.gateway.context(self.request, end)
        with self.assertRaisesRegex(Problem, "WINDOW_CLOSED"):
            Tree(closed, self.gateway, end).require_open()
        from accounts.models import Profile
        from eventing.models import ClassGroup
        profile, _ = Profile.objects.update_or_create(
            user=self.user, defaults={"nickname": "테스트", "cohort": ClassGroup.objects.get(code="test-account")})
        data = self.gateway.participation_inputs(self.ctx, "MAIN")
        self.assertEqual(data["roles"], {self.user.pk: "STUDENT"})
        self.assertEqual(data["student_total"], 0)
        self.assertEqual(data["test_accounts"], {self.user.pk})
        profile.cohort = self.member.class_group
        profile.save(update_fields=["cohort"])
        self.member.is_test = True
        self.member.save(update_fields=["is_test"])
        self.assertFalse(self.gateway.participation_inputs(self.ctx, "MAIN")["test_accounts"])
        OpenWindow.objects.create(event_id=self.event, phase="MAIN", window_no=2,
                                  starts_at=self.at, ends_at=end)
        with self.assertRaisesRegex(Problem, "TEMPORARY_FAILURE"):
            self.gateway.context(self.request, self.at)

    def test_missing_or_unrelated_schedule_never_opens_tree(self):
        from christmas.models import OpenWindow
        from .tests import create_season

        self.window.delete()
        OpenWindow.objects.create(event_id=create_season("unrelated"), window_no=1, phase="MAIN",
                                  starts_at=self.at, ends_at=self.at + timedelta(hours=1))
        self.assertFalse(self.gateway.available())
        context = self.gateway.context(self.request, self.at)
        with self.assertRaisesRegex(Problem, "WINDOW_CLOSED"):
            Tree(context, self.gateway, self.at).require_open()

    def test_database_schedule_controls_availability_and_receipt_statistics(self):
        from christmas.models import OpenWindow

        self.tree_service.register(self.entry)
        self.request.user.is_staff = True

        def students(phase):
            ctx = self.gateway.context(self.request, self.at)
            params = self.gateway.participation_inputs(ctx, phase)
            return Tree(ctx, self.gateway, self.at).participation(phase=phase, **params)["STUDENT"]

        self.assertTrue(self.gateway.available())
        self.assertEqual(students("MAIN")["registrations"], 1)
        self.assertIsNone(students("MAIN")["rate_pct"])
        self.window.starts_at = self.at + timedelta(minutes=10)
        self.window.save()
        self.assertFalse(self.gateway.available())
        self.assertEqual(students("MAIN")["registrations"], 0)
        OpenWindow.objects.create(event_id=self.event, phase="PRE_OPEN", window_no=2,
                                  starts_at=self.at, ends_at=self.window.starts_at)
        self.assertTrue(self.gateway.available())
        self.assertEqual(students("PRE_OPEN")["registrations"], 1)
        self.assertEqual(students("MAIN")["registrations"], 0)

    def test_missing_inventory_service_never_grants_or_debits(self):
        with patch.dict("sys.modules", {"event_inventory": None}):
            self.assertJSONEqual(urls.availability(self.request).content, {"enabled": False})
            with self.assertRaisesRegex(Problem, "TEMPORARY_FAILURE"):
                self.tree_service.register(self.entry)
        self.assertFalse(self.tree_service.notes.exists())
        self.assertFalse(self.tree_service.receipts.exists())

    def _services(self):
        # dev 단독 테스트에서는 아직 병합되지 않은 보유품 함수와 지갑 잠금만 대체한다.
        from points import service
        from points.models import PointWallet
        inventory = Mock()
        inventory.InventoryError = ValueError
        inventory.lock_inventory.return_value = self.stock
        self.enterContext(patch("wish_tree.gateway.inventory_service", return_value=inventory))
        self.enterContext(patch.object(service, "lock_wallet", create=True,
                                       return_value=PointWallet.objects.get(profile__user=self.user)))
        return inventory

    def test_purchase_step_required_even_with_stock(self):
        inventory = self._services()
        self.member.tutorial_step = "GAME01_DONE"
        self.member.save(update_fields=["tutorial_step"])
        result = self.tree_service.register(self.entry)
        self.assertEqual(result["result_code"], "TUTORIAL_STEP_INVALID")
        inventory.change_inventory.assert_not_called()
        self.assertFalse(self.tree_service.notes.exists())

    def test_failed_debit_rolls_back_note_and_leaves_step_unchanged(self):
        from points.service import wallet_balance

        inventory = self._services()
        error = ValueError()
        error.code = "insufficient_inventory"
        inventory.change_inventory.side_effect = error
        result = self.tree_service.register(self.entry)
        self.assertEqual(result["result_code"], "NO_PAPER")
        self.assertFalse(self.tree_service.notes.exists())
        self.member.refresh_from_db()
        self.assertIsNone(self.member.first_note_id)
        self.assertEqual(self.member.tutorial_step, "NOTE_BOUGHT")
        self.assertEqual(wallet_balance(self.user), 20)

    def test_first_reward_stops_at_the_snowball_limit(self):
        self.assertEqual(self.tree_service.register(self.entry)["reward_status"], "DONE")
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.snowball_count, 1000)
        self.assertEqual(self.stock.ledger.get(reason_code="TUTORIAL_NOTE_REWARD").snowball_delta, 20)

    def test_delayed_reward_rolls_back_only_reward_and_replay_is_safe(self):
        from christmas.models import PendingResult
        from points.service import wallet_balance

        inventory = self._services()
        inventory.change_inventory.side_effect = [None, TimeoutError()]
        result = self.tree_service.register(self.entry)
        self.assertEqual(result["reward_status"], "PENDING")
        self.assertEqual(wallet_balance(self.user), 20)
        self.member.refresh_from_db()
        self.assertEqual(self.member.first_note_id, result["note_uuid"])
        self.assertEqual(self.member.tutorial_step, "COMPLETED")
        self.assertTrue(self.member.tutorial_completed_at)
        self.assertEqual(self.tree_service.register(self.entry), result)
        self.assertEqual(PendingResult.objects.filter(request_kind="TUTORIAL_REWARD",
                                                      note_id=result["note_uuid"]).count(), 1)
        self.assertEqual(inventory.change_inventory.call_count, 2)
        inventory.change_inventory.assert_any_call(self.user, reason_code="NOTE_USE",
                                                  source_uuid=result["note_uuid"],
                                                  request_uuid=result["request_uuid"], note=-1)
        inventory.change_inventory.assert_any_call(self.user, reason_code="TUTORIAL_NOTE_REWARD",
                                                  source_uuid=result["note_uuid"], snowball=20)
