"""Short-lived login proof for the local Christmas mini-game; no game DB tables."""
import base64
import hashlib
import hmac
import json
import os
import time
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from accounts.models import get_nickname
from christmas.access import MESSAGE, restricted
from django.conf import settings

@require_GET
@never_cache
def ticket(request):
    if not request.user.is_authenticated:
        return JsonResponse({'message': '먼저 캠퍼스에 로그인해 주세요.'}, status=401)
    if restricted(request.user):
        return JsonResponse({'code': 'EVENT_RESTRICTED', 'message': MESSAGE}, status=403)
    deadline = settings.CHRISTMAS_RESTRICT_UNTIL
    secret = os.environ.get('HIDEOUT_SHARED_SECRET')
    if not secret:
        return JsonResponse({'message': '숨바꼭질 통합 실행 설정을 확인해 주세요.'}, status=503)
    payload = base64.urlsafe_b64encode(json.dumps({'kind': 'ticket', 'sub': str(request.user.pk),
        'name': get_nickname(request.user), 'exp': int(time.time()) + 120,
        'eventUntil': int(deadline.timestamp() * 1000) if deadline else None}, ensure_ascii=False,
        separators=(',', ':')).encode()).rstrip(b'=').decode()
    signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()).rstrip(b'=').decode()
    return JsonResponse({'ticket': payload + '.' + signature})
