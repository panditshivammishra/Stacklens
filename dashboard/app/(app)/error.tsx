'use client'

import { useEffect } from 'react'
import { button } from '../../components/ui'

export default function Error({
  error,
  unstable_retry,
}: {
  error: Error & { digest?: string }
  unstable_retry: () => void
}) {
  useEffect(() => {
    console.error(error)
  }, [error])

  return (
    <div className="max-w-md py-16">
      <p className="font-mono text-[12px] text-err">error</p>
      <h1 className="mt-2 text-[17px] font-semibold tracking-tight text-ink">This page failed to load</h1>
      <p className="mt-2 text-[13px] leading-relaxed text-ink-muted">
        Usually the backend is unreachable or restarting. Your data is not affected.
      </p>
      {error.digest && (
        <p className="mt-3 font-mono text-[12px] text-ink-faint">ref {error.digest}</p>
      )}
      <button onClick={() => unstable_retry()} className={`${button.secondary} mt-6`}>
        Try again
      </button>
    </div>
  )
}
