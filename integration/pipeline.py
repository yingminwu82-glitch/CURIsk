"""Integration pipeline: orchestrates member A -> B -> C over HTTP."""

from __future__ import annotations

import copy
import logging
import time
import uuid
from typing import Any, Callable

from .adapters import b_documents_from_a, b_payloads_to_c, provisional_dimension_scores
from .clients import GatewayClients, UpstreamError
from .config import DEFAULT_WEIGHTS, GatewaySettings, load_entity_map, resolve_entry
from .document_cache import DocumentCache

logger = logging.getLogger("integration.pipeline")

TERMINAL_RUN_STATUSES = {"success", "partial", "failed"}
RUN_STEP_NAMES = ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
# Linear dependency chain: each step consumes the previous step's output.
STEP_DEPENDS_ON: dict[str, str | None] = {
    "collect": None, "match": "collect", "detect": "match", "verify": "detect",
    "ingest": "verify", "assess": "ingest", "impact": "assess", "alert": "impact",
}
HIGH_PRIORITY_ALERTS = {"P1", "P2"}
DEFAULT_ENTITY_SCOPE = "_default"


def _new_step(name: str) -> dict:
    return {
        "name": name, "status": "pending", "duration_ms": 0.0,
        "input_count": 0, "output_count": 0,
        "summary": {}, "reason": None, "error": None,
    }


class _StepTracker:
    """Keeps the 8 pipeline steps and notifies an optional progress callback."""

    def __init__(self, on_step: Callable[[list[dict]], None] | None = None):
        self.items = [_new_step(name) for name in RUN_STEP_NAMES]
        self._by_name = {step["name"]: step for step in self.items}
        self._on_step = on_step
        self._started: dict[str, float] = {}

    def _emit(self) -> None:
        if self._on_step is not None:
            self._on_step(copy.deepcopy(self.items))

    def start(self, name: str, input_count: int = 0) -> None:
        step = self._by_name[name]
        step.update(status="running", input_count=input_count, output_count=0,
                    duration_ms=0.0, summary={}, reason=None, error=None)
        self._started[name] = time.perf_counter()
        self._emit()

    def finish(self, name: str, *, status: str = "success", output_count: int = 0,
               summary: dict | None = None, error: str | None = None,
               input_count: int | None = None) -> None:
        step = self._by_name[name]
        step["status"] = status
        step["duration_ms"] = round((time.perf_counter() - self._started.get(name, time.perf_counter())) * 1000, 2)
        if input_count is not None:
            step["input_count"] = input_count
        step["output_count"] = output_count
        step["summary"] = summary or {}
        step["error"] = error
        step["reason"] = f"{name} failed: {error}" if error else None
        self._emit()

    def skip_rest(self, failed_step: str, message: str) -> None:
        for step in self.items:
            if step["status"] == "pending":
                step["status"] = "skipped"
                step["reason"] = f"skipped because dependency '{failed_step}' failed: {message}"
        self._emit()


