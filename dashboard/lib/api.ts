// The backend's public address: used by server components and shown in SDK snippets.
export const BACKEND_URL = (process.env.NEXT_PUBLIC_BACKEND_URL ?? 'http://localhost:4001').replace(/\/+$/, '')

// Browser calls stay on this origin and reach the backend through next.config.ts rewrites.
const BASE = typeof window === 'undefined' ? BACKEND_URL : ''

export class UnauthorizedError extends Error {
  constructor() {
    super('Not signed in')
    this.name = 'UnauthorizedError'
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  cookieHeader?: string,
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    cache: 'no-store',
    credentials: 'include',
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(cookieHeader ? { cookie: cookieHeader } : {}),
      ...(init.headers ?? {}),
    },
  })

  if (res.status === 401) throw new UnauthorizedError()
  if (!res.ok) throw new Error(`${path} → ${res.status}`)
  return res.json() as Promise<T>
}

export interface Service {
  id: string
  name: string
  last_seen: string
  total_spans: string
  error_count: string
  p95_ms: number | null
}

export interface Span {
  id?: number
  trace_id: string
  span_id: string
  parent_span_id: string | null
  service_id: string
  operation: string
  start_time: number
  duration: number | null
  status: 'ok' | 'error'
  metadata: Record<string, unknown>
  created_at?: string
}

export interface Stats {
  total: string
  errors: string
  p95_ms: number | null
  rps: number | string
}

export interface ServiceMapData {
  nodes: { id: string; name: string; last_seen: string }[]
  edges: { from_service_id: string; to_service_id: string; call_count: number; avg_duration_ms: number }[]
}

export interface Incident {
  id: string
  service_id: string
  type: string
  detected_at: string
  root_cause: string
  post_mortem: string
}

export interface Me {
  id: string
  email: string
  org_id: string
  role: string
}

export interface ManagedService {
  id: string
  name: string
  first_seen: string
  last_seen: string
  active_keys: string
}

export interface ApiKey {
  id: string
  service_id: string
  key_prefix: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

function normalizeSpans(spans: Span[]): Span[] {
  for (const s of spans) {
    const raw = s.metadata as unknown
    if (typeof raw === 'string') {
      try {
        s.metadata = JSON.parse(raw) as Record<string, unknown>
      } catch {
        s.metadata = {}
      }
    }
    s.metadata ??= {}
  }
  return spans
}

export function makeApi(cookieHeader?: string) {
  const get = <T>(path: string) => request<T>(path, {}, cookieHeader)
  const post = <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined }, cookieHeader)
  const del = <T>(path: string) => request<T>(path, { method: 'DELETE' }, cookieHeader)

  return {
    services: () => get<Service[]>('/api/services'),
    spans: (serviceId?: string, limit = 50) =>
      get<Span[]>(`/api/spans?limit=${limit}${serviceId ? `&serviceId=${encodeURIComponent(serviceId)}` : ''}`)
        .then(normalizeSpans),
    trace: (traceId: string) => get<Span[]>(`/api/trace/${traceId}`).then(normalizeSpans),
    serviceMap: () => get<ServiceMapData>('/api/service-map'),
    stats: (serviceId?: string) =>
      get<Stats>(`/api/stats${serviceId ? `?serviceId=${encodeURIComponent(serviceId)}` : ''}`),
    incidents: () => get<Incident[]>('/api/incidents'),

    me: () => get<Me>('/auth/me'),
    login: (email: string, password: string) =>
      post<Me>('/auth/login', { email, password }),
    signup: (email: string, password: string, orgName: string) =>
      post<Me>('/auth/signup', { email, password, org_name: orgName }),
    logout: () => post<{ ok: boolean }>('/auth/logout'),

    managedServices: () => get<ManagedService[]>('/api/services/manage'),
    createService: (name: string) =>
      post<{ service_id: string; name: string; api_key: string }>('/api/services', { name }),
    keys: () => get<ApiKey[]>('/api/keys'),
    createKey: (name: string) =>
      post<{ service_id: string; api_key: string }>('/api/keys', { name }),
    revokeKey: (id: string) => del<{ revoked: boolean }>(`/api/keys/${id}`),
  }
}

export const api = makeApi()

export function serviceName(serviceId: string): string {
  const i = serviceId.indexOf(':')
  return i === -1 ? serviceId : serviceId.slice(i + 1)
}
