import asyncio
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from redis.asyncio import Redis

from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection, connections
from django.test.utils import CaptureQueriesContext
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature

from campus_control.models import FreezeState
from campus_control.service import invalidate

from christmas.models import EventDefinition, Inventory

from . import snowball, snow_combat, socket_db, snowball_inventory as stock
from .cluster import Cluster
from .motion import ControlError, SPEED, MotionController, ground_vector, world
from .snow_session import FINISH_FIRE, RESERVE_FIRE, SnowSession
from .snowball_inventory import BIG_FIRE, PACK, balance, change


class SnowballTests(SimpleTestCase):
    def test_input_priority_release_and_replay(self):
        s = SnowSession(None, None)
        for seq, keys, chosen in [(0, "z", "z"), (1, "zf", "f"), (2, "fz", "f"), (3, "z", "z")]:
            self.assertTrue(s.input({"snowSeq": seq, "snowKeys": list(keys)}, seq/10))
            self.assertEqual(s.held[-1], chosen)
        self.assertFalse(s.input({"snowSeq": 2, "snowKeys": ["f"]}, .4))
        self.assertEqual(s.held, ["z"])
        s.input({"poking": True}, .5)
        self.assertFalse(s.held)

    def test_invalid_input(self):
        for keys in (True, "f", ["z", "z"], ["f", "x"], [{}]):
            with self.assertRaises(ControlError):
                SnowSession(None, None).input({"snowKeys": keys, "snowSeq": 1}, 0)

    async def test_no_queued_throw_or_f_outside(self):
        c = SimpleNamespace(interior=None, pending_transfer=None, pose=dict(floor="campus", x=850, y=480))
        s = SnowSession(SimpleNamespace(state={}, controller=c, arena=SimpleNamespace(visit=None)), None)
        s.inventory = AsyncMock()
        s.held, s.until = ["f"], float("inf")
        await s.request_fire("left", False)
        self.assertEqual(s.next_fire, 0)
        s.next_fire = float("inf")
        s.held = ["z"]
        await s.request_fire("left", False)
        s.next_fire = s.until = 0
        await s.request_fire("left", False)
        self.assertFalse(s.held)
        s.inventory.assert_not_awaited()

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_shared_trigger_switches_and_repeats(self):
        c = SimpleNamespace(interior=None, pending_transfer=None, pose=dict(floor="campus", x=700, y=480))
        socket = SimpleNamespace(state={}, controller=c, arena=SimpleNamespace(visit="visit"),
                                 player_id="self", user=SimpleNamespace(pk=uuid4()),
                                 launch_snow=AsyncMock(), send_packet=AsyncMock(), touch_activity=AsyncMock())
        redis = SimpleNamespace(eval=AsyncMock(return_value=1))
        s = SnowSession(socket, SimpleNamespace(redis_client=lambda: redis))
        s.refresh = AsyncMock()
        s.counts = {"small": 5, "big": 2}
        s.inventory = AsyncMock(return_value=True)
        with patch("campus.snow_session.time") as clock:
            for seq, (now, keys, shots) in enumerate([
                    (0, "z", 1), (.2, "zf", 1), (.4, "z", 1), (.5, "z", 2),
                    (.7, "zf", 2), (.9, "zf", 2), (1, "zf", 3), (1.2, "zf", 3),
                    (1.5, "zf", 4), (1.7, "z", 4), (2, "z", 5), (2.1, "", 5)]):
                clock.monotonic.return_value = now
                s.input({"snowSeq": seq, "snowKeys": list(keys)}, now)
                await s.request_fire("left", False)
                if s.fire_task:
                    await s.fire_task
                self.assertEqual(socket.launch_snow.await_count, shots)
                self.assertEqual(s.inventory.await_count, shots)
        expected = [False, False, True, True, False]
        self.assertEqual([call.args[0]["big"] for call in socket.launch_snow.await_args_list], expected)
        self.assertEqual([call.kwargs["reason"] == BIG_FIRE for call in s.inventory.await_args_list], expected)

    def firing_socket(self):
        from .consumers import CampusConsumer
        s = CampusConsumer()
        s.controller = MotionController(dict(floor="campus", x=700, y=480, dir="left"))
        s.state = {"color": "blue"}
        s.arena = SimpleNamespace(visit=None, after_input=lambda c: None, advance=AsyncMock(return_value=None))
        s.user = SimpleNamespace(pk=uuid4())
        s.player_id = "shooter"
        s.control_lock = asyncio.Lock()
        s.wake = asyncio.Event()
        s.server_control = True
        s.policy_status = {"expiresAt": float("inf")}
        s.sync_freeze = AsyncMock(return_value={"revision": 0, "paused": False})
        s.sync_arena_visit = AsyncMock()
        s.pose_changed = lambda: True
        s.receive_movement = AsyncMock()
        s.send_control_state = AsyncMock(return_value=True)
        s.send_packet = AsyncMock()
        s.launch_snow = AsyncMock()
        s.touch_activity = AsyncMock()
        redis = SimpleNamespace(eval=AsyncMock(return_value=1))
        s.snow = SnowSession(s, SimpleNamespace(redis_client=lambda: redis))
        s.snow.counts = {"small": 5, "big": 2}
        return s

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_delayed_fire_does_not_stall_motion_or_queue_shots(self):
        from .consumers import room
        for delay in (.2, .5, 1):
            s = self.firing_socket()
            started = asyncio.Event()
            loop = asyncio.get_running_loop()

            def debit(*args, **kwargs):
                loop.call_soon_threadsafe(started.set)
                time.sleep(delay)
                return {"small": 4, "big": 2}, True

            async def send(seq, key, held):
                await s.handle_message(json.dumps(dict(type="input", keys=[key], snowSeq=seq, snowKeys=held)))

            with self.subTest(delay=delay), patch.dict(room.players, {s.player_id: s}), patch.object(
                    stock, "change", side_effect=debit) as change_stock:
                await send(1, "a", ["z"])
                await asyncio.wait_for(started.wait(), 2)
                movement = asyncio.create_task(s.motion_loop())
                try:
                    await send(2, "d", ["z"])
                    await socket_db.run(lambda: None)
                    await asyncio.sleep(.11)
                    self.assertGreaterEqual(s.receive_movement.await_count, 2)
                    self.assertNotEqual(s.controller.pose["x"], 700)
                    s.launch_snow.assert_not_awaited()
                    await send(3, "d", [])
                    await asyncio.wait_for(s.snow.fire_task, 2)
                    s.launch_snow.assert_awaited_once()
                    shot = s.launch_snow.await_args.args[0]
                    self.assertNotEqual(shot["x"], 700)
                    self.assertLess(shot["dx"], 0)
                    change_stock.assert_called_once()
                finally:
                    await s.finish_task(movement)
                    await s.finish_task(s.snow.fire_task, cancel=False)

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_approved_shot_keeps_origin_when_stopped(self):
        for state in ("blocked", "closing"):
            s = self.firing_socket()
            async def approved(*args, **kwargs):
                s.controller.pose["x"] += 30
                setattr(s.snow, state, True)
                s.snow.stop()
                return True
            s.snow.inventory = AsyncMock(side_effect=approved)
            s.snow.input({"snowSeq": 1, "snowKeys": ["z"]}, time.monotonic())
            await s.snow.request_fire("left", False)
            await s.snow.fire_task
            await s.snow.request_fire("left", False)
            s.launch_snow.assert_awaited_once()
            self.assertEqual(s.launch_snow.await_args.args[0]["x"], 700)
            s.snow.inventory.assert_awaited_once()

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_pending_shot_stop_and_failed_debit(self):
        s = self.firing_socket()
        s.snow.inventory = AsyncMock(side_effect=ControlError("no stock"))
        for seq in (1, 2):
            s.snow.input({"snowSeq": seq, "snowKeys": ["z"]}, time.monotonic())
            await s.snow.request_fire("left", False)
            if seq == 1:
                s.snow.stop()
            await s.snow.fire_task
        s.snow.inventory.assert_awaited_once()
        s.launch_snow.assert_not_awaited()
        s.send_packet.assert_awaited_once_with({"type": "control_error", "message": "no stock"})

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_arena_exit_before_debit_releases_gate(self):
        s = self.firing_socket()
        s.arena.visit = s.snow.visit = "visit"
        s.snow.input({"snowSeq": 1, "snowKeys": ["f"]}, time.monotonic())
        redis = s.snow.cluster.redis_client()

        async def leave_before_debit(*args, **kwargs):
            s.arena.visit = None
            await s.snow.refresh()
            return True

        redis.eval.side_effect = leave_before_debit
        with patch("campus.snow_session.combat", AsyncMock(return_value=("ok", {"frozen": False}))), patch.object(
                socket_db, "run_fire", AsyncMock()) as debit:
            await s.snow.request_fire("left", False)
            await s.snow.fire_task
            debit.assert_not_awaited()
        self.assertEqual(redis.eval.await_count, 2)
        self.assertEqual(redis.eval.await_args.args[-1], 0)
        self.assertFalse(s.snow.held)
        s.launch_snow.assert_not_awaited()

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_failed_shot_db_reports_error_and_keeps_retry_guard(self):
        s = self.firing_socket()
        s.snow.input({"snowSeq": 1, "snowKeys": ["z"]}, time.monotonic())
        with patch.object(socket_db, "run_fire", AsyncMock(side_effect=DatabaseError())), self.assertLogs(
                "campus.snow_session", level="ERROR"):
            await s.snow.request_fire("left", False)
            await s.snow.fire_task
        self.assertIsNone(s.snow.counts)
        self.assertEqual(s.send_packet.await_args.args[0]["type"], "control_error")
        self.assertEqual(s.snow.cluster.redis_client().eval.await_args.args[-1], 5000)
        s.launch_snow.assert_not_awaited()

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_redis_unreachable_blocks_debit(self):
        s = self.firing_socket()
        s.snow.cluster.redis_client().eval.side_effect = TimeoutError
        s.snow.inventory = AsyncMock()
        s.snow.input({"snowSeq": 1, "snowKeys": ["z"]}, time.monotonic())
        await s.snow.request_fire("left", False)
        await s.snow.fire_task
        s.snow.inventory.assert_not_awaited()
        s.launch_snow.assert_not_awaited()
        self.assertEqual(s.snow.rejected, "z")

    @skipUnless(os.environ.get("SNOW_TEST_REDIS_URL"), "requires a test Redis")
    async def test_shared_fire_gate_and_replayed_action(self):
        url = os.environ["SNOW_TEST_REDIS_URL"]
        async with Redis.from_url(url) as a, Redis.from_url(url) as b:
            first, second = self.firing_socket(), self.firing_socket()
            second.user = first.user
            for s, client in ((first, a), (second, b)):
                s.snow.cluster.redis_client = lambda client=client: client
                s.snow.inventory = AsyncMock(return_value=True)
            gate = f"campus:snowfire:{first.user.pk}"
            action, other = uuid4(), uuid4()

            async def shoot(s, key, token):
                shot = dict(big=key == "f", arena=True, floor="campus")
                await s.snow._reserve_and_launch(key, token, shot, Event())

            # Two processes race on Z and F. Only the winner may reach PostgreSQL.
            await asyncio.gather(shoot(first, "z", action), shoot(second, "f", other))
            self.assertEqual(first.snow.inventory.await_count + second.snow.inventory.await_count, 1)
            self.assertEqual(first.launch_snow.await_count + second.launch_snow.await_count, 1)
            self.assertTrue(0 < await a.pttl(gate) <= 500)
            winner, loser = (action, other) if first.launch_snow.await_count else (other, action)
            await shoot(second, "f", uuid4())
            await asyncio.sleep(.52)
            await shoot(first, "z", winner)
            self.assertEqual(first.snow.inventory.await_count + second.snow.inventory.await_count, 1)
            await shoot(second, "f", loser)
            self.assertEqual(first.snow.inventory.await_count + second.snow.inventory.await_count, 2)
            await a.delete(gate, f"{gate}:{action.hex}", f"{gate}:{other.hex}")

    @skipUnless(os.environ.get("SNOW_TEST_REDIS_URL"), "requires a test Redis")
    async def test_old_lease_cannot_clear_new_gate(self):
        async with Redis.from_url(os.environ["SNOW_TEST_REDIS_URL"]) as redis:
            gate = f"campus:snowfire:{uuid4()}"
            receipt = gate + ":shot"
            self.assertEqual(await redis.eval(RESERVE_FIRE, 2, gate, receipt, "new", 5000), 1)
            self.assertEqual(await redis.eval(FINISH_FIRE, 2, gate, receipt, "old", 0), 0)
            self.assertEqual(await redis.get(gate), b"new")
            await redis.delete(gate)

    def test_small_shot_widens_only_across_its_path(self):
        pose = dict(x=700, y=480, floor="campus")
        body = world("campus").data["radius"]
        for arena in (False, True):
            for direction in snowball.VECTORS:
                shot = snowball.launch(uuid4(), "me", pose, direction, arena)
                dx, dy = shot["dx"], shot["dy"]
                self.assertEqual(shot["radius"], body * .5)
                reach = body + shot["radius"]

                def hit(front, side):
                    target = dict(pose, x=pose["x"] + front*dx - side*dy,
                                  y=pose["y"] + front*dy + side*dx, arenaVisit="v" if arena else None)
                    return snowball.contacts([("p", target)], shot, 0, shot["range"])

                with self.subTest(arena=arena, direction=direction):
                    for sign in (-1, 1):
                        edge = 2 * (1.5 * reach)
                        self.assertEqual(hit(50, sign*(edge-.001))[0][-1], 1)
                        self.assertFalse(hit(50, sign*edge))
                        self.assertFalse(hit(50, sign*(edge+.001)))
                    self.assertAlmostEqual(hit(50, 0)[0][0], 50-reach)
                    self.assertFalse(hit(shot["range"] + reach + .001, 0))

    def test_big_shot_direct_and_graze_widths(self):
        pose = dict(x=700, y=480, floor="campus")
        body = world("campus").data["radius"]
        for direction in snowball.VECTORS:
            shot = snowball.launch(uuid4(), "me", pose, direction, True, big=True)
            dx, dy = shot["dx"], shot["dy"]
            direct = 1.5 * shot["radius"]
            edge = 1.5 * (shot["radius"] + body)
            for sign in (-1, 1):
                for offset, expected in ((direct, 10), (direct+.001, 5), (edge-.001, 5),
                                         (edge, None), (edge+.001, None)):
                    with self.subTest(direction=direction, sign=sign, offset=offset):
                        target = dict(pose, x=700+50*dx-sign*offset*dy,
                                      y=480+50*dy+sign*offset*dx, arenaVisit="v")
                        hits = snowball.contacts([("p", target)], shot, 0, 100)
                        self.assertEqual(hits[0][-1] if hits else None, expected)

    def test_big_overlap_boundary_and_first_contact(self):
        body = world("campus").data["radius"]
        shot = dict(actorId="me", floor="campus", arena=True, big=True, x=0, y=0,
                    dx=1, dy=0, radius=body*1.5)
        for overlap, expected in ((.49, 5), (.50, 10)):
            first = dict(floor="campus", x=40, y=1.5*(shot["radius"] + body*(1-2*overlap)), arenaVisit="v")
            players = [("back", dict(first, x=120, y=0)), ("front", first)]
            hits = snowball.contacts(players, shot, 0, 150)
            self.assertEqual(hits[0][1:], ("front", "v", expected))

    def test_swept_hits_and_guard(self):
        pose = dict(x=700, y=480, floor="campus")
        shot = snowball.launch(uuid4(), "me", pose, "left", True, big=True)
        shot.update(dx=-1, dy=0)
        target = dict(pose, x=650, arenaVisit="visit", jumping=True)
        def hit(**changes):
            return snowball.contacts([("other", dict(target, **changes))], shot, 0, 100)
        self.assertEqual(hit()[0][-1], 10)
        self.assertEqual(hit(y=480+1.5*shot["radius"])[0][-1], 10)
        self.assertEqual(hit(y=480+1.5*shot["radius"]+.01)[0][-1], 5)
        self.assertFalse(hit(y=480+1.5*(shot["radius"]+world("campus").data["radius"])))
        self.assertFalse(hit(arenaVisit=None))
        self.assertEqual(hit(guarding=True, dir="right")[0][-1], 0)
        self.assertEqual(hit(guarding=True, dir="left")[0][-1], 10)
        shot = snowball.launch(uuid4(), "me", pose, "left", True)
        self.assertEqual(shot["range"], SPEED*2)
        self.assertEqual(shot["speed"], SPEED*4)
        self.assertEqual(hit(y=530)[0][-1], 1)

    def test_direction_speed_range_and_hits(self):
        pose = dict(x=700, y=480, floor="campus", dir="left")
        for direction, (x, y) in snowball.VECTORS.items():
            c = MotionController(pose)
            keys = [k for k, active in (("a", x<0), ("d", x>0), ("w", y<0), ("s", y>0)) if active]
            c.input(keys, now=1)
            with patch.object(c.world, "move") as move:
                c.tick(.02, now=1.02)
            vx, vy = (n/.02 for n in move.call_args.args[1:])
            shot = snowball.launch(uuid4(), "me", pose, direction, True)
            self.assertAlmostEqual(shot["speed"]*shot["dx"], 4*vx)
            self.assertAlmostEqual(shot["speed"]*shot["dy"], 4*vy)
            self.assertAlmostEqual(shot["range"], math.hypot(vx, vy)*2)
            self.assertAlmostEqual(shot["range"]/shot["speed"], .5)
            big = snowball.launch(uuid4(), "me", pose, direction, True, big=True)
            self.assertAlmostEqual(big["speed"]*big["dx"], 2.5*vx)
            self.assertAlmostEqual(big["speed"]*big["dy"], 2.5*vy)
            self.assertEqual(big["radius"], c.world.data["radius"]*1.5)
            self.assertIsNone(big["range"])
            for seconds in (1.5, 3):
                target = dict(pose, x=700+seconds*vx, y=480+seconds*vy, arenaVisit="v")
                hits = snowball.contacts([("p", target)], shot, 0, shot["range"])
                self.assertEqual(bool(hits), seconds < 2)

    def test_screen_guard_boundary(self):
        active = world("campus")
        for facing, (x, y) in snowball.VECTORS.items():
            for angle in (0, 44.9, 45, 45.1, 90, 180):
                for sign in (-1, 1):
                    a = math.atan2(y, x) + math.radians(sign*angle)
                    dx, dy = ground_vector(active, -math.cos(a), -math.sin(a))
                    self.assertEqual(snowball.guarded(active, facing, dx, dy), angle <= 45,
                                     (facing, sign*angle))

    async def test_pack_deadline_and_freezing_use_the_same_clock(self):
        for hit, expected in [(None, True), (4999, False), (5000, True)]:
            c = MotionController(dict(x=700, y=875, floor="campus", dir="left"))
            socket = SimpleNamespace(controller=c, state={}, arena=SimpleNamespace(visit="v"),
                                     last_jump=-math.inf, jump_duration=.72, send_packet=AsyncMock())
            s = SnowSession(socket, None)
            s.counts = {"small": 0, "big": 0}
            s.inventory = AsyncMock(return_value=True)
            token = uuid4()
            with patch("campus.snow_session.combat") as combat:
                async def tick(ms):
                    combat.return_value = ("state", {"serverTime": ms, "frozen": bool(hit and ms >= hit),
                                                     "lastHit": hit or 3000, "damage": 1})
                    await s.refresh(force=True)
                await tick(1000)
                self.assertEqual(s.start_pack({"actionId": token.hex})["durationMs"], 4000)
                await tick(3000)
                self.assertEqual(s.start_pack({"actionId": uuid4().hex})["id"], token.hex)
                await tick(4998)
                s.inventory.assert_not_awaited()
                await tick(5000)
                await tick(5100)
            self.assertIsNone(s.pack)
            if expected:
                s.inventory.assert_awaited_once_with(token, reason=PACK)
                self.assertEqual(socket.send_packet.await_args.args[0]["type"], "snow_pack_done")
            else:
                s.inventory.assert_not_awaited()

    async def test_pack_requires_space_and_stationary_player_near_pile(self):
        c = MotionController(dict(x=700, y=875, floor="campus", dir="left"))
        socket = SimpleNamespace(controller=c, state={}, arena=SimpleNamespace(visit="v"),
                                 last_jump=-math.inf, jump_duration=.72)
        s = SnowSession(socket, None)
        s.visit, s.combat_time = "v", 1000
        s.inventory = AsyncMock()
        for x, small, keys, token in [(606, 0, [], uuid4()), (700, 1000, [], uuid4()),
                                      (700, 0, ["control"], uuid4()), (700, 0, [], "bad")]:
            c.pose["x"] = x
            c.input(keys)
            s.counts = {"small": small, "big": 0}
            with self.assertRaises(ControlError):
                s.start_pack({"actionId": str(token)})
        s.start_pack({"actionId": uuid4().hex})
        c.pose["x"] = 606
        with patch("campus.snow_session.combat", return_value=("state", {"serverTime": 5000, "frozen": False})):
            await s.refresh(force=True)
        self.assertIsNone(s.pack)
        s.inventory.assert_not_awaited()

    async def test_pause_keeps_position_and_visit_until_fresh_input(self):
        from .consumers import CampusConsumer
        for x, y in ((700, 480), (606, 744), (700, 875)):
            c = MotionController(dict(x=x, y=y, floor="campus", dir="left"))
            s = SimpleNamespace(state={}, controller=c, arena=SimpleNamespace(visit="same"),
                                send_packet=AsyncMock())
            s.snow = SnowSession(s, None)
            s.snow.visit = "same"
            c.input(["a"])
            c.route = [{"x": x-10, "y": y}]
            s.snow.held = ["z"]
            s.snow.pack = (uuid4(), 5000)
            with patch("campus.consumers.freeze_state", AsyncMock(side_effect=[
                    {"paused": True, "revision": 1}, {"paused": False, "revision": 2}])):
                await CampusConsumer.sync_freeze(s)
                self.assertTrue(s.snow.paused)
                self.assertFalse(c.keys or c.route or s.snow.held or s.snow.pack)
                await CampusConsumer.sync_freeze(s)
                self.assertFalse(s.snow.paused)
                c.tick(.03)
                self.assertEqual((c.pose["x"], c.pose["y"], s.arena.visit), (x, y, "same"))

    def test_diagonal_guard_for_both_sizes(self):
        pose = dict(x=700, y=480, floor="campus")
        for big in (False, True):
            for direction, facing in (("down-left", "right"), ("down-right", "left")):
                shot = snowball.launch(uuid4(), "me", pose, direction, True, big=big)
                for face in (facing, "up"):
                    p = dict(pose, x=700+50*shot["dx"], y=480+50*shot["dy"],
                             arenaVisit="v", guarding=True, aim=face)
                    self.assertEqual(snowball.contacts([("p", p)], shot, 0, 100)[0][-1], 0)
                    p["guarding"] = False
                    self.assertEqual(snowball.contacts([("p", p)], shot, 0, 100)[0][-1], 10 if big else 1)

    async def test_outside_first_collision_is_visual_only(self):
        guide = "campus-guide-kkuwang"
        origin = dict(floor="campus", x=1020, y=430)
        front = dict(floor="campus", x=1080, y=370, dir="left")
        behind = dict(front, x=1200, y=250)
        cases = [
            (origin, "right", front, "hit", "peer"),
            (origin, "right", dict(front, guarding=True), "guard", "peer"),
            (origin, "right", behind, "hit", guide),
            (dict(origin, x=940, y=510), "left", dict(front, x=878, y=572), "wall", None),
        ]
        with patch.object(snowball, "freeze_state", return_value=dict(paused=False, revision=0)), \
                patch.object(snowball, "combat") as combat:
            for pose, direction, peer, reason, target in cases:
                with self.subTest(reason=reason, target=target):
                    shot = snowball.launch(uuid4(), "me", pose, direction, False)
                    shot.update(freezeRevision=0, speed=10000)
                    emit = AsyncMock()
                    await snowball.fly(shot, lambda: [("me", pose), ("peer", peer)], None, emit)
                    emit.assert_awaited_once()
                    event = emit.await_args.args[0]
                    self.assertEqual((event["reason"], event["targetId"], event["arena"]), (reason, target, False))
            combat.assert_not_awaited()

    async def test_pause_cancels_in_flight(self):
        pose = dict(x=700, y=480, floor="campus")
        for paused, revision in ((True, 1), (False, 2)):
            shot = snowball.launch(uuid4(), "me", pose, "left", True)
            shot["freezeRevision"] = 0
            emit = AsyncMock()
            with patch.object(snowball, "freeze_state", AsyncMock(return_value=dict(paused=paused, revision=revision))):
                await snowball.fly(shot, None, None, emit)
            self.assertEqual(emit.await_args.args[0]["reason"], "paused")

    async def test_inventory_retry_after_failure(self):
        s = SnowSession(SimpleNamespace(user=object()), None)
        with self.settings(SNOW_ARENA_EVENT_UUID=uuid4()), patch(
                "campus.snow_session.socket_db.run", AsyncMock(side_effect=[
                    DatabaseError(), {"small": 3}])) as run:
            with self.assertLogs("campus.snow_session", level="ERROR"):
                await s.recover_inventory()
            self.assertIsNone(s.counts)
            await s.recover_inventory()
            self.assertEqual(run.await_count, 1)
            s.retry_at = 0
            await s.recover_inventory()
            self.assertEqual(s.counts, {"small": 3})
            await s.recover_inventory()
            self.assertEqual(run.await_count, 2)

    async def test_freeze_clears_input_route_and_guard(self):
        pose = dict(floor="campus", x=700, y=480, moving=True, running=True, guarding=True)
        c = SimpleNamespace(pose=pose, keys={"w", "control"}, route=[(710, 480)])
        socket = SimpleNamespace(controller=c, state={}, arena=SimpleNamespace(visit="v"))
        s = SnowSession(socket, None)
        s.visit, s.held = "v", ["z"]
        with patch("campus.snow_session.combat", side_effect=[
                ("state", {"frozen": True}), ("state", {"frozen": False})]):
            await s.refresh(force=True)
            self.assertTrue(s.blocked)
            self.assertFalse(c.keys or c.route or s.held or pose["guarding"] or pose["moving"] or pose["running"])
            await s.refresh(force=True)
            self.assertFalse(s.blocked or s.held or c.keys)

    @skipUnless(os.environ.get("SNOW_TEST_REDIS_URL"), "requires a test Redis")
    async def test_freeze_protection_and_warm_boundaries(self):
        async with Redis.from_url(os.environ["SNOW_TEST_REDIS_URL"]) as redis:
            cluster = SimpleNamespace(redis_client=lambda: redis)
            visit = uuid4().hex

            async def step(ms, op, value=0, expected="state"):
                # Control the clock only inside this Lua evaluation.
                script = snow_combat.SCRIPT.replace("redis.call('TIME')", "{100, %d}" % (ms * 1000))
                with patch.object(snow_combat, "SCRIPT", script):
                    result, state = await snow_combat.combat(
                        cluster, visit, op, value, uuid4().hex if op == "hit" else None)
                self.assertEqual(result, expected)
                return state

            await step(0, "enter")
            for _ in range(7):
                await step(0, "hit", 1, "hit")
            frozen = await step(0, "hit", 5, "hit")
            self.assertEqual((frozen["damage"], frozen["frozenUntil"]), (10, 105000))
            await step(4000, "hit", 1, "frozen")
            self.assertTrue((await step(4999, "read"))["frozen"])
            thawed = await step(5000, "read")
            self.assertEqual((thawed["damage"], thawed["frozen"], thawed["protectedUntil"]), (0, False, 107000))
            await step(6000, "hit", 1, "pass")
            await step(6999, "hit", 10, "pass")
            await step(7000, "hit", 1, "hit")
            for _ in range(8):
                await step(7000, "hit", 1, "hit")
            await step(7000, "warm")
            await step(7050, "hit", 10, "wall")
            for ms, damage in [(7299, 9), (7300, 8), (9699, 1), (9700, 0)]:
                self.assertEqual((await step(ms, "warm"))["damage"], damage)
            await step(9800, "leaveWarm")
            await step(9800, "hit", 5, "hit")
            await step(9800, "warm")
            await step(10150, "leaveWarm")
            self.assertEqual((await step(12000, "read"))["damage"], 4)

    def test_obstacles(self):
        for big in (False, True):
            track = snowball.flight_map("campus", big)
            for x, y in [(235, 628), (792, 480), (606, 744), (750, 870)]:
                self.assertTrue(snowball.wall(track, x, y, True))
            self.assertFalse(snowball.wall(track, 700, 480, True))

    @skipUnless(os.environ.get("SNOW_TEST_REDIS_URL"), "requires a test Redis")
    async def test_simultaneous_hits_and_delayed_leave(self):
        url = os.environ["SNOW_TEST_REDIS_URL"]
        old, new = uuid4().hex, uuid4().hex
        async with Redis.from_url(url) as a, Redis.from_url(url) as b:
            first, second = Cluster(), Cluster()
            first.async_redis, second.async_redis = a, b
            hit = snow_combat.combat
            await hit(first, old, "enter")
            shot = uuid4().hex
            await hit(first, old, "hit", 9, shot)
            self.assertEqual((await hit(second, old, "hit", 9, shot))[0], "duplicate")
            results = await asyncio.gather(*(hit(c, old, "hit", 1, uuid4().hex) for c in (first, second)))
            self.assertCountEqual([status for status, _ in results], ["hit", "frozen"])
            frozen = dict(results)["hit"]
            self.assertEqual((await hit(second, old))[1], frozen)
            _, fresh = await hit(second, new, "enter")
            self.assertFalse(fresh["damage"] or fresh["frozen"] or fresh["protectedUntil"])
            with self.settings(CAMPUS_MOVEMENT_REDIS_URL=url):
                await first.clear_arena_visit(old)
                self.assertEqual((await hit(first, old, "hit", 1, uuid4().hex))[0], "missing")
                self.assertEqual((await hit(second, new))[1], fresh)
                await second.clear_arena_visit(new)

    @override_settings(CAMPUS_MOVEMENT_REDIS_URL="redis://localhost")
    async def test_cluster_retries_failed_subscription_once(self):
        c, layer = Cluster(), AsyncMock()
        layer.group_add.side_effect = [ConnectionError(), None]
        with patch("campus.cluster.get_channel_layer", return_value=layer), patch("campus.cluster.READY_SECONDS", 0), \
                patch.object(c, "listen", AsyncMock()), patch.object(c, "heartbeat", AsyncMock()):
            with self.assertRaises(ConnectionError):
                await c.start(None, None)
            self.assertIsNone(c.started)
            await asyncio.gather(c.start(None, None), c.start(None, None))
            await asyncio.gather(*c.tasks)
            self.assertEqual(len(c.tasks), 2)
            self.assertEqual(layer.group_add.await_count, 2)

    def test_cluster_reordering_and_repair(self):
        c = Cluster()
        def send(seq, kind, **data):
            c.apply(dict(proc="other", seq=seq, kind=kind, **data))
        entry = dict(id="p", state=dict(id="p", guarding=False), session="s", channel="c")
        send(1, "join", entry=entry)
        send(4, "moves", players=[dict(id="p", guarding=True)])
        send(3, "moves", players=[entry["state"]])
        send(2, "snapshot", players=[])
        self.assertTrue(c.remote["p"]["state"]["guarding"])
        send(5, "snapshot", players=[entry])
        self.assertFalse(c.remote_moves["p"]["guarding"])
        send(3, "leave", id="p")
        self.assertIn("p", c.remote)
        send(7, "leave", id="p")
        send(6, "snapshot", players=[entry])
        self.assertFalse(c.remote)
        send(9, "snapshot", players=[])
        send(8, "join", entry=dict(entry, id="late"))
        self.assertFalse(c.remote)


class InventoryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="thrower")
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="snow")
        self.addCleanup(invalidate)
        self.settings_override = self.settings(SNOW_ARENA_EVENT_UUID=event.pk)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.stock = Inventory.objects.create(event=event, user=self.user, snowball_count=5, big_snowball_count=2)

    def test_cancel_before_commit_rolls_back_debit_and_ledger(self):
        cancelled = Event()
        save = stock.service.change_inventory

        def cancel_after_write(*args, **kwargs):
            result = save(*args, **kwargs)
            cancelled.set()
            return result

        with patch.object(stock.service, "change_inventory", side_effect=cancel_after_write), self.assertRaises(stock.ShotCancelled):
            change(self.user.pk, uuid4(), lambda: self.user, cancelled=cancelled)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.snowball_count, 5)
        self.assertFalse(self.stock.ledger.exists())

    def test_pause_and_revision_prevent_stale_writes(self):
        state, _ = FreezeState.objects.update_or_create(pk=1, defaults=dict(paused=True, revision=3))
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: self.user, 3)
        state.paused, state.revision = False, 4
        state.save()
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: self.user, 2)
        self.assertFalse(self.stock.ledger.exists())
        self.assertEqual(change(self.user.pk, uuid4(), lambda: self.user, 4),
                         ({"small": 4, "big": 2}, True))

    def test_craft_once_with_remaining_space_and_no_throw_cooldown(self):
        self.stock.snowball_count = 950
        self.stock.save(update_fields=["snowball_count", "big_snowball_count"])
        action = uuid4()
        for token, created in ((action, True), (action, False), (uuid4(), False)):
            self.assertEqual(change(self.user.pk, token, lambda: self.user, reason=PACK),
                             ({"small": 1000, "big": 2}, created))
        self.assertEqual(self.stock.ledger.get().snowball_delta, 50)
        self.assertEqual(change(self.user.pk, uuid4(), lambda: self.user), ({"small": 999, "big": 2}, True))
        self.assertEqual(change(self.user.pk, action, lambda: self.user, reason=PACK),
                         ({"small": 999, "big": 2}, False))
        self.assertEqual(self.stock.ledger.count(), 2)

    def test_craft_cancelled_by_logout_pause_and_closing(self):
        for user, end in ((None, None), (self.user, 1)):
            with self.assertRaises(ControlError):
                change(self.user.pk, uuid4(), lambda: user, reason=PACK, event_end=end)
        FreezeState.objects.update_or_create(pk=1, defaults=dict(paused=True, revision=3))
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: self.user, 3, reason=PACK)
        self.assertFalse(self.stock.ledger.exists())

    def test_first_balance_starts_empty(self):
        user = get_user_model().objects.create(username="new-player")
        self.assertEqual(balance(user), {"small": 0, "big": 0})
        self.assertEqual(Inventory.objects.filter(user=user).count(), 1)

    def test_last_big_shot_replay_and_conflict(self):
        self.stock.snowball_count, self.stock.big_snowball_count = 0, 1
        self.stock.save(update_fields=["snowball_count", "big_snowball_count"])
        action = uuid4()
        for first in (True, False):
            self.assertEqual(change(self.user.pk, action, lambda: self.user, reason=BIG_FIRE),
                             ({"small": 0, "big": 0}, first))
        with self.assertRaises(ControlError):
            change(self.user.pk, action, lambda: self.user)
        entry = self.stock.ledger.get()
        self.assertEqual((entry.reason_code, entry.big_snowball_delta, entry.snowball_delta),
                         ("BIG_SNOWBALL_FIRE", -1, 0))

    def test_empty_big_shot_and_ledger_failure(self):
        with patch("christmas.models.InventoryLedger.save", side_effect=DatabaseError), self.assertRaises(DatabaseError):
            change(self.user.pk, uuid4(), lambda: self.user, reason=BIG_FIRE)
        self.assertEqual(balance(self.user), {"small": 5, "big": 2})
        self.stock.big_snowball_count = 0
        self.stock.save(update_fields=["snowball_count", "big_snowball_count"])
        with self.assertRaisesMessage(ControlError, "큰 눈덩이"):
            change(self.user.pk, uuid4(), lambda: self.user, reason=BIG_FIRE)
        self.assertFalse(self.stock.ledger.exists())

    def test_empty_shot_does_not_write(self):
        self.stock.snowball_count = 0
        self.stock.save(update_fields=["snowball_count", "big_snowball_count"])
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: self.user)
        self.assertFalse(self.stock.ledger.exists())

    def test_replayed_shot_returns_latest_balance(self):
        action = uuid4()
        for first in (True, False):
            self.assertEqual(change(self.user.pk, action, lambda: self.user),
                             ({"small": 4, "big": 2}, first))
        change(self.user.pk, uuid4(), lambda: self.user)
        self.assertEqual(change(self.user.pk, action, lambda: self.user), ({"small": 3, "big": 2}, False))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.snowball_count, 3)
        self.assertEqual(self.stock.ledger.count(), 2)

    def test_santa_both_shots_without_stock_or_debits(self):
        self.stock.snowball_count = self.stock.big_snowball_count = 0
        self.stock.save()
        for role in ("is_staff", "is_superuser"):
            setattr(self.user, role, True)
            for reason in (stock.FIRE, BIG_FIRE):
                self.assertEqual(change(self.user.pk, uuid4(), lambda: self.user, reason=reason),
                                 ({"small": 0, "big": 0, "unlimited": True}, True))
            setattr(self.user, role, False)
        self.assertEqual(balance(self.user), {"small": 0, "big": 0})
        self.assertFalse(self.stock.ledger.exists())
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: self.user)

    def test_santa_respects_pause_and_keeps_existing_stock(self):
        self.user.is_staff = True
        for reason in (stock.FIRE, BIG_FIRE):
            change(self.user.pk, uuid4(), lambda: self.user, reason=reason)
        self.assertEqual(balance(self.user), {"small": 5, "big": 2, "unlimited": True})
        with patch("campus.snowball_inventory.read_state", return_value={"paused": True}):
            with self.assertRaises(ControlError):
                change(self.user.pk, uuid4(), lambda: self.user)

    def test_normal_shot_does_not_read_ledger(self):
        FreezeState.objects.update_or_create(pk=1, defaults={"paused": False})
        for reason in (stock.FIRE, BIG_FIRE):
            with CaptureQueriesContext(connection) as queries:
                change(self.user.pk, uuid4(), lambda: self.user, reason=reason)
            selects = [q["sql"] for q in queries if q["sql"].startswith("SELECT")]
            self.assertFalse(any("event_inventory_ledger" in sql for sql in selects))
            self.assertEqual(sum("event_inventory" in sql for sql in selects), 1)
        self.assertEqual(self.stock.ledger.count(), 2)

    def test_expired_reservation_rolls_back_both_writes(self):
        with patch("campus.snowball_inventory.time") as clock:
            clock.monotonic.side_effect = [1, 6]
            with self.assertRaises(stock.ShotCancelled):
                change(self.user.pk, uuid4(), lambda: self.user, cancelled=Event(), lease_deadline=5)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.snowball_count, 5)
        self.assertFalse(self.stock.ledger.exists())

    def test_expired_session_and_ledger_failure(self):
        with self.assertRaises(ControlError):
            change(self.user.pk, uuid4(), lambda: None)
        with patch("christmas.models.InventoryLedger.save", side_effect=DatabaseError), self.assertRaises(DatabaseError):
            change(self.user.pk, uuid4(), lambda: self.user)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.snowball_count, 5)
        self.assertFalse(self.stock.ledger.exists())


