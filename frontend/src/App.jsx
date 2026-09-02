import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Footer from './components/Footer'
import Header from './components/Header'
import ChatPage from './pages/ChatPage'
import { useDocumentAssistant } from './hooks/useDocumentAssistant'

function AppLayout() {
  const healthState = useDocumentAssistant()
  return <div className="min-vh-100 bg-light d-flex flex-column"><Header health={healthState.health} onNewChat={healthState.newChat} /><Routes><Route path="*" element={<ChatPage assistant={healthState} />} /></Routes><Footer /></div>
}

export default function App() {
  return <BrowserRouter><AppLayout /></BrowserRouter>
}
