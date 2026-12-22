import json
from functools import wraps

from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache

from . import service
from .models import PointLedger
from .service import PointError

PAGE_SIZE = 10


def endpoint(method):
    def decorator(view):
        @never_cache
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method != method:
                response = JsonResponse({'error': 'method_not_allowed'}, status=405)
                response['Allow'] = method
                return response
            if not request.user.is_authenticated:
                return JsonResponse({'error': 'authentication_required', 'message': '다시 로그인해 주세요.'}, status=401)
            try:
                return view(request, *args, **kwargs)
            except PointError as error:
                return JsonResponse({'error': error.code, 'message': str(error)}, status=error.status)
        return wrapped
    return decorator


def body(request):
    if request.content_type != 'application/json':
        raise PointError('Content-Type: application/json이 필요합니다.', 'unsupported_media_type', 415)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise PointError('올바른 JSON을 보내세요.', 'invalid_json')
    if not isinstance(data, dict):
        raise PointError('JSON 객체가 필요합니다.', 'invalid_json')
    return data


def spend_data(ledger):
    return {'request_uuid': str(ledger.request_uuid), 'amount': -ledger.delta, 'reason_code': ledger.reason_code,
            'balance_after': ledger.balance_after, 'created_at': ledger.created_at.isoformat()}


@endpoint('GET')
def balance(request):
    return JsonResponse({'balance': service.wallet_balance(request.user)})


@endpoint('GET')
def check(request):
    raw = request.GET.get('amount', '')
    amount = service.validate_amount(int(raw) if raw.isascii() and raw.isdigit() and len(raw) < 20 else None)
    current = service.wallet_balance(request.user)
    return JsonResponse({'available': current >= amount, 'balance': current, 'shortage': max(0, amount - current)})


@endpoint('GET')
def history(request):
    rows = PointLedger.objects.filter(profile__user=request.user)
    cursor = request.GET.get('cursor')
    if cursor:
        anchor = rows.filter(pk=service.parse_uuid4(cursor)).first()
        if anchor is None:
            raise PointError('포인트 내역을 다시 불러와 주세요.', 'invalid_cursor')
        rows = rows.filter(Q(created_at__lt=anchor.created_at) |
                           Q(created_at=anchor.created_at, ledger_uuid__lt=anchor.ledger_uuid))
    page = list(rows.order_by('-created_at', '-ledger_uuid')[:PAGE_SIZE + 1])
    items = [{'ledger_uuid': str(row.pk), 'amount': row.delta, 'balance_after': row.balance_after,
              'reason_code': row.reason_code, 'description': row.description or ('포인트 적립' if row.delta > 0 else '포인트 사용'),
              'created_at': row.created_at.isoformat()} for row in page[:PAGE_SIZE]]
    return JsonResponse({'items': items, 'next_cursor': str(page[PAGE_SIZE - 1].pk) if len(page) > PAGE_SIZE else None})


@endpoint('POST')
def spends(request):
    data = body(request)
    ledger, created = service.spend_points(request.user, data.get('amount'), reason_code=data.get('reason_code'),
                                           request_uuid=data.get('request_uuid'), description=data.get('description', ''))
    return JsonResponse(spend_data(ledger), status=201 if created else 200)


@endpoint('GET')
def spend_detail(request, request_uuid):
    ledger = PointLedger.objects.filter(profile__user=request.user, request_uuid=request_uuid, delta__lt=0).first()
    if ledger is None:
        raise PointError('차감 내역이 없습니다.', 'spend_not_found', 404)
    return JsonResponse(spend_data(ledger))