class ConcurrentShotTests(TransactionTestCase):
    # Keep the class groups seeded by migrations for other apps.
    available_apps = ["identity", "christmas", "campus_control"]

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_crafts_share_remaining_space(self):
        user = get_user_model().objects.create(username="craft-race")
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="snow")
        stock = Inventory.objects.create(event=event, user=user, snowball_count=950, big_snowball_count=5)
        FreezeState.objects.update_or_create(pk=1, defaults={"paused": False})
        self.addCleanup(invalidate)
        ready = Barrier(3)

        def craft(action):
            try:
                ready.wait(timeout=5)
                return change(user.pk, action, lambda: user, reason=PACK)[1]
            finally:
                connections.close_all()

        token = uuid4()
        with self.settings(SNOW_ARENA_EVENT_UUID=event.pk), ThreadPoolExecutor(max_workers=3) as pool:
            self.assertCountEqual(pool.map(craft, [token, token, uuid4()]), [True, False, False])
        stock.refresh_from_db()
        self.assertEqual((stock.snowball_count, stock.big_snowball_count), (1000, 5))
        self.assertEqual(stock.ledger.get().snowball_delta, 50)

    @skipUnlessDBFeature("has_select_for_update")
    def test_one_big_snowball_two_requests(self):
        user = get_user_model().objects.create(username="last-shot")
        event = EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="snow")
        stock = Inventory.objects.create(event=event, user=user, big_snowball_count=1)
        FreezeState.objects.update_or_create(pk=1, defaults={"paused": False})
        self.addCleanup(invalidate)
        ready = Barrier(2)

        def fire():
            try:
                ready.wait(timeout=5)
                return change(user.pk, uuid4(), lambda: user, reason=BIG_FIRE)[1]
            except ControlError:
                return False
            finally:
                connections.close_all()

        with self.settings(SNOW_ARENA_EVENT_UUID=event.pk), ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(fire) for _ in range(2)]
            self.assertCountEqual([r.result() for r in requests], [True, False])
        stock.refresh_from_db()
        self.assertEqual(stock.big_snowball_count, 0)
        self.assertEqual(stock.ledger.get().big_snowball_delta, -1)


