import { useState } from 'react'
import { ClipboardList } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Loading, PageHeader, PromptModal, Segmented, StatusBadge, UrgencyBadge } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtShortDate, fmtTime } from '../../utils/format.js'

export default function DoctorAppointments() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api('/doctor/appointments'))
  const [tab, setTab] = useState('confirmed')
  const [cancelling, setCancelling] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const rows = tab === 'all' ? data : data.filter((a) => a.status === tab)

  const complete = async (a) => {
    try { await api(`/doctor/appointments/${a.id}/complete`, { method: 'POST' }); toast.success('Marked as completed'); reload() }
    catch (e) { toast.error(e.message) }
  }
  const cancel = async (reason) => {
    setBusy(true)
    try {
      await api(`/doctor/appointments/${cancelling.id}/cancel`, { method: 'POST', body: { reason } })
      toast.success('Appointment cancelled and the request returned to the queue')
      setCancelling(null); reload()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const columns = [
    { key: 'when', header: 'When', render: (a) => <div><p className="font-semibold">{fmtShortDate(a.start_time)}</p><p className="muted text-xs">{fmtTime(a.start_time)} to {fmtTime(a.end_time)}</p></div> },
    { key: 'patient', header: 'Patient', render: (a) => <span className="font-semibold">{a.patient_name}</span> },
    { key: 'duration', header: 'Length', render: (a) => `${a.duration_minutes} min` },
    { key: 'urgency', header: 'Urgency', render: (a) => <UrgencyBadge level={a.urgency} /> },
    { key: 'status', header: 'Status', render: (a) => <StatusBadge status={a.status} /> },
    { key: 'actions', header: '', render: (a) => a.status === 'confirmed' && (
      <div className="flex gap-2">
        <button className="btn-soft btn-sm" onClick={() => complete(a)}>Complete</button>
        <button className="btn-danger btn-sm" onClick={() => setCancelling(a)}>Cancel</button>
      </div>) },
  ]

  return (
    <>
      <PageHeader title="Assigned appointments" subtitle="Visits booked with you."
        actions={<Segmented value={tab} onChange={setTab} options={[
          { value: 'confirmed', label: 'Upcoming' }, { value: 'completed', label: 'Completed' },
          { value: 'cancelled', label: 'Cancelled' }, { value: 'all', label: 'All' }]} />} />
      <Card className="overflow-hidden">
        <DataTable columns={columns} rows={rows}
          empty={<Empty icon={ClipboardList} title="Nothing here" text="Appointments in this view will appear once they are confirmed." />} />
      </Card>
      <PromptModal open={Boolean(cancelling)} danger required busy={busy} title="Cancel this appointment?"
        label="Reason" placeholder="The patient is returned to the scheduling queue" confirmLabel="Cancel appointment"
        onClose={() => setCancelling(null)} onConfirm={cancel} />
    </>
  )
}
