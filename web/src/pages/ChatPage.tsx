import React, { useEffect, useRef, useState } from 'react'
import { chat } from '../api'
import MicButton from '../components/MicButton'

type Turn = { role: 'user' | 'assistant'; content: string }

export default function ChatPage() {
  const [history, setHistory] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [persona, setPersona] = useState<'parvati' | 'aavash'>('parvati')
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => { scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight) }, [history])

  const send = async (text?: string) => {
    const prompt = (text ?? input).trim()
    if (!prompt) return
    setInput('')
    setHistory(h => [...h, { role: 'user', content: prompt }])
    setLoading(true)
    try {
      const res = await chat(prompt, history)
      setHistory(h => [...h, { role: 'assistant', content: res.answer }])
      // Server-side TTS in selected persona
      try {
        const r = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type':'application/json' }, body: JSON.stringify({ text: res.answer, persona }) })
        if (r.ok) { const blob = await r.blob(); const url = URL.createObjectURL(blob); new Audio(url).play() }
      } catch (e) { console.warn('TTS failed', e) }
      // Optional: browser TTS fallback
      if ('speechSynthesis' in window) {
        const u = new SpeechSynthesisUtterance(res.answer)
        window.speechSynthesis.speak(u)
      }
    } catch (e: any) {
      setHistory(h => [...h, { role: 'assistant', content: `⚠️ ${e.message || 'Error'}` }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="container py-6">
      <div className="grid md:grid-cols-3 gap-6">
        <div className="md:col-span-2 card p-4 h-[70vh] flex flex-col">
          <div ref={scrollRef} className="flex-1 overflow-auto space-y-3 pr-1">
            {history.length === 0 && (
              <div className="text-gray-500 text-sm">
                Ask about Aditi Consulting policies. Use <b>Speak</b> to dictate a question (Chrome recommended).
              </div>
            )}
            {history.map((t, i) => (
              <div key={i} className={"p-3 rounded-xl " + (t.role==='user' ? 'bg-blue-50' : 'bg-gray-100')}>
                <div className="badge mb-1">{t.role}</div>
                <div className="whitespace-pre-wrap">{t.content}</div>
              </div>
            ))}
            {loading && <div className="text-gray-500 text-sm">Thinking…</div>}
          </div>
          <div className="mt-3 flex items-center gap-2">
            <select className="input w-auto" value={persona} onChange={e=>setPersona(e.target.value as any)}>
              <option value="parvati">PD Parvati (Female)</option>
              <option value="aavash">PD Aavash (Male)</option>
            </select>
            <input className="input" placeholder="Type your question…" value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>{ if(e.key==='Enter') send() }} />
            <button className="btn btn-primary" onClick={()=>send()}>Send</button>
            <MicButton onText={(txt)=>send(txt)} />
          </div>
        </div>
        <aside className="card p-4 space-y-3">
          <h3 className="font-semibold">How to use</h3>
          <ul className="list-disc pl-5 text-sm text-gray-700 space-y-1">
            <li>Ask questions about uploaded policy documents.</li>
            <li>Sources are cited in answers when available.</li>
            <li>Voice input works in Chrome.</li>
          </ul>
          <h3 className="font-semibold pt-2">Do not</h3>
          <ul className="list-disc pl-5 text-sm text-gray-700 space-y-1">
            <li>Upload confidential data you aren’t allowed to index.</li>
            <li>Share admin credentials.</li>
            <li>Treat answers as legal advice; verify cited sources.</li>
          </ul>
        </aside>
      </div>
    </main>
  )
}
