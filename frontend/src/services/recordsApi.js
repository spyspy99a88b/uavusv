const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8001'

export async function listRecords() {
  const response = await fetch(`${API_BASE}/api/records`)
  ensureOk(response)
  return response.json()
}

export async function createRecord(payload) {
  const response = await fetch(`${API_BASE}/api/records`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  ensureOk(response)
  return response.json()
}

export async function updateRecord(id, payload) {
  const response = await fetch(`${API_BASE}/api/records/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  ensureOk(response)
  return response.json()
}

export async function deleteRecord(id) {
  const response = await fetch(`${API_BASE}/api/records/${id}`, {
    method: 'DELETE',
  })
  ensureOk(response)
  return response.json()
}

function ensureOk(response) {
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`)
  }
}
