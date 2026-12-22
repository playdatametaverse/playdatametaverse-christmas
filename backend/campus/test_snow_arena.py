from datetime import timedelta
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from . import snow_arena as arena
from .motion import ControlError, MotionController, world


def position(x=820, y=480):
    return {"floor": "campus", "x": x, "y": y, "dir": "left"}


class ArenaMapTests(SimpleTestCase):
    def test_boundary_and_nested_rooms(self):
        for x, y, expected in [(792, 480, "outside"), (791, 480, "arena"),
                               (260, 560, "arena"), (606, 744, "warm"),
                               (606, 903, "packing"), (500, 980, "outside")]:
            self.assertEqual(arena.zone(position(x, y)), expected)
        campus = world("campus")
        self.assertFalse(campus.walkable(235, 628))
        self.assertFalse(campus.walkable(792, 620))
        for x, y in [(93, 115), (580.5, 723), (580.5, 876), (792, 480)]:
            self.assertTrue(campus.walkable(x, y))

    def test_route_reaches_both_doors_without_cutting_the_wall_corner(self):
        c = MotionController(position(788, 485))
        for target in (position(700, 870), position(665, 729)):
            c.command("navigate", target)
            for _ in range(180):
                c.tick(1 / 30)
                self.assertTrue(c.world.walkable(c.pose["x"], c.pose["y"]))
                if not c.route:
                    break
            self.assertFalse(c.route)
            self.assertEqual((c.pose["x"], c.pose["y"]), (target["x"], target["y"]))

    def test_window_start_inclusive_end_exclusive(self):
        now = timezone.now()
        end = now + timedelta(hours=1)
        with override_settings(SNOW_ARENA_EVENT_UUID=uuid4(), SNOW_ARENA_WINDOWS=((now, end),)):
            self.assertTrue(arena.is_open(now))
            self.assertFalse(arena.is_open(end))
            with override_settings(SNOW_ARENA_EVENT_UUID=None):
                self.assertFalse(arena.is_open(now))


class AdmissionTests(SimpleTestCase):
    def setUp(self):
        self.c = MotionController(position(794))
        self.gate = arena.Arena(uuid4(), Mock())
        self.gate.check = AsyncMock(return_value="ack_required")

    async def cross(self, walking=True):
        before = self.c.pose.copy()
        self.c.pose.update(x=790, moving=True)
        return await self.gate.advance(self.c, before, walking=walking)

    async def test_ack_is_local_and_requires_releasing_held_keys(self):
        self.c.input(["a"])
        self.assertTrue((await self.gate.acknowledge(self.c))["releaseRequired"])
        self.assertNotIn("a", self.c.keys)
        self.c.input(["a"])
        self.gate.after_input(self.c)
        self.assertNotIn("a", self.c.keys)
        await self.cross()
        self.assertEqual(self.c.pose["x"], 794)
        self.gate.check.assert_awaited_once_with()
        self.c.input([])
        self.gate.after_input(self.c)
        self.c.input(["a"])
        self.gate.check.return_value = "entered"
        self.assertTrue((await self.cross())["first"])
        self.gate.check.assert_awaited_with(crossing=True)
        self.assertIsNotNone(self.gate.visit)

    async def test_denied_tutorial_closure_and_database_failure(self):
        for status in ("tutorial_required", "closed", "unavailable"):
            self.gate.check.return_value = status
            with self.assertRaises(ControlError):
                await self.gate.acknowledge(self.c)
            await self.cross()
            self.assertEqual(self.c.pose["x"], 794)
            self.assertIsNone(self.gate.visit)
        self.c.pose.update(x=970)
        with self.assertRaises(ControlError):
            await self.gate.acknowledge(self.c)

    async def test_cancel_and_reapproach(self):
        advance = self.gate.advance
        self.assertEqual((await advance(self.c, self.c.pose, walking=True))["status"], "ack_required")
        self.assertEqual((await self.cross())["status"], "ack_required")
        self.assertIsNone(await self.cross())
        self.c.pose.update(x=870)
        await advance(self.c, self.c.pose, walking=True)
        self.c.pose.update(x=815)
        self.assertEqual((await advance(self.c, self.c.pose, walking=True))["type"], "arena_notice")

    async def test_blocked_notice_only_on_attempt_once_per_approach(self):
        for status in ("tutorial_required", "closed", "unavailable"):
            with self.subTest(status=status):
                self.gate.check.return_value = status
                self.c.pose.update(x=870)
                await self.gate.advance(self.c, self.c.pose, walking=True)
                self.c.pose.update(x=800)
                self.c.command("navigate", position(710))
                notice = await self.gate.advance(self.c, self.c.pose, walking=True)
                self.assertEqual(notice["type"], "arena_notice")
                self.assertTrue(self.c.route)
                self.assertEqual(await self.cross(), {"type": "arena_blocked", "status": status})
                self.assertFalse(self.c.route)
                self.assertIsNone(await self.cross())
                self.assertEqual(self.c.pose["x"], 800)
                self.assertIsNone(self.gate.visit)

    async def test_closure_between_ack_and_crossing(self):
        await self.gate.acknowledge(self.c)
        self.gate.check.return_value = "closed"
        self.assertEqual(await self.cross(), {"type": "arena_blocked", "status": "closed"})
        self.assertFalse(self.gate.acknowledged)
        self.assertIsNone(await self.cross())

    async def test_no_entry_by_restored_position_or_transfer(self):
        with self.assertRaises(ControlError):
            await self.cross(walking=False)
        self.assertEqual(self.c.pose["x"], 794)
        self.gate.check.assert_not_awaited()
        self.c.pose.update(x=700)
        await self.gate.restore(self.c)
        self.assertEqual(arena.zone(self.c.pose), "outside")
        self.assertIsNone(self.gate.visit)

    async def test_reentry_gets_new_visit_and_close_ejects(self):
        self.gate.check.return_value = "returning"
        self.assertFalse((await self.cross())["first"])
        old = self.gate.visit
        with patch.object(arena, "is_open", return_value=True):
            self.c.pose.update(x=794)
            self.assertEqual((await self.gate.advance(self.c, position(790), walking=True))["type"], "arena_exit")
        self.assertIsNone(self.gate.visit)
        await self.cross()
        self.assertNotEqual(old, self.gate.visit)
        with patch.object(arena, "is_open", return_value=False):
            await self.gate.advance(self.c, self.c.pose, walking=True)
        self.assertEqual(arena.zone(self.c.pose), "outside")
        self.assertIsNone(self.gate.visit)

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_expired_session_cannot_write_first_entry(self):
        gate = arena.Arena(uuid4(), lambda: None)
        gate.acknowledged = True
        with patch.object(arena, "is_open", return_value=True), patch.object(arena, "participant") as query:
            self.assertEqual(await gate.check(crossing=True), "unavailable")
            query.assert_not_called()
