import React, { useEffect, useState } from 'react'
import { adminUpload, deleteDoc, listDocs, adminTTSGet, adminTTSSet } from '../api'

type DocItem = { doc_id: string, name: string, source_path?: string, chunks: number, added_at: number }
type Registry = { documents: DocItem[] }

export default function AdminPage() {
  const [username, setUsername] = useState(localStorage.getItem('adminUser') || 'ASIPL2485')
  const [password, setPassword] = useState(localStorage.getItem('adminPass') || 'JaiMataDi@12')
  const [files, setFiles] = useState<FileList | null>(null)
  const [registry, setRegistry] = useState<Registry>({ documents: [] })
  const [loading, setLoading] = useState(false)
  const [msg, setMsg] = useState('')
  const [ttsProvider, setTtsProvider] = useState('azure')
  const [voiceParvati, setVoiceParvati] = useState('en-IN-NeerjaNeural')
  const [voiceAavash, setVoiceAavash] = useState('en-IN-PrabhatNeural')
  const [isAuthenticated, setIsAuthenticated] = useState(false)

  const refresh = async () => {
    try {
      const reg = await listDocs({username, password})
      setRegistry(reg)
    } catch (e: any) { setMsg(e.message || 'Error'); }
  }

  useEffect(() => {
    if (isAuthenticated) {
      refresh()
      ;(async ()=>{
        try {
          const cfg = await adminTTSGet({username, password})
          setTtsProvider(cfg.provider); setVoiceParvati(cfg.voices?.parvati||''); setVoiceAavash(cfg.voices?.aavash||'')
        } catch (e) { console.warn('Failed to load TTS config', e) }
      })()
    }
  }, [isAuthenticated])

  const handleLogin = async () => {
    setMsg('')
    if (!username || !password) { setMsg('Enter username and password'); return }
    setLoading(true)
    try {
      // attempt to fetch docs as a credential check
      const reg = await listDocs({username, password})
      setRegistry(reg)
      localStorage.setItem('adminUser', username)
      localStorage.setItem('adminPass', password)
      setIsAuthenticated(true)
      setMsg('Logged in')
    } catch (e: any) {
      setMsg(e.message || 'Login failed')
      setIsAuthenticated(false)
    } finally { setLoading(false) }
  }

  const handleLogout = () => {
    setIsAuthenticated(false)
    localStorage.removeItem('adminUser')
    localStorage.removeItem('adminPass')
    setMsg('Logged out')
  }

  const ingest = async () => {
    if (!files || files.length === 0) return
    setLoading(true); setMsg('')
    try {
      await adminUpload(Array.from(files), {username, password})
      setFiles(null)
      await refresh()
      setMsg('Uploaded & indexed successfully.')
    } catch (e: any) { setMsg(e.message || 'Error') } finally { setLoading(false) }
  }

  const del = async (id: string) => {
    if (!confirm('Delete this document (all chunks)?')) return
    setLoading(true); setMsg('')
    try {
      await deleteDoc(id, {username, password})
      await refresh()
      setMsg('Deleted.')
    } catch (e: any) { setMsg(e.message || 'Error') } finally { setLoading(false) }
  }

  const saveTTS = async () => {
    setLoading(true); setMsg('')
    try {
      await adminTTSSet({username, password}, { provider: ttsProvider, voices: { parvati: voiceParvati, aavash: voiceAavash } })
      setMsg('TTS settings updated.')
    } catch (e: any) { setMsg(e.message || 'Error') } finally { setLoading(false) }
  }

  return (
    <main className="container py-6">
      <div className="grid md:grid-cols-3 gap-6">
        <div className="md:col-span-2 card p-4 space-y-4">
          <h2 className="font-semibold text-lg">Admin — Document Manager</h2>

          {/* Login form - always visible */}
          <div className="grid grid-cols-3 gap-2">
            <input className="input" placeholder="Admin username" value={username} onChange={e=>{ setUsername(e.target.value); }} />
            <input type="password" className="input" placeholder="Password" value={password} onChange={e=>{ setPassword(e.target.value); }} />
            {!isAuthenticated ? (
              <button className="btn btn-primary" onClick={handleLogin} disabled={!username || !password || loading}>{loading ? 'Connecting...' : 'Login'}</button>
            ) : (
              <div className="flex space-x-2">
                <button className="btn btn-ghost" onClick={refresh} disabled={loading}>Refresh</button>
                <button className="btn btn-secondary" onClick={handleLogout}>Logout</button>
              </div>
            )}
          </div>

          {!isAuthenticated && (
            <div className="p-3 text-sm text-gray-600">Please login with admin credentials to view/upload documents and manage TTS settings.</div>
          )}

          {isAuthenticated && (
            <>
              <div className="grid md:grid-cols-2 gap-4">
                <div className="card p-3">
                  <h3 className="font-medium">Upload & Ingest</h3>
                  <input type="file" multiple accept=".pdf,.txt,.md" onChange={e=>setFiles(e.target.files)} className="mt-2" />
                  <div className="text-xs text-gray-500 mt-1">Supported: .pdf, .txt, .md</div>
                  <button className="btn btn-primary mt-3" onClick={ingest} disabled={loading}>Ingest</button>
                </div>
                <div className="card p-3">
                  <h3 className="font-medium">Voice Personas (Parvati & Aavash)</h3>
                  <label className="block text-sm mt-2">Provider</label>
                  <select className="input" value={ttsProvider} onChange={e=>setTtsProvider(e.target.value)}>
                    <option value="azure">Azure Speech</option>
                    <option value="polly">AWS Polly</option>
                    <option value="gcloud">Google TTS</option>
                    <option value="elevenlabs">ElevenLabs</option>
                  </select>
                  <label className="block text-sm mt-3">Parvati voice (Female)</label>
                  <input className="input" placeholder="e.g., en-IN-NeerjaNeural" value={voiceParvati} onChange={e=>setVoiceParvati(e.target.value)} />
                  <label className="block text-sm mt-3">Aavash voice (Male)</label>
                  <input className="input" placeholder="e.g., en-IN-PrabhatNeural" value={voiceAavash} onChange={e=>setVoiceAavash(e.target.value)} />
                  <div className="text-xs text-gray-500 mt-2">For ElevenLabs, paste VOICE_IDs here.</div>
                  <button className="btn btn-primary mt-3" onClick={saveTTS} disabled={loading}>Save</button>
                </div>
              </div>

              {msg && <div className="p-2 bg-yellow-50 border border-yellow-200 rounded">{msg}</div>}

              <h3 className="font-medium pt-2">Indexed Documents</h3>
              <div className="overflow-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-gray-600"><th className="py-2">Name</th><th>Chunks</th><th>Added</th><th>Action</th></tr></thead>
                  <tbody>
                    {registry.documents.map(d => (
                      <tr key={d.doc_id} className="border-t">
                        <td className="py-2">{d.name}</td>
                        <td>{d.chunks}</td>
                        <td>{new Date(d.added_at*1000).toLocaleString()}</td>
                        <td><button className="btn bg-red-600 text-white" onClick={()=>del(d.doc_id)}>Delete</button></td>
                      </tr>
                    ))}
                    {registry.documents.length === 0 && <tr><td className="py-3 text-gray-500" colSpan={4}>No documents indexed yet.</td></tr>}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
        <aside className="card p-4">
          <h3 className="font-semibold">Guidelines</h3>
          <ul className="list-disc pl-5 text-sm text-gray-700 space-y-1">
            <li>Only upload company-approved policy documents.</li>
            <li>Re-upload documents after major policy changes.</li>
            <li>Do not share admin credentials.</li>
          </ul>
        </aside>
      </div>
    </main>
  )
}
