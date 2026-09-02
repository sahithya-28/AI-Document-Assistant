import LoadingSpinner from './LoadingSpinner'

export default function QuestionInput({ question, setQuestion, onAsk, asking, disabled }) {
  function submit(event) { event.preventDefault(); onAsk() }
  return <form className="card shadow-sm border-0" onSubmit={submit}><div className="card-body">
    <label htmlFor="question" className="form-label fw-semibold">Ask your documents</label>
    <textarea id="question" className="form-control" rows="3" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="For example, how does authentication work?" disabled={asking} />
    <div className="d-flex justify-content-between align-items-center mt-3 gap-2"><span className="small text-secondary">Answers are grounded in indexed documents.</span><button className="btn btn-primary" disabled={asking || disabled}>{asking ? <LoadingSpinner label="Thinking" /> : 'Ask assistant'}</button></div>
  </div></form>
}
