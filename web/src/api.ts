const BASE = '' // nginx reverse-proxies /api to backend

export async function chat(message: string, history: {role: string, content: string}[] = []) {
  const res = await fetch(`/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, history })
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<{answer: string}>
}

function authHeader(username: string, password: string) {
  return { 'Authorization': 'Basic ' + btoa(`${username}:${password}`) }
}

export async function adminUpload(files: File[], creds: {username: string, password: string}) {
  const form = new FormData()
  files.forEach(f => form.append('files', f))
  const res = await fetch(`/api/admin/upload`, {
    method: 'POST',
    headers: authHeader(creds.username, creds.password),
    body: form
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listDocs(creds: {username: string, password: string}) {
  const res = await fetch(`/api/admin/docs`, { headers: authHeader(creds.username, creds.password) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function deleteDoc(docId: string, creds: {username: string, password: string}) {
  const res = await fetch(`/api/admin/docs/${docId}`, { method: 'DELETE', headers: authHeader(creds.username, creds.password) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function adminTTSGet(creds: {username: string, password: string}) {
  const res = await fetch(`/api/admin/tts`, { headers: authHeader(creds.username, creds.password) })
  if (!res.ok) throw new Error(await res.text())
  return res.json() as Promise<{provider: string, voices: Record<string,string>}>
}

export async function adminTTSSet(creds: {username: string, password: string}, payload: {provider?: string, voices?: Record<string,string>}) {
  const res = await fetch(`/api/admin/tts`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...authHeader(creds.username, creds.password) },
    body: JSON.stringify(payload)
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}
