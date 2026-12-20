import { AsyncLocalStorage } from 'async_hooks'
import { randomUUID } from 'crypto'
import type { Span, SpanContext, StacklensConfig } from '@stacklens/types'

const storage = new AsyncLocalStorage<SpanContext>()

let config: StacklensConfig
const buffer: Span[] = []
let flushTimer: NodeJS.Timeout | null = null
let warnedAboutAuth = false

export function init(cfg: StacklensConfig): void {
  config = {
    backendUrl: 'http://localhost:4001',
    flushInterval: 5000,
    maxBufferSize: 100,
    ...cfg,
  }
  startFlushTimer()
}

export function startSpan(operation: string, metadata?: Record<string, unknown>): Span {
  const parent = storage.getStore()

  const span: Span = {
    traceId: parent?.traceId ?? randomUUID(),
    spanId: randomUUID(),
    parentSpanId: parent?.spanId,
    serviceId: config?.serviceId ?? 'unknown',
    operation,
    startTime: Date.now(),
    status: 'ok',
    metadata,
  }

  return span
}

export function endSpan(span: Span, error?: Error): void {
  span.duration = Date.now() - span.startTime
  if (error) {
    span.status = 'error'
    span.metadata = { ...span.metadata, error: error.message }
  }
  bufferSpan(span)
}

export async function runWithSpan<T>(
  operation: string,
  fn: () => Promise<T>,
  metadata?: Record<string, unknown>
): Promise<T> {
  const span = startSpan(operation, metadata)
  const context: SpanContext = {
    traceId: span.traceId,
    spanId: span.spanId,
    serviceId: span.serviceId,
  }

  return storage.run(context, async () => {
    try {
      const result = await fn()
      endSpan(span)
      return result
    } catch (err) {
      endSpan(span, err as Error)
      throw err
    }
  })
}

export function getCurrentContext(): SpanContext | undefined {
  return storage.getStore()
}

export function runInContext<T>(context: SpanContext, fn: () => T): T {
  return storage.run(context, fn)
}

function bufferSpan(span: Span): void {
  if (buffer.length >= (config?.maxBufferSize ?? 100)) {
    buffer.shift()
  }
  buffer.push(span)
}

function startFlushTimer(): void {
  flushTimer = setInterval(() => {
    flush().catch(() => {})
  }, config.flushInterval)

  flushTimer.unref()
}

async function flush(): Promise<void> {
  if (buffer.length === 0) return

  const spans = buffer.splice(0, buffer.length)

  try {
    const response = await fetch(`${config.backendUrl}/ingest`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(config.apiKey ? { 'x-api-key': config.apiKey } : {}),
      },
      body: JSON.stringify({ spans }),
    })

    if (!response.ok) {
      if (response.status === 401) {
        if (!warnedAboutAuth) {
          warnedAboutAuth = true
          console.warn(
            '[stacklens] ingest rejected (401). Set `apiKey` in your stacklens() ' +
            'config — create one with POST /api/services. Spans are being dropped.'
          )
        }
        return
      }
      buffer.unshift(...spans)
    }
  } catch {
  }
}
