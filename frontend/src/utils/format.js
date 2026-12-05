const toDate = (s) => (typeof s === 'string' && s.length === 10 ? new Date(`${s}T00:00:00`) : new Date(s))

export const fmtDate = (s) =>
  s ? toDate(s).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }) : 'None'
export const fmtShortDate = (s) =>
  s ? toDate(s).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' }) : 'None'
export const fmtTime = (s) =>
  s ? toDate(s).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : ''
export const fmtDateTime = (s) => (s ? `${fmtShortDate(s)}, ${fmtTime(s)}` : 'None')
export const fmtRange = (a, b) => (a ? `${fmtShortDate(a)}, ${fmtTime(a)} to ${fmtTime(b)}` : 'None')

/** "09:00" -> "9:00 AM" */
export const fmtClock = (hhmm) => {
  if (!hhmm) return ''
  const [h, m] = hhmm.split(':').map(Number)
  return new Date(2000, 0, 1, h, m).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
}

export const fmtWait = (hours) => {
  if (hours === null || hours === undefined) return 'None'
  if (hours < 1) return `${Math.round(hours * 60)} min`
  if (hours < 48) return `${hours.toFixed(1)} h`
  return `${(hours / 24).toFixed(1)} days`
}

export const toLocalInput = (d) => {
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export const toDateInput = (d) => toLocalInput(d).slice(0, 10)

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export const URGENCY = {
  low: { label: 'Routine', points: 25, cls: 'bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-200' },
  medium: { label: 'Soon', points: 50, cls: 'bg-sky-100 text-sky-800 dark:bg-sky-400/15 dark:text-sky-200' },
  high: { label: 'Urgent', points: 75, cls: 'bg-amber-100 text-amber-800 dark:bg-amber-400/15 dark:text-amber-200' },
  critical: { label: 'Critical', points: 100, cls: 'bg-rose-100 text-rose-700 dark:bg-rose-400/15 dark:text-rose-200' },
}

export const STATUS = {
  pending: { label: 'Pending', cls: 'bg-amber-100 text-amber-800 dark:bg-amber-400/15 dark:text-amber-200' },
  recommended: { label: 'Awaiting confirmation', cls: 'bg-brand-100 text-brand-800 dark:bg-brand-400/20 dark:text-brand-100' },
  confirmed: { label: 'Confirmed', cls: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-200' },
  completed: { label: 'Completed', cls: 'bg-teal-100 text-teal-800 dark:bg-teal-400/15 dark:text-teal-200' },
  rejected: { label: 'Rejected', cls: 'bg-rose-100 text-rose-700 dark:bg-rose-400/15 dark:text-rose-200' },
  cancelled: { label: 'Cancelled', cls: 'bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300' },
  proposed: { label: 'Proposed', cls: 'bg-brand-100 text-brand-800 dark:bg-brand-400/20 dark:text-brand-100' },
  accepted: { label: 'Accepted', cls: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-200' },
  overridden: { label: 'Overridden', cls: 'bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-200' },
  preview: { label: 'Preview', cls: 'bg-brand-100 text-brand-800 dark:bg-brand-400/20 dark:text-brand-100' },
}
