"""Change notes and snowballs in the event tables (DB-05 3.3). Callers decide why; counts change only here."""
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from christmas.models import EventDefinition, Inventory, InventoryLedger

# Which ledger column holds the record that caused the change.
SOURCES = {
    'PURCHASE': 'order_id',
    'NOTE_USE': 'note_id',
    'TUTORIAL_NOTE_REWARD': 'note_id',
    'SNOWBALL_FIRE': 'action_uuid',
    'BIG_SNOWBALL_FIRE': 'action_uuid',
}
# Same limits as the table constraints.
ITEMS = {
    'note': ('note_count', '쪽지', 100),
    'snowball': ('snowball_count', '눈덩이', 1000),
    'reserve': ('snowball_reserve', '보관 눈덩이', None),
    'big_snowball': ('big_snowball_count', '큰 눈덩이', 25),
}


class InventoryError(Exception):
    def __init__(self, message, code='invalid_request', status=400):
        super().__init__(message)
        self.code = code
        self.status = status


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
    """Call inside a transaction. If points change too, call points.service.lock_wallet first."""
    return Inventory.objects.select_for_update().get(pk=ensure_inventory(user).pk)


def change_inventory(user, *, reason_code, source_uuid, request_uuid=None,
                     note=0, snowball=0, reserve=0, big_snowball=0):
    """Return (ledger, created). Server code only; never expose this over HTTP."""
    source = SOURCES.get(reason_code)
    if source is None:
        raise InventoryError('사유 코드를 확인해 주세요.', 'invalid_reason_code')
    if source_uuid is None:
        raise InventoryError('원본 번호가 필요합니다.', 'invalid_source')
    deltas = {'note': note, 'snowball': snowball, 'reserve': reserve, 'big_snowball': big_snowball}
    if any(type(delta) is not int for delta in deltas.values()) or not any(deltas.values()):
        raise InventoryError('변경할 수량을 확인해 주세요.', 'invalid_change')
    # Joins the caller's transaction, so a failed purchase or registration also undoes this change.
    with transaction.atomic():
        inventory = lock_inventory(user)
        same = Q(reason_code=reason_code, **{source: source_uuid})
        if request_uuid is not None:
            same |= Q(request_uuid=request_uuid)
        previous = InventoryLedger.objects.filter(same, inventory=inventory).first()
        if previous:
            if (previous.reason_code != reason_code or str(getattr(previous, source)) != str(source_uuid)
                    or any(getattr(previous, item + '_delta') != delta for item, delta in deltas.items())):
                raise InventoryError('이미 다른 내용으로 처리한 요청입니다.', 'request_conflict', 409)
            return previous, False
        after = {}
        for item, (field, label, limit) in ITEMS.items():
            after[item] = getattr(inventory, field) + deltas[item]
            if after[item] < 0:
                raise InventoryError(f'{label} 수량이 부족합니다.', 'insufficient_inventory', 409)
            if limit is not None and after[item] > limit:
                raise InventoryError(f'{label} 보유 한도({limit:,})를 넘습니다.', 'limit_exceeded', 409)
        Inventory.objects.filter(pk=inventory.pk).update(
            updated_at=timezone.now(), **{ITEMS[item][0]: count for item, count in after.items()})
        return InventoryLedger.objects.create(
            inventory=inventory, reason_code=reason_code, request_uuid=request_uuid, **{source: source_uuid},
            **{item + '_delta': delta for item, delta in deltas.items()},
            **{item + '_after': count for item, count in after.items()}), True