class StreakTests(SimpleTestCase):
    def test_shared_ranks_and_exit(self):
        board = snow_combat.StreakBoard()
        players = {str(i): dict(nickname=str(i), arenaVisit=str(i), combat={"streak": k})
                   for i, k in enumerate([10, 10, 5, 4, 3, 1, 0])}
        players["outside"] = dict(combat={"streak": 11})
        snapshot = board.snapshot(players.items, "5", 0)
        self.assertEqual(snapshot["rank"], 6)
        self.assertEqual([r for r, _, _ in snapshot["top"]], [1, 1, 3, 4, 5])
        self.assertIsNone(board.snapshot(players.items, "6", .1)["rank"])
        del players["0"]
        self.assertEqual(board.snapshot(players.items, "5", .5)["rank"], 5)
        self.assertEqual(len(snapshot["top"]), 5)

    @skipUnless(os.environ.get("SNOW_TEST_REDIS_URL"), "requires a test Redis")
    async def test_one_winner_reset_and_late_shots(self):
        url = os.environ["SNOW_TEST_REDIS_URL"]
        async with Redis.from_url(url) as a, Redis.from_url(url) as b:
            first, second = Cluster(), Cluster()
            first.async_redis, second.async_redis = a, b
            hit = snow_combat.combat
            left, right, target, other, late = [uuid4().hex for _ in range(5)]
            for visit in (left, right, target, other, late):
                _, state = await hit(first, visit, "enter", include_time=True)
            fired = state["serverTime"]
            await hit(first, target, "hit", 9, uuid4().hex, shooter=(left, fired))
            self.assertNotIn("streak", (await hit(first, left))[1])
            results = await asyncio.gather(*(hit(c, target, "hit", 1, uuid4().hex, shooter=(v, fired))
                                             for c, v in ((first, left), (second, right))))
            self.assertCountEqual([r[0] for r in results], ["hit", "frozen"])
            winner, loser = (left, right) if results[0][0] == "hit" else (right, left)
            self.assertEqual((await hit(second, winner, "warm"))[1]["streak"], 1)
            self.assertNotIn("streak", (await hit(first, loser))[1])
            await hit(first, winner, "leaveWarm")
            await hit(second, winner, "hit", 10, uuid4().hex, shooter=(loser, fired))
            await hit(first, other, "hit", 10, uuid4().hex, shooter=(winner, fired))
            self.assertNotIn("streak", (await hit(first, winner))[1])
            self.assertEqual((await hit(first, loser))[1]["streak"], 1)
            with self.settings(CAMPUS_MOVEMENT_REDIS_URL=url):
                await first.clear_arena_visit(loser)
                await hit(second, late, "hit", 10, uuid4().hex, shooter=(loser, fired))
                self.assertEqual((await hit(first, loser))[0], "missing")
