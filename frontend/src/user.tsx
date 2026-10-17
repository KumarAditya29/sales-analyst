import { createContext, useContext } from 'react'
import type { User } from './api/types'

interface UserState {
  users: User[]
  user: User
  setUserId: (id: string) => void
}

export const UserContext = createContext<UserState | null>(null)

export function useUser(): UserState {
  const v = useContext(UserContext)
  if (!v) throw new Error('useUser outside UserContext')
  return v
}
