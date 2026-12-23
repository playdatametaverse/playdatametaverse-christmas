"""Run with nginx and Daphne on Linux, without sudo, DB or production accounts."""
import base64
import contextlib
import os
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "files"))
import movement_rollout as deploy


@contextlib.contextmanager
def process(*command, **kwargs):
    worker = subprocess.Popen(command, **kwargs)
    try:
        yield worker
    finally:
        worker.terminate()
        worker.wait(timeout=10)


def free_ports(count):
    with contextlib.ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


def connect(port, route):
    sock = socket.create_connection(("127.0.0.1", port), 3)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((f"GET /ws/{route}/ HTTP/1.1\r\nHost: localhost\r\n"
                  "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
    reply = b""
    while not reply.endswith(b"\r\n\r\n"):
        byte = sock.recv(1)
        if not byte or len(reply) > 4096:
            raise RuntimeError("incomplete response")
        reply += byte
    if not reply.startswith(b"HTTP/1.1 101 "):
        sock.close()
        raise RuntimeError(reply[:48])
    return sock


def echo(sock):
    mask = os.urandom(4)
    sock.sendall(b"\x81\x81" + mask + bytes([mask[0] ^ ord("x")]))
    header = sock.recv(2, socket.MSG_WAITALL)
    if len(header) != 2 or header[0] != 129 or header[1] > 125:
        raise RuntimeError("WebSocket disconnected")
    return sock.recv(header[1], socket.MSG_WAITALL).decode()


APP = """
import os
port = os.environ['TEST_PORT']
async def application(scope, receive, send):
    if scope['type'] == 'http':
        await send({'type':'http.response.start','status':200})
        await send({'type':'http.response.body','body':('test '+port).encode()})
        return
    await receive()
    await send({'type':'websocket.accept'})
    while True:
        event = await receive()
        if event['type'] == 'websocket.disconnect':
            return
        await send({'type':'websocket.send','text':port+event['text']})
"""


class Handoff(unittest.TestCase):
    def test_connections_survive_reload_and_rollback(self):
        gateway, probe, *ports = free_ports(8)
        blue, green = ports[:3], ports[3:]
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            path = Path(folder)
            (path / "fixture.py").write_text(APP)
            for port in ports:
                stack.enter_context(process(
                    sys.executable, "-m", "daphne", "-v", "0", "-b", "127.0.0.1",
                    "-p", str(port), "fixture:application", cwd=folder,
                    env=dict(os.environ, TEST_PORT=str(port))))
            for port in ports:
                deploy.wait(lambda: deploy.ready(port, "test", [port]), 15, "echo worker")
            config = path / "nginx.conf"

            def write(pool):
                deploy.atomic(config, deploy.render(pool, "127.0.0.1", gateway, probe))

            def check(pool):
                deploy.wait(lambda: deploy.ready(probe, "test", pool), 5, "switch")

            def clients(pool):
                conns = [stack.enter_context(connect(gateway, route))
                         for route in ["campus", "movement"] * 6]
                replies = [echo(sock) for sock in conns]
                self.assertEqual(set(replies), {str(p) + "x" for p in pool})
                return conns, replies

            write(blue)
            proxy = stack.enter_context(process(
                "nginx", "-p", folder + "/", "-c", str(config),
                "-e", "stderr", "-g", "daemon off;"))
            check(blue)
            first, a = clients(blue)
            write(green)
            proxy.send_signal(signal.SIGHUP)
            check(green)
            second, b = clients(green)
            self.assertEqual([echo(s) for s in first], a)
            write(blue)
            proxy.send_signal(signal.SIGHUP)
            check(blue)
            clients(blue)
            self.assertEqual([echo(s) for s in first + second], a + b)


if __name__ == "__main__":
    unittest.main()
