import json
from dataclasses import replace
from functools import wraps

from django.conf import settings
from django.db import DatabaseError
from django.http import HttpResponse, JsonResponse
from django.urls import path
from django.utils import timezone
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import live
from .domain import MESSAGES, Problem, fields, require, text
from .services import Tree


def failure(code, **extra):
    status, message = MESSAGES[code]
    return JsonResponse(dict(code=code, message=message, retryable=status == 503, **extra), status=status)


def endpoint(methods="GET", ops=False):
    def decorate(fn):
        @never_cache
        @require_http_methods(methods.split())
        @wraps(fn)
        def wrapped(request, **kwargs):
            received = getattr(request, 'event_received', None) or timezone.now()
            try:
                require(request.user.is_authenticated, "LOGIN_REQUIRED")
                require(request.user.is_active, "NOT_ELIGIBLE")
                # 05-1. 운영 권한은 매 요청의 로그인 계정에서만 판정한다.
                staff = request.user.is_staff
                if ops:
                    require(staff, "OPERATOR_REQUIRED")
                provider = getattr(settings, "WISH_TREE_GATEWAY", None)
                require(provider, "TEMPORARY_FAILURE")
                gateway = import_string(provider)()
                ctx = gateway.context(request, received)
                require(ctx.user == request.user.pk, "NOT_ELIGIBLE")
                ctx = replace(ctx, operator=staff)
                if not ops:
                    require(ctx.eligible or (staff and request.method == "GET"), "NOT_ELIGIBLE")
                data = {}
                if request.method in ("POST", "PUT"):
                    require(request.content_type == "application/json" and len(request.body) <= 32768)
                    try:
                        data = json.loads(request.body.decode())
                    except (ValueError, RecursionError):
                        raise Problem() from None
                    require(type(data) is dict)
                return fn(Tree(ctx, gateway, received), request, data, **kwargs)
            except Problem as exc:
                return failure(exc.code, **({"fields": {exc.field: MESSAGES[exc.code][1]}} if exc.field else {}))
            except (DatabaseError, TimeoutError, ConnectionError):
                return failure("TEMPORARY_FAILURE")
        return wrapped
    return decorate


def number(raw, maximum, error="INVALID_INPUT"):
    require(raw.isascii() and raw.isdigit() and len(raw) <= 10 and 1 <= int(raw) <= maximum, error)
    return int(raw)


@never_cache
@require_http_methods(["GET"])
def availability(request):
    provider = getattr(settings, "WISH_TREE_GATEWAY", None)
    if not provider:
        return JsonResponse({"enabled": False})
    try:
        available = getattr(import_string(provider)(), "available", None)
        return JsonResponse({"enabled": available is None or bool(available())})
    except (ImportError, Problem, DatabaseError, TimeoutError, ConnectionError):
        return JsonResponse({"enabled": False})


@endpoint()
def overview(tree, request, data):
    return JsonResponse(tree.overview())


@endpoint("GET POST")
def notes(tree, request, data):
    if request.method == "POST":
        result = tree.register(data)
        if result["status"] == "FAILED":
            code = result["result_code"]
            if code in MESSAGES:
                return failure(code, request_uuid=result["request_uuid"])
            return JsonResponse(with_message(result))
        return JsonResponse(result, status=202 if result["status"] == "PENDING" else 201)
    page = request.GET.get("page_no")
    return JsonResponse(tree.page(request.GET.get("topic_code"),
                                  None if page is None else number(page, 32767, "INVALID_PAGE")))


def with_message(result):
    if result["status"] == "FAILED":
        result["message"] = MESSAGES.get(result["result_code"], (None, "쪽지가 등록되지 않았어요."))[1]
    return result


@endpoint()
def result(tree, request, data, rid):
    return JsonResponse(with_message(tree.result(rid)))


@endpoint()
def unnotified(tree, request, data):
    results = tree.unnotified()
    for item in results["items"]:
        with_message(item)
    return JsonResponse(results)


@endpoint("POST")
def acknowledge(tree, request, data, rid):
    fields(data)
    tree.acknowledge(rid)
    return JsonResponse({"acknowledged": True})


@endpoint()
def note(tree, request, data, uid):
    return JsonResponse(tree.detail(uid))


@endpoint("PUT")
def heart(tree, request, data, uid):
    fields(data, "is_on", "action_seq")
    return JsonResponse(tree.heart(uid, **data))


@endpoint("POST")
def report(tree, request, data, uid):
    fields(data, "reason_text")
    return JsonResponse(tree.report(uid, text(data["reason_text"], "reason_text", 100, 400)), status=201)


@endpoint(ops=True)
def participation(tree, request, data):
    phase = request.GET.get("phase")
    require(set(request.GET) == {"phase"} and len(request.GET.getlist("phase")) == 1
            and phase in ("PRE_OPEN", "MAIN"))
    provider = getattr(tree.gateway, "participation_inputs", None)
    require(callable(provider), "TEMPORARY_FAILURE")
    inputs = provider(tree.ctx, phase)
    require(isinstance(inputs, dict) and set(inputs) == {
        "windows", "roles", "test_accounts", "excluded_notes", "student_total",
    }, "TEMPORARY_FAILURE")
    return JsonResponse(tree.participation(phase=phase, **inputs))


@endpoint(ops=True)
def cases(tree, request, data):
    return JsonResponse(tree.cases(request.GET.get("cursor"), number(request.GET.get("limit", "20"), 100),
                                   request.GET.get("tab", "pending")))


@endpoint(ops=True)
def changes(tree, request, data):
    require(set(request.GET) == {"since"} and len(request.GET.getlist("since")) == 1)
    parts = request.GET["since"].split(",")
    require(len(parts) == 2 and all(s.isascii() and s.isdecimal() and len(s) <= 18 for s in parts))
    live.wait_for_change(tree, [int(s) for s in parts])
    return HttpResponse(status=204)


@endpoint(ops=True)
def review(tree, request, data, uid):
    return JsonResponse(tree.review(uid))


@endpoint(ops=True)
def reported_body(tree, request, data, uid):
    return JsonResponse(tree.reported_body(uid))


@endpoint("POST", ops=True)
def moderate(tree, request, data, uid):
    fields(data, "action", "expected_version", optional=("report_ids",))
    return JsonResponse(tree.change(uid, data["action"], data["expected_version"], data.get("report_ids")))


urlpatterns = [
    path("", overview),
    path("availability/", availability),
    path("notes/", notes),
    path("requests/", unnotified),
    path("requests/<uuid:rid>/ack/", acknowledge),
    path("requests/<uuid:rid>/", result),
    path("notes/<uuid:uid>/", note),
    path("notes/<uuid:uid>/heart/", heart),
    path("notes/<uuid:uid>/reports/", report),
    path("ops/participation/", participation),
    path("ops/reports/", cases),
    path("ops/changes/", changes),
    path("ops/notes/<uuid:uid>/", review),
    path("ops/notes/<uuid:uid>/body/", reported_body),
    path("ops/notes/<uuid:uid>/actions/", moderate),
]
