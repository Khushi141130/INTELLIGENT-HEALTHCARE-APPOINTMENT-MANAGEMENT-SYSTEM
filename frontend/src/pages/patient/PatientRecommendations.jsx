import { Link } from 'react-router-dom'
import { Sparkles } from 'lucide-react'
import { api } from '../../api/client.js'
import { RecommendationCard } from '../../components/Recommendation.jsx'
import { Card, Empty, ErrorState, Loading, PageHeader } from '../../components/ui.jsx'
import { useFetch } from '../../hooks/useFetch.js'

const NOTE = {
  proposed: 'Waiting for your doctor or the clinic to confirm this slot.',
  accepted: 'Confirmed. It now appears under My appointments.',
  rejected: 'This slot was declined. Your request went back to the queue for a new recommendation.',
  overridden: 'The clinic replaced this recommendation with a manual choice.',
}

export default function PatientRecommendations() {
  const { data, loading, error, reload } = useFetch(() => api('/patient/recommendations'))
  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  return (
    <>
      <PageHeader title="Recommendations" subtitle="Slots proposed for your requests, with the scores and reasoning behind each one." />
      {data.length === 0 ? (
        <Card><Empty icon={Sparkles} title="No recommendations yet" text="When the clinic runs scheduling for your request, the proposed slot appears here."
          action={<Link to="/patient/appointments" className="btn-soft btn-sm">View my requests</Link>} /></Card>
      ) : (
        <div className="space-y-5">
          {data.map((r) => <RecommendationCard key={r.id} rec={r} footerNote={NOTE[r.status]} />)}
        </div>
      )}
    </>
  )
}
