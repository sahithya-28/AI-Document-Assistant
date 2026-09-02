import { useState } from 'react'
import LoadingSpinner from './LoadingSpinner'

export default function McpPanel({ connecting, onConnect }) {
  const [folder, setFolder] = useState('')
  const [repository, setRepository] = useState('')
  const [branch, setBranch] = useState('')
  return <section className="card shadow-sm border-0"><div className="card-body"><h2 className="h6">Connect a source</h2><p className="small text-secondary">Index a configured local folder or GitHub repository.</p>
    <div className="vstack gap-2"><input className="form-control form-control-sm" value={folder} onChange={(event) => setFolder(event.target.value)} placeholder="Local folder path" disabled={connecting} /><button className="btn btn-outline-primary btn-sm" disabled={connecting} onClick={() => onConnect('filesystem', folder)}>{connecting ? <LoadingSpinner label="Indexing" /> : 'Connect local folder'}</button>
    <input className="form-control form-control-sm" value={repository} onChange={(event) => setRepository(event.target.value)} placeholder="owner/repository or GitHub URL" disabled={connecting} /><input className="form-control form-control-sm" value={branch} onChange={(event) => setBranch(event.target.value)} placeholder="Branch (optional)" disabled={connecting} /><button className="btn btn-outline-dark btn-sm" disabled={connecting} onClick={() => onConnect('github', repository, branch)}>{connecting ? <LoadingSpinner label="Indexing" /> : 'Connect GitHub repository'}</button></div>
  </div></section>
}
