import { useState } from 'react'
import { Check, Sparkles, X } from 'lucide-react'
import { api } from '../../api/client.js'
import { RecommendationCard } from '../../components/Recommendation.jsx'
import { Card, Empty, ErrorState, Loading, PageHeader, PromptModal, Segmented } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'

export default function DoctorRecommendations() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api('/doctor/recommendations'))
  const [tab, setTab] = useState('proposed')
  const [rejecting, setRejecting] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const rows = tab === 'proposed' ? data.filter((r) => r.status === 'proposed') : data.filter((r) => r.status !== 'proposed')

  const accept = async (r) => {
    try { await api(`/doctor/recommendations/${r.id}/accept`, { method: 'POST' }); toast.success('Appointment confirmed'); reload() }
    catch (e) { toast.error(e.message); reload() }
  }
  const reject = async (note) => {
    setBusy(true)
    try {
      await api(`/doctor/recommendations/${rejecting.id}/reject`, { method: 'POST', body: { note: note || null } })
      toast.success('Recommendation rejected. The request is back in the queue.')
      setRejecting(null); reload()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Recommendations" subtitle="Accept a slot to confirm the appointment, or reject it to send the request back to the queue."
        actions={<Segmented value={tab} onChange={setTab} options={[{ value: 'proposed', label: 'Needs decision' }, { value: 'history', label: 'History' }]} />} />
      {rows.length === 0 ? (
        <Card><Empty icon={Sparkles} title={tab === 'proposed' ? 'No recommendations waiting' : 'No history yet'} text="Proposals from the scheduling engine for your calendar will appear here." /></Card>
      ) : (
        <div className="space-y-5">
          {rows.map((r) => (
            <RecommendationCard key={r.id} rec={r} showPatient
              actions={r.status === 'proposed' && <>
                <button className="btn-primary" onClick={() => accept(r)}><Check className="h-4 w-4" /> Accept</button>
                <button className="btn-danger" onClick={() => setRejecting(r)}><X className="h-4 w-4" /> Reject</button>
              </>} />
          ))}
        </div>
      )}
      <PromptModal open={Boolean(rejecting)} danger busy={busy} title="Reject this recommendation?" label="Note for the scheduler"
        placeholder="For example: I am in surgery at that time" confirmLabel="Reject"
        onClose={() => setRejecting(null)} onConfirm={reject} />
    </>
  )
}
