export function LogoMark({ className = 'h-9 w-9' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="9" className="fill-brand-600" />
      <path d="M13 7h6v6h6v6h-6v6h-6v-6H7v-6h6z" fill="white" />
    </svg>
  )
}

export function Brand({ compact = false }) {
  return (
    <div className="flex items-center gap-3">
      <LogoMark />
      {!compact && (
        <div className="leading-tight">
          <p className="text-base font-extrabold tracking-tight">Jeevan HealthCare</p>
          <p className="muted text-xs font-medium">Appointment management</p>
        </div>
      )}
    </div>
  )
}
