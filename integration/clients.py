"""HTTP clients for the three member services used by the integration gateway."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from .config import GatewaySettings

logger = logging.getLogger("integration.clients")


class UpstreamError(RuntimeError):
    """An upstream member service failed or was unreachable.

    ``http_status`` is the status the gateway should return to its caller
    (502 Bad Gateway, 504 Gateway Timeout).  The message is safe to show to
    clients; detailed upstream bodies are only written to the log.
    """

    def __init__(
        self,
        message: str,
        *,
        upstream: str,
        code: str = "upstream_error",
        http_status: int = 502,
        upstream_status: int | None = None,
    ):
        super().__init__(message)
        self.upstream = upstream
        self.code = code
        self.http_status = http_status
        self.upstream_status = upstream_status


class GatewayClients:
    def __init__(self, settings: GatewaySettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self._transport = transport
        self._client = httpx.Client(timeout=settings.timeout_seconds, transport=transport)

    # --- transport helpers ---------------------------------------------------
    def _request(
        self,
        method: str,
        url: str,
        *,
        upstream: str,
        json_body: Any = None,
    ) -> Any:
        try:
            response = self._client.request(method, url, json=json_body)
        except httpx.TimeoutException as exc:
            logger.warning("upstream %s timed out: %s %s (%s)", upstream, method, url, exc)
            raise UpstreamError(
                f"upstream {upstream} timed out", upstream=upstream,
                code="upstream_timeout", http_status=504,
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("upstream %s unreachable: %s %s (%s)", upstream, method, url, exc)
            raise UpstreamError(
                f"upstream {upstream} is unreachable", upstream=upstream,
                code="upstream_unreachable", http_status=502,
            ) from exc
        if response.status_code >= 400:
            logger.warning(
                "upstream %s returned HTTP %s for %s %s: %s",
                upstream, response.status_code, method, url, response.text[:1000],
            )
            raise UpstreamError(
                f"upstream {upstream} returned HTTP {response.status_code}",
                upstream=upstream, code="upstream_http_error",
                http_status=502, upstream_status=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            logger.warning(
                "upstream %s returned a non-JSON response for %s %s: %s",
                upstream, method, url, response.text[:500],
            )
            raise UpstreamError(
                f"upstream {upstream} returned an invalid (non-JSON) response",
                upstream=upstream, code="upstream_invalid_response", http_status=502,
            ) from exc

    def _agent_envelope(self, method: str, url: str, *, upstream: str, json_body: Any = None) -> Any:
        payload = self._request(method, url, upstream=upstream, json_body=json_body)
        if not isinstance(payload, dict) or "data" not in payload:
            logger.warning("upstream %s unexpected envelope from %s: %s", upstream, url, str(payload)[:300])
            raise UpstreamError(
                f"upstream {upstream} returned an unexpected response shape",
                upstream=upstream, code="upstream_invalid_response", http_status=502,
            )
        data = payload.get("data")
        if payload.get("status") == "failed" or (data is None and payload.get("errors")):
            logger.warning("upstream %s business failure from %s: %s", upstream, url, payload.get("errors"))
            raise UpstreamError(
                f"upstream {upstream} reported a failed response",
                upstream=upstream, code="upstream_business_error", http_status=502,
            )
        return data

    def _expect(self, payload: Any, *, upstream: str, what: str, check) -> Any:
        if not check(payload):
            logger.warning("upstream %s invalid %s payload: %s", upstream, what, str(payload)[:300])
            raise UpstreamError(
                f"upstream {upstream} returned an unexpected response shape ({what})",
                upstream=upstream, code="upstream_invalid_response", http_status=502,
            )
        return payload

    # --- Agent 1 (member A) --------------------------------------------------
    def agent1_list_documents(self, limit: int = 500) -> list[dict]:
        data = self._agent_envelope(
            "GET", f"{self.settings.agent1_url}/api/v1/documents?limit={limit}", upstream="agent1"
        )
        self._expect(data, upstream="agent1", what="documents",
                     check=lambda d: isinstance(d, dict) and isinstance(d.get("items"), list))
        return list(data["items"])

    def agent1_list_sources(self) -> list[dict]:
        data = self._agent_envelope("GET", f"{self.settings.agent1_url}/api/v1/sources", upstream="agent1")
        self._expect(data, upstream="agent1", what="sources", check=lambda d: isinstance(d, list))
        return list(data)

    def agent1_list_targets(self) -> list[dict]:
        data = self._agent_envelope(
            "GET", f"{self.settings.agent1_url}/api/v1/monitoring/targets", upstream="agent1"
        )
        self._expect(data, upstream="agent1", what="targets", check=lambda d: isinstance(d, list))
        return list(data)

    def agent1_create_run(self, target_ids: list[str], mode: str = "incremental") -> dict:
        data = self._agent_envelope(
            "POST",
            f"{self.settings.agent1_url}/api/v1/monitoring/runs",
            upstream="agent1",
            json_body={"target_ids": list(target_ids), "source_ids": [], "mode": mode},
        )
        self._expect(data, upstream="agent1", what="run", check=lambda d: isinstance(d, dict))
        return data

    def agent1_get_run(self, run_id: str) -> dict:
        data = self._agent_envelope(
            "GET", f"{self.settings.agent1_url}/api/v1/monitoring/runs/{run_id}", upstream="agent1"
        )
        self._expect(data, upstream="agent1", what="run", check=lambda d: isinstance(d, dict))
        return data

    # --- Agent 2 (member A) --------------------------------------------------
    def agent2_match(self, document: dict, target_entity_ids: list[str]) -> dict:
        data = self._agent_envelope(
            "POST",
            f"{self.settings.agent2_url}/api/v1/entities/match",
            upstream="agent2",
            json_body={"document": document, "target_entity_ids": list(target_entity_ids)},
        )
        self._expect(data, upstream="agent2", what="match",
                     check=lambda d: isinstance(d, dict) and isinstance(d.get("results"), list))
        return data

    # --- Member B ------------------------------------------------------------
    def member_b_detect(self, documents: list[dict], task_id: str | None = None) -> dict:
        body: dict[str, Any] = {"documents": list(documents)}
        if task_id:
            body["task_id"] = task_id
        payload = self._request(
            "POST", f"{self.settings.member_b_url}/events/detect", upstream="member_b", json_body=body
        )
        self._expect(payload, upstream="member_b", what="detection",
                     check=lambda d: isinstance(d, dict) and isinstance(d.get("events"), list))
        return payload

    def member_b_verify(self, event: dict, documents: list[dict], task_id: str | None = None) -> dict:
        body: dict[str, Any] = {"event": event, "documents": list(documents)}
        if task_id:
            body["task_id"] = task_id
        payload = self._request(
            "POST", f"{self.settings.member_b_url}/evidence/verify", upstream="member_b", json_body=body
        )
        result = payload.get("result") if isinstance(payload, dict) else None
        if not isinstance(result, dict):
            logger.warning("member_b returned no verification result: %s", str(payload)[:300])
            raise UpstreamError(
                "upstream member_b returned an unexpected response shape (verification result)",
                upstream="member_b", code="upstream_invalid_response", http_status=502,
            )
        return result

    # --- Member C ------------------------------------------------------------
    def member_c_ingest_events(self, events: list[dict]) -> dict:
        return self._request(
            "POST",
            f"{self.settings.member_c_url}/api/corporate/events",
            upstream="member_c",
            json_body=list(events),
        )

    def member_c_ingest_evidence(self, evidence: list[dict]) -> dict:
        return self._request(
            "POST",
            f"{self.settings.member_c_url}/api/corporate/evidence",
            upstream="member_c",
            json_body=list(evidence),
        )

    def member_c_assess(self, entity_id: str, weights: dict, dimension_scores: dict) -> dict:
        return self._request(
            "POST",
            f"{self.settings.member_c_url}/api/corporate/entities/{entity_id}/assess",
            upstream="member_c",
            json_body={"weights": weights, "dimension_scores": dimension_scores},
        )

    def member_c_create_impact(self, entity_id: str) -> dict:
        return self._request(
            "POST",
            f"{self.settings.member_c_url}/api/agent6/entities/{entity_id}/impact-assessments",
            upstream="member_c",
            json_body={},
        )

    def member_c_evaluate_alerts(self, entity_id: str) -> dict:
        return self._request(
            "POST",
            f"{self.settings.member_c_url}/api/agent6/entities/{entity_id}/alerts/evaluate",
            upstream="member_c",
            json_body={},
        )

    # --- health probe --------------------------------------------------------
    def probe(self, url: str) -> dict:
        """Probe one upstream health URL. Never raises; returns an independent status."""
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.settings.health_timeout_seconds, transport=self._transport) as client:
                response = client.get(url)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            ok = response.status_code < 400
            return {
                "ok": ok,
                "status": "ok" if ok else "unhealthy",
                "http_status": response.status_code,
                "latency_ms": latency_ms,
            }
        except httpx.TimeoutException:
            return {"ok": False, "status": "timeout", "http_status": None,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
        except httpx.HTTPError:
            return {"ok": False, "status": "unreachable", "http_status": None,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
