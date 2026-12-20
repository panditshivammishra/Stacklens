'use client'

import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { api } from '../lib/api'

export function LogoutButton() {
  const router = useRouter()
  const [busy, setBusy] = useState(false)

  async function logout() {
    setBusy(true)
    try {
      await api.logout()
    } finally {
      router.push('/login')
      router.refresh()
    }
  }

  return (
    <button
      onClick={logout}
      disabled={busy}
      className="text-[12px] text-ink-muted transition-colors hover:text-ink disabled:opacity-50"
    >
      {busy ? 'Signing out…' : 'Sign out'}
    </button>
  )
}
