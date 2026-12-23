from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from . import tutorial_runtime, tutorial_integration
from .consumers import CampusConsumer
from .motion import ControlError, MotionController, world
from .tutorial_arcade import GAME, approach, at_cabinet
from .views import map_view


@override_settings(CHRISTMAS_TUTORIAL_MODE="integration",
                   CHRISTMAS_TUTORIAL_PROVIDER="test_christmas_provider")
class TutorialModeTests(SimpleTestCase):
    def setUp(self):
        state = dict(step="NOT_STARTED", target="npc1", sites={"npc1":[10,20,30],"npc2":[40,50,60]},
                     guideId="npc2", now=10, closesAt=0, panel=None, round=None, shards=21, notes=0,
                     snowballs=8, rewardPending=False, privateData="hidden")
        self.state = state
        self.provider = SimpleNamespace(GAME_SCRIPT="game-01.js", GAME_CSS="game-01.css",
            **{key: Mock(return_value=state) for key in ("enter", *tutorial_integration.ROUTES)})
        modules = patch.dict("sys.modules", {"test_christmas_provider": self.provider})
        modules.start()
        self.addCleanup(modules.stop)

    def test_entry_walk_stops_in_manager_range(self):
        campus = world("campus")
        for dt in (.016, .025, .033, .04):
            ctrl = MotionController(dict(floor="campus", dir="up", **campus.closest(*campus.data["spawn"])))
            ctrl.tutorial_locked = True
            ctrl.command("navigate", dict(x=2156, y=869))
            for _ in range(120):
                ctrl.tick(dt)
                if not ctrl.route:
                    break
            self.assertFalse(ctrl.route)
            self.assertEqual((ctrl.pose["x"], ctrl.pose["y"], ctrl.pose["dir"]), (2156, 869, "up"))
            self.assertEqual(ctrl.hints()["nearbyId"], "manager-suhyeon")

    def test_tutorial_disabled_by_default_or_configured_for_integration(self):
        with self.settings(CHRISTMAS_TUTORIAL_MODE="off"):
            self.assertIsNone(tutorial_runtime.view_config())
            with self.assertRaises(RuntimeError):
                tutorial_runtime.backend()
        self.assertEqual(tutorial_runtime.view_config(), dict(mode="integration",
                         gameScript="game-01.js", gameCss="game-01.css"))

    def test_guest_and_unfinished_profile_redirect_before_tutorial(self):
        request = RequestFactory().get("/", HTTP_HOST="127.0.0.1")
        with patch.object(tutorial_runtime, "view_config") as config:
            request.user = AnonymousUser()
            self.assertRedirects(map_view(request), reverse("accounts:login") + "?next=/",
                                 fetch_redirect_response=False)
            request.user = SimpleNamespace(is_authenticated=True,
                                           campus_profile=SimpleNamespace(setup_complete=False))
            self.assertRedirects(map_view(request), reverse("accounts:setup"),
                                 fetch_redirect_response=False)
            config.assert_not_called()

    async def test_guest_socket_closes_before_tutorial(self):
        socket = CampusConsumer()
        socket.scope = {"user": AnonymousUser()}
        socket.close = AsyncMock()
        await socket.connect()
        socket.close.assert_awaited_once_with(code=4401)
        self.provider.enter.assert_not_called()

    def test_missing_account_never_reaches_tutorial_services(self):
        with patch.object(tutorial_integration, "provider") as provider:
            for account in (None, ""):
                with self.assertRaises(ControlError):
                    tutorial_integration.dispatch(account, "conn")
                for op in ("status", "cabinet", "settle"):
                    with self.assertRaises(ControlError):
                        tutorial_integration.dispatch(account, "conn", {}, dict(op=op, id=str(uuid4())))
            provider.assert_not_called()

    def test_missing_provider_or_demo_assets_do_not_fall_back(self):
        for name in ("", "campus.tutorial_mock", "missing_tutorial_module"):
            with self.settings(CHRISTMAS_TUTORIAL_PROVIDER=name), self.assertRaises(ImproperlyConfigured):
                tutorial_runtime.view_config()
        self.provider.GAME_SCRIPT = "tutorial-game01.js"
        with self.assertRaises(ImproperlyConfigured):
            tutorial_runtime.view_config()
        self.provider.market = None
        with self.assertRaisesRegex(ImproperlyConfigured, "market"):
            tutorial_runtime.view_config()

    def test_service_routes_keep_account_pose_and_request_id(self):
        service = tutorial_runtime.backend()
        user, conn = uuid4(), uuid4().hex
        pose = dict(floor="campus", x=5, y=1)
        state = service.dispatch(user, conn)
        self.assertNotIn("privateData", state)
        self.assertEqual(state["shards"], 21)
        self.provider.enter.assert_called_once_with(user, conn)
        for op in ("status", "cabinet", "market", "tree", "throw"):
            data = dict(op=op, id=str(uuid4()))
            service.dispatch(user, conn, pose, data)
            getattr(self.provider, tutorial_integration.HANDLER[op]).assert_called_once_with(user, conn, pose, data)

    def test_default_game_uses_team_arcade_without_legacy_arena_hooks(self):
        del self.provider.GAME_SCRIPT
        del self.provider.GAME_CSS
        config = tutorial_runtime.view_config()
        self.assertEqual(config["gameScript"], "tutorial-arcade.js")
        self.assertNotIn("arenaEntered", tutorial_integration.dispatch(uuid4(), "conn"))

    def test_uuid_is_canonical_and_invalid_requests_never_reach_wallet(self):
        user, key = uuid4(), uuid4()
        for value in (key.hex, str(key)):
            tutorial_integration.dispatch(user, "conn", {}, dict(op="throw", id=value))
        self.assertEqual([call.args[-1]["id"] for call in self.provider.wallet.call_args_list],
                         [str(key), str(key)])
        for value in ("1234-2345-3456-4567", "00000000-0000-1000-8000-000000000000", None):
            with self.assertRaises(ControlError):
                tutorial_integration.dispatch(user, "conn", {}, dict(op="throw", id=value))
        self.assertEqual(self.provider.wallet.call_count, 2)

    def test_first_swap_requires_confirmation_for_this_round_and_a_deadline(self):
        request = dict(id=str(uuid4()), op="swap", roundId="current", cells=[0, 1])
        for round_id, until in (("other", 40), ("current", None), ("current", float("nan"))):
            self.provider.game.return_value = dict(self.state, step="MARKET_INTRO",
                                                   round=dict(id=round_id, until=until))
            with self.assertRaises(ControlError):
                tutorial_integration.dispatch(uuid4(), "conn", {}, request)
        self.provider.game.return_value = dict(self.state, step="MARKET_INTRO",
                                               round=dict(id="current", until=40))
        self.assertEqual(tutorial_integration.dispatch(uuid4(), "conn", {}, request)["round"]["until"], 40)

    def test_unconfirmed_or_invalid_responses_cannot_finish_a_step(self):
        for op in ("enter", "craft", "arena_crossed", "buy", "send", "finish", "start"):
            with self.assertRaises(ControlError):
                tutorial_integration.dispatch("user", "conn", {}, dict(op=op, id=str(uuid4())))
        self.provider.enter.return_value = {"step":"COMPLETED"}
        with self.assertRaises(ControlError):
            tutorial_integration.dispatch("user", "conn")
        self.provider.tree.return_value = dict(self.state, step="COMPLETED", target=None,
                                                registrationId="reg1", rewardPending=True)
        result = tutorial_integration.dispatch("user", "conn", {}, dict(op="send", id=str(uuid4())))
        self.assertEqual(result["registrationId"], "reg1")
        self.assertTrue(result["rewardPending"])


