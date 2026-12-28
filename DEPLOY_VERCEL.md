# CURisk on Vercel

CURisk is deployed as one Vercel project with four Vercel Services. The public URL is the Orchestra / system dashboard. Vercel routes the original Agent 1–2, Agent 3–4, Integration Gateway, and Agent 5–6 services behind that same origin.

## Import settings

- Git repository: `yingminwu82-glitch/CURIsk`
- Project Root Directory: repository root (`.`)
- Keep the root `vercel.json`; it declares the Services, service bindings, and public route map.
- Do not pick one of the detected subdirectories as the project root. Doing that bypasses the root Services configuration.

## Public routes

| URL path | Service | Contents |
| --- | --- | --- |
| `/` and `/api/*` | `system` | Orchestra, Main Dashboard, Agent 5, Agent 6, system APIs |
| `/agent1/*`, `/agent2/*` | `member_a` | Agent 1 and Agent 2 APIs; their dashboard is built with `system` |
| `/member-b/*` | `member_b` | Agent 3 and Agent 4 APIs and dashboard |
| `/gateway/*` | `integration` | Integration Gateway and end-to-end pipeline endpoints |

Service bindings provide private URLs for the gateway and for the Agent 5–6 orchestrator. The browser-facing frontend defaults use the shared deployment origin for Agent 1–4 and the gateway; local development keeps its existing localhost service ports.

## Data persistence

The current repository includes local SQLite and JSON-file demo storage. Vercel function filesystems and in-memory SQLite are not a durable shared database across cold starts or concurrent instances. Set the database connection variables to hosted persistent storage before relying on production persistence. Agent 1, Agent 2, and Agent 5–6 accept SQLAlchemy database URLs; Agent 3–4 currently uses SQLite directly and needs a durable storage migration for multi-instance production use. Gateway run/cache JSON files are temporary on Vercel.

The UI and API code are included by the Services config, but persistent multi-instance state must be configured separately to preserve stored data across serverless instances.
