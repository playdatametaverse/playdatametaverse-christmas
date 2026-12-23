"""Gift market API. The request picks a quantity on sale; prices and limits come from the server."""
from django.http import JsonResponse

from event_inventory.service import InventoryError
from points.views import body, endpoint

from . import service

REJECTIONS = {
    'NOT_ALLOWED': ('tutorial_restricted', '현재 튜토리얼 단계에서는 이 상품을 구매할 수 없어요.'),
    'INSUFFICIENT_SHARD': ('insufficient_points', '조각이 부족해요.'),
    'CLOSED': ('event_closed', '운영 시간이 끝났어요.'),
    'LIMIT_EXCEEDED': ('limit_exceeded', '보유 한도를 넘어 구매할 수 없어요.'),
}


def order_data(user, order):
    data = {'order': {'request_uuid': str(order.request_uuid), 'product_code': order.product_code,
                      'unit_qty': order.unit_qty, 'price': order.price, 'status': order.status,
                      'decided_at': order.decided_at.isoformat()}, **service.market_state(user)}
    if order.reject_reason:
        data['error'], data['message'] = REJECTIONS[order.reject_reason]
    return data


@endpoint('GET')
def market(request):
    return JsonResponse(service.market_state(request.user))


@endpoint('POST')
def orders(request):
    data = body(request)
    try:
        order, created = service.purchase(request.user, data.get('product_code'), data.get('unit_qty'), data.get('request_uuid'), received_at=getattr(request, 'event_received', None))
    except InventoryError as error:
        return JsonResponse({'error': error.code, 'message': str(error)}, status=error.status)
    return JsonResponse(order_data(request.user, order), status=409 if order.reject_reason else 201 if created else 200)


@endpoint('GET')
def order_detail(request, request_uuid):
    order = service.find_order(request.user, request_uuid)
    if order is None:
        return JsonResponse({'error': 'order_not_found', 'message': '구매 내역이 없습니다.'}, status=404)
    return JsonResponse(order_data(request.user, order))
