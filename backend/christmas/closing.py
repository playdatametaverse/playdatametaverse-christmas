"""Operating windows use half-open [start, end) intervals in server time."""
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from christmas.models import OpenWindow, PendingResult


def schedule(at):
    event = settings.SNOW_ARENA_EVENT_UUID
    if not event:
        return None
    rows = list(OpenWindow.objects.filter(event_id=event).order_by('starts_at')
                .values_list('starts_at', 'ends_at', 'is_final'))
    if not rows:
        return None
    for start, end, final in rows:
        if at < start:
            return {'open': False, 'next': start, 'final': False}
        if at < end:
            return {'open': True, 'starts': start, 'ends': end, 'final': final}
        if final:
            return {'open': False, 'final': True}
    return {'open': False, 'final': False}


def socket_deadline():
    window = schedule(timezone.now())
    if window is None:
        return None
    return window['ends'].timestamp() if window['open'] else 0


class WindowMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.event_received = timezone.now()
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        path = request.path_info
        if not hasattr(request,"user") or not request.user.is_authenticated:
            return
        if path in ('/', '/learning/'):
            request.event_window = schedule(request.event_received)
            if request.event_window and not request.event_window['open']:
                return redirect('event-exit')
        elif request.method == 'POST' and (
            path in ('/api/learning/sessions/', '/api/learning/content-open/') or
            path.endswith('/answers/') and path.startswith('/api/learning/') or
            path.startswith('/api/christmas/wish-tree/') and not path.startswith(
                ('/api/christmas/wish-tree/ops/', '/api/christmas/wish-tree/requests/'))
        ):
            window = schedule(request.event_received)
            if window and not window['open']:
                return JsonResponse({'code':'WINDOW_CLOSED', 'error':'event_closed',
                                     'message':'운영 시간이 끝났어요.'}, status=409)
            request.event_window = window


def pending_rows(user=None):
    query = PendingResult.objects.filter(event_id=settings.SNOW_ARENA_EVENT_UUID)
    return query.filter(user=user) if user is not None else query


@never_cache
@require_GET
def results(request):
    if not request.user.is_authenticated:
        return JsonResponse({}, status=401)
    ops = request.GET.get('scope') == 'all'
    if ops and not request.user.is_staff:
        return JsonResponse({}, status=403)
    rows = pending_rows(None if ops else request.user)
    if not ops:
        rows = rows.filter(notified_at=None)
        current = schedule(timezone.now())
        if current and current['open']:
            rows = rows.filter(wait_started_at__lt=current['starts'])
    if request.GET.get('status'):
        rows = rows.filter(status=request.GET['status'])
    fields = ['pending_uuid','request_kind','status','result_code','wait_started_at','resolved_at']
    if ops:
        fields += ['user_id','request_uuid','order_id','note_id','learning_session_id','play_id']
    try:
        offset = min(1000000, max(0, int(request.GET.get('offset', 0))))
    except ValueError:
        return JsonResponse({}, status=400)
    return JsonResponse({'results':list(rows.order_by('-wait_started_at','pk').values(*fields)[offset:offset+50])})


@require_POST
def acknowledge(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({}, status=401)
    pending_rows(request.user).filter(pk=pk, notified_at=None).exclude(status='PENDING').update(notified_at=timezone.now())
    return JsonResponse({'ok': True})


@never_cache
@require_GET
def exit_page(request):
    from config.presentation import presentation_response
    window = schedule(timezone.now()) or {}
    return presentation_response(request, 'event-exit.html', {
        'final': window.get('final'), 'next_open': timezone.localtime(window['next']).strftime('%m월 %d일 %H:%M') if window.get('next') else None,
        'pending': request.GET.get('pending') == '1' or (
            request.user.is_authenticated and pending_rows(request.user).filter(status='PENDING').exists()),
    })
