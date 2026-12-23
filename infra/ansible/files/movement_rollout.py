"""Single-host transaction. The controller owns the order of the two hosts."""
import argparse
import fcntl
import ipaddress
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

ROOT = Path("/opt/christmas-movement")
CONF = ROOT / "nginx.conf"
PROXY = "christmas-motion-proxy.service"
LEGACY = "christmas-movement.service"
PORTS = (14201, 14202, 14203)
FORMER_PORTS = (14101, 14102, 14103)
PROBE = 14033


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def units(ports=PORTS):
    return [f"christmas-motion@{port}.service" for port in ports]


def render(ports, host, port=14031, probe=PROBE, *, drain=False, peer=None):
    template = Path(__file__).with_name("movement_nginx.conf").read_text()
    mode = "local"
    route = "motion"
    if drain and peer:
        # Keep the primary reachable by both ingress paths while it forwards to the backup.
        address, destination = peer
        route = f"{ipaddress.IPv4Address(address)}:{int(destination)}"
        mode = "forward"
    elif drain:
        mode = "offline"
        # HUP closes only the LAN listener. Existing WebSockets finish on old nginx workers.
        template = template.split("    # LAN listener")[0] + "}\n"
    workers = "\n        ".join(f"server 127.0.0.1:{p};" for p in ports)
    return (template.replace("@HOST@", str(ipaddress.IPv4Address(host)))
            .replace("@MODE@", mode).replace("@ROUTE@", route)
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


def verify(ports, sha, routed=True):
    for port in ports:
        wait(lambda: ready(port, sha, [port]), 35, f"{port} readiness failed")
    if routed:
        wait(lambda: ready(PROBE, sha, ports), 15, "proxy did not switch")


def idle(ports):
    return all(not run("ss", "-Hnt", "state", "established", "sport", "=", f":{p}")
               for p in ports)


def listening():
    return bool(run("ss", "-Hlt", "sport", "=", ":14031"))


def validate(config):
    test = ROOT / "candidate.conf"
    atomic(test, config)
    run("nginx", "-t", "-e", "stderr", "-p", str(ROOT) + "/", "-c", str(test))


def mode_is(port, expected):
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", "/_mode")
        response = conn.getresponse()
        return response.status == 200 and response.read().decode() == expected
    except (OSError, HTTPException):
        return False
    finally:
        conn.close()


def reload_proxy(config, mode):
    atomic(CONF, config)
    run("systemctl", "reload", PROXY)
    if "location = /_mode" in config:
        wait(lambda: mode_is(PROBE, mode), 10, "proxy mode did not change")
    wait(lambda: listening() == (mode != "offline"), 10, "listener did not change")


def stage(sha, archive):
    target = Path(tempfile.mkdtemp(dir=ROOT, prefix="release-"))
    try:
        with tarfile.open(archive) as tar:
            if any(not (m.isfile() or m.isdir()) for m in tar):
                raise ValueError("unexpected archive member")
            tar.extractall(target, filter="data")
        shutil.copyfile(ROOT / "movement_runtime.py", target / "movement_runtime.py")
        atomic(target / "REVISION", sha)
        target.chmod(0o755)
        return target
    except BaseException:
        shutil.rmtree(target)
        raise


def start(ports, directory, sha):
    for port in ports:
        link = ROOT / str(port)
        tmp = link.with_suffix(".new")
        tmp.unlink(missing_ok=True)
        tmp.symlink_to(directory)
        tmp.replace(link)
    run("systemctl", "enable", "--now", *units(ports))
    verify(ports, sha, routed=False)


def withdraw(host, ports, timeout, peer):
    config = render(ports, host, drain=True, peer=peer)
    validate(config)
    reload_proxy(config, "forward" if peer else "offline")
    # Forwarded sessions remain on the gateway. Only the retiring generation uses local workers.
    pid = run("systemctl", "show", "-p", "MainPID", "--value", PROXY)
    wait(lambda: "shutting down" not in run("ps", "--ppid", pid, "-o", "args=")
         and idle(ports), timeout, "connections still open; deployment deferred")


def rollout(host, sha, archive, timeout, recycle, peer=None):
    public = "# rolling\n" + render(PORTS, host)
    validate(public)
    before = CONF.read_text() if CONF.exists() else None
    old_ports = FORMER_PORTS if before and before.startswith("# blue\n") else PORTS
    if before:
        old_dir = (ROOT / str(old_ports[0])).resolve(strict=True)
        old_sha = (old_dir / "REVISION").read_text().strip()
        verify(old_ports, old_sha)
        if not listening() or ("location = /_mode" in before and not mode_is(PROBE, "local")):
            raise RuntimeError("node already withdrawn; inspect interrupted rollout")
        if before == public and old_sha == sha and not recycle:
            print("unchanged", sha, *PORTS)
            return
        other = FORMER_PORTS if old_ports == PORTS else PORTS
        if any(run("systemctl", "show", "-p", "ActiveState", "--value", unit)
               != "inactive" for unit in units(other)):
            raise RuntimeError("previous deployment still draining; inspect before migration")
    elif not idle([14031]):
        raise RuntimeError("legacy connections still active; retry when idle")

    target = stage(sha, archive)
    replacing = False
    try:
        if before:
            withdraw(host, old_ports, timeout, peer)
        replacing = True
        # This is the only stop/start point. No standby worker pool is launched.
        run("systemctl", "disable", "--now", *(units(old_ports) if before else [LEGACY]))
        start(PORTS, target, sha)
        if before:
            reload_proxy(public, "local")
        else:
            atomic(CONF, public)
            run("systemctl", "enable", "--now", PROXY)
            wait(listening, 10, "proxy startup failed")
        verify(PORTS, sha)
    except BaseException:
        if replacing:
            if listening() and mode_is(PROBE, "local"):
                withdraw(host, PORTS, timeout, peer)
            run("systemctl", "disable", "--now", *units())
            if before:
                start(old_ports, old_dir, old_sha)
            else:
                run("systemctl", "disable", "--now", PROXY)
                CONF.unlink(missing_ok=True)
                run("systemctl", "enable", "--now", LEGACY)
        if before:
            reload_proxy(before, "local")
            verify(old_ports, old_sha)
        shutil.rmtree(target)
        raise

    # The prior release is only a disk snapshot. No process serves it.
    if before:
        for path in ROOT.glob("release-*"):
            if path not in (target, old_dir) and path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
    print("active rolling", sha, *PORTS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("host", type=ipaddress.IPv4Address)
    parser.add_argument("sha")
    parser.add_argument("archive", type=Path)
    parser.add_argument("--drain", type=int, default=300)
    parser.add_argument("--forward-to", type=ipaddress.IPv4Address)
    parser.add_argument("--recycle", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.sha) or args.drain < 1:
        parser.error("invalid SHA or timeout")
    os.umask(0o022)
    with (ROOT / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rollout(args.host, args.sha, args.archive, args.drain, args.recycle,
                (args.forward_to, 14031) if args.forward_to else None)
