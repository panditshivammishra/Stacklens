import { startSpan, endSpan, runInContext } from './tracer'
import type { SpanContext } from '@stacklens/types'

interface IncomingLike {
  method?: string
  url?: string
  path?: string
  headers: Record<string, string | string[] | undefined>
}

interface ResponseLike {
  statusCode: number
  on(event: 'finish', cb: () => void): void
}

function header(req: IncomingLike, name: string): string | undefined {
  const value = req.headers[name]
  return Array.isArray(value) ? value[0] : value
}

export function stacklensMiddleware() {
  return function stacklensTrace(
    req: IncomingLike,
    res: ResponseLike,
    next: () => void
  ): void {
    const path = req.path ?? (req.url ?? '/').split('?')[0]
    const operation = `${(req.method ?? 'GET').toUpperCase()} ${path}`

    const traceId = header(req, 'x-trace-id')
    const parentSpanId = header(req, 'x-parent-span-id')

    const openSpan = (): void => {
      const span = startSpan(operation, { url: req.url, method: req.method })

      res.on('finish', () => {
        span.metadata = { ...span.metadata, statusCode: res.statusCode }
        const failed = res.statusCode >= 400
        endSpan(span, failed ? new Error(`HTTP ${res.statusCode}`) : undefined)
      })

      const context: SpanContext = {
        traceId: span.traceId,
        spanId: span.spanId,
        serviceId: span.serviceId,
      }
      runInContext(context, next)
    }

    if (traceId && parentSpanId) {
      const callerContext: SpanContext = {
        traceId,
        spanId: parentSpanId,
        serviceId: header(req, 'x-service-id') ?? 'unknown',
      }
      runInContext(callerContext, openSpan)
    } else {
      openSpan()
    }
  }
}