class IntegrationPipeline:
    def __init__(
        self,
        settings: GatewaySettings,
        clients: GatewayClients,
        cache: DocumentCache | None = None,
    ):
        self.settings = settings
        self.clients = clients
        self.cache = cache or DocumentCache(settings.state_dir / "documents.json")

    # --- entity resolution ---------------------------------------------------
    def _entry(self, c_entity_id: str | None, company_name: str | None) -> dict:
        entries = load_entity_map(self.settings.entity_map_path)
        entry = resolve_entry(entries, c_entity_id=c_entity_id, company_name=company_name)
        if entry is None:
            raise ValueError(f"unknown entity: c_entity_id={c_entity_id} company_name={company_name}")
        return entry

    # --- collect -------------------------------------------------------------
    def collect(
        self,
        c_entity_id: str,
        company_name: str | None = None,
        run_collection: bool = True,
    ) -> dict:
        entry = self._entry(c_entity_id, company_name)
        warnings: list[str] = []
        if run_collection:
            self._run_agent1_collection(entry, company_name, warnings)

        documents = self.clients.agent1_list_documents()
        sources = []
        for source in self.clients.agent1_list_sources():
            if source.get("enabled") is False:
                continue
            health = source.get("health_status")
            sources.append(
                {
                    "source": source.get("source_name") or source.get("source_id"),
                    "status": "error" if health == "failed" else "ok",
                    "items": int(source.get("last_document_count") or 0),
                }
            )
        return {
            "a_entity_id": entry["a_entity_id"],
            "documents": documents,
            "total": len(documents),
            "sources": sources,
            "warnings": warnings,
        }

    def _run_agent1_collection(self, entry: dict, company_name: str | None, warnings: list[str]) -> None:
        names = {n.strip().lower() for n in [company_name or entry.get("company_name") or "", *(entry.get("aliases") or [])] if n}
        target_ids: list[str] = []
        for target in self.clients.agent1_list_targets():
            target_names = {str(n).strip().lower() for n in (target.get("company_names") or [])}
            if target_names & names:
                target_ids = [target["target_id"]]
                break
        run = self.clients.agent1_create_run(target_ids)
        run_id = run.get("run_id")
        if not run_id:
            warnings.append("agent1 run response had no run_id")
            return
        status = run.get("status")
        deadline = time.monotonic() + self.settings.run_poll_timeout_seconds
        while status not in TERMINAL_RUN_STATUSES:
            if time.monotonic() >= deadline:
                warnings.append(f"agent1 run {run_id} did not finish before timeout (last status: {status})")
                return
            if self.settings.run_poll_interval_seconds > 0:
                time.sleep(self.settings.run_poll_interval_seconds)
            status = self.clients.agent1_get_run(run_id).get("status")
        if status in {"partial", "failed"}:
            warnings.append(f"agent1 run {run_id} finished with status {status}")

    # --- match ---------------------------------------------------------------
    def match(
        self,
        c_entity_id: str,
        company_name: str | None,
        documents: list[dict] | None = None,
        document_ids: list[str] | None = None,
    ) -> dict:
        """Match A documents to the target entity.

        ``documents`` are A ``MonitoringDocument`` JSON; ``document_ids`` are
        historical documents resolved from the gateway's A-document cache (used
        to re-match previously unmatched documents).
        """
        entry = self._entry(c_entity_id, company_name)
        a_entity_id = entry["a_entity_id"]
        warnings: list[str] = []
        new_documents = list(documents or [])
        backlog_documents: list[dict] = []
        if document_ids:
            found, missing = self.cache.get_a_documents(document_ids)
            backlog_documents = found
            if missing:
                warnings.append(f"documents not in cache: {', '.join(missing)}")
        if new_documents:
            self.cache.put_a_documents(new_documents)

        all_documents = new_documents + backlog_documents
        matches: list[dict] = []
        for document in all_documents:
            batch = self.clients.agent2_match(document, [a_entity_id])
            matches.extend(batch.get("results") or [])
        b_documents = b_documents_from_a(
            all_documents,
            matches,
            a_entity_id=a_entity_id,
            company_name=company_name or entry.get("company_name"),
            member_b_project_dir=self.settings.member_b_project_dir,
        )
        self.cache.put_b_documents(c_entity_id, b_documents)
        return {"a_entity_id": a_entity_id, "documents": b_documents, "matches": matches, "warnings": warnings}

    # --- detect --------------------------------------------------------------
    def detect(
        self,
        c_entity_id: str | None = None,
        documents: list[dict] | None = None,
        document_ids: list[str] | None = None,
        task_id: str | None = None,
    ) -> dict:
        scope = c_entity_id or DEFAULT_ENTITY_SCOPE
        warnings: list[str] = []
        if documents is not None:
            selected = list(documents)
            self.cache.put_b_documents(scope, selected)
        else:
            selected = []
            if document_ids:
                found, missing = self.cache.get_b_documents(scope, document_ids)
                selected = found
                if missing:
                    warnings.append(f"documents not in cache for entity {scope}: {', '.join(missing)}")
        response = self.clients.member_b_detect(selected, task_id)
        result = dict(response)
        result["warnings"] = warnings
        return result

    # --- verify --------------------------------------------------------------
    def verify(
        self,
        c_entity_id: str,
        events: list[dict],
        documents: list[dict] | None = None,
        task_id: str | None = None,
        company_name: str | None = None,
    ) -> dict:
        entry = self._entry(c_entity_id, company_name)
        a_entity_id = entry["a_entity_id"]
        pool = list(documents) if documents is not None else self.cache.all_b_documents(c_entity_id)
        results: list[dict] = []
        warnings: list[str] = []
        for event in events:
            wanted = set(event.get("document_ids") or [])
            related = [doc for doc in pool if doc.get("document_id") in wanted]
            if not related:
                warnings.append(
                    f"event {event.get('event_id')}: no related documents found; using all {len(pool)} documents"
                )
                related = list(pool)
            verification = self.clients.member_b_verify(event, related, task_id)
            payloads = b_payloads_to_c(
                event,
                verification,
                c_entity_id=c_entity_id,
                a_entity_id=a_entity_id,
                member_b_project_dir=self.settings.member_b_project_dir,
            )
            results.append(
                {
                    "event_id": event.get("event_id"),
                    "verification": verification,
                    "c_event": payloads["event"],
                    "c_evidence": payloads["evidence"],
                }
            )
        return {"a_entity_id": a_entity_id, "results": results, "warnings": warnings}

    # --- full chain ----------------------------------------------------------
    RUN_STEPS = RUN_STEP_NAMES

    def run(
        self,
        c_entity_id: str,
        company_name: str | None = None,
        run_collection: bool = True,
        weights: dict[str, float] | None = None,
        on_step: Callable[[list[dict]], None] | None = None,
    ) -> dict:
        task_id = "int-" + uuid.uuid4().hex[:10]
        steps = _StepTracker(on_step)
        errors: list[str] = []
        warnings: list[str] = []
        state: dict[str, Any] = {
            "documents": [], "matches": [], "events": [], "evidence": [], "evidence_items": [],
            "ingest": None, "assessment": None, "impact": None, "alerts": None, "manual_review": None,
        }

        def finish(status: str) -> dict:
            return {
                "task_id": task_id, "status": status, "entity_id": c_entity_id, "company_name": company_name,
                "documents": state["documents"], "matches": state["matches"], "events": state["events"],
                "evidence": state["evidence"], "evidence_items": state["evidence_items"],
                "ingest": state["ingest"], "assessment": state["assessment"], "impact": state["impact"],
                "alerts": state["alerts"], "manual_review": state["manual_review"],
                "steps": steps.items, "errors": errors, "warnings": warnings,
            }

        def fail(step_name: str, exc: Exception) -> dict:
            if isinstance(exc, (UpstreamError, ValueError)):
                message = str(exc)
            else:
                logger.exception("unexpected error in integration step %s", step_name)
                message = f"internal gateway error in step {step_name}"
            errors.append(message)
            steps.finish(step_name, status="failed", error=message)
            steps.skip_rest(step_name, message)
            return finish("failed" if step_name == "collect" else "partial")

        # 1) collect
        steps.start("collect")
        try:
            collected = self.collect(c_entity_id, company_name, run_collection)
        except (ValueError, UpstreamError) as exc:
            return fail("collect", exc)
        warnings.extend(collected.get("warnings") or [])
        state["documents"] = collected["documents"]
        steps.finish("collect", input_count=len(collected["sources"]), output_count=collected["total"],
                     summary={"sources": collected["sources"], "warnings": collected.get("warnings") or []})

        # 2) match
        steps.start("match", input_count=len(collected["documents"]))
        try:
            matched = self.match(c_entity_id, company_name, collected["documents"])
        except (ValueError, UpstreamError) as exc:
            return fail("match", exc)
        warnings.extend(matched.get("warnings") or [])
        state["matches"] = matched["matches"]
        state["documents"] = matched["documents"]
        steps.finish("match", output_count=len(matched["documents"]),
                     summary={"documents_matched": len(matched["documents"]), "matches": len(matched["matches"])})

        # 3) detect
        steps.start("detect", input_count=len(matched["documents"]))
        try:
            detected = self.detect(c_entity_id, documents=matched["documents"])
        except UpstreamError as exc:
            return fail("detect", exc)
        warnings.extend(detected.get("warnings") or [])
        events = detected.get("events") or []
        state["events"] = events
        steps.finish("detect", output_count=len(events), summary={
            "events_created": len(events),
            "review_items": len(detected.get("review_items") or []),
            "ignored_documents": len(detected.get("ignored_documents") or []),
        })

        # 4) verify
        steps.start("verify", input_count=len(events))
        try:
            verified = self.verify(c_entity_id, events, company_name=company_name)
        except (ValueError, UpstreamError) as exc:
            return fail("verify", exc)
        warnings.extend(verified.get("warnings") or [])
        results = verified["results"]
        c_events = [item["c_event"] for item in results]
        c_evidence = [ev for item in results for ev in item["c_evidence"]]
        evidence_items: list[dict] = []
        verification_by_event: dict[str, dict] = {}
        for item in results:
            verification = item.get("verification") or {}
            verification_by_event[item["event_id"]] = verification
            meta = {ev.get("evidence_id"): ev for ev in (verification.get("evidence") or [])}
            for c_ev in item["c_evidence"]:
                enriched = dict(c_ev)
                source_meta = meta.get(c_ev.get("evidence_id")) or {}
                enriched["source_name"] = source_meta.get("source")
                enriched["supports_event"] = source_meta.get("supports_event")
                evidence_items.append(enriched)
        state["evidence_items"] = evidence_items
        state["evidence"] = [ev["evidence_id"] for ev in c_evidence]
        state["events"] = [
            {
                **event,
                "verification_status": (verification_by_event.get(event.get("event_id")) or {}).get("verification_status", "pending"),
                "needs_human_review": (verification_by_event.get(event.get("event_id")) or {}).get("needs_human_review"),
                "review_reasons": (verification_by_event.get(event.get("event_id")) or {}).get("review_reasons") or [],
                "independent_sources": (verification_by_event.get(event.get("event_id")) or {}).get("independent_sources"),
            }
            for event in events
        ]
        steps.finish("verify", output_count=len(c_evidence), summary={
            "events": len(c_events), "evidence": len(c_evidence),
        })

        # 5) ingest
        steps.start("ingest", input_count=len(c_events) + len(c_evidence))
        try:
            events_response = self.clients.member_c_ingest_events(c_events)
            evidence_response = self.clients.member_c_ingest_evidence(c_evidence)
        except UpstreamError as exc:
            return fail("ingest", exc)
        ingested_events = (
            len(events_response.get("ingested") or [])
            if isinstance(events_response, dict) and isinstance(events_response.get("ingested"), list)
            else len(c_events)
        )
        ingested_evidence = (
            int(evidence_response.get("ingested") or 0)
            if isinstance(evidence_response, dict) else len(c_evidence)
        )
        state["ingest"] = {
            "events": len(c_events), "evidence": len(c_evidence),
            "events_ingested": ingested_events, "evidence_ingested": ingested_evidence,
            "events_skipped_existing": (events_response or {}).get("skipped_existing") if isinstance(events_response, dict) else None,
            "evidence_skipped_existing": (evidence_response or {}).get("skipped_existing") if isinstance(evidence_response, dict) else None,
            "events_response": events_response, "evidence_response": evidence_response,
        }
        steps.finish("ingest", output_count=ingested_events + ingested_evidence, summary={
            "events_ingested": ingested_events, "evidence_ingested": ingested_evidence,
            "events_skipped_existing": state["ingest"]["events_skipped_existing"],
            "evidence_skipped_existing": state["ingest"]["evidence_skipped_existing"],
        })

        # 6) assess
        steps.start("assess", input_count=len(c_events))
        try:
            status_by_event = {
                item["event_id"]: (item["verification"] or {}).get("verification_status", "pending")
                for item in results
            }
            dimension_scores = provisional_dimension_scores(c_events, status_by_event)
            assessment = self.clients.member_c_assess(
                c_entity_id, weights or DEFAULT_WEIGHTS, dimension_scores
            )
        except UpstreamError as exc:
            return fail("assess", exc)
        state["assessment"] = assessment
        confidence = assessment.get("evidence_confidence") if isinstance(assessment, dict) else None
        steps.finish("assess", output_count=1, summary={
            "risk_score": assessment.get("risk_score") if isinstance(assessment, dict) else None,
            "risk_level": assessment.get("risk_level") if isinstance(assessment, dict) else None,
            "evidence_confidence": (confidence or {}).get("confidence_score") if isinstance(confidence, dict) else None,
            "dimension_scores": dimension_scores,
        })

        # 7) impact
        steps.start("impact", input_count=1)
        try:
            impact = self.clients.member_c_create_impact(c_entity_id)
        except UpstreamError as exc:
            return fail("impact", exc)
        state["impact"] = impact
        steps.finish("impact", output_count=1, summary={
            "impact_id": impact.get("impact_id") if isinstance(impact, dict) else None,
            "overall_impact_level": impact.get("overall_impact_level") if isinstance(impact, dict) else None,
            "overall_confidence": impact.get("overall_confidence") if isinstance(impact, dict) else None,
        })

        # 8) alert
        steps.start("alert", input_count=1)
        try:
            alerts = self.clients.member_c_evaluate_alerts(c_entity_id)
        except UpstreamError as exc:
            return fail("alert", exc)
        state["alerts"] = alerts
        created = alerts.get("created") if isinstance(alerts, dict) else (alerts if isinstance(alerts, list) else [])
        created = created or []
        high = [a for a in created if isinstance(a, dict) and a.get("priority") in HIGH_PRIORITY_ALERTS]
        high_ids = [a.get("alert_id") for a in high]
        state["manual_review"] = {
            "required": bool(high),
            "status": "pending_human_review" if high else "not_required",
            "reason": (
                f"High-priority alert(s) {', '.join(str(i) for i in high_ids)} await human confirmation before case escalation"
                if high else None
            ),
            "alert_ids": high_ids,
            "source": "Agent 6 alert evaluation",
        }
        steps.finish("alert", output_count=len(created), summary={
            "alerts_created": len(created),
            "alerts_skipped_duplicates": alerts.get("skipped_duplicates") if isinstance(alerts, dict) else None,
            "manual_review_required": bool(high),
        })
        return finish("ok")
