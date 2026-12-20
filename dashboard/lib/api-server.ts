import 'server-only'
import { cookies } from 'next/headers'
import { makeApi } from './api'

export async function serverApi() {
  const store = await cookies()
  return makeApi(store.toString())
}
