"""Temporary admission policy shared by HTTP and Movement."""
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

MESSAGE = "게임과 이벤트는 정식 운영 시작 후 이용할 수 있습니다."
EVENT_PATHS = (
    "/api/christmas/", "/api/campus/lunch/", "/api/learning/",
    "/api/points/", "/learning/", "/content/",
)


def restricted(user):
    deadline = settings.CHRISTMAS_RESTRICT_UNTIL
    if deadline is None or timezone.now() >= deadline:
        return False
    return not (
        user.is_authenticated and user.is_active and (
            user.is_staff or user.is_superuser
            or user.get_username() in settings.CHRISTMAS_TEST_ACCOUNTS
        )
    )


class EventAdmissionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if (path.startswith(EVENT_PATHS) or path == "/api/campus/hideout-ticket/") and restricted(request.user):
            if path == "/api/christmas/wish-tree/availability/":
                response = JsonResponse({"enabled": False})
            elif path.startswith("/api/"):
                response = JsonResponse({"code": "EVENT_RESTRICTED", "message": MESSAGE}, status=403)
            else:
                response = HttpResponse(MESSAGE, status=403, content_type="text/plain; charset=utf-8")
            response["Cache-Control"] = "private, no-store"
            return response
        return self.get_response(request)
