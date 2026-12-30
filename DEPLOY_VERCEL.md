# CURisk on Vercel

> Current tutorial demo case: **ABC Trading Limited**. The A/B/C seed snapshots and the Vercel
> entrypoints are aligned to the six-agent ABC dataset. The previous 星河 seeds are kept in
> `seed_backup_xinghe/`. Redeploying this tree updates the public demo to ABC.

CURisk is deployed as **one Vercel project** with **four Vercel Services**. Users open a single public URL — the Orchestra / system dashboard — and every Agent page and API is reached from there on the same origin.

- **Public entry (production):** `https://curisk.vercel.app`
- **Project:** `yingminwu82-glitchs-projects/curisk` (linked to `yingminwu82-glitch/CURIsk`, production branch `main`)
- **Repository:** `https://github.com/yingminwu82-glitch/CURIsk` (branch `main`)

Pushing to `main` triggers a production deployment through the GitHub integration. You can also deploy from the CLI:

```bash
vercel          # preview deployment
vercel --prod   # production deployment
```

## Services overview

| Service | Root | Entrypoint | Public routes | Bindings |
|---------|------|------------|---------------|----------|
| `system` | `Agent5,6/` | `index:app` | `/` and everything not listed below | → `integration` |
| `member_a` | `agent1,2/` | `vercel_app:app` | `/agent1/*`, `/agent2/*` | — |
| `member_b` | `agent 3,4/` | `vercel_app:app` | `/member-b/*` (API + `/member-b/dashboard`) | — |
| `integration` | `.` | `integration_vercel:app` | `/gateway/*` | → `member_a`, `member_b` |

### Routing

Top-level `rewrites` in the root `vercel.json` select the service; the service receives the original path:

| URL path | Service | Contents |
|----------|---------|----------|
| `/` | `system` | Orchestra / Main Dashboard React app (built by `npm --prefix frontend ci && npm --prefix frontend run build`) |
| `/api/*` | `system` | Agent 5 / Agent 6 / Orchestrator / monitoring APIs |
| `/agent12.html?agent=1#timeline` | `system` (static) | Agent 1 dashboard (same-origin bundle calling `/agent1` APIs) |
| `/agent12.html?agent=2#matching` | `system` (static) | Agent 2 dashboard (same-origin bundle calling `/agent2` APIs) |
| `/agent1/*`, `/agent2/*` | `member_a` | Agent 1 and Agent 2 APIs |
| `/member-b/*` | `member_b` | Agent 3 and Agent 4 APIs and dashboard (`/member-b/dashboard`) |
| `/gateway/*` | `integration` | Integration Gateway and end-to-end pipeline endpoints |

The main dashboard opens Agents 1–4 in an iframe (Agent 1/2 → `/agent12.html?...`, Agent 3/4 → `/member-b/dashboard?view=agentN`). Agents 5 and 6 render inside the main React app. The Orchestrator workspace opens Agents 1–6 from its execution trace.

### Service bindings

- `system` → `integration` (`CURISK_GATEWAY_SERVICE_URL`): the Orchestrator's external mode calls the gateway privately.
- `integration` → `member_a` (`CURISK_MEMBER_A_SERVICE_URL`) and `member_b` (`CURISK_MEMBER_B_SERVICE_URL`): the gateway calls Agent 1–4 privately.

Vercel rejects **circular** service bindings, so the gateway cannot bind back to `system`. Instead `integration/config.py` calls the system service over HTTP using the public production domain (`VERCEL_PROJECT_PRODUCTION_URL`, e.g. `https://curisk.vercel.app`) on production, and `VERCEL_URL` on previews. Per-deployment URLs (`curisk-*.vercel.app`) are behind Vercel Authentication, so the production alias must stay public.

### Build notes

- If a project-level environment variable `CURISK_MEMBER_C_SERVICE_URL` is set it takes precedence over the production-domain fallback; normally it should not be set.
- Python functions bundle all files in the service at build time. Each service's `functions.<entry>.excludeFiles` keeps `frontend/node_modules`, tests, caches and databases out of the bundle so it stays under Vercel's 225 MB function limit.
- `integration` bundles the repo root and needs `agent 3,4/` (member B adapters + `shared` schemas), so `Agent5,6/**` and `agent1,2/**` are excluded from its bundle.
- `Agent5,6/requirements.txt` includes `feedparser` (imported by the system service at startup).
- `POST /gateway/api/integration/runs` defaults to the original async behaviour (202 + polling). Pass `?sync=true` to run the pipeline inline and receive the finished run record (status 200). The Integration Workspace UI uses the sync mode because serverless functions are frozen once the response has been sent.

## Public routes quick check

