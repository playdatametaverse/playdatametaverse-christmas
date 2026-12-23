"""Per-worker local probe. Only the two WebSocket routes cross the LAN proxy."""
import asyncio
import os
from pathlib import Path

from config.movement_asgi import application as movement
from django.conf import settings
from django.db import connection
from redis import Redis

identity = f"{Path('REVISION').read_text().strip()} {os.environ['MOVEMENT_PORT']}".encode()


def dependencies():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        with Redis.from_url(settings.CAMPUS_MOVEMENT_REDIS_URL, socket_connect_timeout=2,
                            socket_timeout=2) as client:
            return client.ping()
    finally:
        connection.close()


async def application(scope, receive, send):
    if scope["type"] != "http" or scope["path"] != "/_ready":
        return await movement(scope, receive, send)
    try:
        ready = await asyncio.wait_for(asyncio.to_thread(dependencies), 6)
    except Exception:
        ready = False
    await send({"type": "http.response.start", "status": 200 if ready else 503,
                "headers": [(b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": identity if ready else b"unavailable"})
