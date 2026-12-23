"""Run with nginx and Daphne on Linux, without sudo, DB or production accounts."""
import base64
import contextlib
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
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
    def test_rolling_behind_gateway(self):
        # Two hosts. Three independent workers per host. Never start an extra pool.
        gateway, gateway_probe, one, two, probe1, probe2, *ports = free_ports(12)
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            root = Path(folder)
            (root / "fixture.py").write_text(APP)
            for port in ports:
                stack.enter_context(process(
                    sys.executable, "-m", "daphne", "-v", "0", "-b", "127.0.0.1",
                    "-p", str(port), "fixture:application", cwd=folder,
                    env=dict(os.environ, TEST_PORT=str(port))))
            for port in ports:
                deploy.wait(lambda: deploy.ready(port, "test", [port]), 15, "worker")

            def nginx(name, config):
                path = root / name
                path.mkdir()
                conf = path / "nginx.conf"
                deploy.atomic(conf, config)
                proc = stack.enter_context(process(
                    "nginx", "-p", str(path) + "/", "-c", str(conf),
                    "-e", "stderr", "-g", "daemon off;"))
                return proc, conf

            def node(index, lan, probe):
                pool = ports[index:index+3]

                def config(drain=False):
                    return deploy.render(pool, "127.0.0.1", lan, probe, drain=drain,
                                         peer=("127.0.0.1", two) if lan == one else None)

                proc, conf = nginx(str(lan), config())
                deploy.wait(lambda: deploy.ready(probe, "test", pool), 5, "startup")

                def change(drain):
                    deploy.atomic(conf, config(drain))
                    proc.send_signal(signal.SIGHUP)
                    mode = ("forward" if lan == one else "offline") if drain else "local"
                    deploy.wait(lambda: deploy.mode_is(probe, mode), 5, "mode")
                    deploy.wait(lambda: accepting(lan) == (mode != "offline"), 5, "listener")
                return change

            def accepting(port):
                with socket.socket() as sock:
                    return sock.connect_ex(("127.0.0.1", port)) == 0

            first = node(0, one, probe1)
            second = node(3, two, probe2)
            edge = deploy.render([one, two], "127.0.0.1", gateway, gateway_probe)
            for port in (one, two):
                edge = edge.replace(f":{port};", f":{port} max_fails=1 fail_timeout=1s;")
            nginx("gateway", edge)
            deploy.wait(lambda: accepting(gateway), 5, "gateway startup")

            def clients(pool):
                sockets = [connect(gateway, route) for route in ["campus", "movement"] * 6]
                for sock in sockets:
                    stack.callback(sock.close)
                results = [echo(sock) for sock in sockets]
                self.assertEqual(set(results), {str(p) + "x" for p in pool})
                return sockets, results

            current, replies = clients(ports)
            first(True)
            peer, expected = clients(ports[3:])
            self.assertEqual([echo(sock) for sock in current], replies)
            for sock in current:
                sock.close()
            first(False)
            for sock in peer:
                sock.close()
            time.sleep(0.25)
            peer, expected = clients(ports)
            second(True)
            restored, _ = clients(ports[:3])
            self.assertEqual([echo(sock) for sock in peer], expected)
            for sock in peer:
                sock.close()
            for sock in restored:
                sock.close()
            second(False)
            time.sleep(2.1)
            # nginx clears the failed peer counter after the first recovered session ends.
            for _ in range(4):
                with connect(gateway, "movement") as sock:
                    self.assertIn(echo(sock), {str(p) + "x" for p in ports})
                time.sleep(0.1)
            clients(ports)


if __name__ == "__main__":
    unittest.main()
