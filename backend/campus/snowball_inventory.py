"""The event team owns both tables. Only confirmed inventory changes are durable."""
import time
from datetime import timedelta

from django.db import transaction
from django.db.models.functions import Now
from campus_control.service import read_state

from christmas.models import InventoryLedger
from event_inventory import service
from .motion import ControlError

PACK = InventoryLedger.Reason.SNOWBALL_CRAFT
FIRE = InventoryLedger.Reason.SNOWBALL_FIRE
BIG_FIRE = InventoryLedger.Reason.BIG_SNOWBALL_FIRE


def balance(user):
    try:
        row = service.ensure_inventory(user)
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return {"small": row.snowball_count, "big": row.big_snowball_count}


class ShotCancelled(Exception):
    """발사 대기 중 상태가 바뀌면 재고와 이력을 함께 롤백한다."""


@transaction.atomic
def change(user_id, action, session_user, revision=None, reason=FIRE, event_end=None, *, cancelled=None):
    if reason not in (FIRE, BIG_FIRE, PACK):
        raise ControlError("눈덩이 동작을 확인해 주세요.")
    if cancelled is not None and cancelled.is_set():
        raise ShotCancelled
    user = session_user()
    if user is None or user.pk != user_id:
        raise ControlError("로그인을 확인해 주세요.")
    try:
        # Serialize the cooldown check with the common inventory update.
        row = service.lock_inventory(user)
        history = row.ledger.filter(user=user)
        previous = history.filter(action_uuid=action).first()
        if previous:
            if previous.reason_code != reason:
                raise ControlError("이미 다른 동작에서 사용한 번호예요.")
            # A retry after another shot must report the current balance.
            return {"small": row.snowball_count, "big": row.big_snowball_count}, False
        # A main pause or resume may have occurred while waiting for the row lock.
        state = read_state(force=True)
        if state["paused"] or (revision is not None and revision != state["revision"]):
            raise ControlError("이용 상태가 바뀌었어요. 키를 놓고 다시 시도해 주세요.")
        if reason == PACK:
            if event_end is not None and time.time() >= event_end:
                raise ControlError("행사가 종료됐어요.")
            grant = min(100, 1000 - row.snowball_count)
            if not grant:
                return {"small": row.snowball_count, "big": row.big_snowball_count}, False
            delta = {"snowball": grant}
        else:
            if history.filter(reason_code__in=(FIRE, BIG_FIRE),
                              created_at__gt=Now()-timedelta(milliseconds=500)).exists():
                raise ControlError("잠시 후 다시 던져 주세요.")
            delta = {"big_snowball": -1} if reason == BIG_FIRE else {"snowball": -1}
        entry, created = service.change_inventory(user, reason_code=reason, source_uuid=action, **delta)
        if cancelled is not None and (cancelled.is_set() or (event_end is not None and time.time() >= event_end)):
            raise ShotCancelled
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return {"small": entry.snowball_after, "big": entry.big_snowball_after}, created
