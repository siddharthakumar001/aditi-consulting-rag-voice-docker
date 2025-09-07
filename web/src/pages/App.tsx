import React, { useEffect, useState } from 'react'
import Header from '../components/Header'
import ChatPage from './ChatPage'
import AdminPage from './AdminPage'

export default function App() {
  const [route, setRoute] = useState(window.location.pathname)
  useEffect(() => {
    const onPop = () => setRoute(window.location.pathname)
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  const navigate = (path: string) => { window.history.pushState({}, '', path); setRoute(path) }
  useEffect(() => {
    const handler = (e: any) => {
      const a = e.target.closest('a'); if (!a) return
      const href = a.getAttribute('href')
      if (href && href.startsWith('/')) { e.preventDefault(); navigate(href) }
    }
    document.addEventListener('click', handler)
    return () => document.removeEventListener('click', handler)
  }, [])
  return (<>
    <Header />
    {route === '/admin' ? <AdminPage /> : <ChatPage />}
  </>)
}
