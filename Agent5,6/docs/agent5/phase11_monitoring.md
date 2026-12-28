# Agent 5 / CURisk — Phase 11 Autonomous Corporate Monitoring & Alerting

Pipeline: **Monitor → Identify → Detect → Verify → Assess → Alert** (Agents 1 → 2 → 3 → 4 → 5 → 6).

## 1. Open-source migration / research
| Item | Value |
|---|---|
| Migrated | **feedparser 6.0.14** (BSD-2-Clause, github.com/kurtmckee/feedparser) — RSS/Atom parsing |
| Used in | `backend/app/services/monitoring/feeds.py` (`parse_feed_bytes`, `fetch_feed`) |
| Other | rule-based entity matching / event detection / evidence verification / alerts (custom, no LLM per step); httpx for fetching; existing SQLAlchemy + FastAPI |
| New backend tables | `monitor_targets`, `monitor_feeds`, `monitor_documents`, `monitor_runs`, `monitor_alert_rules`, `monitor_alerts` (`app/models/monitoring_entities.py`) |
| Agent 3/4 storage | reuse existing `corporate_risk_events` / `corporate_evidence` so Agent 5's `CorporateRiskService` works unchanged |
| New endpoints | `/api/monitor/*` (`app/api/routes/monitoring.py`), additive `main.py` include |

## 2. Implemented agents
- **Agent 1 — Information Monitoring**: 3 RSS feeds; fetch + normalize (title/content/url/published); incremental dedupe by content hash + document id; per-source status/error; partial failure isolated; manual run (`POST /targets/{id}/run`) + optional in-process scheduler (`/scheduler/start|stop`).
- **Agent 2 — Entity Intelligence**: name/alias match (title 0.92/0.85, content 0.78/0.72), keyword-only → `needs_review` 0.45, short/ambiguous name → `needs_review`; human confirmation via `PATCH /documents/{id}/match`; entity graph endpoint (`/targets/{id}/entity-graph`).
- **Agent 3 — Event Detection**: 20 rule-based event types → dimension (`severity.event_dimension`); clustering by same type + title similarity ≥0.75 (duplicate_report flag + shared cluster); `event_time` = reported (published_at) time documented as `event_time_source: published_at`.
- **Agent 4 — Evidence Verification**: cross-source corroboration; reprint detection (text similarity ≥0.8 across outlets is NOT independent); status: verified (≥2 independent sources) / partially_supported (1 reliable source) / pending / contradicted (denial words); source reliability map; provenance notes; writes `corporate_evidence`.
- **Agent 5 integration**: provisional dimension scores (verified 30 / partially_supported 15 / pending 5 / contradicted 0; no event → None, never 0) → existing `CorporateRiskService.assess` (unchanged engine, snapshot, report, confidence from real evidence).
- **Agent 6 — Impact & Alert**: default rules (`new_verified_event`, `score_increase ≥10`, `dimension_threshold ≥70`) + user-created rules; alerts created only from real run results; priority/impact/recommended actions; Alert Inbox statuses unread/read/pending/closed; dedup by title.

## 3. Real data sources (live)
- CNBC Business RSS — https://www.cnbc.com/id/100003114/device/rss/rss.html
- MarketWatch Top Stories RSS — https://feeds.content.dowjones.io/public/rss/mw_topstories
- PR Newswire — https://www.prnewswire.com/rss/news-releases-list.rss

## 4. Real end-to-end run (live)
Target `Applied Aerospace & Defense` (`mon-applied-aerospace-defense`, aliases AADX / Applied Aerospace, keyword IPO):
- Sources: CNBC 30 ok · MarketWatch 10 ok · PR Newswire 20 ok → 60 documents fetched.
- Agent 2: 1 matched (confidence 0.92, matched on "Applied Aerospace" in title).
- Agent 3: 1 event — `lawsuit` → Legal & Regulatory Risk.
- Agent 4: 1 evidence — `mon-evid-73b9ca6e1803048c`, PR Newswire, partially_supported, independent_sources [PR Newswire], reprint False.
- Agent 5: provisional legal_regulatory_risk = 15 → risk_score 15.0, risk_level PENDING_APPROVAL, completeness PARTIAL.
- Agent 6: custom rule "Any material dimension score (>=10)" → alert MEDIUM "High dimension score: Legal & Regulatory Risk (15/100)" → marked read. Re-run: 0 new docs / 0 new events (incremental).

Offline pipeline test (`tests/test_monitoring.py`): PR Newswire fails → status `partial`, CNBC + MarketWatch still processed → 2 docs, 2 events, 2 evidence verified, risk_score 60, alerts created.

## 5. Frontend
- Main Dashboard: all 6 agents COMPLETED + live runtime figures from `/api/monitor/status`; clicking an agent opens its module.
- New `MonitoringWorkspace` (`pages/monitoring/MonitoringWorkspace.tsx`) with 5 tabs: Monitoring Center · Entities · Event Intelligence · Evidence Verification · Alert Center.

## 6. Tests
- Backend full: **128 passed, 2 failed** (2 pre-existing transaction_fraud_v1 failures).
- `tests/test_monitoring.py`: 9 passed (feed parsing, entity matching, event detection, reprint, corroboration, provisional scores, pipeline end-to-end, alerts, human confirm, incremental rerun, status/scheduler).
- Frontend `npm run build`: ✅ (2531 modules).
- Frontend pure-logic tests: 8 passed.
- Playwright (Edge): main dashboard 6/6 completed + runtime; monitoring tabs render; real event/evidence/alert visible; console only favicon 404.
