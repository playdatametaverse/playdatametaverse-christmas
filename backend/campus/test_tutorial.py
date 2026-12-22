from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from . import tutorial_runtime, tutorial_integration
from .motion import ControlError, MotionController, world
from .tutorial_arcade import GAME, approach, at_cabinet


@override_settings(CHRISTMAS_TUTORIAL_MODE="integration",
                   CHRISTMAS_TUTORIAL_PROVIDER="test_christmas_provider")
class TutorialModeTests(SimpleTestCase):
    def setUp(self):
        state = dict(step="NOT_STARTED", target="npc1", sites={"npc1":[10,20,30],"npc2":[40,50,60]},
                     guideId="npc2", now=10, closesAt=0, panel=None, round=None, shards=21, notes=0,
                     snowballs=8, reserve=0, rewardPending=False, arenaEntered=False, privateData="hidden")
        self.state = state
        self.provider = SimpleNamespace(GAME_SCRIPT="game-01.js", GAME_CSS="game-01.css",
            **{key: Mock(return_value=state) for key in ("enter", *tutorial_integration.ROUTES, "record_entry")})
        modules = patch.dict("sys.modules", {"test_christmas_provider": self.provider})
        modules.start()
        self.addCleanup(modules.stop)

    def test_tutorial_disabled_by_default_or_configured_for_integration(self):
        with self.settings(CHRISTMAS_TUTORIAL_MODE="off"):
            self.assertIsNone(tutorial_runtime.view_config())
            with self.assertRaises(RuntimeError):
                tutorial_runtime.backend()
        self.assertEqual(tutorial_runtime.view_config(), dict(mode="integration",
                         gameScript="game-01.js", gameCss="game-01.css"))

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
            data = dict(op=op, id=uuid4().hex)
            service.dispatch(user, conn, pose, data)
            getattr(self.provider, tutorial_integration.HANDLER[op]).assert_called_once_with(user, conn, pose, data)
        service.record_entry(user, conn)
        self.provider.record_entry.assert_called_once_with(user, conn)

    def test_unconfirmed_or_invalid_responses_cannot_finish_a_step(self):
        for op in ("enter", "craft", "arena_crossed", "buy", "send", "finish", "start"):
            with self.assertRaises(ControlError):
                tutorial_integration.dispatch("user", "conn", {}, dict(op=op, id=uuid4().hex))
        self.provider.enter.return_value = {"step":"COMPLETED"}
        with self.assertRaises(ControlError):
            tutorial_integration.dispatch("user", "conn")
        self.provider.tree.return_value = dict(self.state, step="COMPLETED", target=None,
                                                registrationId="reg1", rewardPending=True)
        result = tutorial_integration.dispatch("user", "conn", {}, dict(op="send", id=uuid4().hex))
        self.assertEqual(result["registrationId"], "reg1")
        self.assertTrue(result["rewardPending"])


class TutorialMapTests(SimpleTestCase):
    def test_arena_decision_replay_does_not_advance_or_reverse_the_gate(self):
        for accept in (True, False):
            ctrl = MotionController(dict(floor="campus", x=510, y=550, dir="left"))
            ctrl.configure_arena(False)
            with self.assertRaises(ControlError):
                ctrl.command("tutorial_arena", {"accept": True})
            ctrl.route = [dict(x=460, y=550)]
            self.assertEqual(ctrl.tick(.04), [{"type":"arena_prompt"}])
            for choice in (accept, accept, not accept):
                response = ctrl.command("tutorial_arena", {"accept": choice})
                self.assertEqual(response, {"accepted": accept})
                self.assertEqual(ctrl.arena_gate, "approved" if accept else "dismissed")
                self.assertEqual(ctrl.pose["x"], 510)
            ctrl.configure_arena(False)
            with self.assertRaises(ControlError):
                ctrl.command("tutorial_arena", {"accept": accept})

    def test_arena_approval_is_transient_until_crossing(self):
        ctrl = MotionController(dict(floor="campus", x=510, y=550, dir="left"))
        ctrl.configure_arena(False)
        def step(x):
            ctrl.route = [dict(x=x, y=550)]
            return ctrl.tick(.04)
        self.assertEqual(step(460), [{"type":"arena_prompt"}])
        self.assertEqual(ctrl.pose["x"], 510)
        ctrl.command("tutorial_arena", {"accept":False})
        for _ in range(8):
            self.assertEqual(step(460), [])
        self.assertGreater(ctrl.pose["x"], 480)
        for _ in range(8):
            step(560)
        results = [event for _ in range(8) for event in step(460)]
        self.assertEqual(results, [{"type":"arena_prompt"}])
        ctrl.command("tutorial_arena", {"accept":True})
        ctrl.configure_arena(False)
        self.assertEqual(step(460), [{"type":"arena_prompt"}])
        ctrl.command("tutorial_arena", {"accept":True})
        results = [event for _ in range(10) for event in step(460)]
        self.assertEqual(results,[{"type":"arena_crossed"}])

    def test_arena_boundary_unlocks(self):
        ctrl = MotionController(dict(floor="campus", x=481, y=50, dir="left"))
        ctrl.tutorial_locked = True
        ctrl.route = [dict(x=477, y=50)]
        self.assertEqual(ctrl.tick(.04), [{"type": "tutorial_locked"}])
        self.assertEqual(ctrl.pose["x"], 481)
        ctrl.tutorial_locked = False
        ctrl.route = [dict(x=477, y=50)]
        ctrl.tick(.04)
        self.assertEqual(ctrl.pose["x"], 477)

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
