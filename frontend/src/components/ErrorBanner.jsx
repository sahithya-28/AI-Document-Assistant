export default function ErrorBanner({ message, onDismiss }) {
  if (!message) return null
  return <div className="alert alert-danger alert-dismissible" role="alert">{message}<button type="button" className="btn-close" onClick={onDismiss} aria-label="Dismiss error" /></div>
}
