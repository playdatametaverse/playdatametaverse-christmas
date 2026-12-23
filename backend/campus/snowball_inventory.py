"""The event team owns both tables. Only confirmed inventory changes are durable."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models.functions import Now
from campus_control.service import read_state

from christmas.models import InventoryLedger
from event_inventory import service
from .motion import ControlError

FIRE = InventoryLedger.Reason.SNOWBALL_FIRE
BIG_FIRE = InventoryLedger.Reason.BIG_SNOWBALL_FIRE


def _counts(small, big, reserve):
    counts = {"small": small, "big": big}
    if settings.CHRISTMAS_TUTORIAL_MODE == "integration":
        counts["reserve"] = reserve
    return counts


def balance(user):
    try:
        row = service.ensure_inventory(user)
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return _counts(row.snowball_count, row.big_snowball_count, row.snowball_reserve)


@transaction.atomic
def change(user_id, action, session_user, revision=None, big=False):
    reason = BIG_FIRE if big else FIRE
    user = session_user()
    if user is None or user.pk != user_id:
        raise ControlError("로그인을 확인해 주세요.")
    try:
        # Serialize the cooldown check with the common inventory update.
        row = service.lock_inventory(user)
        previous = row.ledger.filter(action_uuid=action).first()
        if previous:
            if previous.reason_code != reason:
                raise ControlError("이미 다른 동작에서 사용한 번호예요.")
            # A retry after another shot must report the current balance.
            return _counts(row.snowball_count, row.big_snowball_count, row.snowball_reserve), False
        # A main pause or resume may have occurred while waiting for the row lock.
        state = read_state(force=True)
        if state["paused"] or (revision is not None and revision != state["revision"]):
            raise ControlError("이용 상태가 바뀌었어요. 키를 놓고 다시 시도해 주세요.")
        if row.ledger.filter(reason_code__in=(FIRE, BIG_FIRE),
                             created_at__gt=Now()-timedelta(milliseconds=500)).exists():
            raise ControlError("잠시 후 다시 던져 주세요.")
        delta = {"big_snowball": -1} if big else {"snowball": -1}
        if (not big and settings.CHRISTMAS_TUTORIAL_MODE == "integration"
                and row.snowball_count and row.snowball_reserve):
            # DB-07 §8.1. Charge and refill in one ledger entry, after action deduplication.
            refill = min(row.snowball_reserve, 1001 - row.snowball_count)
            delta = {"snowball": refill - 1, "reserve": -refill}
        entry, created = service.change_inventory(user, reason_code=reason, source_uuid=action, **delta)
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return _counts(entry.snowball_after, entry.big_snowball_after, entry.reserve_after), created
