"""Snow arena boundaries and admission. One gate per movement connection."""
import logging
from uuid import uuid4

from django.conf import settings
from christmas.access import restricted
from django.db import DatabaseError
from django.db.models import Case, Exists, When
from django.utils import timezone

from christmas.models import OpenWindow, Participant

from . import socket_db
from .motion import ControlError, inside, world

ROOMS = {row["id"]: row for row in world("campus").data["rooms"]}
GATE_X = ROOMS["lounge2"]["x"] + ROOMS["lounge2"]["w"]
GATE_TOP = ROOMS["corridor"]["y"]
GATE_BOTTOM = GATE_TOP + ROOMS["corridor"]["h"]
APPROACH = 48
EXIT = {"x": GATE_X + APPROACH + 10, "y": (GATE_TOP + GATE_BOTTOM) / 2}
DIRECTIONS = {"w", "a", "s", "d", "arrowup", "arrowleft", "arrowdown", "arrowright"}


def zone(pose):
    """The blue line belongs to the outside until the player's centre passes it."""
    x, y = pose["x"], pose["y"]
    if pose["floor"] != "campus" or x >= GATE_X:
        return "outside"
    for room, name in (("meeting-l2-a", "warm"), ("meeting-l2-b", "packing"),
                       ("left-top", "arena"), ("lounge2", "arena")):
        if inside(ROOMS[room], x, y):
            return name
    return "outside"


def near_gate(pose):
    return (pose["floor"] == "campus" and GATE_X <= pose["x"] <= GATE_X + APPROACH
            and GATE_TOP < pose["y"] < GATE_BOTTOM)


def participant(user_id, crossed_at=None, acknowledged=False):
    """Only an actual crossing can record a visit. The event team owns the row."""
    event_id = settings.SNOW_ARENA_EVENT_UUID
    member = Participant.objects.filter(event_id=event_id, user_id=user_id)
    if crossed_at is not None:
        eligible = member.filter(tutorial_completed_at__isnull=False)
        # Check the current schedule in the same statement as the first-entry write.
        main = Exists(OpenWindow.objects.filter(
            event_id=event_id, phase=OpenWindow.Phase.MAIN,
            starts_at__lte=crossed_at, ends_at__gt=crossed_at,
        ))
        if acknowledged and eligible.filter(snowfight_entered_at__isnull=True).update(
            snowfight_entered_at=crossed_at,
            snowfight_main_entered_at=Case(
                When(main, snowfight_main_entered_at__isnull=True, then=crossed_at),
                default="snowfight_main_entered_at",
            ),
        ):
            return "entered"
        # Pre-event players return without a second confirmation dialog.
        if eligible.filter(main, snowfight_entered_at__isnull=False,
                           snowfight_main_entered_at__isnull=True).update(snowfight_main_entered_at=crossed_at):
            return "returning"
    row = member.values_list("tutorial_completed_at", "snowfight_entered_at").first()
    if not row:
        return "unavailable"
    if row[0] is None:
        return "tutorial_required"
    return "returning" if row[1] is not None else "ack_required"


def stop(controller, position):
    controller.pose.update(x=position["x"], y=position["y"], moving=False, running=False)
    controller.exit_return = {k: position[k] for k in ("x", "y")}
    controller.route.clear()


class Arena:
    def __init__(self, user_id, session_user, *, event_user=None):
        self.event_user = event_user
        self.session_user = session_user
        self.user_id = user_id
        self.acknowledged = False
        self.wait_release = False
        self.notice = None
        self.warned = False
        self.visit = None

    async def check(self, *, crossing=False):
        crossed_at = timezone.now() if crossing else None
        if not settings.SNOW_ARENA_EVENT_UUID or restricted(self.event_user):
            return "closed"
        try:
            if crossing and await socket_db.run(self.session_user) is None:
                return "unavailable"
            return await socket_db.run(participant, self.user_id, crossed_at, self.acknowledged)
        except DatabaseError:
            logging.getLogger(__name__).exception("Cannot verify snow arena admission")
            return "unavailable"

    async def restore(self, controller):
        # A saved position, including one copied from a replaced socket, cannot grant first entry.
        self.visit = None
        if zone(controller.pose) != "outside":
            if await self.check() == "returning":
                self.visit = uuid4().hex
            else:
                stop(controller, EXIT)

    async def acknowledge(self, controller):
        if controller.interior or not near_gate(controller.pose):
            raise ControlError("눈싸움장 입구에서 확인해 주세요.")
        status = await self.check()
        if status not in ("ack_required", "returning"):
            raise ControlError({
                "closed": "눈싸움장 설정을 확인해 주세요.",
                "tutorial_required": "튜토리얼을 완료한 뒤 입장해 주세요.",
                "unavailable": "입장 정보를 확인하지 못했어요. 다시 시도해 주세요.",
            }[status])
        if not self.acknowledged:
            self.acknowledged = True
            self.wait_release = bool(controller.keys & DIRECTIONS)
            controller.keys.difference_update(DIRECTIONS)
            controller.route.clear()
        self.warned = False
        self.notice = "ready"
        return {"type": "arena_ack", "allowed": True, "releaseRequired": self.wait_release}

    def after_input(self, controller):
        if self.wait_release:
            self.wait_release = bool(controller.keys & DIRECTIONS)
            controller.keys.difference_update(DIRECTIONS)

    def block_entry(self, controller, previous):
        stop(controller, previous)
        if not self.warned:
            self.warned = True
            return {"type": "arena_blocked", "status": self.notice}
        return None

    async def advance(self, controller, previous, *, walking):
        """Validate the proposed pose before it can be published or checkpointed."""
        pose = controller.pose
        if self.visit:
            if zone(pose) == "outside":
                self.visit = None
                self.notice = None
                return {"type": "arena_exit", "status": "left"}
            return None

        if zone(pose) == "outside":
            if not near_gate(pose):
                self.warned = False
                self.notice = None
            elif self.notice is None and not self.acknowledged:
                self.notice = await self.check()
                if self.notice != "returning":
                    # A blocked click-to-walk must reach the gate to trigger the same notice as a key.
                    if self.notice == "ack_required":
                        controller.route.clear()
                    return {"type": "arena_notice", "status": self.notice}
            return None

        # Keep the unapproved pose private even if the socket is replaced during the DB call.
        proposed = pose.copy()
        pose.update(previous)
        controller.exit_return = {k: previous[k] for k in ("x", "y")}
        if not walking:
            stop(controller, previous)
            raise ControlError("눈싸움장 입구를 통해 입장해 주세요.")
        if not near_gate(previous) or self.wait_release:
            stop(controller, previous)
            return None
        if self.notice and self.notice != "returning" and not self.acknowledged:
            return self.block_entry(controller, previous)
        status = await self.check(crossing=True)
        if status not in ("entered", "returning"):
            self.acknowledged = False
            self.notice = status
            return self.block_entry(controller, previous)
        pose.update(proposed)
        controller.exit_return = {k: pose[k] for k in ("x", "y")}
        self.visit = uuid4().hex
        self.acknowledged = False
        self.notice = None
        return {"type": "arena_enter", "first": status == "entered"}
