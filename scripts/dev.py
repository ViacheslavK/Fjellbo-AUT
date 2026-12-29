"""Cross-platform one-command local dev runner for Fjellbo (`just dev`)."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    backend_dir = repo_root / "backend"
    frontend_dir = repo_root / "frontend"

    backend_port = os.environ.get("BACKEND_PORT", "8000")
    frontend_port = os.environ.get("FRONTEND_PORT", "5173")

    env = os.environ.copy()
    env.setdefault("DEBUG", "true")
    env["BACKEND_PORT"] = backend_port
    env["FRONTEND_PORT"] = frontend_port

    npm_cmd = shutil.which("npm") or "npm"

    backend_proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", f"127.0.0.1:{backend_port}"],
        cwd=backend_dir,
        env=env,
    )
    frontend_proc = subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=frontend_dir,
        env=env,
    )

    procs = [backend_proc, frontend_proc]

    def shutdown(*_args: object) -> None:
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        while True:
            for proc in procs:
                code = proc.poll()
                if code is not None:
                    shutdown()
                    return code
            backend_proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        return main_wait_loop(procs)
    except KeyboardInterrupt:
        shutdown()
        return 0


def main_wait_loop(procs: list[subprocess.Popen[bytes]]) -> int:
    try:
        while True:
            for proc in procs:
                code = proc.poll()
                if code is not None:
                    for other in procs:
                        if other.poll() is None:
                            other.terminate()
                    return code
            try:
                procs[0].wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                continue
    except KeyboardInterrupt:
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
