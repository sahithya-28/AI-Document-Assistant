import { useEffect, useState } from 'react'
import { askQuestion, connectGitHubRepository, connectLocalFolder, deleteSession, getSession, healthCheck, maxUploadSize, uploadDocument, userFacingError } from '../services/api'

export function useDocumentAssistant() {
  const [documents, setDocuments] = useState([])
  const [health, setHealth] = useState({ status: 'checking' })
  const [answer, setAnswer] = useState(null)
  const [history, setHistory] = useState([])
  const [sessionId, setSessionId] = useState(() => localStorage.getItem('document_assistant_session_id') || '')
  const [question, setQuestion] = useState('')
  const [uploading, setUploading] = useState(false)
  const [asking, setAsking] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    healthCheck().then(setHealth).catch(() => setHealth({ status: 'unavailable' }))
  }, [])

  useEffect(() => {
    if (!sessionId) return
    getSession(sessionId).then((response) => setHistory(response.messages || [])).catch(() => {
      localStorage.removeItem('document_assistant_session_id')
      setSessionId('')
    })
  }, [sessionId])

  async function upload(files) {
    const supportedFiles = files.filter((file) => /\.(pdf|zip)$/i.test(file.name))
    if (!supportedFiles.length) {
      setError('Choose at least one PDF document or ZIP project to upload.')
      return false
    }
    const oversizedFile = supportedFiles.find((file) => file.size > maxUploadSize)
    if (oversizedFile) {
      const maximumMebibytes = Math.round(maxUploadSize / (1024 * 1024))
      setError(`${oversizedFile.name} exceeds the maximum allowed size of ${maximumMebibytes} MiB.`)
      return false
    }
    setError('')
    setNotice('')
    setUploading(true)
    setUploadProgress(0)
    try {
      setNotice('Uploading and indexing documents…')
      const response = await uploadDocument(supportedFiles, (event) => {
        if (event.total) {
          const progress = Math.round((event.loaded * 100) / event.total)
          setUploadProgress(progress)
          if (progress === 100) setNotice('Upload complete. Indexing is still running…')
        }
      })
      setDocuments((current) => [...current, ...(response.documents || [])])
      setNotice(`${response.documents?.length || supportedFiles.length} upload(s) indexed successfully.`)
      return true
    } catch (requestError) {
      setError(userFacingError(requestError, 'The document upload failed.'))
      return false
    } finally {
      setUploading(false)
    }
  }

  async function ask() {
    const trimmedQuestion = question.trim()
    if (!trimmedQuestion) {
      setError('Enter a question before asking the assistant.')
      return
    }
    if (!documents.length) {
      setError('Upload and index a PDF before asking a question.')
      return
    }
    setError('')
    setNotice('')
    setAsking(true)
    try {
      const response = await askQuestion(trimmedQuestion, sessionId)
      setSessionId(response.session_id)
      localStorage.setItem('document_assistant_session_id', response.session_id)
      setAnswer({ ...response, timestamp: new Date().toLocaleString() })
      setHistory((current) => [...current, { role: 'user', message: trimmedQuestion }, { role: 'assistant', message: response.answer }])
    } catch (requestError) {
      setError(userFacingError(requestError, 'Unable to generate an answer.'))
    } finally {
      setAsking(false)
    }
  }

  async function newChat() {
    if (sessionId) {
      try { await deleteSession(sessionId) } catch { /* Expired sessions are already cleared server-side. */ }
    }
    localStorage.removeItem('document_assistant_session_id')
    setSessionId('')
    setHistory([])
    setAnswer(null)
    setQuestion('')
    setNotice('Started a new conversation.')
  }

  async function connectMcp(sourceType, value, branch = '') {
    if (!value.trim()) { setError(sourceType === 'github' ? 'Enter a GitHub owner/repository or URL.' : 'Enter a local folder path.'); return false }
    setError(''); setNotice(`Connecting and indexing ${sourceType === 'github' ? 'GitHub repository' : 'local folder'}…`); setUploading(true)
    try {
      const response = sourceType === 'github'
        ? await connectGitHubRepository(value.trim(), branch.trim())
        : await connectLocalFolder(value.trim())
      const name = response.repository || response.source
      setDocuments((current) => [...current, { filename: name, pages: null, files_indexed: response.files_indexed, source_type: sourceType }])
      setNotice(`${response.files_indexed} ${sourceType} file(s) indexed.`)
      return true
    } catch (requestError) {
      setError(userFacingError(requestError, `Unable to index the ${sourceType} source.`)); return false
    } finally { setUploading(false) }
  }

  return {
    documents, health, answer, history, sessionId, question, uploading, asking, uploadProgress, error, notice,
    setQuestion, setError, upload, ask, newChat, connectMcp,
  }
}
