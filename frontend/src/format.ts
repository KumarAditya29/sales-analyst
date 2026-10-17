import type { User } from './api/types'

/** The place a user's role is limited to, as the people in the company would say it. */
export function scopeOf(u: User): string {
  return u.territory ?? u.sub_region ?? u.region ?? 'All regions'
}

export function userLabel(u: User): string {
  return `${u.user_id} · ${scopeOf(u)}`
}
