import { useEffect, useState } from 'react'
import { AlertCircle, Loader2, X } from 'lucide-react'
import { STATUS, URGENCY } from '../utils/format.js'

export function Card({ className = '', children, ...rest }) {
  return <div className={`glass rounded-2xl ${className}`} {...rest}>{children}</div>
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <p className="muted mt-1 max-w-2xl text-sm">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function StatCard({ label, value, hint, icon: Icon, tone = 'brand' }) {
  const tones = {
    brand: 'bg-brand-100 text-brand-700 dark:bg-brand-400/20 dark:text-brand-100',
    amber: 'bg-amber-100 text-amber-700 dark:bg-amber-400/15 dark:text-amber-200',
    green: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-400/15 dark:text-emerald-200',
    rose: 'bg-rose-100 text-rose-700 dark:bg-rose-400/15 dark:text-rose-200',
    teal: 'bg-teal-100 text-teal-700 dark:bg-teal-400/15 dark:text-teal-200',
  }
  return (
    <Card className="p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="muted text-sm font-semibold">{label}</p>
          <p className="mt-1 text-3xl font-extrabold tabular-nums tracking-tight">{value}</p>
          {hint && <p className="muted mt-1 text-xs">{hint}</p>}
        </div>
        {Icon && (
          <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${tones[tone]}`}>
            <Icon className="h-5 w-5" />
          </span>
        )}
      </div>
    </Card>
  )
}

export function StatusBadge({ status }) {
  const s = STATUS[status] || { label: status, cls: 'bg-slate-100 text-slate-700' }
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${s.cls}`}>{s.label}</span>
}

export function UrgencyBadge({ level }) {
  const u = URGENCY[level] || URGENCY.medium
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${u.cls}`}>{u.label}</span>
}

export function Spinner({ className = 'h-5 w-5' }) {
  return <Loader2 className={`animate-spin ${className}`} aria-hidden="true" />
}

export function Loading({ label = 'Loading' }) {
  return (
    <div className="muted flex items-center justify-center gap-2 py-16 text-sm" role="status">
      <Spinner /> {label}
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <Card className="flex flex-col items-center gap-3 p-8 text-center">
      <AlertCircle className="h-8 w-8 text-rose-500" />
      <p className="max-w-md text-sm">{message}</p>
      {onRetry && <button className="btn-soft" onClick={onRetry}>Try again</button>}
    </Card>
  )
}

export function Empty({ icon: Icon, title, text, action }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      {Icon && <span className="mb-1 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 text-brand-600 dark:bg-white/10 dark:text-brand-200"><Icon className="h-6 w-6" /></span>}
      <p className="font-bold">{title}</p>
      {text && <p className="muted max-w-sm text-sm">{text}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function Field({ label, hint, error, children, htmlFor, className = '' }) {
  return (
    <div className={className}>
      {label && <label className="label" htmlFor={htmlFor}>{label}</label>}
      {children}
      {error ? <p className="mt-1 text-xs text-rose-600 dark:text-rose-300">{error}</p> : hint && <p className="hint">{hint}</p>}
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer, wide = false }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-6" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-brand-900/40 backdrop-blur-sm" onClick={onClose} />
      <div className={`glass-strong relative flex max-h-[92vh] w-full flex-col rounded-t-3xl sm:rounded-2xl ${wide ? 'sm:max-w-3xl' : 'sm:max-w-lg'}`}>
        <div className="flex items-center justify-between gap-4 border-b border-brand-100 px-5 py-4 dark:border-white/10">
          <h2 className="text-lg font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="btn-ghost btn-sm !px-2"><X className="h-4 w-4" /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-brand-100 px-5 py-4 dark:border-white/10">{footer}</div>}
      </div>
    </div>
  )
}

/** Ask for an optional or required text (reject reasons, cancel reasons, notes). */
export function PromptModal({ open, title, label, placeholder, confirmLabel, required = false, danger = false, busy, onConfirm, onClose }) {
  return <PromptInner key={open ? 'o' : 'c'} {...{ open, title, label, placeholder, confirmLabel, required, danger, busy, onConfirm, onClose }} />
}

function PromptInner({ open, title, label, placeholder, confirmLabel = 'Confirm', required, danger, busy, onConfirm, onClose }) {
  const [text, setText] = useState('')
  const invalid = required && text.trim().length < 3
  return (
    <Modal open={open} onClose={onClose} title={title}
      footer={<>
        <button className="btn-ghost" onClick={onClose}>Keep as is</button>
        <button className={danger ? 'btn-danger' : 'btn-primary'} disabled={invalid || busy} onClick={() => onConfirm(text.trim())}>
          {busy && <Spinner className="h-4 w-4" />}{confirmLabel}
        </button>
      </>}>
      <Field label={label} hint={required ? 'Required. This is saved in the audit log.' : 'Optional'} htmlFor="prompt-text">
        <textarea id="prompt-text" className="input min-h-[96px]" value={text} placeholder={placeholder}
          onChange={(e) => setText(e.target.value)} autoFocus />
      </Field>
    </Modal>
  )
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex max-w-full overflow-x-auto rounded-xl bg-brand-100/70 p-1 dark:bg-white/10" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={`whitespace-nowrap rounded-lg px-3.5 py-1.5 text-sm font-semibold transition-colors ${
            value === o.value ? 'bg-white text-brand-700 shadow-sm dark:bg-brand-600 dark:text-white' : 'muted hover:text-brand-700 dark:hover:text-white'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function DataTable({ columns, rows, rowKey = 'id', empty }) {
  if (!rows?.length) return empty || null
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>{columns.map((c) => <th key={c.key} className={c.className}>{c.header}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[rowKey]}>
              {columns.map((c) => <td key={c.key} className={c.className}>{c.render ? c.render(row) : row[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
