'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'

const nav = [
  { href: '/', label: 'Overview' },
  { href: '/service-map', label: 'Service map' },
  { href: '/incidents', label: 'Incidents' },
  { href: '/settings', label: 'Settings' },
]

export function NavLinks() {
  const pathname = usePathname()

  const isActive = (href: string) =>
    href === '/' ? pathname === '/' || pathname.startsWith('/trace/') : pathname.startsWith(href)

  return (
    <nav className="-mx-1 flex h-full min-w-0 items-stretch gap-1 overflow-x-auto px-1 [scrollbar-width:none]">
      {nav.map(({ href, label }) => {
        const active = isActive(href)
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? 'page' : undefined}
            className={`relative flex shrink-0 items-center px-2.5 text-[13px] whitespace-nowrap transition-colors ${
              active ? 'text-ink' : 'text-ink-faint hover:text-ink-muted'
            }`}
          >
            {label}
            {active && (
              <span aria-hidden className="absolute inset-x-2.5 bottom-0 h-px bg-signal" />
            )}
          </Link>
        )
      })}
    </nav>
  )
}
