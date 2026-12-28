"""Real end-to-end check: start the 5 services and run the integrated chain.

Usage (from CURisk root):
    py integration/scripts/e2e_check.py

Starts Agent 1 (:8101), Agent 2 (:8102), Member B (:8130), Member C (:8000,
ORCHESTRATOR_AGENT_MODE=external) and the integration gateway (:8200) with
temporary SQLite databases, then verifies:

1. POST gateway /api/integration/run for 星河智能股份有限公司 -> status ok,
   risk score + evidence confidence returned, Agent 6 impact + alerts succeed.
2. POST member C /api/orchestrator/tasks (external mode) -> entity_id
   ent_xinghe_001, first four plan steps ran via the gateway (via=external).

Exits 0 on success, 1 on failure.  Member B's SQLite path is hard-coded in its
own project (member_b/data/fraud_radar.db), so that file is touched as expected.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
ENTITY_ID = "ent_xinghe_001"
COMPANY_NAME = "星河智能股份有限公司"


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _tail(path: Path, lines: int = 25) -> str:
    if not path.exists():
        return "(no log)"
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="fraud_radar_e2e_"))
    logs = tmp / "logs"
    logs.mkdir()
    base_env = os.environ.copy()

    db_url = lambda name: f"sqlite:///{(tmp / name).as_posix()}"  # noqa: E731
    services = [
        ("agent1", 8101, ROOT / "agent1,2",
         [PY, "-m", "uvicorn", "member_a.api.agent1:app", "--port", "8101"],
         {"AGENT1_DATABASE_URL": db_url("agent1.db")}, "/health"),
        ("agent2", 8102, ROOT / "agent1,2",
         [PY, "-m", "uvicorn", "member_a.api.agent2:app", "--port", "8102"],
         {"AGENT2_DATABASE_URL": db_url("agent2.db")}, "/health"),
        ("member_b", 8130, ROOT / "agent 3,4",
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
    ]

    for name, port, *_rest in services:
        if not _free(port):
            print(f"port {port} ({name}) is already in use; stop the running service first")
            return 1

    procs: list[tuple[str, subprocess.Popen]] = []
    handles = []
    # Member B hard-codes its SQLite path; snapshot it so the run leaves B's own data as it was.
    b_db = ROOT / "agent 3,4" / "member_b" / "data" / "fraud_radar.db"
    b_db_existed = b_db.exists()
    b_db_backup = tmp / "member_b_backup.db"
    if b_db_existed:
        shutil.copy2(b_db, b_db_backup)

    def cleanup() -> None:
        for _name, proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for _name, proc in procs:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        for handle in handles:
            handle.close()
        if b_db_existed:
            shutil.copy2(b_db_backup, b_db)
        else:
            if b_db.exists():
                b_db.unlink()
            try:
                b_db.parent.rmdir()
            except OSError:
                pass

    try:
        for name, port, cwd, cmd, extra_env, _health in services:
            env = base_env.copy()
            env.update(extra_env)
            log = open(logs / f"{name}.log", "w", encoding="utf-8")
            handles.append(log)
            proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT)
            procs.append((name, proc))

        # wait for every service to become healthy
        deadline = time.monotonic() + float(os.getenv('E2E_WAIT', '90'))
        pending = {name: (port, health) for name, port, _c, _cmd, _e, health in services}
        last_health: dict = {}
        while pending:
            for name, (port, health) in list(pending.items()):
                try:
                    r = httpx.get(f"http://127.0.0.1:{port}{health}", timeout=5.0)
                    if name == "gateway" and os.getenv("E2E_DEBUG"):
                        print(f"[debug] gateway health {r.status_code} {r.text[:300]}")
                    if r.status_code == 200:
                        if name == "gateway":
                            upstreams = r.json().get("upstreams") or {}
                            if not (r.json().get("status") == "ok" and
                                    all(isinstance(v, dict) and v.get("ok") for v in upstreams.values())):
                                last_health.update(upstreams)
                                continue
                        pending.pop(name)
                except httpx.HTTPError as exc:
                    if name == "gateway" and os.getenv("E2E_DEBUG"):
                        print(f"[debug] gateway health error {type(exc).__name__}: {exc}")
            if not pending:
                break
            dead = [n for n, p in procs if p.poll() is not None]
            if dead:
                print(f"service process exited early: {dead}")
                for n in dead:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}")
                return 1
            if time.monotonic() > deadline:
                print(f"timed out waiting for services: {sorted(pending)}; last gateway upstreams: {last_health}")
                for n in pending:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}")
                return 1
            time.sleep(0.5)

        failures: list[str] = []

        def check_steps(steps: list[dict], key: str, expected: list[str], label: str) -> None:
            names = [s[key] for s in steps]
            if names != expected:
                failures.append(f"{label}: steps {names} != expected {expected}")
            for step in steps:
                status = step.get("status")
                if status != "success":
                    failures.append(f"{label}: step {step[key]} has status '{status}' (reason={step.get('reason') or step.get('summary', {}).get('error')})")

        # 1) C orchestrator external mode
        task_url = "http://127.0.0.1:8000/api/orchestrator/tasks"
        r2 = httpx.post(task_url, json={"goal": "Investigate corporate risk", "company_name": COMPANY_NAME}, timeout=180.0)
        task = r2.json() if r2.headers.get("content-type", "").startswith("application/json") else {"raw": r2.text}
        print("\n== C orchestrator task (external mode) ==")
        print(f"http={r2.status_code} entity_id={task.get('entity_id')} status={task.get('status')}")
        steps2 = task.get("steps") or []
        print("steps:", [(s["action"], s["status"], s["output_summary"].get("via")) for s in steps2])
        result = task.get("result") or {}
        result_assessment = result.get("assessment") or {}
        reviews = task.get("reviews") or []
        pending_reviews = [rv for rv in reviews if rv.get("status") == "pending"]
        print(f"result events={len(result.get('events') or [])} evidence={len(result.get('evidence') or [])} "
              f"risk_score={result_assessment.get('risk_score')} alerts={len(result.get('alerts') or [])} "
              f"pending_reviews={[rv.get('review_type') for rv in pending_reviews]}")
        if r2.status_code != 201:
            failures.append(f"orchestrator task http {r2.status_code}")
        if task.get("entity_id") != ENTITY_ID:
            failures.append(f"task entity_id {task.get('entity_id')} != {ENTITY_ID}")
        check_steps(steps2, "action", ["collect", "match", "detect", "verify", "assess", "alert"], "orchestrator")
        if not all(s["output_summary"].get("via") == "external" for s in steps2[:4]):
            failures.append("orchestrator first four steps are not marked via=external")
        if task.get("status") not in ("completed", "waiting_review"):
            failures.append(f"task status {task.get('status')}")
        if task.get("status") == "waiting_review" and not pending_reviews:
            failures.append("task is waiting_review but has no pending human review")
        if result_assessment.get("risk_score") is None:
            failures.append("task result assessment.risk_score is None")

        # 2) gateway full chain (first run creates, second run must be idempotent)
        run_url = "http://127.0.0.1:8200/api/integration/run"
        expected_run_steps = ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
        run_body = {}
        for attempt in (1, 2):
            r = httpx.post(run_url, json={"c_entity_id": ENTITY_ID, "company_name": COMPANY_NAME}, timeout=180.0)
            run_body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text}
            print(f"\n== gateway /api/integration/run (attempt {attempt}) ==")
            print(f"http={r.status_code} status={run_body.get('status')} documents={len(run_body.get('documents') or [])} "
                  f"events={len(run_body.get('events') or [])} evidence={len(run_body.get('evidence') or [])}")
            print("steps:", [(s["name"], s["status"]) for s in run_body.get("steps") or []])
            assessment = run_body.get("assessment") or {}
            confidence = assessment.get("evidence_confidence") or {}
            mr = run_body.get("manual_review") or {}
            print(f"risk_score={assessment.get('risk_score')} risk_level={assessment.get('risk_level')} "
                  f"evidence_confidence={confidence.get('confidence_score')} ({confidence.get('confidence_level')}) "
                  f"manual_review={mr.get('status')}/{mr.get('reason')}")
            print("errors:", run_body.get("errors"))
            if r.status_code != 200 or run_body.get("status") != "ok":
                failures.append(f"gateway run attempt {attempt} did not finish with status ok")
            check_steps(run_body.get("steps") or [], "name", expected_run_steps, f"gateway run attempt {attempt}")
            if assessment.get("risk_score") is None:
                failures.append(f"attempt {attempt}: assessment.risk_score is None")
            if not confidence:
                failures.append(f"attempt {attempt}: assessment.evidence_confidence missing")
            if not isinstance(mr, dict) or "status" not in mr:
                failures.append(f"attempt {attempt}: manual_review missing")
            if run_body.get("errors"):
                failures.append(f"attempt {attempt}: run errors: {run_body['errors']}")
            if attempt == 1:
                continue
            ingest = run_body.get("ingest") or {}
            if not ingest.get("events_skipped_existing") and not ingest.get("evidence_skipped_existing"):
                failures.append("second gateway run did not report any idempotently skipped event/evidence")

        if failures:
            print("\nFAILED:")
            for failure in failures:
                print(" -", failure)
            print("\nrun body:", json.dumps(run_body, ensure_ascii=False)[:2000])
            print("\ntask body:", json.dumps(task, ensure_ascii=False)[:2000])
            for name, _port, *_rest in services:
                print(f"--- {name}.log (tail) ---\n{_tail(logs / f'{name}.log', 15)}")
            return 1
        print("\nE2E OK")
        return 0
    finally:
        cleanup()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
