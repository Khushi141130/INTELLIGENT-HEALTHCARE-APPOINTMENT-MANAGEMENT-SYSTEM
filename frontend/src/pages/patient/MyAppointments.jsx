import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarPlus, Check } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, Empty, ErrorState, Loading, PageHeader, PromptModal, Segmented, StatusBadge, UrgencyBadge } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtClock, fmtDate, fmtDateTime, fmtRange, fmtWait } from '../../utils/format.js'

const STEPS = ['Requested', 'Slot proposed', 'Confirmed']
const stepIndex = { pending: 0, recommended: 1, confirmed: 2 }

function Timeline({ status }) {
  const current = stepIndex[status]
  return (
    <ol className="flex items-center gap-2" aria-label="Progress">
      {STEPS.map((label, i) => {
        const done = i < current || (i === current && status === 'confirmed')
        const active = i === current && !done
        return (
          <li key={label} className="flex flex-1 items-center gap-2 last:flex-none">
            <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
              done ? 'bg-emerald-500 text-white' : active ? 'bg-brand-600 text-white' : 'bg-brand-100 text-brand-700 dark:bg-white/10 dark:text-brand-200'}`}>
              {done ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>
            <span className={`whitespace-nowrap text-xs font-semibold ${active || done ? '' : 'muted'}`}>{label}</span>
            {i < STEPS.length - 1 && <span className={`h-0.5 flex-1 rounded ${i < current ? 'bg-emerald-400' : 'bg-brand-100 dark:bg-white/10'}`} />}
          </li>
        )
      })}
    </ol>
  )
}

export default function MyAppointments() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api('/patient/requests'))
  const [tab, setTab] = useState('active')
  const [cancelling, setCancelling] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const isActive = (r) => ['pending', 'recommended', 'confirmed'].includes(r.status)
  const rows = tab === 'active' ? data.filter(isActive) : data

  const cancel = async (note) => {
    setBusy(true)
    try {
      await api(`/patient/requests/${cancelling.id}/cancel`, { method: 'POST', body: { note: note || null } })
      toast.success('Request cancelled')
      setCancelling(null)
      reload()
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title="My appointments" subtitle="Every request, from submission to confirmation."
        actions={<>
          <Segmented value={tab} onChange={setTab} options={[{ value: 'active', label: 'Active' }, { value: 'all', label: 'All history' }]} />
          <Link to="/patient/book" className="btn-primary"><CalendarPlus className="h-4 w-4" /> Book</Link>
        </>} />

      {rows.length === 0 ? (
        <Card><Empty icon={CalendarPlus} title={tab === 'active' ? 'No active requests' : 'No requests yet'}
          text="Book an appointment and it will show up here with live status."
          action={<Link to="/patient/book" className="btn-primary btn-sm">Book appointment</Link>} /></Card>
      ) : (
        <div className="space-y-4">
          {rows.map((r) => (
            <Card key={r.id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-extrabold">{r.specialty}</h2>
                  <p className="muted text-sm">Request #{r.id}, submitted {fmtDateTime(r.created_at)}</p>
                </div>
                <div className="flex items-center gap-2"><UrgencyBadge level={r.urgency} /><StatusBadge status={r.status} /></div>
              </div>

              <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-4">
                <div><dt className="muted text-xs font-semibold">Preferred date</dt><dd className="font-semibold">{fmtDate(r.preferred_date)}</dd></div>
                <div><dt className="muted text-xs font-semibold">Time window</dt><dd className="font-semibold">{fmtClock(r.window_start)} to {fmtClock(r.window_end)}</dd></div>
                <div><dt className="muted text-xs font-semibold">Length</dt><dd className="font-semibold">{r.duration_minutes} minutes</dd></div>
                <div><dt className="muted text-xs font-semibold">Flexibility</dt><dd className="font-semibold">{r.flexibility_days ? `Up to ${r.flexibility_days} day(s) later` : 'Preferred date only'}</dd></div>
              </dl>

              {stepIndex[r.status] !== undefined && <div className="mt-5"><Timeline status={r.status} /></div>}

              {r.status === 'confirmed' && r.appointment && (
                <div className="mt-4 rounded-xl bg-emerald-50 p-3.5 text-sm dark:bg-emerald-400/10">
                  <p className="font-bold">{fmtRange(r.appointment.start_time, r.appointment.end_time)}</p>
                  <p className="muted">Dr. {r.appointment.doctor_name}, {r.appointment.specialty}</p>
                </div>
              )}
              {r.status === 'recommended' && r.recommendation && (
                <div className="mt-4 rounded-xl bg-brand-50 p-3.5 text-sm dark:bg-white/5">
                  <p className="font-bold">Proposed: {fmtRange(r.recommendation.slot_start, r.recommendation.slot_end)} with Dr. {r.recommendation.doctor_name}</p>
                  <p className="muted">Waiting for confirmation. <Link to="/patient/recommendations" className="font-semibold text-brand-600 hover:underline dark:text-brand-300">See why this slot</Link></p>
                </div>
              )}
              {r.status === 'pending' && <p className="muted mt-3 text-sm">In the queue for {fmtWait(r.waiting_hours)}.</p>}
              {r.status === 'rejected' && r.rejection_reason && (
                <p className="mt-4 rounded-xl bg-rose-50 p-3.5 text-sm dark:bg-rose-400/10">The clinic could not schedule this request: {r.rejection_reason}</p>
              )}

              {isActive(r) && (
                <div className="mt-4 border-t border-brand-100 pt-4 dark:border-white/10">
                  <button className="btn-danger btn-sm" onClick={() => setCancelling(r)}>Cancel request</button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      <PromptModal open={Boolean(cancelling)} danger busy={busy} title="Cancel this request?" label="Reason"
        placeholder="Tell the clinic why (optional)" confirmLabel="Cancel request"
        onClose={() => setCancelling(null)} onConfirm={cancel} />
    </>
  )
}
