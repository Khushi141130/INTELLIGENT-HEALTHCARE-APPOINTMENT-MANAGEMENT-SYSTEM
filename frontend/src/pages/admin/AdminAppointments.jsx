import { useState } from 'react'
import { CalendarCheck } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Loading, PageHeader, PromptModal, Segmented, StatusBadge, UrgencyBadge } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtShortDate, fmtTime } from '../../utils/format.js'

export default function AdminAppointments() {
  const toast = useToast()
  const [tab, setTab] = useState('confirmed')
  const { data, loading, error, reload } = useFetch(() => api('/admin/appointments', { params: { status: tab === 'all' ? undefined : tab } }), [tab])
  const [cancelling, setCancelling] = useState(null)
  const [busy, setBusy] = useState(false)

  const cancel = async (reason) => {
    setBusy(true)
    try {
      await api(`/admin/appointments/${cancelling.id}/cancel`, { method: 'POST', body: { reason } })
      toast.success('Appointment cancelled and the request returned to the queue'); setCancelling(null); reload()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  const columns = [
    { key: 'when', header: 'When', render: (a) => <div><p className="font-semibold">{fmtShortDate(a.start_time)}</p><p className="muted text-xs">{fmtTime(a.start_time)} to {fmtTime(a.end_time)}</p></div> },
    { key: 'patient', header: 'Patient', render: (a) => <span className="font-semibold">{a.patient_name}</span> },
    { key: 'doctor', header: 'Doctor', render: (a) => <div><p className="font-semibold">Dr. {a.doctor_name}</p><p className="muted text-xs">{a.specialty}</p></div> },
    { key: 'urgency', header: 'Urgency', render: (a) => <UrgencyBadge level={a.urgency} /> },
    { key: 'source', header: 'Placed by', render: (a) => (a.source === 'admin_override' ? 'Administrator override' : 'Scheduling engine') },
    { key: 'status', header: 'Status', render: (a) => <StatusBadge status={a.status} /> },
    { key: 'actions', header: '', render: (a) => a.status === 'confirmed' && <button className="btn-danger btn-sm" onClick={() => setCancelling(a)}>Cancel</button> },
  ]

  return (
    <>
      <PageHeader title="Appointments" subtitle="Every booked visit across all doctors."
        actions={<Segmented value={tab} onChange={setTab} options={[
          { value: 'confirmed', label: 'Upcoming' }, { value: 'completed', label: 'Completed' },
          { value: 'cancelled', label: 'Cancelled' }, { value: 'all', label: 'All' }]} />} />
      {loading && !data ? <Loading /> : error && !data ? <ErrorState message={error} onRetry={reload} /> : (
        <Card className="overflow-hidden">
          <DataTable columns={columns} rows={data} empty={<Empty icon={CalendarCheck} title="No appointments in this view" />} />
        </Card>
      )}
      <PromptModal open={Boolean(cancelling)} danger required busy={busy} title="Cancel this appointment?" label="Reason"
        placeholder="The request returns to the scheduling queue" confirmLabel="Cancel appointment"
        onClose={() => setCancelling(null)} onConfirm={cancel} />
    </>
  )
}
