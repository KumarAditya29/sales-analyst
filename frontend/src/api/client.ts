import type { Answer, DistributorView, RequestRecord, User } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the analyst service. Is the backend running?')
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new ApiError(res.status, typeof body?.detail === 'string' ? body.detail : res.statusText)
  }
  return res.json()
}

export const getUsers = () => call<User[]>('/users')

export const ask = (userId: string, question: string) =>
  call<Answer>('/ask', { method: 'POST', body: JSON.stringify({ user_id: userId, question }) })

export const escalate = (requestId: string, userId: string) =>
  call<RequestRecord>(`/requests/${encodeURIComponent(requestId)}/escalate`, {
    method: 'POST',
    body: JSON.stringify({ user_id: userId }),
  })

export const getDistributor = (distributorId: string, userId: string) =>
  call<DistributorView>(`/distributors/${encodeURIComponent(distributorId)}?user_id=${encodeURIComponent(userId)}`)
