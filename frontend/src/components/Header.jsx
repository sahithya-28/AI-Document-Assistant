export default function Header({ health, onNewChat }) {
  const connected = health.status === 'healthy' || health.status === 'ok' || health.status === 'degraded'
  return (
    <header className="border-bottom bg-white px-4 py-3 d-flex flex-wrap justify-content-between align-items-center gap-2">
      <div>
        <h1 className="h4 mb-0 text-primary">Document Assistant</h1>
        <p className="small text-secondary mb-0">Grounded answers from your uploaded PDFs</p>
      </div>
      <div className="d-flex align-items-center gap-2"><button type="button" className="btn btn-outline-primary btn-sm" onClick={onNewChat}>New chat</button><span className={`badge text-bg-${connected ? 'success' : health.status === 'checking' ? 'secondary' : 'warning'}`}>
        {health.status === 'degraded' ? 'Backend connected (limited)' : connected ? 'Backend connected' : health.status === 'checking' ? 'Checking backend' : 'Backend unavailable'}
      </span></div>
    </header>
  )
}
