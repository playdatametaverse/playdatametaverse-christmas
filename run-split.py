"""Run frontend and backend together in one terminal; Ctrl+C stops both."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend-port", type=int, default=14029)
    parser.add_argument("--backend-port", type=int, default=14030)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--migrate", action="store_true", help="Explicitly apply reviewed database migrations")
    parser.add_argument("--tutorial", choices=("integration",))
    parser.add_argument("--check-tutorial", action="store_true", help="Check tutorial wiring without starting servers")
    options = parser.parse_args()
    if options.check_tutorial and not options.tutorial:
        parser.error("--check-tutorial requires --tutorial")
    if options.tutorial and options.migrate:
        parser.error("Run reviewed migrations separately from the tutorial launcher")
    if options.tutorial:
        options.bind = "127.0.0.1"
    ports = (options.frontend_port, options.backend_port)
    if len(set(ports)) != 2 or any(not 1 <= port <= 65535 for port in ports):
        parser.error("Choose different ports between 1 and 65535; the two service ports must differ")
    for port in (() if options.check_tutorial else ports):
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1" if options.tutorial else "0.0.0.0", port))
            except OSError:
                parser.exit(1, f"Port {port} is already in use. Use the running server or stop it before restarting.\n")
    root = Path(__file__).resolve().parent
    if not options.tutorial:
        subprocess.run(["node", "frontend/tools/build-christmas-map.cjs"], cwd=root, check=True)
    from dotenv import load_dotenv
    load_dotenv(root / ".env", override=False)
    env = os.environ.copy()
    if (root / "db.sqlite3").is_file():
        env.setdefault("CAMPUS_DATA_DIR", str(root))
    env["BACKEND_URL"] = f"http://127.0.0.1:{options.backend_port}"
    # Keep HTTP/session and movement transport on the same backend.
    env["MOVEMENT_BACKEND_URL"] = env["BACKEND_URL"]
    if options.tutorial:
        env.update(CHRISTMAS_TUTORIAL_MODE=options.tutorial,
                   DJANGO_SETTINGS_MODULE="config.settings", PYTHONUTF8="1")
        check = subprocess.run([sys.executable, "-m", "campus.tutorial_launch"], cwd=root / "backend", env=env)
        if check.returncode or options.check_tutorial:
            return check.returncode
    if options.migrate:
        subprocess.run([sys.executable, "manage.py", "migrate", "--noinput"],
                       cwd=root / "backend", env=env, check=True)
    # Fail before starting partial services if the existing database is offline.
    subprocess.run([sys.executable, "manage.py", "shell", "-c",
                    "from django.db import connection; connection.ensure_connection(); print('Database ready')"],
                   cwd=root / "backend", env=env, check=True)
    processes = []
    try:
        if options.tutorial or env.get("SNOW_ARENA_EVENT_UUID", "").strip():
            processes.append(subprocess.Popen([sys.executable, "manage.py", "reconcile_event", "--watch"],
                cwd=root / "backend", env=env))
        processes.append(subprocess.Popen([sys.executable, "run-campus.py", "--port",
            str(options.backend_port), "--bind", "127.0.0.1", "--noreload"],
            cwd=root / "backend", env=env))
        processes.append(subprocess.Popen([sys.executable, "manage.py", "runserver",
            f"{options.bind}:{options.frontend_port}", "--noreload"],
            cwd=root / "frontend", env=env))
        print(f"Campus: http://127.0.0.1:{options.frontend_port}/", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(.2)
        return next((process.returncode for process in processes if process.returncode), 0)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                if os.name == "nt":
                    # Windows venv launchers own a second Python process.
                    # Stop the complete child tree so old ports do not remain open.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
