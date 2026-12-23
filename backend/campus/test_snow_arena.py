from datetime import timedelta
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from christmas.models import EventDefinition, OpenWindow, Participant, WishNote, WishTree
from eventing.models import ClassGroup, MapFloor, MapZone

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

    @override_settings(SNOW_ARENA_EVENT_UUID=None)
    async def test_no_season_cannot_enter(self):
        self.assertEqual(await arena.Arena(uuid4(), Mock()).check(), "closed")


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

    async def test_only_leaving_the_zone_ends_visit(self):
        self.gate.check.return_value = "returning"
        self.assertFalse((await self.cross())["first"])
        old = self.gate.visit
        self.assertIsNone(await self.gate.advance(self.c, self.c.pose, walking=True))
        self.assertEqual(self.gate.visit, old)
        self.c.pose.update(x=794)
        self.assertEqual((await self.gate.advance(self.c, position(790), walking=True))["type"], "arena_exit")
        self.assertIsNone(self.gate.visit)
        await self.cross()
        self.assertNotEqual(old, self.gate.visit)

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_expired_session_cannot_write_first_entry(self):
        gate = arena.Arena(uuid4(), lambda: None)
        gate.acknowledged = True
        with patch.object(arena, "participant") as query:
            self.assertEqual(await gate.check(crossing=True), "unavailable")
            query.assert_not_called()

    @override_settings(SNOW_ARENA_EVENT_UUID=uuid4())
    async def test_only_crossings_pass_server_time_even_without_a_second_prompt(self):
        gate = arena.Arena(uuid4(), lambda: object())
        now = timezone.now()
        with patch.object(arena.timezone, "now", return_value=now), \
                patch.object(arena, "participant", return_value="returning") as query:
            await gate.restore(MotionController(position(700)))
            query.assert_called_once_with(gate.user_id, None, False)
            await gate.check(crossing=True)
            query.assert_called_with(gate.user_id, now, False)


class EntryRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="arena-visitor")
        cls.event = EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="시즌")
        zone = MapZone.objects.create(floor=MapFloor.objects.first(), code="arena-test", zone_type="CONTENT", name="홀")
        tree = WishTree.objects.create(tree_uuid=uuid4(), event=cls.event, zone=zone, tree_code="t", tree_name="트리")
        cls.start = timezone.now()
        cls.end = cls.start + timedelta(hours=2)
        cls.window = OpenWindow.objects.create(
            event=cls.event, window_no=2, phase=OpenWindow.Phase.MAIN, starts_at=cls.start, ends_at=cls.end)
        before = cls.start - timedelta(days=1)
        note = WishNote.objects.create(tree=tree, topic_code="WISH", author_user=cls.user, body="소원",
                                       page_no=1, slot_no=1, request_uuid=uuid4(), received_at=before)
        cls.member = Participant.objects.create(
            event=cls.event, user=cls.user, class_group=ClassGroup.objects.get(code="mlo-1"),
            participant_role="STUDENT", role_source="COHORT", tutorial_step="COMPLETED",
            first_note=note, first_noted_at=before, tutorial_completed_at=before)

    def setUp(self):
        self.enterContext(override_settings(SNOW_ARENA_EVENT_UUID=self.event.pk))

    def assert_times(self, first, main):
        self.member.refresh_from_db()
        self.assertEqual((self.member.snowfight_entered_at, self.member.snowfight_main_entered_at), (first, main))

    def test_pre_event_player_returns_without_prompt(self):
        before = self.start - timedelta(microseconds=1)
        OpenWindow.objects.create(event=self.event, window_no=1, phase=OpenWindow.Phase.PRE_OPEN,
                                  starts_at=before, ends_at=self.start)
        self.assertEqual(arena.participant(self.user.pk, before, acknowledged=True), "entered")
        self.assertEqual(arena.participant(self.user.pk), "returning")
        self.assert_times(before, None)
        self.assertEqual(arena.participant(self.user.pk, self.start), "returning")
        self.assert_times(before, self.start)
        for again in (self.start + timedelta(minutes=1), self.end - timedelta(seconds=1), self.start + timedelta(days=1)):
            self.assertEqual(arena.participant(self.user.pk, again), "returning")
        self.assert_times(before, self.start)

    def test_first_visit_in_main_records_both_even_for_test_accounts(self):
        Participant.objects.filter(pk=self.member.pk).update(is_test=True)
        self.assertEqual(arena.participant(self.user.pk, self.start, acknowledged=True), "entered")
        self.assertEqual(arena.participant(self.user.pk, self.start + timedelta(seconds=1), acknowledged=True), "returning")
        self.assert_times(self.start, self.start)

    def test_changed_schedule_applies_to_next_crossing(self):
        new_start = self.start + timedelta(minutes=15)
        OpenWindow.objects.filter(pk=self.window.pk).update(starts_at=new_start)
        self.assertEqual(arena.participant(self.user.pk, self.start, acknowledged=True), "entered")
        self.assert_times(self.start, None)
        crossed = self.start + timedelta(minutes=1)
        OpenWindow.objects.filter(pk=self.window.pk).update(starts_at=crossed)
        self.assertEqual(arena.participant(self.user.pk, crossed), "returning")
        self.assert_times(self.start, crossed)

    def test_no_main_window_for_this_event_only_records_first_entry(self):
        other = EventDefinition.objects.create(event_uuid=uuid4(), event_type="CAMPAIGN", event_name="다른 행사")
        OpenWindow.objects.filter(pk=self.window.pk).update(event=other)
        self.assertEqual(arena.participant(self.user.pk, self.start, acknowledged=True), "entered")
        self.assertEqual(arena.participant(self.user.pk, self.start + timedelta(minutes=1)), "returning")
        self.assert_times(self.start, None)

    def test_end_excludes_main_record_but_does_not_block_entry(self):
        self.assertEqual(arena.participant(self.user.pk, self.end, acknowledged=True), "entered")
        self.assert_times(self.end, None)

    def test_preview_unconfirmed_ineligible_and_wrong_event_never_record(self):
        self.assertEqual(arena.participant(self.user.pk), "ack_required")
        self.assertEqual(arena.participant(self.user.pk, self.start), "ack_required")
        with self.settings(SNOW_ARENA_EVENT_UUID=uuid4()):
            self.assertEqual(arena.participant(self.user.pk, self.start, acknowledged=True), "unavailable")
        Participant.objects.filter(pk=self.member.pk).update(tutorial_completed_at=None)
        self.assertEqual(arena.participant(self.user.pk, self.start, acknowledged=True), "tutorial_required")
        self.assert_times(None, None)
