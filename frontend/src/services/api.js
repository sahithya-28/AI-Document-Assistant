import axios from 'axios'

export const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001/api'
export const maxUploadSize = Number(import.meta.env.VITE_MAX_UPLOAD_SIZE || 104857600)

const api = axios.create({
  baseURL: apiBaseUrl,
  timeout: 65000,
})

const uploadTimeout = Number(import.meta.env.VITE_UPLOAD_TIMEOUT_MS || 900000)

export async function healthCheck() {
  const { data } = await api.get('/health')
  return data
}

export async function uploadDocument(files, onUploadProgress) {
  const formData = new FormData()
  files.forEach((file) => formData.append('files', file))
  const { data } = await api.post('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress,
    timeout: uploadTimeout,
  })
  return data
}

export async function askQuestion(question, sessionId) {
  const { data } = await api.post('/ask', { question, ...(sessionId ? { session_id: sessionId } : {}) })
  return data
}

export async function getSession(sessionId) {
  const { data } = await api.get(`/session/${encodeURIComponent(sessionId)}`)
  return data
}

export async function deleteSession(sessionId) {
  await api.delete(`/session/${encodeURIComponent(sessionId)}`)
}

export async function connectLocalFolder(folderPath) {
  const { data } = await api.post('/mcp/filesystem', { folder_path: folderPath })
  return data
}

export async function connectGitHubRepository(repository, branch) {
  const { data } = await api.post('/mcp/github', { repository, ...(branch ? { branch } : {}) })
  return data
}

export function userFacingError(error, fallback) {
  if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.'
  if (!error.response) return 'Unable to reach the backend. Confirm that it is running.'
  if (error.response.status === 503) return error.response.data?.detail || 'A required backend service is unavailable. Please try again later.'
  return error.response.data?.detail || fallback
}
