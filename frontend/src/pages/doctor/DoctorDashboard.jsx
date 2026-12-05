import { Link } from 'react-router-dom'
import { CalendarCheck, CalendarClock, CheckCheck, Sparkles } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, Empty, ErrorState, Loading, PageHeader, StatCard, UrgencyBadge } from '../../components/ui.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtRange, fmtTime } from '../../utils/format.js'

export default function DoctorDashboard() {
  const { user } = useAuth()
  const appts = useFetch(() => api('/doctor/appointments'))
  const recs = useFetch(() => api('/doctor/recommendations', { params: { status: 'proposed' } }))

  if ((appts.loading && !appts.data) || (recs.loading && !recs.data)) return <Loading />
  if (appts.error && !appts.data) return <ErrorState message={appts.error} onRetry={appts.reload} />
  if (recs.error && !recs.data) return <ErrorState message={recs.error} onRetry={recs.reload} />

  const now = new Date()
  const sameDay = (a, b) => a.toDateString() === b.toDateString()
  const weekEnd = new Date(now.getTime() + 7 * 86400000)
  const confirmed = appts.data.filter((a) => a.status === 'confirmed')
  const today = confirmed.filter((a) => sameDay(new Date(a.start_time), now))
  const week = confirmed.filter((a) => new Date(a.start_time) > now && new Date(a.start_time) < weekEnd)
  const done = appts.data.filter((a) => a.status === 'completed').length

  return (
    <>
      <PageHeader title={`Good day, ${user.full_name}`} subtitle={user.specialty ? `${user.specialty} clinic` : 'Your clinic day at a glance'} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Today" value={today.length} hint="Confirmed visits" icon={CalendarClock} />
        <StatCard label="Next 7 days" value={week.length} hint="Upcoming visits" icon={CalendarCheck} tone="teal" />
        <StatCard label="Needs your decision" value={recs.data.length} hint="Recommendations" icon={Sparkles} tone="amber" />
        <StatCard label="Completed" value={done} hint="All time" icon={CheckCheck} tone="green" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="font-bold">Today&apos;s schedule</h2>
          {today.length === 0 ? <Empty icon={CalendarClock} title="No visits today" text="Confirmed appointments for today appear here." /> : (
            <ul className="mt-3 divide-y divide-brand-100 dark:divide-white/10">
              {today.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-3 py-3">
                  <div><p className="font-semibold">{a.patient_name}</p><p className="muted text-xs">{fmtTime(a.start_time)} to {fmtTime(a.end_time)}</p></div>
                  <UrgencyBadge level={a.urgency} />
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <h2 className="font-bold">Recommendations to review</h2>
            <Link to="/doctor/recommendations" className="text-sm font-semibold text-brand-600 hover:underline dark:text-brand-300">Open</Link>
          </div>
          {recs.data.length === 0 ? <Empty icon={Sparkles} title="All caught up" text="New slot proposals will show up here." /> : (
            <ul className="mt-3 divide-y divide-brand-100 dark:divide-white/10">
              {recs.data.slice(0, 5).map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0"><p className="font-semibold">{r.patient_name}</p><p className="muted text-xs">{fmtRange(r.slot_start, r.slot_end)}</p></div>
                  <span className="text-sm font-extrabold tabular-nums">{r.total_score.toFixed(1)}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  )
}
