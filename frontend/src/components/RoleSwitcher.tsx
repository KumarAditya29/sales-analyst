import { useId } from 'react'
import type { User } from '../api/types'
import { userLabel } from '../format'
import './RoleSwitcher.css'

interface Props {
  users: User[]
  current: User
  onChange: (userId: string) => void
}

/** Who is asking decides what the answer may show, so this is the first control on the page. */
export function RoleSwitcher({ users, current, onChange }: Props) {
  const id = useId()
  const roles = [...new Set(users.map((u) => u.role))].sort()
  return (
    <div className="switcher">
      <label htmlFor={id}>Asking as</label>
      <select id={id} value={current.user_id} onChange={(e) => onChange(e.target.value)}>
        {roles.map((role) => (
          <optgroup key={role} label={role}>
            {users
              .filter((u) => u.role === role)
              .map((u) => (
                <option key={u.user_id} value={u.user_id}>
                  {userLabel(u)}
                </option>
              ))}
          </optgroup>
        ))}
      </select>
    </div>
  )
}
