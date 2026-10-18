import { useCallback, useEffect, useMemo, useState } from 'react'
import { BrowserRouter, Route, Routes, useSearchParams } from 'react-router-dom'
import { ApiError, getUsers } from './api/client'
import type { User } from './api/types'
import { Header } from './components/Header'
import { DEFAULT_USER } from './config'
import { AskPage } from './pages/AskPage'
import { DistributorPage } from './pages/DistributorPage'
import './components/StateCard.css'
import { UserContext } from './user'

function Shell({ users }: { users: User[] }) {
  const [params, setParams] = useSearchParams()
  const asked = params.get('as')
  // an unknown ?as= falls back to the default user rather than showing someone else's scope by accident
  const user = users.find((u) => u.user_id === asked) ?? users.find((u) => u.user_id === DEFAULT_USER) ?? users[0]

  const setUserId = useCallback(
    (id: string) =>
      setParams(
        (p) => {
          p.set('as', id)
          return p
        },
        { replace: true },
      ),
    [setParams],
  )
  const value = useMemo(() => ({ users, user, setUserId }), [users, user, setUserId])

  return (
    <UserContext.Provider value={value}>
      <Header />
      <main className="page">
        <Routes>
          <Route path="/" element={<AskPage />} />
          <Route path="/distributors/:id" element={<DistributorPage />} />
        </Routes>
      </main>
    </UserContext.Provider>
  )
}

export default function App() {
  const [users, setUsers] = useState<User[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    getUsers()
      .then((u) => {
        setError(null)
        setUsers(u)
      })
      .catch((e: ApiError) => setError(e.message))
  }, [])
  useEffect(load, [load])

  if (error)
    return (
      <main className="page">
        <p>{error}</p>
        <button onClick={load}>Try again</button>
      </main>
    )
  if (!users) return <main className="page muted">Loading…</main>
  return (
    <BrowserRouter>
      <Shell users={users} />
    </BrowserRouter>
  )
}
