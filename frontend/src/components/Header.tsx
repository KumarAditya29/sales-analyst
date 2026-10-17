import { Link } from 'react-router-dom'
import { useUser } from '../user'
import { RoleSwitcher } from './RoleSwitcher'
import './Header.css'

export function Header() {
  const { users, user, setUserId } = useUser()
  return (
    <header className="header">
      <div className="header-inner">
        <Link to={`/?as=${user.user_id}`} className="brand">
          Sales analyst
        </Link>
        <RoleSwitcher users={users} current={user} onChange={setUserId} />
      </div>
    </header>
  )
}
