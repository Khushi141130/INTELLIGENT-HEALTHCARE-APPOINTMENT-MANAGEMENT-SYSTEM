import { useState } from 'react'
import { Check, ShieldCheck, Sparkles, X } from 'lucide-react'
import { api } from '../../api/client.js'
import OverrideModal from '../../components/OverrideModal.jsx'
import { RecommendationCard } from '../../components/Recommendation.jsx'
import { Card, Empty, ErrorState, Loading, PageHeader, PromptModal, Segmented } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'

export default function AdminRecommendations() {
  const toast = useToast()
  const [tab, setTab] = useState('proposed')
  const { data, loading, error, reload } = useFetch(() => api('/admin/recommendations', { params: { status: tab === 'proposed' ? 'proposed' : undefined } }), [tab])
  const [rejecting, setRejecting] = useState(null)
  const [overriding, setOverriding] = useState(null)
  const [busy, setBusy] = useState(false)

  const confirm = async (r) => {
    try { await api(`/admin/recommendations/${r.id}/confirm`, { method: 'POST' }); toast.success('Appointment confirmed'); reload() }
    catch (e) { toast.error(e.message); reload() }
  }
  const reject = async (note) => {
    setBusy(true)
    try {
      await api(`/admin/recommendations/${rejecting.id}/reject`, { method: 'POST', body: { note: note || null } })
      toast.success('Rejected. The request is back in the queue.'); setRejecting(null); reload()
    } catch (e) { toast.error(e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHeader title="Recommendations" subtitle="Review the scores behind every proposed slot. Confirm it, reject it, or override it with your own choice."
        actions={<Segmented value={tab} onChange={setTab} options={[{ value: 'proposed', label: 'Needs review' }, { value: 'all', label: 'All history' }]} />} />

      {loading && !data ? <Loading /> : error && !data ? <ErrorState message={error} onRetry={reload} /> : data.length === 0 ? (
        <Card><Empty icon={Sparkles} title="Nothing to review" text="Run the scheduler from the queue to generate recommendations." /></Card>
      ) : (
        <div className="space-y-5">
          {data.map((r) => (
            <RecommendationCard key={r.id} rec={r} showPatient
              actions={r.status === 'proposed' && <>
                <button className="btn-primary" onClick={() => confirm(r)}><Check className="h-4 w-4" /> Confirm</button>
                <button className="btn-soft" onClick={() => setOverriding({ id: r.request_id, patient_name: r.patient_name, specialty: r.specialty, duration_minutes: r.duration_minutes, window_start: '', window_end: '' })}><ShieldCheck className="h-4 w-4" /> Override</button>
                <button className="btn-danger" onClick={() => setRejecting(r)}><X className="h-4 w-4" /> Reject</button>
              </>} />
          ))}
        </div>
      )}

      <PromptModal open={Boolean(rejecting)} danger busy={busy} title="Reject this recommendation?" label="Note"
        placeholder="Why is this slot not suitable? (optional)" confirmLabel="Reject"
        onClose={() => setRejecting(null)} onConfirm={reject} />
      {overriding && <OverrideModal request={overriding} onClose={() => setOverriding(null)} onDone={() => { setOverriding(null); reload() }} />}
    </>
  )
}
