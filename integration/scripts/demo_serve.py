"""Start the full Integration demo stack for interactive use.

Usage (from CURisk root):
    py integration/scripts/demo_serve.py

Starts Agent 1 (:8101), Agent 2 (:8102), Member B (:8130), Member C (:8000,
ORCHESTRATOR_AGENT_MODE=external), the integration gateway (:8200) and the C
frontend Vite dev server (:5173), then prints READY and keeps running until
Ctrl+C.  All SQLite databases are temporary: Member A/C via env vars and
Member B by running a temp copy of its project directory, so member data on
disk is never touched.  Stop with Ctrl+C (or kill the process) to shut the
child services down.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "Agent5,6" / "frontend"
PY = sys.executable
URL = "http://127.0.0.1:5173/?integration=1"


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _tail(path: Path, lines: int = 15) -> str:
    if not path.exists():
        return "(no log)"
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="fraud_radar_demo_"))
    logs = tmp / "logs"
    logs.mkdir()
    base_env = os.environ.copy()

    ports = [8101, 8102, 8130, 8000, 8200, 5173]
    busy = [p for p in ports if not _free(p)]
    if busy:
        print(f"ports already in use: {busy}; stop the running services first", flush=True)
        return 1

    member_b_dir = tmp / "member_b_project"
    shutil.copytree(ROOT / "agent 3,4", member_b_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    node = shutil.which("node")
    vite_bin = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite_bin.exists():
        print("node or vite not found; run `npm install` in Agent5,6/frontend first", flush=True)
        return 1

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
         {"DATABASE_URL": db_url("fraud_radar.db"), "USE_MOCK_APIS": "true", "USE_MOCK_LLM": "true",
          "ORCHESTRATOR_AGENT_MODE": "external", "INTEGRATION_GATEWAY_URL": "http://127.0.0.1:8200"},
         "/api/health"),
        ("gateway", 8200, ROOT,
         [PY, "-m", "uvicorn", "integration.api:app", "--port", "8200"],
         {"INTEGRATION_STATE_DIR": str(tmp / "gateway_state")}, "/health"),
        ("vite", 5173, FRONTEND,
         [node, str(vite_bin), "--port", "5173", "--strictPort", "--host", "127.0.0.1"],
         {}, "/"),
    ]

    procs: list[tuple[str, subprocess.Popen]] = []
    handles = []

    def shutdown() -> None:
        for _name, proc in procs:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        for _name, proc in procs:
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
        for handle in handles:
            try:
                handle.close()
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)

    def _signal(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _signal)

    try:
        for name, _port, cwd, cmd, extra_env, _health in services:
            env = base_env.copy()
            env.update(extra_env)
            log = open(logs / f"{name}.log", "w", encoding="utf-8")
            handles.append(log)
            procs.append((name, subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT)))
        (tmp / "pids.json").write_text(
            json.dumps({"tmp": str(tmp), "pids": {n: p.pid for n, p in procs}}), encoding="utf-8"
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
                            if not (body.get("status") == "ok" and all(isinstance(v, dict) and v.get("ok") for v in upstreams.values())):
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
