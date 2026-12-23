"""Socket dispatch -> real Django tables. Only domain owners are replaced in tests."""
import asyncio
import sys
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from asgiref.sync import async_to_sync, sync_to_async
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Profile
from christmas import models as m
from eventing.models import ClassGroup, MapFloor, MapZone, PlatformSession
from points.models import PointLedger, PointWallet
from points.service import grant_points, spend_points

from .consumers import CampusConsumer
from .motion import ControlError, MotionController
from .tutorial import GUIDE, MANAGER, MARKET, TREE, sites
from .tutorial_arcade import GAME
from .tutorial_integration import dispatch, open_connection


def position(target):
    x, y, _ = sites()[target]
    return dict(x=x, y=y, floor="campus", dir="left")


@override_settings(CHRISTMAS_TUTORIAL_MODE="integration", CHRISTMAS_TUTORIAL_PROVIDER="campus.tutorial_db",
                   CHRISTMAS_TUTORIAL_GATEWAY="tutorial_test_gateway")
class TutorialDatabaseTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.user = get_user_model().objects.create(username="tutorial-user")
        cohort, _ = ClassGroup.objects.get_or_create(code="test-account", defaults={"name": "test"})
        Profile.objects.create(user=self.user, cohort=cohort, nickname="test")
        self.session = PlatformSession.objects.create(user=self.user, started_at=self.now, last_seen_at=self.now)
        self.event = m.EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="test")
        self.window = m.OpenWindow.objects.create(event=self.event, window_no=1, phase="PRE_OPEN",
                                                  starts_at=self.now-timedelta(hours=1),
                                                  ends_at=self.now+timedelta(hours=1))
        self.enable = self.settings(CHRISTMAS_EVENT_UUID=self.event.pk, SNOW_ARENA_EVENT_UUID=self.event.pk)
        self.enable.enable()
        self.addCleanup(self.enable.disable)
        self.gateway = SimpleNamespace(game=Mock(), market=Mock(), tree=Mock(), wallet=Mock())
        modules = patch.dict(sys.modules, {"tutorial_test_gateway": self.gateway})
        modules.start()
        self.addCleanup(modules.stop)
        self.owner = dict(event=self.event, user=self.user)
        self.logs = m.TutorialStepLog.objects.filter(**self.owner)
        self.connect()
        self.p = m.Participant.objects.get(**self.owner)

    def test_participant_role_depends_only_on_staff(self):
        self.assertEqual((self.p.participant_role, self.p.is_test), ("STUDENT", True))
        for code, staff in (("ops-team", False), ("manager-instructor", False), ("ordinary", True)):
            with self.subTest(code=code):
                user = get_user_model().objects.create(username=code, is_staff=staff)
                cohort, _ = ClassGroup.objects.get_or_create(code=code, defaults={"name": code})
                Profile.objects.create(user=user, cohort=cohort, nickname=code[:6])
                dispatch(user.pk, open_connection(uuid4().hex, str(uuid4())))
                member = m.Participant.objects.get(event=self.event, user=user)
                self.assertEqual(member.participant_role, "OPERATOR" if staff else "STUDENT")
                self.assertFalse(member.is_test)

    def connect(self):
        self.conn = open_connection(uuid4().hex, str(self.session.pk))
        return dispatch(self.user.pk, self.conn)

    def request(self, op, target=MANAGER, key=None, **fields):
        return dispatch(self.user.pk, self.conn, position(target), dict(op=op, id=str(key or uuid4()), **fields))

    def legacy_intro(self):
        # A saved account from the previous flow, before guide rewards existed.
        from .tutorial_results import record
        self.request("manager")
        for number in (4, 5):
            record(self.p, number, uuid4(), self.now)
        m.Participant.objects.filter(**self.owner).update(tutorial_step="MARKET_INTRO")

    def test_guide_grant_and_log_roll_back_together(self):
        self.request("manager")
        with patch("campus.tutorial_db.record", side_effect=ControlError("log failed")), self.assertRaises(ControlError):
            self.request("guide", GUIDE)
        self.assertEqual(self.connect()["step"], "MANAGER_TALK")
        self.assertFalse(PointLedger.objects.exists())
        self.assertEqual(self.request("guide", GUIDE)["shards"], 100)

    def test_resume_old_guide_step_once(self):
        m.Participant.objects.filter(**self.owner).update(tutorial_step="GUIDE_TALK")
        for _ in range(2):
            state = self.connect()
            self.assertEqual((state["target"], state["shards"]), (MARKET, 100))
        self.assertEqual(PointLedger.objects.get().reason_code, "TUTORIAL_GUIDE_REWARD")

    def test_short_path_real_market_tree_and_free_play(self):
        self.use_shared_services()
        self.request("manager")
        key = uuid4()
        for _ in range(2):
            state = self.request("guide", GUIDE, key=key)
            self.assertEqual((state["step"], state["target"], state["shards"]), ("GUIDE_TALK", MARKET, 100))
        for op, target in (("guide", GUIDE), ("intro", MARKET), ("cabinet", GAME), ("buy", MARKET)):
            with self.assertRaises(ControlError):
                self.request(op, target)
        self.assertEqual(self.connect()["shards"], 100)
        self.request("market", MARKET)
        purchase = uuid4()
        for _ in range(2):
            state = self.request("buy", MARKET, key=purchase)
            self.assertEqual((state["target"], state["shards"], state["notes"]), (TREE, 0, 1))
        self.request("tree", TREE)
        self.request("write", TREE)
        self.assertEqual(self.register_http(uuid4()).status_code, 201)
        state = self.connect()
        self.assertEqual((state["step"], state["shards"], state["notes"], state["snowballs"]),
                         ("COMPLETED", 100, 0, 50))
        self.assertEqual(PointLedger.objects.filter(reason_code="TUTORIAL_GUIDE_REWARD").count(), 1)
        self.assertFalse(m.GamePlay.objects.exists())
        self.assertFalse(self.logs.filter(step_code__gte="U05", step_code__lte="U11").exists())

    def test_first_entry_dialogue_replay_order_distance_and_resume(self):
        self.assertTrue(self.p.is_test)
        self.assertIsNotNone(self.p.tutorial_started_at)
        dispatch(self.user.pk, self.conn)
        for op, target in (("guide", GUIDE), ("manager", TREE), ("intro", MARKET), ("cabinet", GAME)):
            with self.assertRaises(ControlError):
                self.request(op, target)
        key = uuid4()
        self.request("manager", key=key)
        self.request("manager", key=key)
        self.request("guide", GUIDE)
        self.assertEqual(self.request("manager", key=key)["step"], "GUIDE_TALK")
        with self.assertRaises(ControlError):
            self.request("manager")
        self.window.phase = "MAIN"
        self.window.save()
        self.assertEqual(self.connect()["target"], MARKET)
        self.request("status")
        self.assertCountEqual(self.logs.values_list("step_code", flat=True), ["U01","U02","U03","U04"])
        self.assertFalse(m.Inventory.objects.exists())
        self.assertEqual(PointWallet.objects.get().balance, 100)

    def test_event_account_isolation_and_closed_window(self):
        other = m.EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="other")
        with self.settings(CHRISTMAS_EVENT_UUID=other.pk, SNOW_ARENA_EVENT_UUID=other.pk), self.assertRaises(ControlError):
            self.connect()
        self.assertFalse(m.Participant.objects.filter(event=other).exists())
        with self.assertRaises(ControlError):
            dispatch(uuid4(), open_connection(uuid4().hex, str(self.session.pk)))
        self.window.ends_at = self.now
        self.window.save()
        with self.assertRaises(ControlError):
            self.request("manager")
        self.assertEqual(self.request("status")["step"], "NOT_STARTED")
        self.assertEqual(self.logs.count(), 1)

    def test_failed_log_write_rolls_back_step(self):
        with patch("campus.tutorial_db.record", side_effect=ControlError("log failed")), self.assertRaises(ControlError):
            self.request("manager")
        self.assertEqual(self.request("status")["step"], "NOT_STARTED")

    def test_movement_command_uses_authenticated_pose_and_socket_session(self):
        socket = CampusConsumer()
        socket.snow = SimpleNamespace(refresh=AsyncMock(), blocked=False)
        socket.tutorial_connection, socket.user = self.conn, self.user
        socket.state, socket.control_lock, socket.logout_prepared = {}, asyncio.Lock(), False
        socket.current_identity, socket.send_packet, socket.touch_activity = AsyncMock(), AsyncMock(), AsyncMock()
        socket.controller = MotionController(position(TREE))
        command = dict(action="tutorial", requestId="test",
                       data=dict(op="manager", id=str(uuid4()), pose=position(MANAGER)))
        # Keep DB access on this Django TestCase's transaction thread.
        with patch("campus.consumers.socket_db.run", lambda fn, *args: sync_to_async(fn)(*args)):
            async_to_sync(socket.receive_control)(command)
            self.assertIn("error", socket.send_packet.call_args.args[0])
            socket.controller.pose = position(MANAGER)
            async_to_sync(socket.receive_control)(command)
        self.assertEqual(socket.send_packet.call_args.args[0]["result"]["target"], GUIDE)
        self.assertTrue(socket.controller.tutorial_locked)

    def test_client_board_cannot_create_a_native_play(self):
        self.legacy_intro()
        self.request("cabinet", GAME)
        for pair in ([0, 2], [6, 7], [True, 2], [], [0, 1]):
            with self.assertRaises(ControlError):
                self.request("start", GAME, board="0"*49, first=pair)
        self.gateway.game.assert_not_called()
        key = uuid4()
        with self.settings(CHRISTMAS_TUTORIAL_GATEWAY=""):
            for _ in range(2):
                with self.assertRaisesRegex(ControlError, "서버에서 생성"):
                    self.request("start", GAME, key=key, **self.board())
        self.assertFalse(self.logs.filter(step_code="U07").exists())
        self.assertFalse(m.GamePlay.objects.exists())

    @staticmethod
    def board():
        return dict(board="0010234"+"1234512"+"2345123"+"3451234"+"4512345"+"5123451"+"1234512", first=[2,3])

    def start(self):
        self.request("cabinet", GAME)
        def create(data, session_id, **kwargs):
            self.assertEqual(session_id, str(self.session.pk))
            game, _ = m.GameDefinition.objects.get_or_create(game_code="test-01", defaults=dict(
                game_uuid=uuid4(), game_name="test", is_enabled=True, is_placed=True))
            self.play = m.GamePlay.objects.create(**self.owner, session=self.session, game=game,
                                                  play_kind="TUTORIAL", start_request_uuid=data["id"])
            return dict(id=str(self.play.pk), until=None, **self.board())
        self.gateway.game.side_effect = create
        self.request("start", GAME, **self.board())
        return str(self.play.pk)

    def pay(self):
        with transaction.atomic():
            grant_points(self.user, 100, reason_code="TUTORIAL_GAME_REWARD", request_uuid=self.play.pk)
            self.play.reward_status = "PAID"
            self.play.save()
            m.Participant.objects.filter(pk=self.p.pk, user=self.user, tutorial_step="MARKET_INTRO").update(
                tutorial_step="GAME01_DONE")

    def test_two_quits_then_first_swap_and_delayed_payment(self):
        self.legacy_intro()
        for _ in range(2):
            rid = self.start()
            self.gateway.game.side_effect = lambda **kw: m.GamePlay.objects.filter(pk=rid, user=self.user).update(status="INTERRUPTED")
            quit_id = uuid4()
            self.request("quit", GAME, key=quit_id, roundId=rid)
            self.request("quit", GAME, key=quit_id, roundId=rid)
        rid = self.start()
        for pair in ([1,2], [False,3]):
            with self.assertRaises(ControlError):
                self.request("swap", GAME, cells=pair, roundId=rid)
        def swap(**kwargs):
            self.play.measure_started_at = timezone.now()
            self.play.save()
            return dict(id=rid, until=self.play.measure_started_at.timestamp()+30)
        self.gateway.game.side_effect = swap
        self.request("swap", GAME, cells=[3,2], roundId=rid)
        def finish(**kwargs):
            self.play.status, self.play.reward_status = "FINISHED", "PENDING"
            self.play.result_saved_at = timezone.now()
            self.play.save()
            self.reward = m.PendingResult.objects.create(**self.owner, play=self.play, request_kind="GAME_REWARD")
        self.gateway.game.side_effect = finish
        state = self.request("finish", GAME, roundId=rid, score=999999)
        self.assertEqual(state["waiting"], ["GAME_REWARD"])
        self.assertEqual(self.connect()["step"], "MARKET_INTRO")
        self.assertEqual(self.logs.filter(step_code="U07").count(), 3)
        self.assertEqual(self.logs.filter(step_code="U08").count(), 1)
        self.assertEqual(self.logs.filter(step_code="U09").count(), 1)
        self.assertFalse(self.logs.filter(step_code="U10").exists())
        self.request("cabinet", GAME)
        self.assertIsNone(self.conn.panel)
        self.assertFalse(PointLedger.objects.exists())
        self.pay()
        self.reward.status, self.reward.resolved_at = "DONE", timezone.now()
        self.reward.save()
        state = self.request("status")
        self.assertEqual((state["target"], state["shards"]), (MARKET, 100))
        self.assertEqual(self.logs.filter(step_code="U10").count(), 1)
        self.assertFalse(self.logs.filter(step_code="U11").exists())
        self.assertEqual(PointLedger.objects.count(), 1)

    def test_lost_confirmation_after_first_swap_cannot_restart_the_timer(self):
        self.legacy_intro()
        rid = self.start()
        key = uuid4()
        self.play.measure_started_at = self.now
        self.play.save()
        self.gateway.game.reset_mock(side_effect=True)
        self.gateway.game.return_value = dict(id=rid, until=self.now.timestamp()+30)
        for _ in range(2):
            self.request("swap", GAME, key=key, roundId=rid, cells=[2,3])
        with self.assertRaises(ControlError):
            self.request("swap", GAME, roundId=rid, cells=[2,3])
        self.gateway.game.assert_called_once()
        self.assertEqual(self.logs.filter(step_code="U08").count(), 1)

    def test_pending_result_only_acknowledges_displayed_final_tutorial_results(self):
        self.legacy_intro()
        self.start()
        pending = m.PendingResult.objects.create(**self.owner, request_kind="GAME_RESULT", play=self.play)
        unrelated = m.PendingResult.objects.create(**self.owner, request_kind="LEARNING_SETTLE",
            request_uuid=uuid4(), status="DONE", resolved_at=self.now)
        state = self.connect()
        self.assertIn("GAME_RESULT", state["waiting"])
        self.assertIsNone(state["round"])
        self.request("notice_seen", receipts=[{"kind":"GAME_RESULT","id":str(pending.pk)}])
        pending.refresh_from_db()
        self.assertIsNone(pending.notified_at)
        self.play.status = "SERVICE_FAILED"
        self.play.save()
        pending.status, pending.resolved_at = "FAILED", timezone.now()
        pending.save()
        state = self.request("status")
        self.assertEqual(state["waiting"], [])
        self.assertEqual(state["notices"], [{"kind":"GAME_RESULT","id":str(pending.pk),"status":"FAILED"}])
        self.request("notice_seen", receipts=[{"kind":"GAME_RESULT","id":str(pending.pk)},
                                              {"kind":"LEARNING_SETTLE","id":str(unrelated.request_uuid)}])
        self.assertFalse(self.connect()["notices"])
        unrelated.refresh_from_db()
        self.assertIsNone(unrelated.notified_at)

    def market_entry(self):
        self.legacy_intro()
        rid = self.start()
        with self.assertRaises(ControlError):
            self.request("finish", GAME, roundId=rid)
        self.play.measure_started_at = self.now - timedelta(seconds=30)
        self.play.save()
        self.gateway.game.side_effect = lambda **kw: dict(id=rid)
        self.request("swap", GAME, roundId=rid, cells=[2,3])

        def finish(data, **kwargs):
            self.assertNotIn("score", data)
            self.play.status = "FINISHED"
            self.play.result_saved_at = self.now
            self.pay()
        self.gateway.game.side_effect = finish
        result = self.request("finish", GAME, roundId=rid, score=123)
        self.assertEqual(result["panel"], "result")
        self.request("return", GAME)
        self.request("market", MARKET)
        self.stock = m.Inventory.objects.create(**self.owner, snowball_count=980)

    @transaction.atomic
    def purchase(self, data, received_at, **kwargs):
        self.assertEqual((data["product_code"], data["unit_qty"]), ("NOTE", 1))
        order = m.MarketOrder.objects.create(
            user=self.user, inventory=self.stock, request_uuid=data["id"], product_code="NOTE", unit_qty=1, price=100,
            is_tutorial=True, status="SUCCEEDED", received_at=received_at, decided_at=timezone.now())
        spend_points(self.user, 100, reason_code="PURCHASE", request_uuid=order.pk)
        self.stock.note_count = 1
        self.stock.save()
        m.InventoryLedger.objects.create(user=self.user, inventory=self.stock, order=order, reason_code="PURCHASE",
            note_delta=1, note_after=1, snowball_after=980, big_snowball_after=0)
        m.Participant.objects.filter(pk=self.p.pk, user=self.user, tutorial_step="GAME01_DONE").update(tutorial_step="NOTE_BOUGHT")
        m.PendingResult.objects.create(**self.owner, request_kind="PURCHASE", request_uuid=data["id"],
                                       order=order, status="DONE", resolved_at=timezone.now())

    @transaction.atomic
    def register(self, data, received_at, **kwargs):
        floor = MapFloor.objects.create(code="tutorial-floor", name="tutorial")
        zone = MapZone.objects.create(floor=floor, code="hall", name="hall", zone_type="CONTENT")
        tree = m.WishTree.objects.create(tree_uuid=uuid4(), event=self.event, zone=zone, tree_code="t", tree_name="tree")
        self.note = m.WishNote.objects.create(author_user=self.user, tree=tree, topic_code="WISH",
            page_no=1, slot_no=1, body=data["body"], received_at=received_at, request_uuid=data["id"])
        self.stock.note_count = 0
        self.stock.save()
        m.InventoryLedger.objects.create(user=self.user, inventory=self.stock, note=self.note, reason_code="NOTE_USE",
            note_delta=-1, note_after=0, snowball_after=980, big_snowball_after=0)
        m.Participant.objects.filter(pk=self.p.pk, user=self.user, tutorial_step="NOTE_BOUGHT").update(
            tutorial_step="COMPLETED", tutorial_completed_at=timezone.now(),
            first_note=self.note, first_noted_at=timezone.now())
        m.PendingResult.objects.create(**self.owner, request_kind="NOTE_REGISTER", request_uuid=data["id"],
                                       note=self.note, status="DONE", resolved_at=timezone.now())
        self.reward = m.PendingResult.objects.create(**self.owner, request_kind="TUTORIAL_REWARD", note=self.note)

    def test_failed_purchase_does_not_log_success_or_advance(self):
        self.market_entry()
        key = uuid4()
        self.gateway.market.return_value = {"step": "NOTE_BOUGHT"}
        for _ in range(2):
            with self.assertRaises(ControlError):
                self.request("buy", MARKET, key=key)
        self.assertEqual(self.logs.filter(step_code="U13").count(), 1)
        self.assertFalse(self.logs.filter(step_code="U14").exists())
        self.assertEqual(self.request("status")["shards"], 100)

    def test_purchase_registration_retries_and_delayed_reward(self):
        self.market_entry()
        self.gateway.market.side_effect = self.purchase
        order_id, request_id = uuid4(), uuid4()
        for _ in range(2):
            state = self.request("buy", MARKET, key=order_id, product_code="BIG_SNOWBALL", unit_qty=99)
            self.assertEqual((state["target"], state["shards"], state["notes"]), (TREE, 0, 1))
        self.gateway.market.assert_called_once()
        self.request("tree", TREE)
        self.request("write", TREE)
        for topic, body in (("wish","  "), ("thanks","wish"), ("wish","a"*51)):
            with self.assertRaises(ControlError):
                self.request("send", TREE, topic=topic, body=body)
        self.gateway.tree.assert_not_called()
        self.gateway.tree.side_effect = self.register
        for _ in range(2):
            state = self.request("send", TREE, key=request_id, topic="wish", body="private wish")
            self.assertNotIn("private wish", str(state))
            self.assertEqual((state["step"], state["target"], state["rewardPending"]), ("COMPLETED", None, True))
        with self.assertRaises(ControlError):
            self.request("send", TREE, key=request_id, topic="wish", body="different wish")
        self.gateway.tree.assert_called_once()
        with self.assertRaises(ControlError):
            self.request("settle")
        self.note.visibility = "DELETED"
        self.note.save()
        self.assertEqual(self.connect()["step"], "COMPLETED")
        self.reward.status, self.reward.resolved_at = "DONE", timezone.now()
        self.reward.save()
        self.assertTrue(self.request("status")["rewardPending"])
        grant_points(self.user, 100, reason_code="TUTORIAL_NOTE_REWARD", request_uuid=self.note.pk)
        self.assertTrue(self.request("status")["rewardPending"])
        m.InventoryLedger.objects.create(user=self.user, inventory=self.stock, note=self.note,
            reason_code="TUTORIAL_NOTE_REWARD", snowball_delta=20,
            note_after=0, snowball_after=1000, big_snowball_after=0)
        self.stock.snowball_count = 1000
        self.stock.save()
        self.assertEqual(self.request("settle")["rewardSnowballs"], 20)
        state = self.request("status")
        self.assertEqual(len(state["notices"]), 3)
        receipts = [{"id": n["id"], "kind": n["kind"]} for n in state["notices"]]
        self.request("notice_seen", receipts=receipts)
        self.assertFalse(self.connect()["notices"])
        self.assertCountEqual(self.logs.values_list("step_code", flat=True),
                              [f"U{i:02d}" for i in range(1,18) if i != 2])
        self.assertEqual(m.WishNote.objects.count(), 1)
        self.assertEqual(m.MarketOrder.objects.count(), 1)
        self.assertEqual(PointLedger.objects.count(), 3)

    def test_throw_reads_confirmed_inventory_only_once(self):
        stock = m.Inventory.objects.create(**self.owner, snowball_count=1000)

        def consume(data, **kwargs):
            stock.snowball_count -= 1
            stock.save()
            m.InventoryLedger.objects.create(user=self.user, inventory=stock, reason_code="SNOWBALL_FIRE",
                action_uuid=data["id"], snowball_delta=-1, note_after=0, snowball_after=999,
                big_snowball_after=0)

        self.gateway.wallet.side_effect = consume
        action = uuid4()
        for _ in range(2):
            state = self.request("throw", key=action)
            self.assertEqual(state["snowballs"], 999)
            self.assertNotIn("reserve", state)
        self.gateway.wallet.assert_called_once()
        self.assertEqual(m.InventoryLedger.objects.filter(inventory=stock).count(), 1)

    def use_shared_services(self):
        self.enterContext(self.settings(CHRISTMAS_TUTORIAL_GATEWAY="", SNOW_ARENA_EVENT_UUID=self.event.pk,
                                        WISH_TREE_GATEWAY="wish_tree.gateway.ChristmasGateway"))
        floor, _ = MapFloor.objects.get_or_create(code="campus", defaults={"name":"18층"})
        zone, _ = MapZone.objects.get_or_create(floor=floor, code="class3-4",
                                                defaults={"zone_type":"CLASSROOM","name":"시그니처 홀"})
        m.WishTree.objects.create(tree_uuid=uuid4(), event=self.event, zone=zone,
                                  tree_code=TREE, tree_name="소원트리")
        self.client.force_login(self.user)

    def register_http(self, rid):
        return self.client.post("/api/christmas/wish-tree/notes/", {
            "request_uuid": str(rid), "topic_code": "WISH", "page_no": 1, "body": "첫 소원"
        }, content_type="application/json")

    def native_start(self):
        self.request("cabinet", GAME)
        key = uuid4()
        state = self.request("start", GAME, key=key)
        self.assertTrue(state["serverBoard"])
        self.assertEqual(self.request("start", GAME, key=key)["round"], state["round"])
        return state["round"]

    def native_round(self):
        from christmas.arcade_rules import replay
        from eventing.events import ensure_platform_session
        self.use_shared_services()
        session = self.client.session
        sid = ensure_platform_session(self.user, session)
        session.save()
        self.session = PlatformSession.objects.get(pk=sid)
        self.connect()
        self.legacy_intro()
        for seconds in (60, 50):
            with patch("django.utils.timezone.now", return_value=self.now-timedelta(seconds=seconds)):
                self.request("quit", GAME, roundId=self.native_start()["id"])
        game = self.native_start()
        self.request("swap", GAME, roundId=game["id"], cells=game["first"])
        row = m.GamePlay.objects.get(**self.owner, pk=game["id"])
        inputs = [[0, *game["first"]]]
        score, _, elapsed = replay(1, row.evidence, inputs)
        at = timezone.now() - timedelta(milliseconds=elapsed+100)
        m.GamePlay.objects.filter(**self.owner, pk=row.pk).update(started_at=at, measure_started_at=at)
        self.url = "/api/christmas/arcade/" + game["id"] + "/finish/"
        self.payload = {"inputs": inputs, "value": score}
        return game["id"]

    def submit_game(self):
        return self.client.post(self.url, self.payload, content_type="application/json")

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=True)
    def test_native_replay_purchase_registration_and_free_play(self):
        rid = self.native_round()
        for _ in range(2):
            response = self.submit_game()
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["value"], self.payload["value"])
        result = self.request("finish", GAME, roundId=rid)
        self.assertEqual((result["panel"], result["shards"]), ("result", 100))
        self.request("return", GAME)
        self.request("market", MARKET)
        self.request("buy", MARKET)
        self.request("tree", TREE)
        self.request("write", TREE)
        self.assertEqual(self.register_http(uuid4()).status_code, 201)
        state = self.connect()
        self.assertEqual((state["step"], state["shards"], state["notes"], state["snowballs"]),
                         ("COMPLETED", 100, 0, 50))
        self.assertEqual(set(self.logs.values_list("step_code", flat=True)), {f"U{i:02d}" for i in range(1, 18)})
        from .tutorial_results import completion_counts, step_counts, unfinished_counts
        participants = m.Participant.objects.filter(**self.owner)
        # Test accounts still receive both rewards and log all steps. Only reporting filters them.
        self.assertFalse(step_counts(self.window, participants).exists())
        self.assertFalse(completion_counts(self.event.pk).exists())
        cohort, _ = ClassGroup.objects.get_or_create(code="ordinary", defaults={"name": "ordinary"})
        Profile.objects.filter(user=self.user).update(cohort=cohort)
        totals = {r["step_code"]: (r["reached_users"], r["actions"])
                  for r in step_counts(self.window)}
        self.assertEqual(totals["U07"], (1, 3))
        self.assertEqual(totals["U09"], (1, 1))
        self.assertEqual(totals["U17"], (1, 1))
        self.assertEqual(len(totals), 17)
        self.assertFalse(unfinished_counts(self.event.pk).exists())
        self.assertEqual(completion_counts(self.event.pk).get()["completed_main"], 0)
        self.window.phase = "MAIN"
        self.window.save(update_fields=["phase"])
        self.assertEqual(completion_counts(self.event.pk).get(), {
            "participant_role": "STUDENT", "completed_main": 1, "not_completed": 0})
        for code in ("U08", "U09", "U10", "U14", "U17"):
            self.assertEqual(self.logs.filter(step_code=code).count(), 1)
        self.assertEqual(PointLedger.objects.filter(reason_code="TUTORIAL_GAME_REWARD").count(), 1)
        self.assertFalse(m.PendingResult.objects.filter(**self.owner, status="PENDING").exists())
        for tutorial, status in ((True, 409), (False, 200)):
            response = self.client.post("/api/christmas/arcade/start/",
                dict(game=1, tutorial=tutorial, request_uuid=str(uuid4())), content_type="application/json")
            self.assertEqual(response.status_code, status, response.content)

    def test_step_counts_use_current_cohort_including_operators(self):
        from .tutorial_results import completion_counts, step_counts, unfinished_counts
        cohort, _ = ClassGroup.objects.get_or_create(code="ops-team", defaults={"name": "ops"})
        operator = get_user_model().objects.create(username="operator", is_staff=True)
        profile = Profile.objects.create(user=operator, cohort=cohort, nickname="운영자")
        dispatch(operator.pk, open_connection(uuid4().hex, str(uuid4())))
        self.assertEqual(list(step_counts(self.window)), [
            {"step_code": "U01", "reached_users": 1, "actions": 1}])
        self.assertEqual(completion_counts(self.event.pk).get(), {
            "participant_role": "OPERATOR", "completed_main": 0, "not_completed": 1})
        self.assertEqual(unfinished_counts(self.event.pk).get(), {"tutorial_step": "NOT_STARTED", "users": 1})
        profile.cohort = self.user.campus_profile.cohort
        profile.save(update_fields=["cohort"])
        self.assertFalse(step_counts(self.window).exists())
        self.assertFalse(unfinished_counts(self.event.pk).exists())

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=True)
    def test_failed_reward_log_rolls_back_wallet_and_step_before_retry(self):
        from django.db import DatabaseError
        from .tutorial_results import record

        def fail_reward_log(member, number, action, when):
            if number == 10:
                raise DatabaseError("reward log unavailable")
            return record(member, number, action, when)

        rid = self.native_round()
        with patch("campus.tutorial_game.record", side_effect=fail_reward_log), self.assertLogs(
                "campus.tutorial_game", level="ERROR"):
            self.assertEqual(self.submit_game().status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.tutorial_step, "MARKET_INTRO")
        self.assertEqual(m.GamePlay.objects.get(**self.owner, pk=rid).reward_status, "PENDING")
        self.assertFalse(PointLedger.objects.exists())
        self.assertFalse(PointWallet.objects.filter(balance__gt=0).exists())
        for _ in range(2):
            state = self.connect()
            self.assertEqual((state["step"], state["shards"]), ("GAME01_DONE", 100))
        self.assertEqual(PointLedger.objects.count(), 1)
        self.assertEqual(self.logs.filter(step_code="U10").count(), 1)

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=True)
    def test_earlier_round_defers_tutorial_without_settling_other_games(self):
        from .tutorial_game import recover
        rid = self.native_round()
        current = m.GamePlay.objects.get(**self.owner, pk=rid)
        earlier = m.GamePlay.objects.create(**self.owner, game=current.game, session=self.session,
            started_at=current.started_at-timedelta(seconds=1), start_request_uuid=uuid4())
        self.assertEqual(self.submit_game().status_code, 200)
        current.refresh_from_db()
        self.assertEqual(current.reward_status, "PENDING")
        self.assertFalse(PointLedger.objects.exists())
        earlier.status, earlier.reward_status = "FINISHED", "PENDING"
        earlier.save(update_fields=["status", "reward_status"])
        self.assertEqual(self.connect()["waiting"], ["GAME_REWARD"])
        self.assertFalse(PointLedger.objects.exists())
        earlier.reward_status = "PAID"
        earlier.save(update_fields=["reward_status"])
        later = m.GamePlay.objects.create(**self.owner, game=current.game, session=self.session,
            started_at=current.started_at+timedelta(seconds=1), start_request_uuid=uuid4())
        recover(self.user.pk)
        recover(self.user.pk)
        self.assertEqual(self.connect()["step"], "GAME01_DONE")
        self.assertEqual(PointLedger.objects.get().request_uuid, current.pk)
        later.refresh_from_db()
        self.assertEqual((later.status, later.reward_status), ("RUNNING", "NONE"))

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=False)
    def test_native_recover_receipt_then_wait_for_external_ledger(self):
        rid = self.native_round()
        with patch("campus.tutorial_game._verify", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.submit_game()
        self.assertTrue(m.PendingResult.objects.filter(**self.owner, request_kind="GAME_RESULT", status="PENDING").exists())
        state = self.connect()
        self.assertEqual((state["waiting"], state["shards"]), (["GAME_REWARD"], 0))
        m.GamePlay.objects.filter(**self.owner, pk=rid).update(reward_status="PAID")
        m.PendingResult.objects.filter(**self.owner, play_id=rid, request_kind="GAME_REWARD").update(
            status="DONE", resolved_at=timezone.now())
        self.assertEqual(self.connect()["step"], "MARKET_INTRO")
        grant_points(self.user, 100, reason_code="TUTORIAL_GAME_REWARD", request_uuid=rid)
        self.assertEqual(self.connect()["step"], "GAME01_DONE")
        self.assertEqual(self.connect()["shards"], 100)

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=True)
    def test_native_invalid_score_no_payout(self):
        rid = self.native_round()
        self.payload["value"] += 1
        self.assertEqual(self.submit_game().status_code, 422)
        self.assertEqual(self.connect()["step"], "MARKET_INTRO")
        self.assertFalse(PointLedger.objects.exists())
        self.assertEqual(m.GamePlay.objects.get(**self.owner, pk=rid).status, "INTERRUPTED")

    @override_settings(CHRISTMAS_TUTORIAL_GATEWAY="")
    def test_native_cancel_at_cutoff_before_measure(self):
        self.legacy_intro()
        rid = self.native_start()["id"]
        with patch("django.utils.timezone.now", return_value=self.window.ends_at):
            self.request("quit", GAME, roundId=rid)
        self.assertEqual(m.GamePlay.objects.get(**self.owner, pk=rid).status, "CANCELLED")
        self.assertFalse(self.logs.filter(step_code="U08").exists())

    @override_settings(CHRISTMAS_TUTORIAL_SETTLE=True)
    def test_native_settlement_worker_at_close_and_retry(self):
        from django.core.management import call_command
        rid = self.native_round()
        self.window.ends_at = timezone.now() - timedelta(seconds=1)
        self.window.save()
        with patch("campus.tutorial_game.grant_points", side_effect=OverflowError), self.assertLogs(
                "campus.tutorial_game", level="ERROR"):
            self.assertEqual(self.submit_game().status_code, 200)
        self.assertFalse(PointLedger.objects.exists())
        self.assertEqual(m.GamePlay.objects.get(**self.owner, pk=rid).reward_status, "PENDING")
        # The command normally owns its connection. Here it shares TestCase's outer transaction.
        with patch("christmas.management.commands.reconcile_event.close_old_connections"):
            for _ in range(2):
                call_command("reconcile_event")
        self.assertEqual(self.connect()["step"], "GAME01_DONE")
        self.assertEqual(PointLedger.objects.filter(reason_code="TUTORIAL_GAME_REWARD").count(), 1)

    def test_new_tree_approaches_follow_map(self):
        from .tutorial import validate_action
        for x, y in ((1434, 189), (1294, 329), (1419, 314), (1380, 350)):
            validate_action("NOTE_BOUGHT", "tree", dict(x=x, y=y, floor="campus"), None)
        with self.assertRaises(ControlError):
            validate_action("NOTE_BOUGHT", "tree", dict(x=1450, y=345, floor="campus"), None)

    def test_shared_market_tree_and_snow_inventory_after_confirmed_game(self):
        from campus.snowball_inventory import change
        from gift_market.service import purchase

        self.market_entry()  # Only the game gateway is simulated.
        self.use_shared_services()
        for qty in (1, 5):
            order, _ = purchase(self.user, "BIG_SNOWBALL", qty, uuid4())
            self.assertEqual(order.reject_reason, "NOT_ALLOWED")
        rid = uuid4()
        for _ in range(2):
            state = self.request("buy", MARKET, key=rid)
            self.assertEqual((state["step"], state["notes"], state["shards"]), ("NOTE_BOUGHT", 1, 0))
        self.assertEqual(m.MarketOrder.objects.filter(status="SUCCEEDED").count(), 1)
        self.assertEqual(purchase(self.user, "NOTE", 1, uuid4())[0].reject_reason, "NOT_ALLOWED")
        self.request("tree", TREE)
        self.request("write", TREE)
        rid = uuid4()
        for _ in range(2):
            response = self.register_http(rid)
            self.assertTrue(response.status_code in (200,201), response.content)
            self.assertEqual(response.json()["reward_status"], "DONE")
        state = self.request("status")
        self.assertEqual((state["step"], state["shards"], state["notes"]), ("COMPLETED", 100, 0))
        self.assertFalse(state["rewardPending"])
        self.assertEqual((state["snowballs"], state["rewardSnowballs"], state["bigSnowballs"]), (1000,20,0))
        self.assertEqual(self.connect()["target"], None)
        self.assertEqual(m.WishNote.objects.filter(author_user=self.user).count(), 1)
        self.assertEqual(self.logs.filter(step_code="U17").count(), 1)
        self.assertEqual(PointLedger.objects.filter(reason_code="TUTORIAL_NOTE_REWARD").count(), 1)
        action = uuid4()
        for expected in (True, False):
            stock, changed = change(self.user.pk, action, lambda: self.user)
            self.assertEqual((stock["small"], changed), (999, expected))
        self.assertEqual(self.connect()["rewardSnowballs"], 20)
        self.assertEqual(self.register_http(rid).json()["reward_snowballs"], 20)
        self.assertEqual(self.request("status")["snowballs"], 999)
        for qty in (1, 5):
            self.assertEqual(purchase(self.user, "BIG_SNOWBALL", qty, uuid4())[0].status, "SUCCEEDED")
        self.assertEqual(self.request("status")["bigSnowballs"], 6)

    def check_reward_limit(self, initial, awarded):
        from campus.snowball_inventory import change
        from wish_tree.gateway import ChristmasGateway

        self.market_entry()
        self.use_shared_services()
        self.stock.snowball_count, self.stock.big_snowball_count = initial, 7
        self.stock.save()
        self.request("buy", MARKET)
        self.request("tree", TREE)
        self.request("write", TREE)
        rid = uuid4()
        first = self.register_http(rid).json()
        self.assertEqual((first["reward_status"], first["reward_snowballs"]), ("DONE", awarded))
        state = self.connect()
        self.assertEqual((state["step"], state["shards"], state["rewardSnowballs"]), ("COMPLETED", 100, awarded))
        self.assertFalse(state["rewardPending"])
        self.assertEqual(state["snowballs"], initial + awarded)
        change(self.user.pk, uuid4(), lambda: self.user)
        # Replay both a registration and the independent settlement after a shot.
        self.assertEqual(self.register_http(rid).json()["reward_snowballs"], awarded)
        gateway = ChristmasGateway()
        gateway.user = self.user
        gateway.grant_reward(None, first["note_uuid"])
        state = self.connect()
        self.assertEqual((state["snowballs"], state["bigSnowballs"]), (initial + awarded - 1, 7))
        self.assertEqual((state["rewardSnowballs"], state["shards"]), (awarded, 100))
        self.assertFalse(state["rewardPending"])
        self.assertNotIn("reserve", state)
        entry = self.stock.ledger.get(reason_code="TUTORIAL_NOTE_REWARD")
        self.assertEqual((entry.user_id, entry.snowball_delta), (self.user.pk, awarded))
        self.assertEqual(PointLedger.objects.filter(reason_code="TUTORIAL_NOTE_REWARD").count(), 1)

    def test_full_stock_is_a_confirmed_zero_award(self):
        self.check_reward_limit(1000, 0)

    def test_full_first_note_reward(self):
        self.check_reward_limit(0, 50)

    def test_partial_first_note_reward(self):
        self.check_reward_limit(980, 20)

    def test_shared_tree_delayed_reward_allows_free_play(self):
        from christmas.management.commands.reconcile_event import reconcile
        from event_inventory.service import change_inventory
        from wish_tree.ports import RewardDelayed
        self.market_entry()
        self.use_shared_services()
        self.request("buy", MARKET)
        self.request("tree", TREE)
        self.request("write", TREE)
        with patch("wish_tree.gateway.ChristmasGateway.grant_reward", side_effect=RewardDelayed):
            result = self.register_http(uuid4())
        self.assertEqual(result.json()["reward_status"], "PENDING")
        self.assertIsNone(result.json()["reward_snowballs"])
        state = self.connect()
        self.assertEqual((state["step"], state["notes"], state["shards"]), ("COMPLETED",0,0))
        self.assertTrue(state["rewardPending"])
        self.assertEqual(state["waiting"], [])
        self.assertNotIn("rewardSnowballs", state)
        self.assertEqual(self.logs.filter(step_code="U17").count(), 1)
        # Stock can change during free play before the worker settles the reward.
        change_inventory(self.user, reason_code="SNOWBALL_CRAFT", source_uuid=uuid4(), snowball=20)
        pending = m.PendingResult.objects.get(**self.owner, request_kind="TUTORIAL_REWARD")
        reconcile(pending.pk, pending.user_id)
        reconcile(pending.pk, pending.user_id)
        settled = self.request("settle")
        self.assertFalse(settled["rewardPending"])
        self.assertEqual((settled["shards"], settled["snowballs"], settled["rewardSnowballs"]), (100, 1000, 0))
        self.assertEqual(self.connect()["rewardSnowballs"], 0)
        self.assertEqual(self.logs.filter(step_code="U17").count(), 1)

    def test_previous_window_receipt_is_reported_only_by_common_results(self):
        self.market_entry()
        self.use_shared_services()
        row = m.PendingResult.objects.create(**self.owner, request_kind="GAME_REWARD", play=self.play,
            status="DONE", resolved_at=self.now, wait_started_at=self.window.starts_at-timedelta(seconds=1))
        self.assertEqual(self.connect()["notices"], [])
        url = "/api/christmas/results/"
        self.assertEqual([r["pending_uuid"] for r in self.client.get(url).json()["results"]], [str(row.pk)])
        self.client.post(f"{url}{row.pk}/ack/")
        row.refresh_from_db()
        self.assertIsNotNone(row.notified_at)
        self.assertEqual(self.client.get(url).json()["results"], [])
