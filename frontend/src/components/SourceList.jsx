export default function SourceList({ sources }) {
  if (!sources?.length) return null
  return <section className="border-top pt-3 mt-3"><h3 className="h6">Sources</h3><div className="list-group list-group-flush">{sources.map((source, index) => <div className="list-group-item px-0" key={`${source.chunk_id}-${index}`}><div className="fw-semibold">{source.source}</div><small className="text-secondary">{source.file_path || `Page ${source.page_number ?? '—'}`}{source.language ? ` · ${source.language}` : ''}{source.start_line ? ` · Lines ${source.start_line}${source.end_line ? `–${source.end_line}` : ''}` : ''}</small></div>)}</div></section>
}
