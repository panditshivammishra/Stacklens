'use client'

import { useEffect, useState } from 'react'

const BASE = process.env.NEXT_PUBLIC_BACKEND_URL ?? 'http://localhost:4001'

export type StreamStatus = 'connecting' | 'live' | 'reconnecting' | 'closed'

export function useSSE<T>(
  event: string,
  onMessage: (data: T) => void
): StreamStatus {
  const [status, setStatus] = useState<StreamStatus>('connecting')

  useEffect(() => {
    const es = new EventSource(`${BASE}/api/sse`, { withCredentials: true })

    es.addEventListener(event, (e: MessageEvent) => {
      try {
        onMessage(JSON.parse(e.data) as T)
      } catch {
      }
    })

    es.onopen = () => setStatus('live')

    es.onerror = () => {
      setStatus(es.readyState === EventSource.CLOSED ? 'closed' : 'reconnecting')
    }

    return () => es.close()
  }, [event, onMessage])

  return status
}
