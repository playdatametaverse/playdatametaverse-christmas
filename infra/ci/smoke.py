"""Run against disposable CI services only. Never use a deployed account."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:9001"


@contextmanager
def server(folder, port, app):
    if app:
        cmd = ["-m", "daphne", "-b", "127.0.0.1", "-p", str(port), app]
    else:
        cmd = ["manage.py", "runserver", f"127.0.0.1:{port}", "--noreload"]
    proc = subprocess.Popen([sys.executable, *cmd], cwd=ROOT / folder)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(f"server on {port} exited")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError(port)
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def signup():
    from django.test import Client
    user = "ci" + secrets.token_hex(5)
    password = secrets.token_urlsafe(20)
    client = Client(HTTP_HOST="127.0.0.1")
    response = client.post("/accounts/signup/", dict(
        username=user, password1=password, password2=password, cohort="skn-36"))
    assert response.status_code == 302 and response.url == "/accounts/setup/"
    setup = client.post("/accounts/setup/", {"nickname": user, "avatar": "male-2"})
    assert setup.status_code == 302 and setup.url == "/"
    return client.cookies["campus_sessionid"].OutputString().split(";", 1)[0]


def receive(ws, predicate):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        packet = json.loads(ws.recv(timeout=max(0.1, deadline - time.monotonic())))
        if predicate(packet):
            return packet
    raise TimeoutError("expected WebSocket event not received")


def realtime(stack):
    import django
    from redis import Redis
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    django.setup()
    with Redis.from_url(os.environ["CAMPUS_REDIS_URL"]) as redis:
        assert redis.ping()
    a, b = signup(), signup()
    for port in (9011, 9012):
        stack.enter_context(server("backend", port, "config.movement_asgi:application"))
    url = "ws://127.0.0.1:9011/ws/movement/"
    try:
        with connect(url, origin=ORIGIN, proxy=None):
            raise AssertionError("anonymous WebSocket accepted")
    except InvalidStatus as error:
        assert error.response.status_code == 403
    first = stack.enter_context(connect(url, origin=ORIGIN, additional_headers={"Cookie": a}, proxy=None))
    receive(first, lambda p: p["type"] == "welcome")
    other = stack.enter_context(connect("ws://127.0.0.1:9012/ws/campus/", origin=ORIGIN,
                                        additional_headers={"Cookie": b}, proxy=None))
    welcome = receive(other, lambda p: p["type"] == "welcome")
    player = welcome["selfId"]
    initial = next(p for p in welcome["players"] if p["id"] == player)
    receive(first, lambda p: p["type"] == "join" and p["player"]["id"] == player)
    other.send(json.dumps({"type": "input", "keys": ["d"]}))
    receive(first, lambda p: p["type"] == "moves" and any(
        item["id"] == player and (item["x"], item["y"]) != (initial["x"], initial["y"])
        for item in p["players"]))
    print("Anonymous rejection, two authenticated workers and remote movement passed")


def browser(stack):
    from playwright.sync_api import sync_playwright
    stack.enter_context(server("backend", 9003, "config.asgi:application"))
    stack.enter_context(server("frontend", 9001, None))
    playwright = stack.enter_context(sync_playwright())
    chromium = playwright.chromium.launch()
    stack.callback(chromium.close)
    page = chromium.new_page()
    page.set_default_timeout(15000)
    user = "ci" + secrets.token_hex(5)
    password = secrets.token_urlsafe(20)
    page.goto(ORIGIN + "/accounts/signup/")
    page.fill('[name="username"]', user)
    page.fill('[name="password1"]', password)
    page.fill('[name="password2"]', password)
    page.select_option('[name="cohort"]', "skn-36")
    page.click(".auth-submit")
    page.wait_for_url(ORIGIN + "/accounts/setup/")
    page.click(".setup-logout button")
    page.wait_for_url(ORIGIN + "/accounts/login/**")
    page.fill("#id_username", user)
    page.fill("#id_password", password)
    page.click(".login-submit")
    page.wait_for_url(ORIGIN + "/accounts/setup/")
    page.fill('[name="nickname"]', user)
    page.locator(".avatar-option").first.click()
    page.click(".auth-submit")
    page.wait_for_url(ORIGIN + "/")
    page.locator("#mapCanvas").wait_for(state="visible")
    page.wait_for_function("typeof window.CampusPresence?.create === 'function'")
    print("Signup, logout, login, character creation and campus entry passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["realtime", "browser"])
    args = parser.parse_args()
    if os.getenv("CI_EPHEMERAL_DB") != "1":
        parser.error("requires an isolated CI database")
    with ExitStack() as stack:
        (realtime if args.scenario == "realtime" else browser)(stack)
