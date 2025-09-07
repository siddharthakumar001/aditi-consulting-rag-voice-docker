import React, { useEffect, useRef, useState } from 'react'
declare global { interface Window { webkitSpeechRecognition: any } }
export default function MicButton({ onText }: { onText: (text: string) => void }) {
  const [listening, setListening] = useState(false)
  const recRef = useRef<any>(null)
  useEffect(() => {
    if ('webkitSpeechRecognition' in window) {
      const rec = new window.webkitSpeechRecognition()
      rec.continuous = false
      rec.interimResults = true
      rec.lang = 'en-US'
      rec.onresult = (e: any) => {
        let final = ''
        for (let i = e.resultIndex; i < e.results.length; ++i) {
          const transcript = e.results[i][0].transcript
          if (e.results[i].isFinal) final += transcript
        }
        if (final) onText(final)
      }
      rec.onend = () => setListening(false)
      recRef.current = rec
    }
  }, [])
  const toggle = () => {
    if (!recRef.current) return alert('Speech recognition not supported in this browser.')
    if (listening) { recRef.current.stop(); setListening(false) } else { recRef.current.start(); setListening(true) }
  }
  return (
    <button className={`btn ${listening ? 'bg-red-600 text-white' : 'btn-primary'}`} onClick={toggle}>
      {listening ? 'Stop' : 'Speak'}
    </button>
  )
}
