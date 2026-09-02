import AnswerCard from '../components/AnswerCard'
import ConversationHistory from '../components/ConversationHistory'
import ErrorBanner from '../components/ErrorBanner'
import QuestionInput from '../components/QuestionInput'
import Sidebar from '../components/Sidebar'

export default function ChatPage({ assistant }) {
  return <div className="container-fluid p-4"><div className="row g-4"><Sidebar documents={assistant.documents} uploading={assistant.uploading} progress={assistant.uploadProgress} onUpload={assistant.upload} onConnectMcp={assistant.connectMcp} /><main className="col-lg-8 col-xl-9"><div className="vstack gap-3">{assistant.notice && <div className="alert alert-success mb-0">{assistant.notice}</div>}<ErrorBanner message={assistant.error} onDismiss={() => assistant.setError('')} /><QuestionInput question={assistant.question} setQuestion={assistant.setQuestion} onAsk={assistant.ask} asking={assistant.asking} disabled={!assistant.documents.length} /><ConversationHistory messages={assistant.history} /><AnswerCard answer={assistant.answer} /></div></main></div></div>
}
