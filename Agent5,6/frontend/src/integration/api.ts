import type { CHealth, EntityEntry, GatewayHealth, HumanReviewItem, OrchestratorTaskDetail, RunRecord, RunSummary } from './types'

// The integration gateway is a separate service (default port 8200).  In local
// development the page runs on the Vite dev server (5173) and calls the gateway
// directly; the gateway allows those dashboard origins via CORS.
const env = (import.meta as unknown as { env?: Record<string, string | undefined> }).env
const browserHost = typeof window !== 'undefined' && window.location.hostname ? window.location.hostname : '127.0.0.1'
const isLocalDevelopment = browserHost === 'localhost' || browserHost === '127.0.0.1'
const sameOrigin = typeof window !== 'undefined' ? window.location.origin : ''
export const GATEWAY_BASE = (env?.VITE_GATEWAY_URL || (isLocalDevelopment ? `http://${browserHost}:8200` : `${sameOrigin}/gateway`)).replace(/\/$/, '')

async function jsonRequest<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } })
  } catch {
    throw new Error(`无法连接服务 ${url}`)
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const body = await response.json()
      message = body?.error?.message || (typeof body?.detail === 'string' ? body.detail : message)
    } catch {
      /* non-JSON error body */
    }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

export const integrationApi = {
  entities: () => jsonRequest<EntityEntry[]>(`${GATEWAY_BASE}/api/integration/entities`),
  gatewayHealth: () => jsonRequest<GatewayHealth>(`${GATEWAY_BASE}/health`),
  startRun: (body: { c_entity_id: string; company_name?: string }) =>
    jsonRequest<RunRecord>(`${GATEWAY_BASE}/api/integration/runs`, { method: 'POST', body: JSON.stringify(body) }),
  // Runs the pipeline inline and returns the finished record. Used by the UI so
  // the run still completes when the gateway runs as a serverless function
  // (background threads are frozen once the HTTP response has been sent).
  runSync: (body: { c_entity_id: string; company_name?: string }) =>
    jsonRequest<RunRecord>(`${GATEWAY_BASE}/api/integration/runs?sync=true`, { method: 'POST', body: JSON.stringify(body) }),
  getRun: (runId: string) => jsonRequest<RunRecord>(`${GATEWAY_BASE}/api/integration/runs/${encodeURIComponent(runId)}`),
  listRuns: () => jsonRequest<{ runs: RunSummary[] }>(`${GATEWAY_BASE}/api/integration/runs?limit=15`),
  cHealth: () => jsonRequest<CHealth>('/api/health'),
  pendingReviews: () => jsonRequest<HumanReviewItem[]>('/api/orchestrator/reviews?status=pending'),
  createOrchestratorTask: (body: { goal: string; company_name: string }) =>
    jsonRequest<OrchestratorTaskDetail>('/api/orchestrator/tasks', { method: 'POST', body: JSON.stringify(body) }),
}
