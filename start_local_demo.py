"""Start the integrated A→B→C demo locally (no Vite needed).

The package already contains the built frontend in ``Agent5,6/frontend/dist``;
this script starts the five backend services with temporary SQLite databases and
serves the built Integration Workspace from the C backend on port 8000.

Usage (from CURisk root):
    .venv\\Scripts\\python.exe start_local_demo.py

Open:
    http://127.0.0.1:8000/?integration=1

Press Ctrl+C to stop all child services.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
FRONTEND_DIST = ROOT / "Agent5,6" / "frontend" / "dist"
URL = "http://127.0.0.1:8000/?integration=1"
PY = sys.executable


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _tail(path: Path, lines: int = 20) -> str:
    if not path.exists():
        return "(no log)"
    return "\n".join(
        path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    )


def main() -> int:
    if not FRONTEND_DIST.is_dir():
        print(f"missing frontend build: {FRONTEND_DIST}", flush=True)
        return 1

    ports = [8101, 8102, 8130, 8000, 8200]
    busy = [p for p in ports if not _free(p)]
    if busy:
        print(f"ports already in use: {busy}; stop existing services first", flush=True)
        return 1

    tmp = Path(tempfile.mkdtemp(prefix="curisk_local_"))
    logs = tmp / "logs"
    logs.mkdir()
    base_env = os.environ.copy()

    member_b_dir = tmp / "member_b_project"
    shutil.copytree(
        ROOT / "agent 3,4",
        member_b_dir,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "data"),
    )

    db_url = lambda name: f"sqlite:///{(tmp / name).as_posix()}"  # noqa: E731
    services = [
        ("agent1", 8101, ROOT / "agent1,2",
         [PY, "-m", "uvicorn", "member_a.api.agent1:app", "--port", "8101"],
         {"AGENT1_DATABASE_URL": db_url("agent1.db")}, "/health"),
        ("agent2", 8102, ROOT / "agent1,2",
         [PY, "-m", "uvicorn", "member_a.api.agent2:app", "--port", "8102"],
         {"AGENT2_DATABASE_URL": db_url("agent2.db")}, "/health"),
        ("member_b", 8130, member_b_dir,
         [PY, "-m", "uvicorn", "member_b.api:app", "--port", "8130"],
         {"USE_MOCK_LLM": "true"}, "/health"),
        ("member_c", 8000, ROOT / "Agent5,6" / "backend",
         [PY, "-m", "uvicorn", "app.main:app", "--port", "8000"],
         {"DATABASE_URL": db_url("fraud_radar.db"), "USE_MOCK_APIS": "true",
          "USE_MOCK_LLM": "true", "ORCHESTRATOR_AGENT_MODE": "external",
          "INTEGRATION_GATEWAY_URL": "http://127.0.0.1:8200"}, "/api/health"),
        ("gateway", 8200, ROOT,
         [PY, "-m", "uvicorn", "integration.api:app", "--port", "8200"],
         {"INTEGRATION_STATE_DIR": str(tmp / "gateway_state")}, "/health"),
    ]

    procs: list[tuple[str, subprocess.Popen]] = []
    handles = []

    def shutdown() -> None:
        for _name, proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for _name, proc in procs:
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
        for handle in handles:
            handle.close()
        shutil.rmtree(tmp, ignore_errors=True)

    try:
        for name, _port, cwd, cmd, extra_env, _health in services:
            env = base_env.copy()
            env.update(extra_env)
            log = open(logs / f"{name}.log", "w", encoding="utf-8")
            handles.append(log)
            procs.append(
                (
                    name,
                    subprocess.Popen(
                        cmd,
                        cwd=str(cwd),
                        env=env,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    ),
                )
            )

        deadline = time.monotonic() + 120
        pending = {name: (port, health) for name, port, _c, _cmd, _e, health in services}
        while pending:
            for name, (port, health) in list(pending.items()):
                try:
                    r = httpx.get(f"http://127.0.0.1:{port}{health}", timeout=5.0)
                    if r.status_code == 200:
                        if name == "gateway":
                            body = r.json()
                            upstreams = body.get("upstreams") or {}
                            if not (
                                body.get("status") == "ok"
                                and all(
                                    isinstance(v, dict) and v.get("ok")
                                    for v in upstreams.values()
                                )
                            ):
                                continue
                        pending.pop(name)
                except httpx.HTTPError:
                    pass
            if not pending:
                break
            dead = [n for n, p in procs if p.poll() is not None]
            if dead:
                print(f"service process exited early: {dead}", flush=True)
                for n in dead:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}", flush=True)
                shutdown()
                return 1
            if time.monotonic() > deadline:
                print(f"timed out waiting for services: {sorted(pending)}", flush=True)
                for n in pending:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}", flush=True)
                shutdown()
                return 1
            time.sleep(0.5)

        print(f"READY {URL}", flush=True)
        print(f"state dir: {tmp}", flush=True)
        while True:
            dead = [n for n, p in procs if p.poll() is not None]
            if dead:
                print(f"service exited: {dead}", flush=True)
                for n in dead:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}", flush=True)
                break
            time.sleep(1.0)
        return 1
    except KeyboardInterrupt:
        print("stopping demo services…", flush=True)
        return 0
    finally:
        shutdown()


if __name__ == "__main__":
    sys.exit(main())
