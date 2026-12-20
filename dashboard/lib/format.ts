import { serviceName } from './api'

export function formatMs(ms: number | string | null | undefined): string {
  if (ms == null || ms === '') return '—'
  const n = Number(ms)
  if (!Number.isFinite(n)) return '—'
  if (n === 0) return '0 ms'
  if (n < 1) return '<1 ms'
  if (n < 1000) return `${Math.round(n)} ms`
  return `${(n / 1000).toFixed(n < 10_000 ? 2 : 1)} s`
}

export function formatCount(n: number | string | null | undefined): string {
  if (n == null || n === '') return '—'
  return Number(n).toLocaleString('en-US')
}

export function errorRate(errors: number | string, total: number | string): number | null {
  const t = Number(total)
  if (!t) return null
  return (Number(errors) / t) * 100
}

export function timeAgo(when: string | number, now: number = Date.now()): string {
  const t = typeof when === 'number' ? when : Date.parse(when)
  if (!Number.isFinite(t)) return '—'
  const s = Math.max(0, Math.round((now - t) / 1000))
  if (s < 60) return `${s}s ago`
  const m = Math.round(s / 60)
  if (m < 60) return `${m}m ago`
  const h = Math.round(m / 60)
  if (h < 48) return `${h}h ago`
  return `${Math.round(h / 24)}d ago`
}

export function clockTime(epochMs: number): string {
  const d = new Date(epochMs)
  const pad = (n: number, w = 2) => String(n).padStart(w, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`
}

export function utcStamp(iso: string): string {
  return (
    new Date(iso).toLocaleString('en-US', {
      timeZone: 'UTC',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }) + ' UTC'
  )
}

const SERVICE_PALETTE = [
  '#6fa3d8',
  '#b392d4',
  '#4fb3a9',
  '#d98e6a',
  '#c7b04f',
  '#d67fa4',
]

export function serviceColor(serviceIdOrName: string): string {
  const name = serviceName(serviceIdOrName ?? '')
  let h = 0x811c9dc5
  for (let i = 0; i < name.length; i++) {
    h ^= name.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return SERVICE_PALETTE[(h >>> 0) % SERVICE_PALETTE.length]
}
