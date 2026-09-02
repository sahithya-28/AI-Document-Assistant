export default function DocumentList({ documents }) {
  return <section className="card shadow-sm border-0"><div className="card-body">
    <div className="d-flex justify-content-between align-items-center"><h2 className="h6 mb-0">Indexed documents</h2><span className="badge text-bg-secondary">{documents.length}</span></div>
    {documents.length ? <ul className="list-group list-group-flush mt-2">{documents.map((document, index) => <li className="list-group-item px-0" key={`${document.filename}-${index}`}><div className="small fw-semibold text-truncate">{document.filename}</div><div className="small text-secondary">{document.source_type ? `${document.source_type} · ${document.files_indexed} files` : `${document.pages ?? '—'} page(s)`}</div></li>)}</ul> : <p className="small text-secondary mb-0 mt-3">No documents indexed yet.</p>}
  </div></section>
}
