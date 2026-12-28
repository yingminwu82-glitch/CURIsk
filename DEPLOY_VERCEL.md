# CURisk on Vercel

CURisk is deployed as **one Vercel project** with **four Vercel Services** (Beta). The public URL is the Orchestra / system dashboard. Vercel routes the original Agent 1–2, Agent 3–4, Integration Gateway, and Agent 5–6 services behind that same origin.

## Repository

- GitHub: `https://github.com/yingminwu82-glitch/CURIsk`
- All code is on the `main` branch.

## Import settings (Vercel Dashboard)

1. Go to [vercel.com/new](https://vercel.com/new) and import the GitHub repository.
2. **Project Root Directory**: set to repository root (`.`) — do **not** pick one of the detected subdirectories. The root `vercel.json` declares all four Services, their bindings, and the public route map.
3. Keep the root `vercel.json`; it is already committed.
4. Framework preset: **Other** (the Services config handles everything).

## Deploy with Vercel CLI

```bash
# from the repository root
vercel          # preview deployment
vercel --prod   # production deployment
```

The CLI will detect `vercel.json` and build all four Services automatically.

## Services overview

| Service | Root | Entrypoint | Public routes | Bindings |
|---------|------|------------|---------------|----------|
| `system` | `Agent5,6/` | `index:app` | `/` and `/api/*` (catch-all) | → `integration` |
| `member_a` | `agent1,2/` | `vercel_app:app` | `/agent1/*`, `/agent2/*` | — |
| `member_b` | `agent 3,4/` | `vercel_app:app` | `/member-b/*` | — |
| `integration` | `.` | `integration_vercel:app` | `/gateway/*` | → `member_a`, `member_b`, `system` |

Service bindings provide private internal URLs at runtime. The gateway uses them to call Agent 1–2, Agent 3–4, and the system (Agent 5–6) without exposing separate public origins.

### Build command (system service only)

The `system` service builds the React/Vite frontend before the Python function is packaged:

```
npm --prefix frontend ci && npm --prefix frontend run build
```

The built `frontend/dist/` is included in the serverless function via `includeFiles`.

## Public routes

| URL path | Service | Contents |
|----------|---------|----------|
| `/` and `/api/*` | `system` | Orchestra, Main Dashboard, Agent 5, Agent 6, system APIs |
| `/agent1/*`, `/agent2/*` | `member_a` | Agent 1 and Agent 2 APIs |
| `/member-b/*` | `member_b` | Agent 3 and Agent 4 APIs and dashboard |
| `/gateway/*` | `integration` | Integration Gateway and end-to-end pipeline endpoints |

## Data persistence

The current repository includes local SQLite and JSON-file demo storage. Vercel serverless function filesystems and in-memory SQLite are **not durable** across cold starts or concurrent instances.

| Service | Storage | Vercel behavior |
|---------|---------|-----------------|
| Agent 1–2 (`member_a`) | SQLAlchemy `sqlite://` (in-memory) | Data lost on cold start |
| Agent 3–4 (`member_b`) | SQLite file at `/tmp/curisk-agent34.db` | Data lost on cold start |
| Agent 5–6 (`system`) | SQLAlchemy `sqlite://` (in-memory) | Data lost on cold start |
| Gateway (`integration`) | JSON files at `/tmp/curisk-integration/` | Data lost on cold start |

To preserve production data, set hosted database connection variables (e.g. `DATABASE_URL`, `AGENT1_DATABASE_URL`, `AGENT34_DATABASE_PATH`) as Vercel project environment variables pointing to a managed PostgreSQL or external database.

## Environment variables

The following are set automatically by service bindings at runtime — do **not** set them manually:

- `CURISK_GATEWAY_SERVICE_URL` (in `system`)
- `CURISK_MEMBER_A_SERVICE_URL` (in `integration`)
- `CURISK_MEMBER_B_SERVICE_URL` (in `integration`)
- `CURISK_MEMBER_C_SERVICE_URL` (in `integration`)

Optional environment variables you may set:

| Variable | Purpose | Default |
|----------|---------|---------|
| `DATABASE_URL` | SQLAlchemy URL for Agent 5–6 | `sqlite://` |
| `AGENT1_DATABASE_URL` | SQLAlchemy URL for Agent 1 | `sqlite://` |
| `AGENT34_DATABASE_PATH` | SQLite file path for Agent 3–4 | `/tmp/curisk-agent34.db` |
| `DEEPSEEK_API_KEY` | Enable real LLM for Agent 3 | Mock LLM |
| `LLM_PROVIDER` | `auto`, `mock`, or `deepseek` | `auto` |

## Python runtime

Vercel uses Python 3.12 by default. The codebase is compatible with 3.12+.
