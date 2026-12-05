import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ListOrdered, Play, ShieldCheck, X } from 'lucide-react'
import { api } from '../../api/client.js'
import OverrideModal from '../../components/OverrideModal.jsx'
import { RecommendationCard } from '../../components/Recommendation.jsx'
import { Card, DataTable, Empty, ErrorState, Loading, Modal, PageHeader, PromptModal, Spinner, UrgencyBadge } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtClock, fmtShortDate, fmtTime, fmtWait } from '../../utils/format.js'

export default function Queue() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api('/admin/queue'))
  const [autoConfirm, setAutoConfirm] = useState(false)
  const [running, setRunning] = useState(false)
  const [detail, setDetail] = useState(null)
  const [rejecting, setRejecting] = useState(null)
  const [overriding, setOverriding] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const run = async () => {
    setRunning(true)
    try {
      const res = await api('/admin/scheduler/run', { method: 'POST', body: { auto_confirm: autoConfirm } })
      const blocked = res.unschedulable.length
      toast.success(`${res.recommended} ${autoConfirm ? 'appointments confirmed' : 'recommendations created'}${blocked ? `, ${blocked} could not be placed` : ''}`)
      reload()
    } catch (e) { toast.error(e.message) } finally { setRunning(false) }
  }

  const reject = async (reason) => {
    setBusy(true)
    try {
      await api(`/admin/requests/${rejecting.id}/reject`, { method: 'POST', body: { reason } })
      toast.success('Request rejected'); setRejecting(null); reload()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const setUrgency = async (r, urgency) => {
    try { await api(`/admin/requests/${r.id}/urgency`, { method: 'PATCH', body: { urgency } }); reload() }
    catch (e) { toast.error(e.message) }
  }

  const columns = [
    { key: 'rank', header: '#', render: (r) => r.priority.rank ? <span className="font-extrabold tabular-nums">{r.priority.rank}</span> : <span className="muted">None</span> },
    { key: 'patient', header: 'Patient', render: (r) => <div><p className="font-semibold">{r.patient_name}</p><p className="muted text-xs">{r.specialty}, {r.duration_minutes} min</p></div> },
    { key: 'urgency', header: 'Urgency', render: (r) => (
      <select aria-label={`Urgency for request ${r.id}`} className="input !w-auto !px-2 !py-1 text-xs font-semibold" value={r.urgency} onChange={(e) => setUrgency(r, e.target.value)}>
        <option value="low">Routine</option><option value="medium">Soon</option><option value="high">Urgent</option><option value="critical">Critical</option>
      </select>) },
    { key: 'wait', header: 'Waiting', render: (r) => fmtWait(r.waiting_hours) },
    { key: 'window', header: 'Wants', render: (r) => <div><p>{fmtShortDate(r.preferred_date)}</p><p className="muted text-xs">{fmtClock(r.window_start)} to {fmtClock(r.window_end)}</p></div> },
    { key: 'score', header: 'Priority', render: (r) => (
      <div className="min-w-[7rem]">
        <p className="font-extrabold tabular-nums">{r.priority.total_score.toFixed(2)}{r.priority.blocked && <span className="muted ml-1 text-xs font-medium">before fit</span>}</p>
        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-brand-100 dark:bg-white/10"><div className="h-full rounded-full bg-brand-600" style={{ width: `${r.priority.total_score}%` }} /></div>
      </div>) },
    { key: 'slot', header: 'Proposed slot', render: (r) => r.priority.blocked
      ? <span className="text-sm font-semibold text-rose-600 dark:text-rose-300">No feasible slot</span>
      : <div><p className="font-semibold">Dr. {r.priority.doctor_name}</p><p className="muted text-xs">{fmtShortDate(r.priority.slot_start)}, {fmtTime(r.priority.slot_start)}</p></div> },
    { key: 'actions', header: '', render: (r) => (
      <div className="flex gap-2">
        <button className="btn-soft btn-sm" onClick={() => setDetail(r)}>Why</button>
        <button className="btn-soft btn-sm" onClick={() => setOverriding(r)} aria-label="Override"><ShieldCheck className="h-4 w-4" /></button>
        <button className="btn-danger btn-sm" onClick={() => setRejecting(r)} aria-label="Reject request"><X className="h-4 w-4" /></button>
      </div>) },
  ]

  const feasible = data.filter((r) => !r.priority.blocked).length
  const w = data[0]?.priority.weights

  return (
    <>
      <PageHeader title="Appointment queue"
        subtitle="A live preview of how the scheduler would place every pending request. Nothing is booked until you run it."
        actions={<>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={autoConfirm} onChange={(e) => setAutoConfirm(e.target.checked)} />
            Confirm automatically
          </label>
          <button className="btn-primary" onClick={run} disabled={running || feasible === 0}>
            {running ? <Spinner className="h-4 w-4" /> : <Play className="h-4 w-4" />} Run scheduler
          </button>
        </>} />

      <Card className="mb-4 p-4 text-sm">
        <span className="font-bold">Priority score</span> = {w ? <>{w.urgency.toFixed(2)} x urgency + {w.waiting.toFixed(2)} x waiting time + {w.availability.toFixed(2)} x availability fit</> : 'urgency, waiting time and availability fit, weighted'}.
        <span className="muted"> Ties go to the oldest request, then the lowest request ID. Slots must pass specialty, availability, time window, duration and overlap checks first. </span>
        <Link to="/admin/settings" className="font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">Change weights</Link>
        <span className="muted"> or </span>
        <Link to="/admin/capacity" className="font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">see why requests are blocked</Link>.
      </Card>

      <Card className="overflow-hidden">
        <DataTable columns={columns} rows={data}
          empty={<Empty icon={ListOrdered} title="The queue is empty" text="New patient requests will be ranked here as they arrive." />} />
      </Card>

      <Modal open={Boolean(detail)} onClose={() => setDetail(null)} wide title={detail ? `Request #${detail.id}, ${detail.patient_name}` : ''}>
        {detail && (
          detail.priority.blocked ? (
            <div>
              <p className="rounded-xl bg-rose-50 p-3.5 text-sm dark:bg-rose-400/10">{detail.priority.reason}</p>
              <p className="muted mt-3 text-sm">Urgency {detail.priority.urgency_score}, waiting {detail.priority.waiting_score}. These score before availability fit can be applied.</p>
            </div>
          ) : (
            <RecommendationCard showPatient rec={{ ...detail.priority, status: 'preview', urgency: detail.urgency, patient_name: detail.patient_name, specialty: detail.specialty, queue_rank: detail.priority.rank }} />
          )
        )}
      </Modal>

      <PromptModal open={Boolean(rejecting)} danger required busy={busy} title="Reject this request?" label="Reason shown to the patient"
        placeholder="For example: this service is not offered at the clinic" confirmLabel="Reject request"
        onClose={() => setRejecting(null)} onConfirm={reject} />
      {overriding && <OverrideModal request={overriding} onClose={() => setOverriding(null)} onDone={() => { setOverriding(null); reload() }} />}
    </>
  )
}
