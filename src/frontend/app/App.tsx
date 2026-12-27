import { useEffect, useState } from 'react'
import { signOut } from './api'
import { Shell } from './shared/Shell'
import { PricingPage } from './pricing/PricingPage'
import { AdminPage } from './admin/AdminPage'
import { Login } from './admin/Login'
import './style.css'

export const App = () => {
  const [admin, setAdmin] = useState(location.hash === '#admin')
  const [authenticated, setAuthenticated] = useState(false)
  useEffect(() => {
    const change = () => setAdmin(location.hash === '#admin')
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  const logout = () => {
    signOut()
    setAuthenticated(false)
  }
  return (
    <Shell admin={admin}>
      {!admin ? (
        <PricingPage />
      ) : authenticated ? (
        <AdminPage logout={logout} />
      ) : (
        <Login onLogin={() => setAuthenticated(true)} />
      )}
    </Shell>
  )
}
