"""The event team owns both tables. Only confirmed inventory changes are durable."""
import time

from django.db import transaction
from campus_control.service import read_state

from accounts.models import is_santa_gm
from christmas.models import InventoryLedger
from event_inventory import service
from .motion import ControlError

PACK = InventoryLedger.Reason.SNOWBALL_CRAFT
FIRE = InventoryLedger.Reason.SNOWBALL_FIRE
BIG_FIRE = InventoryLedger.Reason.BIG_SNOWBALL_FIRE


def counts(user, small, big):
    result = {"small": small, "big": big}
    if is_santa_gm(user):
        result["unlimited"] = True
    return result


def balance(user):
    try:
        row = service.ensure_inventory(user)
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return counts(user, row.snowball_count, row.big_snowball_count)


class ShotCancelled(Exception):
    """발사 대기 중 상태가 바뀌면 재고와 이력을 함께 롤백한다."""


@transaction.atomic
def change(user_id, action, session_user, revision=None, reason=FIRE, event_end=None, *, cancelled=None, lease_deadline=None):
    if reason not in (FIRE, BIG_FIRE, PACK):
        raise ControlError("눈덩이 동작을 확인해 주세요.")
    def check_shot():
        if cancelled is not None and (cancelled.is_set()
                or (lease_deadline is not None and time.monotonic() >= lease_deadline)
                or (event_end is not None and time.time() >= event_end)):
            raise ShotCancelled

    check_shot()
    user = session_user()
    if user is None or user.pk != user_id:
        raise ControlError("로그인을 확인해 주세요.")
    def check_state():
        state = read_state(force=True)
        if state["paused"] or (revision is not None and revision != state["revision"]):
            raise ControlError("이용 상태가 바뀌었어요. 키를 놓고 다시 시도해 주세요.")
        check_shot()

    if reason in (FIRE, BIG_FIRE) and is_santa_gm(user):
        current = balance(user)
        check_state()
        return current, True

    try:
        if reason == PACK:
            row = service.lock_inventory(user)
            previous = row.ledger.filter(user=user, action_uuid=action).first()
            if previous:
                if previous.reason_code != reason:
                    raise ControlError("이미 다른 동작에서 사용한 번호예요.")
                return counts(user, row.snowball_count, row.big_snowball_count), False
            if event_end is not None and time.time() >= event_end:
                raise ControlError("행사가 종료됐어요.")
            grant = min(100, 1000 - row.snowball_count)
            if not grant:
                return counts(user, row.snowball_count, row.big_snowball_count), False
            delta = {"snowball": grant}
        else:
            delta = {"big_snowball": -1} if reason == BIG_FIRE else {"snowball": -1}
        entry, created = service.change_inventory(user, reason_code=reason, source_uuid=action, **delta)
        if not created:
            return balance(user), False
        # Check the pause after the row lock, still inside the outer transaction.
        check_state()
    except service.InventoryError as exc:
        raise ControlError(str(exc)) from exc
    return counts(user, entry.snowball_after, entry.big_snowball_after), created
