import type * as httpNS from 'http'
import { startSpan, endSpan } from '../tracer'

/* eslint-disable @typescript-eslint/no-var-requires */
const http = require('http') as typeof httpNS
const https = require('https') as typeof import('https')

type Http = typeof httpNS
type Https = typeof import('https')
export function instrumentHttp(): void {
  patchModule(http)
  patchModule(https)
}

function patchModule(module: Http | Https): void {
  const originalRequest = module.request.bind(module)

  // @ts-expect-error
  module.request = wrap(originalRequest)

  module.get = function (...args: Parameters<RequestFn>) {
    const req = (module.request as RequestFn)(...args)
    req.end()
    return req
  }
}

type RequestFn = (
  options: httpNS.RequestOptions | string | URL,
  ...rest: unknown[]
) => httpNS.ClientRequest

function wrap(original: RequestFn): RequestFn {
  return function (options: httpNS.RequestOptions | string | URL, ...rest: unknown[]) {
    const url = resolveUrl(options)
    const method = (typeof options === 'object' && !('href' in options) ? options.method : 'GET') ?? 'GET'
    const operation = `${method.toUpperCase()} ${url}`

    const span = startSpan(operation, { url, method })

    const req = original(options, ...rest)

    req.setHeader('x-trace-id', span.traceId)
    req.setHeader('x-parent-span-id', span.spanId)
    req.setHeader('x-service-id', span.serviceId)

    req.on('response', (res:any) => {
      const isError = res.statusCode !== undefined && res.statusCode >= 400
      endSpan(span, isError ? new Error(`HTTP ${res.statusCode}`) : undefined)
      if (span.metadata) {
        span.metadata.statusCode = res.statusCode
      }
    })

    req.on('error', (err:any) => {
      endSpan(span, err)
    })

    return req
  }
}

function resolveUrl(options: httpNS.RequestOptions | string | URL): string {
  if (typeof options === 'string') return options
  if (options instanceof URL) return options.pathname
  const { hostname, path, port } = options
  return `${hostname ?? ''}${port ? `:${port}` : ''}${path ?? '/'}`
}
