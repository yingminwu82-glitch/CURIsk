"""Browser verification of the Integration Workspace (real services + headless Chrome).

Usage (from CURisk root):
    py integration/scripts/ui_verify.py

Starts Agent 1 (:8101), Agent 2 (:8102), Member B (:8130), Member C (:8000,
external orchestrator mode), the integration gateway (:8200) and the Vite dev
server (:5173) with temporary SQLite databases (Member B's hard-coded SQLite is
snapshotted and restored), then drives the UI with Playwright + local Chrome:

1. open /?integration=1 -> 星河智能股份有限公司 preselected, mode badges external
2. click "run" -> 8/8 steps success, KPI cards populated (Agent 5 score, risk
   level, evidence confidence + LIMITED, Agent 6 impact, alerts)
3. start Orchestrator task (external) -> task waits for human review, pending
   reviews are listed
4. English/Chinese toggle
5. repeat run -> ingest reports idempotently skipped existing event/evidence
6. failure flow: stop Member B, run again -> detect failed, later steps skipped
   with reasons, no stack trace leaked

Screenshots are written to a temp directory printed at the end (override with
UI_SHOTS_DIR).  Exits 0 only when every UI check passes.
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
FRONTEND = ROOT / "Agent5,6" / "frontend"
PY = sys.executable
ENTITY_ID = "ent_xinghe_001"
COMPANY_NAME = "星河智能股份有限公司"
STEP_NAMES = ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]

CHROME_CANDIDATES = [
    os.getenv("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _tail(path: Path, lines: int = 20) -> str:
    if not path.exists():
        return "(no log)"
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def _chrome() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="integration_ui_"))
    logs = tmp / "logs"
    logs.mkdir()
    shots = Path(os.getenv("UI_SHOTS_DIR") or (tmp / "shots"))
    shots.mkdir(parents=True, exist_ok=True)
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
    node = shutil.which("node")
    vite_bin = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite_bin.exists():
        print("node or vite not found; run `npm install` in Agent5,6/frontend first")
        return 1

    for name, port, *_rest in services:
        if not _free(port):
            print(f"port {port} ({name}) is already in use; stop the running service first")
            return 1
    if not _free(5173):
        print("port 5173 (vite) is already in use; stop the running frontend first")
        return 1

    procs: list[tuple[str, subprocess.Popen]] = []
    handles = []
    b_db = ROOT / "agent 3,4" / "member_b" / "data" / "fraud_radar.db"
    b_db_existed = b_db.exists()
    b_db_backup = tmp / "member_b_backup.db"
    if b_db_existed:
        shutil.copy2(b_db, b_db_backup)

    def stop(name: str) -> None:
        for proc_name, proc in procs:
            if proc_name == name and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()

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
        for name, _port, cwd, cmd, extra_env, _health in services:
            env = base_env.copy()
            env.update(extra_env)
            log = open(logs / f"{name}.log", "w", encoding="utf-8")
            handles.append(log)
            procs.append((name, subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT)))

        vite_env = base_env.copy()
        vite_log = open(logs / "vite.log", "w", encoding="utf-8")
        handles.append(vite_log)
        procs.append((
            "vite",
            subprocess.Popen(
                [node, str(vite_bin), "--port", "5173", "--strictPort", "--host", "127.0.0.1"],
                cwd=str(FRONTEND), env=vite_env, stdout=vite_log, stderr=subprocess.STDOUT,
            ),
        ))

        deadline = time.monotonic() + float(os.getenv("UI_WAIT", "120"))
        pending = {name: (port, health) for name, port, _c, _cmd, _e, health in services}
        pending["vite"] = (5173, "/")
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
                print(f"service process exited early: {dead}")
                for n in dead:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}")
                return 1
            if time.monotonic() > deadline:
                print(f"timed out waiting for services: {sorted(pending)}")
                for n in pending:
                    print(f"--- {n}.log ---\n{_tail(logs / f'{n}.log')}")
                return 1
            time.sleep(0.5)

        return run_browser(dbg := {"shots": shots, "tmp": tmp, "logs": logs}, stop)
    finally:
        cleanup()
        shutil.rmtree(tmp, ignore_errors=True)


def run_browser(ctx: dict, stop) -> int:
    from playwright.sync_api import Page, sync_playwright

    shots: Path = ctx["shots"]
    failures: list[str] = []
    page_errors: list[str] = []

    def check(condition: bool, message: str) -> None:
        if condition:
            print(f"  ok   {message}")
        else:
            print(f"  FAIL {message}")
            failures.append(message)

    def snap(page: Page, name: str) -> None:
        page.screenshot(path=str(shots / name), full_page=True)

    def text_of(page: Page, testid: str) -> str:
        return page.locator(f'[data-testid="{testid}"]').inner_text().strip()

    def wait_step_status(page: Page, step: str, status: str, timeout: int = 150_000) -> None:
        page.wait_for_function(
            "([s, st]) => document.querySelector(`[data-testid='iw-step-${s}']`)?.getAttribute('data-status') === st",
            arg=[step, status], timeout=timeout,
        )

    def run_pipeline(page: Page, expected_status: str, timeout: int = 180_000) -> None:
        page.locator('[data-testid="iw-run-btn"]').click()
        page.wait_for_function(
            "() => document.querySelector('[data-testid=iw-run-btn]')?.disabled === true",
            timeout=15_000,
        )
        page.wait_for_function(
            """(expected) => {
                const el = document.querySelector('[data-testid="iw-run-status"]');
                const btn = document.querySelector('[data-testid="iw-run-btn"]');
                if (!el || !btn) return false;
                const txt = el.innerText.trim();
                const done = expected.some(x => txt.includes(x));
                return done && !btn.disabled;
            }""",
            arg=expected_status, timeout=timeout,
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=_chrome(), headless=True)
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, locale="zh-CN")
        page = context.new_page()
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.set_default_timeout(20_000)

        print("\n== 1. open Integration Workspace ==")
        page.goto("http://127.0.0.1:5173/?integration=1", wait_until="domcontentloaded")
        page.wait_for_selector('[data-testid="iw-company-input"]')
        page.wait_for_function(
            "() => (document.querySelector('[data-testid=iw-company-input]')?.value || '').includes('星河')",
            timeout=20_000,
        )
        page.wait_for_function(
            "() => (document.querySelector('[data-testid=iw-ci-mode]')?.innerText || '').includes('external')"
            " && (document.querySelector('[data-testid=iw-gateway-mode]')?.innerText || '').includes('external')"
            " && !(document.querySelector('[data-testid=iw-gateway-mode]')?.innerText || '').includes('degraded')",
            timeout=20_000,
        )
        check(COMPANY_NAME in page.locator('[data-testid="iw-company-input"]').input_value(), f"company preselected: {COMPANY_NAME}")
        check("external" in text_of(page, "iw-ci-mode"), f"orchestrator mode badge shows external ({text_of(page, 'iw-ci-mode')})")
        check("external" in text_of(page, "iw-gateway-mode"), f"pipeline mode badge shows external ({text_of(page, 'iw-gateway-mode')})")
        snap(page, "01_idle.png")

        print("\n== 2. one-click run (orchestrator external + gateway pipeline) ==")
        run_pipeline(page, ["成功", "Succeeded"])
        status_text = text_of(page, "iw-run-status")
        check(any(x in status_text for x in ["成功", "Succeeded"]), f"run status success ({status_text})")
        for name in STEP_NAMES:
            st = page.locator(f'[data-testid="iw-step-{name}"]').get_attribute("data-status")
            check(st == "success", f"step {name} status success (got {st})")
        risk_score = text_of(page, "iw-risk-score")
        risk_level = text_of(page, "iw-risk-level")
        confidence = text_of(page, "iw-evidence-confidence")
        conf_level = text_of(page, "iw-confidence-level")
        impact_level = text_of(page, "iw-impact-level")
        alert_count = text_of(page, "iw-alert-count")
        check(risk_score not in ("", "—"), f"Agent 5 risk score shown ({risk_score})")
        check(risk_level not in ("", "—"), f"risk level shown ({risk_level})")
        check(confidence not in ("", "—"), f"evidence confidence score shown ({confidence})")
        check("LIMITED" in conf_level, f"evidence confidence level shows LIMITED explicitly ({conf_level})")
        check(impact_level not in ("", "—"), f"Agent 6 impact level shown ({impact_level})")
        check(alert_count.isdigit(), f"alert count shown ({alert_count})")
        page.locator('[data-testid="iw-step-verify"]').click()
        page.wait_for_selector('[data-testid="iw-step-detail"]')
        detail = text_of(page, "iw-step-detail")
        check("events" in detail and "evidence" in detail, "step click expands details (verify step)")
        snap(page, "02_gateway_run.png")

        print("\n== 3. manual review state (orchestrator task paused) ==")
        check(page.locator('[data-testid="iw-orch-error"]').count() == 0, "no orchestrator error banner")
        orch_text = text_of(page, "iw-orch-task-status")
        check(("等待人工复核" in orch_text or "waiting" in orch_text), f"orchestrator task waiting for human review ({orch_text})")
        review_items = page.locator('[data-testid="iw-review-item"]').count()
        check(review_items >= 1, f"pending review items listed ({review_items})")
        check(page.locator('[data-testid="iw-manual-review"] .iw-review-banner.pending').count() == 1,
              "manual review banner shows waiting state")
        kpi_text = text_of(page, "iw-manual-review-kpi")
        check("等待人工复核" in kpi_text, f"KPI manual review shows pending human review ({kpi_text})")
        check(page.locator('[data-testid="iw-open-reviews"]').is_visible(), "review center entry button visible")
        review_text = page.locator('[data-testid="iw-manual-review"]').inner_text()
        check("高" in review_text or "High" in review_text or "HIGH" in review_text, "waiting reason/type shown in manual review panel")
        snap(page, "03_manual_review.png")

        print("\n== 4. language toggle ==")
        page.locator('[data-testid="iw-lang-toggle"]').click()
        page.wait_for_function("() => (document.querySelector('.iw-title b')?.innerText || '') === 'Integration Workspace'")
        check(page.locator(".iw-title b").inner_text() == "Integration Workspace", "English UI title shown")
        check("Collect" in text_of(page, "iw-step-collect"), "step names translated to English")
        snap(page, "04_english.png")
        page.locator('[data-testid="iw-lang-toggle"]').click()
        page.wait_for_function("() => (document.querySelector('.iw-title b')?.innerText || '') === '统一集成工作台'")
        check(page.locator(".iw-title b").inner_text() == "统一集成工作台", "Chinese UI title restored")

        print("\n== 5. idempotent repeat run ==")
        score_before = risk_score
        run_pipeline(page, ["成功", "Succeeded"])
        score_after = text_of(page, "iw-risk-score")
        check(score_after == score_before, f"repeat run deterministic risk score ({score_before} -> {score_after})")
        page.locator('[data-testid="iw-step-ingest"]').click()
        page.wait_for_selector('[data-testid="iw-step-detail"] pre')
        ingest_summary = json.loads(page.locator('[data-testid="iw-step-detail"] pre').inner_text())
        skipped_events = ingest_summary.get("events_skipped_existing") or []
        skipped_evidence = ingest_summary.get("evidence_skipped_existing") or []
        check(bool(skipped_events) or bool(skipped_evidence),
              f"repeat run skipped existing rows in ingest (events={len(skipped_events)}, evidence={len(skipped_evidence)})")
        check(ingest_summary.get("events_ingested") == 0 and ingest_summary.get("evidence_ingested") == 0
              or bool(skipped_events) or bool(skipped_evidence),
              f"retry did not duplicate ingestion ({ingest_summary})")
        hist_rows = page.locator('[data-testid="iw-history-row"]').count()
        check(hist_rows >= 2, f"run history lists runs ({hist_rows})")
        snap(page, "05_repeat_run_idempotent.png")

        print("\n== 6. failure flow (stop Member B) ==")
        stop("member_b")
        for _ in range(40):
            if _free(8130):
                break
            time.sleep(0.25)
        run_pipeline(page, ["部分成功", "失败", "Partially succeeded", "Failed"], timeout=180_000)
        st = text_of(page, "iw-run-status")
        check(any(x in st for x in ["部分成功", "失败", "Partially succeeded", "Failed"]), f"run reports failure/partial ({st})")
        detect_status = page.locator('[data-testid="iw-step-detect"]').get_attribute("data-status")
        verify_status = page.locator('[data-testid="iw-step-verify"]').get_attribute("data-status")
        check(detect_status == "failed", f"detect step failed (got {detect_status})")
        check(verify_status == "skipped", f"downstream verify step skipped (got {verify_status})")
        check(page.locator('[data-testid="iw-step-verify"]').inner_text().find("skipped because") >= 0
              or "跳过" in page.locator('[data-testid="iw-step-verify"]').inner_text(),
              "skipped step shows skip reason")
        page.locator('[data-testid="iw-step-detect"]').click()
        page.wait_for_selector('[data-testid="iw-step-detail"]')
        fail_detail = text_of(page, "iw-step-detail")
        check("失败原因" in fail_detail, "failed step detail shows failure reason")
        body_text = page.locator("body").inner_text()
        check("Traceback" not in body_text and "File \"" not in body_text, "no stack trace leaked to UI")
        snap(page, "06_error_flow.png")

        browser.close()

    if page_errors:
        failures.extend([f"page error: {e}" for e in page_errors])
    print(f"\nScreenshots: {shots}")
    if failures:
        print("\nUI VERIFY FAILED:")
        for f in failures:
            print(" -", f)
        return 1
    print("\nUI VERIFY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
