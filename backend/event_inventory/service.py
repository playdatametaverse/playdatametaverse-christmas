"""Change notes and snowballs in the event tables (DB-05 3.3). Callers decide why; counts change only here."""
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from christmas.models import EventDefinition, Inventory, InventoryLedger

# Reason: ledger column for the record behind the change, direction of the total, items it may touch.
REASONS = {
    'PURCHASE': ('order_id', 1, {'note', 'snowball', 'big_snowball'}),
    'NOTE_USE': ('note_id', -1, {'note'}),
    'TUTORIAL_NOTE_REWARD': ('note_id', 1, {'snowball'}),
    'SNOWBALL_CRAFT': ('action_uuid', 1, {'snowball'}),
    'SNOWBALL_FIRE': ('action_uuid', -1, {'snowball'}),
    'BIG_SNOWBALL_FIRE': ('action_uuid', -1, {'big_snowball'}),
}
# The most snowballs one row may add.
GRANT_LIMITS = {'TUTORIAL_NOTE_REWARD': 50, 'SNOWBALL_CRAFT': 100}
# Same limits as the table constraints.
ITEMS = {
    'note': ('note_count', '쪽지', 100),
    'snowball': ('snowball_count', '눈덩이', 1000),
    'big_snowball': ('big_snowball_count', '큰 눈덩이', 100),
}


class InventoryError(Exception):
    def __init__(self, message, code='invalid_request', status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def parse_uuid(value):
    try:
        return uuid.UUID(str(value))
    except ValueError:
        raise InventoryError('원본 번호나 요청 번호를 확인해 주세요.', 'invalid_source') from None


def tutorial_reward_snowballs(event_id, user_id, note_id):
    """A capped award of zero is a receipt, not a missing payment."""
    return InventoryLedger.objects.filter(
        user_id=user_id, inventory__event_id=event_id, inventory__user_id=user_id,
        note_id=note_id, reason_code='TUTORIAL_NOTE_REWARD',
    ).filter(
        Q(snowball_delta=50, snowball_after__gte=50)
        | Q(snowball_after=1000, snowball_delta__range=(0, 49))
    ).values_list('snowball_delta', flat=True).first()


def ensure_inventory(user):
    # The season UUID the snow arena already reads; both must point at the same event.
    event_uuid = settings.SNOW_ARENA_EVENT_UUID
    inventory = Inventory.objects.filter(event_id=event_uuid, user=user).first()
    if inventory:
        return inventory
    # The foreign key is checked only at commit, so a missing season row must be caught here.
    if not EventDefinition.objects.filter(pk=event_uuid).exists():
        raise InventoryError('이벤트가 설정되지 않았습니다.', 'event_not_configured', 503)
    return Inventory.objects.get_or_create(event_id=event_uuid, user=user)[0]


def lock_inventory(user):
    """Call inside a transaction. If points change too, call points.service.lock_wallet first.

    Every query on a per-user table names the user, or it cannot run once the tables are split by user (DB-07 3.6).
    """
    rows = Inventory.objects.select_for_update().filter(user=user, event_id=settings.SNOW_ARENA_EVENT_UUID)
    try:
        return rows.get()
    except Inventory.DoesNotExist:
        return rows.get(pk=ensure_inventory(user).pk)


def change_inventory(user, *, reason_code, source_uuid, request_uuid=None,
                     note=0, snowball=0, big_snowball=0):
    """Return (ledger, created). Server code only; never expose this over HTTP.

    A user's request_uuid fits one ledger row, so a tutorial reward given with a registration must leave it out.
    That reward may be 0 when the user is full: its row still marks the reward as given.
    """
    if reason_code not in REASONS:
        raise InventoryError('사유 코드를 확인해 주세요.', 'invalid_reason_code')
    source, direction, items = REASONS[reason_code]
    source_uuid = parse_uuid(source_uuid)
    request_uuid = None if request_uuid is None else parse_uuid(request_uuid)
    deltas = {'note': note, 'snowball': snowball, 'big_snowball': big_snowball}
    is_reward = reason_code == 'TUTORIAL_NOTE_REWARD'
    if (any(type(delta) is not int for delta in deltas.values())
            or sum(deltas.values()) * direction < (0 if is_reward else 1)
            or snowball > GRANT_LIMITS.get(reason_code, snowball)
            or not {item for item, delta in deltas.items() if delta} <= items):
        raise InventoryError('변경할 수량을 확인해 주세요.', 'invalid_change')
    # On a normal shot, rely on event_ledger_action_unique instead of reading
    # history. A failed insert rolls back the debit before we check for a replay.
    firing = reason_code in ('SNOWBALL_FIRE', 'BIG_SNOWBALL_FIRE') and request_uuid is None
    inventory = None
    try:
        with transaction.atomic():
            inventory = lock_inventory(user)
            if not firing:
                previous = _previous(user, inventory, reason_code, source, source_uuid, request_uuid, deltas)
                if previous:
                    return previous, False
            return _write(user, inventory, reason_code, source, source_uuid, request_uuid, deltas)
    except (IntegrityError, InventoryError) as exc:
        if not firing or inventory is None:
            raise
        # Replaying the last snowball can fail the stock check before the insert.
        if isinstance(exc, InventoryError) and exc.code != 'insufficient_inventory':
            raise
        previous = _previous(user, inventory, reason_code, source, source_uuid, request_uuid, deltas)
        if not previous:
            raise
        return previous, False


def _previous(user, inventory, reason_code, source, source_uuid, request_uuid, deltas):
    same = Q(**{source: source_uuid})
    if source != 'action_uuid':
        same &= Q(reason_code=reason_code)
    if request_uuid is not None:
        same |= Q(request_uuid=request_uuid)
    previous = InventoryLedger.objects.filter(same, user=user, inventory=inventory).first()
    # The reward depends on the room left at that moment, so a retry may ask for a different amount.
    if previous and (previous.reason_code != reason_code or getattr(previous, source) != source_uuid
            or reason_code != 'TUTORIAL_NOTE_REWARD' and any(
                getattr(previous, item + '_delta') != delta for item, delta in deltas.items())):
        raise InventoryError('이미 다른 내용으로 처리한 요청입니다.', 'request_conflict', 409)
    return previous


def _write(user, inventory, reason_code, source, source_uuid, request_uuid, deltas):
    after = {}
    for item, (field, label, limit) in ITEMS.items():
        after[item] = getattr(inventory, field) + deltas[item]
        if after[item] < 0:
            raise InventoryError(f'{label} 수량이 부족합니다.', 'insufficient_inventory', 409)
        if deltas[item] > 0 and after[item] > limit:
            raise InventoryError(f'{label} 보유 한도({limit:,})를 넘습니다.', 'limit_exceeded', 409)
    Inventory.objects.filter(pk=inventory.pk, user=user).update(
        updated_at=timezone.now(), **{ITEMS[item][0]: count for item, count in after.items()})
    return InventoryLedger.objects.create(
        user=user, inventory=inventory, reason_code=reason_code, request_uuid=request_uuid, **{source: source_uuid},
        **{item + '_delta': delta for item, delta in deltas.items()},
        **{item + '_after': count for item, count in after.items()}), True