class TutorialMapTests(SimpleTestCase):
    def test_study_requires_tutorial_completion_but_leave_is_always_allowed(self):
        desks = [o for o in world("campus").data["objects"] if o.get("action") == "study_desk"]
        self.assertTrue(desks)
        for desk in desks:
            with self.subTest(desk=desk["id"]):
                rect = desk["footprint"]
                pos = dict(floor="campus", dir="up", x=rect["x"] + rect["w"]/2,
                           y=rect["y"] + rect["h"] + 20)
                socket = CampusConsumer()
                socket.snow = Mock()
                socket.controller = MotionController(pos)
                socket.state = {}
                self.assertEqual(socket.controller.hints()["nearbyId"], desk["id"])
                socket.controller.tutorial_locked = True
                with self.assertRaisesRegex(ControlError, "튜토리얼 완료 후"):
                    socket.set_study_status("study_enter", {"desk":desk["id"]})
                self.assertNotIn("studying", socket.state)
                socket.controller.tutorial_locked = False
                self.assertTrue(socket.set_study_status("study_enter", {"desk":desk["id"]})["studying"])
                socket.controller.tutorial_locked = True
                self.assertFalse(socket.set_study_status("study_leave", {})["studying"])
                self.assertNotIn("studying", socket.state)

    def test_cabinet_uses_shared_map_and_front_only(self):
        campus = world("campus")
        cabinets = [o["id"] for o in campus.data["objects"] if o["type"] == "winter-arcade"]
        self.assertCountEqual(cabinets, [f"arcade-{n}" for n in range(1, 6)])
        self.assertFalse(campus.walkable(2240, 377))
        x, y, radius = approach()
        self.assertEqual(radius, campus.objects[GAME]["interactionRadius"])
        front = dict(floor="campus", x=x, y=y, dir="left")
        self.assertTrue(at_cabinet(front))
        ctrl = MotionController(front)
        self.assertIs(ctrl.world, campus)
        self.assertEqual(ctrl.hints()["nearbyId"], GAME)
        for x, y in ((2291, 413), (2319, 377), (2266, 345)):
            self.assertFalse(at_cabinet(dict(front, x=x, y=y)))
