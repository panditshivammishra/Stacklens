import { NextResponse, type NextRequest } from 'next/server'

const PUBLIC_PATHS = ['/login']

export function proxy(req: NextRequest) {
  const { pathname } = req.nextUrl
  const hasSession = req.cookies.has('stacklens_session')

  if (PUBLIC_PATHS.includes(pathname)) {
    if (hasSession) return NextResponse.redirect(new URL('/', req.url))
    return NextResponse.next()
  }

  if (!hasSession) {
    const url = new URL('/login', req.url)
    if (pathname !== '/') url.searchParams.set('next', pathname)
    return NextResponse.redirect(url)
  }

  return NextResponse.next()
}

export const config = {
  // api/ and auth/ are rewritten to the backend, which does its own auth.
  matcher: ['/((?!api/|auth/|_next/static|_next/image|favicon.ico).*)'],
}
