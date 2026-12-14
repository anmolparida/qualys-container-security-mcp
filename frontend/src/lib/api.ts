import type { ChatRequest, ChatMessage, DashboardEndpoint } from '../types/api'
import { authHeaders, llmHeaders, signalAuthRequired } from './credentials'

const BASE = '/api'

export type AuthMode = 'service' | 'user'

async function authFailure(res: Response): Promise<never> {
  let message = 'Please sign in to Qualys'
  try {
    const body = await res.json()
    if (body?.message) message = body.message
  } catch { /* ignore */ }
  signalAuthRequired(message)
  throw new Error(message)
}

export type LlmBilling = 'host' | 'user'

export interface AppConfig {
  auth_mode: AuthMode
  llm_billing?: LlmBilling
  llm?: { provider: 'bedrock' | 'user'; model?: string; region?: string; bedrock_default?: string; anthropic_default?: string }
  tool_count?: number
}

/** "global.anthropic.claude-haiku-5-5" -> "Claude Haiku 5.5" (falls back to the raw ID). */
export function modelName(id?: string): string {
  if (!id) return 'Claude'
  const m = id.match(/claude-([a-z]+)-(\d+)(?:-(\d+))?/i)
  if (!m) return id
  const family = m[1][0].toUpperCase() + m[1].slice(1)
  return `Claude ${family} ${m[2]}${m[3] && m[3].length <= 2 ? '.' + m[3] : ''}`
}

export async function fetchConfig(): Promise<AppConfig> {
  const res = await fetch(`${BASE}/config`)
  if (!res.ok) throw new Error(`API error ${res.status}`)
  return res.json()
}

/** Validate credentials with a tiny Qualys call. Throws with Qualys's reason on failure. */
export async function checkSession(headers: Record<string, string>): Promise<void> {
  const res = await fetch(`${BASE}/session`, { headers })
  if (res.ok) return
  let message = `Sign-in failed (${res.status})`
  try {
    const body = await res.json()
    message = body?.message ?? body?.detail ?? message
  } catch { /* ignore */ }
  throw new Error(message)
}

/** Validate the user's own AI key with a tiny request billed to them. */
export async function checkLlm(headers: Record<string, string>): Promise<void> {
  const res = await fetch(`${BASE}/llm/check`, { method: 'POST', headers })
  if (res.ok) return
  let message = `AI key check failed (${res.status})`
  try {
    const body = await res.json()
    message = body?.message ?? message
  } catch { /* ignore */ }
  throw new Error(message)
}

export async function fetchDashboard<T = any>(path: DashboardEndpoint): Promise<T> {
  const res = await fetch(`${BASE}/dashboard/${path}`, { headers: authHeaders() })
  if (res.status === 401) return authFailure(res)
  if (!res.ok) {
    let message = `API error ${res.status}`
    try {
      const body = await res.json()
      message = body?.message ?? body?.detail ?? message
    } catch { /* not JSON */ }
    throw new Error(message)
  }
  return res.json()
}

const MAX_HISTORY = 10

export async function* streamChat(message: string, history: ChatMessage[], signal?: AbortSignal) {
  const trimmed = history.slice(-MAX_HISTORY)
  const body: ChatRequest = { message, history: trimmed }
  const res = await fetch(`${BASE}/chat/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders(), ...llmHeaders() },
    body: JSON.stringify(body),
    signal,
  })
  if (res.status === 401) return authFailure(res)
  if (!res.ok) throw new Error(`Chat error ${res.status}`)
  const reader = res.body!.getReader()
  const decoder = new TextDecoder()
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    yield decoder.decode(value, { stream: true })
  }
}
