"""Single-host transaction. The controller owns the order of the two hosts."""
import argparse
import fcntl
import ipaddress
import os
import re
import shutil
import subprocess
import tarfile
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

ROOT = Path("/opt/christmas-movement")
CONF = ROOT / "nginx.conf"
PROXY = "christmas-motion-proxy.service"
LEGACY = "christmas-movement.service"
PORTS = {"blue": (14101, 14102, 14103), "green": (14201, 14202, 14203)}
PROBE = 14033


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def units(color):
    return [f"christmas-motion@{port}.service" for port in PORTS[color]]


def render(ports, host, port=14031, probe=PROBE):
    template = Path(__file__).with_name("movement_nginx.conf").read_text()
    workers = "\n        ".join(f"server 127.0.0.1:{p};" for p in ports)
    return (template.replace("@HOST@", str(ipaddress.IPv4Address(host)))
            .replace("@WORKERS@", workers).replace("@PORT@", str(port))
            .replace("@PROBE@", str(probe)))


def atomic(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.chmod(0o644)
    tmp.replace(path)


def ready(port, sha, expected):
    conn = HTTPConnection("127.0.0.1", port, timeout=7)
    try:
        conn.request("GET", "/_ready")
        response = conn.getresponse()
        return response.status == 200 and response.read() in [
            f"{sha} {p}".encode() for p in expected]
    except (OSError, HTTPException):
        return False
    finally:
        conn.close()


def wait(check, timeout, message):
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() >= deadline:
            raise TimeoutError(message)
        time.sleep(0.5)


def verify(color, sha, routed=True):
    ports = PORTS[color]
    for port in ports:
        wait(lambda: ready(port, sha, [port]), 35, f"{port} readiness failed")
    if routed:
        wait(lambda: ready(PROBE, sha, ports), 15, "proxy did not switch")


def idle(ports):
    return all(not run("ss", "-Hnt", "state", "established", "sport", "=", f":{p}")
               for p in ports)


def drained(color):
    # A retiring nginx worker may still be completing a handshake.
    pid = run("systemctl", "show", "-p", "MainPID", "--value", PROXY)
    children = run("ps", "--ppid", pid, "-o", "args=")
    return "shutting down" not in children and idle(PORTS[color])


def retire(color, timeout):
    wait(lambda: drained(color), timeout, "drain pending, leaving both pools running")
    run("systemctl", "disable", "--now", *units(color))


def revision(color):
    return (ROOT / color / "REVISION").read_text().strip()


def prepare(color, sha, archive):
    target = ROOT / color
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(mode=0o755)
    with tarfile.open(archive) as tar:
        if any(not (m.isfile() or m.isdir()) for m in tar):
            raise ValueError("unexpected archive member")
        tar.extractall(target, filter="data")
    shutil.copyfile(ROOT / "movement_runtime.py", target / "movement_runtime.py")
    atomic(target / "REVISION", sha)
    for port in PORTS[color]:
        link = ROOT / str(port)
        if not link.exists():
            link.symlink_to(target)
    run("systemctl", "start", *units(color))
    verify(color, sha, routed=False)


def rollout(host, sha, archive, timeout, recycle):
    old = None
    previous = None
    if CONF.exists():
        previous = CONF.read_text()
        old = previous.splitlines()[0].removeprefix("# ")
        verify(old, revision(old))
    new = "green" if old == "blue" else "blue"
    if old:
        retire(new, timeout)
        if revision(old) == sha and not recycle:
            print("unchanged", old, sha)
            return

    candidate = "# " + new + "\n" + render(PORTS[new], host)
    test = ROOT / "candidate.conf"
    atomic(test, candidate)
    # Validate in a separate prefix so root does not create the proxy's temp dirs.
    run("nginx", "-t", "-e", "stderr", "-p", str(ROOT) + "/", "-c", str(test))
    switched = False
    try:
        prepare(new, sha, archive)
        if not old and not idle([14031]):
            raise RuntimeError("legacy connections still active, retry when idle")
        run("systemctl", "enable", *units(new))
        if not old:
            run("systemctl", "disable", "--now", LEGACY)
        test.replace(CONF)
        switched = True
        if old:
            run("systemctl", "reload", PROXY)
        else:
            run("systemctl", "enable", "--now", PROXY)
        verify(new, sha)
    except BaseException:
        if old and switched:
            atomic(CONF, previous)
            run("systemctl", "reload", PROXY)
            verify(old, revision(old))
            retire(new, timeout)
        else:
            if not old:
                if switched:
                    run("systemctl", "disable", "--now", PROXY)
                    CONF.unlink()
                run("systemctl", "enable", "--now", LEGACY)
            run("systemctl", "disable", "--now", *units(new))
        raise
    if old:
        retire(old, timeout)
    verify(new, sha)
    print("active", new, sha, *PORTS[new])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("host", type=ipaddress.IPv4Address)
    parser.add_argument("sha")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--drain", type=int, default=300)
    parser.add_argument("--recycle", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.sha) or args.drain < 1:
        parser.error("invalid SHA or timeout")
    os.umask(0o022)
    with (ROOT / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rollout(args.host, args.sha, args.archive, args.drain, args.recycle)
