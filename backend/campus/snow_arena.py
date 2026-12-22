"""Snow arena boundaries and admission. One gate per movement connection."""
import logging
from uuid import uuid4

from django.conf import settings
from django.db import DatabaseError, connection
from django.utils import timezone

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


def is_open(now):
    return bool(settings.SNOW_ARENA_EVENT_UUID) and any(
        start <= now < end for start, end in settings.SNOW_ARENA_WINDOWS
    )


def participant(user_id, entered_at=None):
    """The event team owns the table and creates the row. Never create or replace it here."""
    event_id = settings.SNOW_ARENA_EVENT_UUID
    ids = (event_id, user_id) if connection.features.has_native_uuid_field else (event_id.hex, user_id.hex)
    with connection.cursor() as cursor:
        if entered_at is not None:
            cursor.execute(
                "UPDATE event_participant SET snowfight_entered_at = %s "
                "WHERE event_uuid = %s AND user_uuid = %s "
                "AND tutorial_completed_at IS NOT NULL AND snowfight_entered_at IS NULL",
                (entered_at, *ids),
            )
            if cursor.rowcount == 1:
                return "entered"
        cursor.execute(
            "SELECT tutorial_completed_at, snowfight_entered_at FROM event_participant "
            "WHERE event_uuid = %s AND user_uuid = %s", ids,
        )
        row = cursor.fetchone()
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
    def __init__(self, user_id, session_user):
        self.session_user = session_user
        self.user_id = user_id
        self.acknowledged = False
        self.wait_release = False
        self.notice = None
        self.warned = False
        self.visit = None

    async def check(self, *, crossing=False):
        now = timezone.now()
        if not is_open(now):
            return "closed"
        try:
            if crossing and await socket_db.run(self.session_user) is None:
                return "unavailable"
            return await socket_db.run(participant, self.user_id, now if crossing and self.acknowledged else None)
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
                "closed": "눈싸움장 운영 시간이 아닙니다.",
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
            closed = not is_open(timezone.now())
            if closed:
                stop(controller, EXIT)
            if zone(pose) == "outside":
                self.visit = None
                self.notice = None
                return {"type": "arena_exit", "status": "closed" if closed else "left"}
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
