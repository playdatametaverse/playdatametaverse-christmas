"""Sell event items for points. One transaction holds the order, the payment and the delivery (DB-07 5)."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from christmas.models import Inventory, MarketOrder, Participant
from event_inventory.service import ITEMS, change_inventory, lock_inventory
from points.service import PointError, lock_wallet, parse_uuid4, spend_points, wallet_balance

PRODUCTS = {
    'NOTE': {'item': 'note', 'name': '소원 쪽지', 'unit': '장', 'prices': {1: 100}},  # quantity: price
    'BIG_SNOWBALL': {'item': 'big_snowball', 'name': '큰 눈덩이', 'unit': '개', 'prices': {1: 12, 5: 50}},
}


def market_state(user):
    inventory = Inventory.objects.filter(event_id=settings.SNOW_ARENA_EVENT_UUID, user=user).first() or Inventory()
    products = []
    for code, product in PRODUCTS.items():
        field, _, limit = ITEMS[product['item']]
        products.append({'product_code': code, 'name': product['name'], 'unit': product['unit'],
                         'options': [{'unit_qty': qty, 'price': price} for qty, price in product['prices'].items()],
                         'limit': limit, 'held': getattr(inventory, field)})
    return {
        'balance': wallet_balance(user), 'products': products,
        'snow': {
            'small': inventory.snowball_count,
            'big': inventory.big_snowball_count,
        },
    }


def find_order(user, request_uuid):
    return MarketOrder.objects.filter(user=user, inventory__user=user, inventory__event_id=settings.SNOW_ARENA_EVENT_UUID,
                                      request_uuid=request_uuid).first()


def purchase(user, product_code, unit_qty, request_uuid, *, received_at=None, tutorial_only=False):
    """Return (order, created). A refusal is an order too, so a repeated request gets the same answer."""
    from christmas.closing import schedule
    from christmas.models import PendingResult
    received_at = received_at or timezone.now()
    window = schedule(received_at)
    product = PRODUCTS.get(product_code) if isinstance(product_code, str) else None
    price = product['prices'].get(unit_qty) if product and type(unit_qty) is int else None  # True would count as 1.
    if price is None:
        raise PointError('판매하지 않는 상품입니다.', 'invalid_product')
    request_uuid = parse_uuid4(request_uuid)
    with transaction.atomic():
        wallet = lock_wallet(user)
        inventory = lock_inventory(user)
        order = MarketOrder.objects.filter(user=user, inventory=inventory, request_uuid=request_uuid).first()
        if order:
            if (order.product_code, order.unit_qty) != (product_code, unit_qty):
                raise PointError('이미 다른 상품이나 수량으로 처리한 요청 번호입니다.', 'request_conflict', 409)
            return order, False
        field, _, limit = ITEMS[product['item']]
        member = Participant.objects.select_for_update().filter(event_id=inventory.event_id, user=user)
        guarded = tutorial_only or settings.CHRISTMAS_TUTORIAL_MODE == 'integration'
        step = member.values_list('tutorial_step', flat=True).first() if guarded else None
        note_steps = (Participant.TutorialStep.GUIDE_TALK, Participant.TutorialStep.GAME01_DONE)
        tutorial_note = step in note_steps and product_code == 'NOTE'
        reject_reason = None
        if window and not window['open']:
            reject_reason = MarketOrder.RejectReason.CLOSED
        elif guarded and not tutorial_note and (tutorial_only or step != 'COMPLETED'):
            reject_reason = MarketOrder.RejectReason.NOT_ALLOWED
        elif wallet.balance < price:
            reject_reason = MarketOrder.RejectReason.INSUFFICIENT_SHARD
        elif getattr(inventory, field) + unit_qty > limit:
            reject_reason = MarketOrder.RejectReason.LIMIT_EXCEEDED
        # The first note moves the tutorial on; the wish tree accepts a first registration only after this (DB-07 5).
        is_tutorial = reject_reason is None and product_code == 'NOTE' and bool(member.filter(
            tutorial_step__in=note_steps,
        ).update(tutorial_step=Participant.TutorialStep.NOTE_BOUGHT, updated_at=timezone.now()))
        order = MarketOrder.objects.create(
            user=user, inventory=inventory, request_uuid=request_uuid, product_code=product_code,
            unit_qty=unit_qty, price=price, is_tutorial=is_tutorial, reject_reason=reject_reason,
            status=MarketOrder.Status.REJECTED if reject_reason else MarketOrder.Status.SUCCEEDED,
            received_at=received_at, decided_at=timezone.now())
        if reject_reason is None:
            spend_points(user, price, reason_code='PURCHASE', request_uuid=order.pk,
                         description=f"기프트 마켓 · {product['name']} {unit_qty}{product['unit']}")
            change_inventory(user, reason_code='PURCHASE', source_uuid=order.pk, request_uuid=request_uuid,
                             **{product['item']: unit_qty})
        if window and window['open'] and timezone.now() >= window['ends']:
            PendingResult.objects.get_or_create(
                event_id=inventory.event_id, user=user, request_kind='PURCHASE',
                request_uuid=request_uuid, defaults=dict(order=order, wait_started_at=received_at,
                status='FAILED' if reject_reason else 'DONE', resolved_at=timezone.now(),
                result_code=reject_reason or 'PURCHASED'))
        return order, True
