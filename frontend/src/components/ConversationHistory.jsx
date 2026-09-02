export default function ConversationHistory({ messages }) {
  if (!messages?.length) return null
  return <section className="card border-0 shadow-sm"><div className="card-body"><h2 className="h6">Conversation</h2><div className="vstack gap-3">{messages.map((item, index) => <div key={`${item.message_id || index}-${item.role}`}><div className="small fw-semibold text-secondary text-capitalize">{item.role}</div><div className="text-break" style={{ whiteSpace: 'pre-wrap' }}>{item.message}</div></div>)}</div></div></section>
}
