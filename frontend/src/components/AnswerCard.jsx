import SourceList from './SourceList'

export default function AnswerCard({ answer }) {
  if (!answer) return <div className="card border-0 shadow-sm"><div className="card-body text-center py-5 text-secondary">Upload a PDF, then ask a question to receive a grounded answer.</div></div>
  return <article className="card border-0 shadow-sm"><div className="card-body"><div className="d-flex justify-content-between gap-3"><h2 className="h6 text-secondary">Your question</h2><small className="text-secondary text-nowrap">{answer.timestamp}</small></div><p className="fw-semibold">{answer.question}</p><h2 className="h6 text-secondary">Answer</h2><p className="mb-0 text-break" style={{ whiteSpace: 'pre-wrap' }}>{answer.answer}</p><SourceList sources={answer.sources} /></div></article>
}
