import React from 'react'
export default function Header() {
  return (
    <header className="border-b bg-white">
      <div className="container py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <img src="/aditi-logo.svg" className="h-8" alt="Aditi Consulting" />
          <div className="text-sm text-gray-600 hidden md:block">
            <a href="https://www.aditiconsulting.com/" target="_blank" className="hover:underline">aditiconsulting.com</a>
          </div>
        </div>
        <nav className="flex items-center gap-4 text-sm">
          <a href="/" className="text-gray-700 hover:text-aditi-blue">Chat</a>
          <a href="/admin" className="text-gray-700 hover:text-aditi-blue">Admin</a>
        </nav>
      </div>
    </header>
  )
}
