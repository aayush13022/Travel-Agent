import type { RunDetailResponse, RunStatusResponse } from './types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

async function parseError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string | { msg?: string }[] }
    if (typeof data.detail === 'string') return data.detail
    if (Array.isArray(data.detail)) {
      return data.detail.map((d) => d.msg ?? JSON.stringify(d)).join('; ')
    }
  } catch {
    /* ignore */
  }
  return `Request failed (${res.status})`
}

/** Start planning in the background; poll status until complete. */
export async function startPlan(request: string): Promise<RunStatusResponse> {
  const res = await fetch(`${API_BASE}/plan/async`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ request }),
  })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json() as Promise<RunStatusResponse>
}

export async function getRunStatus(runId: string): Promise<RunStatusResponse> {
  const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}/status`)
  if (!res.ok) throw new Error(await parseError(res))
  return res.json() as Promise<RunStatusResponse>
}

export async function getRun(runId: string): Promise<RunDetailResponse> {
  const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}`)
  if (!res.ok) throw new Error(await parseError(res))
  return res.json() as Promise<RunDetailResponse>
}

export { API_BASE }
