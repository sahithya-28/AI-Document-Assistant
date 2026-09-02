import DocumentList from './DocumentList'
import McpPanel from './McpPanel'
import UploadPanel from './UploadPanel'

export default function Sidebar(props) {
  return <aside className="col-lg-4 col-xl-3"><div className="vstack gap-3"><UploadPanel {...props} /><McpPanel connecting={props.uploading} onConnect={props.onConnectMcp} /><DocumentList documents={props.documents} /></div></aside>
}