```bash
curl https://curisk.vercel.app/                                  # Orchestra / Main Dashboard
curl https://curisk.vercel.app/api/health                        # system API
curl https://curisk.vercel.app/agent1/health                     # member A · Agent 1
curl https://curisk.vercel.app/agent2/health                     # member A · Agent 2
curl https://curisk.vercel.app/member-b/health                   # member B · Agent 3/4
curl https://curisk.vercel.app/gateway/health                    # integration gateway + upstream probes
```

## Demo data seeding

The deployed site should look the same as a local run (`http://localhost:8000`). Because the Vercel bundle is read-only, each service restores a bundled gzipped SQLite snapshot into `/tmp` on cold start, before the FastAPI app is imported:

| Service | Seed snapshot | Restored to | Entrypoint |
|---------|---------------|-------------|------------|
| `system` | `Agent5,6/backend/seed/fraud_radar_seed.db.gz` | `/tmp/curisk-system.db` | `Agent5,6/index.py` |
| `member_a` | `agent1,2/seed/agent1_seed.db.gz`, `agent2_seed.db.gz` | `/tmp/agent1_seed.db`, `/tmp/agent2_seed.db` | `agent1,2/vercel_app.py` |
| `member_b` | `agent 3,4/member_b/seed/fraud_radar_seed.db.gz` | `/tmp/curisk-agent34.db` | `agent 3,4/vercel_app.py` |

- `system` snapshot carries the monitoring targets, documents, events, evidence, alerts, orchestrator tasks and risk cases shown on the Main Dashboard.
- An explicit `DATABASE_URL`, `AGENT1_DATABASE_URL`, `AGENT2_DATABASE_URL` or `AGENT34_DATABASE_PATH` environment variable always wins over the seed.
- To refresh the seeded demo data, replace the snapshot from the local database, e.g.:

```python
import gzip, shutil, sqlite3
src = sqlite3.connect("Agent5,6/backend/fraud_radar.db")
dst = sqlite3.connect("/tmp/snapshot.db")
src.backup(dst); dst.close(); src.close()
with open("/tmp/snapshot.db", "rb") as fi, gzip.open("Agent5,6/backend/seed/fraud_radar_seed.db.gz", "wb", compresslevel=9) as fo:
    shutil.copyfileobj(fi, fo)
```

The seed is a cold-start snapshot: changes made on one serverless instance are not shared with other instances or preserved after the instance is recycled. Set hosted database variables (below) for durable multi-instance data.

## Data persistence

The repository uses local SQLite and JSON-file demo storage. Vercel serverless functions are not durable across cold starts or concurrent instances.

| Service | Storage | Vercel behaviour |
|---------|---------|------------------|
| Agent 1–2 (`member_a`) | SQLAlchemy in-memory SQLite (`sqlite://`, StaticPool) | Seeded on cold start, lost afterwards |
| Agent 3–4 (`member_b`) | SQLite file at `/tmp/curisk-agent34.db` | Lost on cold start |
| Agent 5–6 (`system`) | SQLAlchemy in-memory SQLite (`sqlite://`, StaticPool) | Seeded on cold start, lost afterwards |
| Gateway (`integration`) | JSON files at `/tmp/curisk-integration/` | Lost on cold start |

To preserve production data, set hosted database connection variables (e.g. `DATABASE_URL`, `AGENT1_DATABASE_URL`, `AGENT2_DATABASE_URL`, `AGENT34_DATABASE_PATH`) as Vercel project environment variables pointing at a managed PostgreSQL or other external store.

## Environment variables

Set automatically by service bindings at runtime — do **not** set them manually:

- `CURISK_GATEWAY_SERVICE_URL` (in `system`)
- `CURISK_MEMBER_A_SERVICE_URL` (in `integration`)
- `CURISK_MEMBER_B_SERVICE_URL` (in `integration`)

Optional environment variables you may set:

| Variable | Purpose | Default |
|----------|---------|---------|
| `DATABASE_URL` | SQLAlchemy URL for Agent 5–6 | `sqlite://` |
| `AGENT1_DATABASE_URL` | SQLAlchemy URL for Agent 1 | `sqlite://` |
| `AGENT2_DATABASE_URL` | SQLAlchemy URL for Agent 2 | `sqlite://` |
| `AGENT34_DATABASE_PATH` | SQLite file path for Agent 3–4 | `/tmp/curisk-agent34.db` |
| `DEEPSEEK_API_KEY` | Enable real LLM for Agent 3 | Mock LLM |
| `LLM_PROVIDER` | `auto`, `mock`, or `deepseek` | `auto` |

## Python runtime

Vercel uses Python 3.12 by default. The codebase is compatible with 3.12+.
