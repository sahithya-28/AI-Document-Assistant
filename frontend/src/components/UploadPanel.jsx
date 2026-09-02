import { useRef } from 'react'
import LoadingSpinner from './LoadingSpinner'

export default function UploadPanel({ uploading, progress, onUpload }) {
  const inputRef = useRef(null)
  async function submit(event) {
    event.preventDefault()
    if (inputRef.current?.files?.length) {
      const succeeded = await onUpload(Array.from(inputRef.current.files))
      if (succeeded) inputRef.current.value = ''
    }
  }
  return <section className="card shadow-sm border-0"><div className="card-body">
    <h2 className="h6">Upload documents</h2>
    <p className="small text-secondary">PDF documents or ZIP software projects. Uploads are extracted, scanned, and indexed.</p>
    <form onSubmit={submit}>
      <input ref={inputRef} className="form-control form-control-sm mb-3" type="file" accept="application/pdf,.pdf,application/zip,.zip" multiple disabled={uploading} />
      {uploading && <div className="progress mb-3" role="progressbar" aria-label="Upload progress"><div className="progress-bar" style={{ width: `${progress}%` }}>{progress}%</div></div>}
      <button className="btn btn-primary btn-sm w-100" disabled={uploading}>{uploading ? <LoadingSpinner label="Uploading · extracting · scanning · indexing" /> : 'Upload PDFs or ZIPs'}</button>
    </form>
  </div></section>
}
