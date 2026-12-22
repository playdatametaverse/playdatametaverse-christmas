"""One server-selected tutorial backend for both map rendering and movement."""
from django.conf import settings

from . import tutorial_integration


def enabled():
    return settings.CHRISTMAS_TUTORIAL_MODE != "off"


def backend():
    if enabled():
        return tutorial_integration
    raise RuntimeError("Tutorial is disabled")


def view_config():
    if not enabled():
        return None
    return {"mode": settings.CHRISTMAS_TUTORIAL_MODE, **backend().assets()}
