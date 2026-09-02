export default function LoadingSpinner({ label }) {
  return <span className="d-inline-flex align-items-center gap-2"><span className="spinner-border spinner-border-sm" aria-hidden="true" />{label}</span>
}
