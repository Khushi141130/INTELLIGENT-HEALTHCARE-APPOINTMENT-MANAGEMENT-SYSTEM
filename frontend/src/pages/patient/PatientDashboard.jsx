import { Link } from 'react-router-dom'
import { CalendarCheck, CalendarPlus, Hourglass, Stethoscope } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, Empty, ErrorState, Loading, PageHeader, StatCard, StatusBadge, UrgencyBadge } from '../../components/ui.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtDate, fmtRange, fmtWait } from '../../utils/format.js'

export default function PatientDashboard() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useFetch(() => api('/patient/requests'))

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const now = new Date()
  const open = data.filter((r) => r.status === 'pending' || r.status === 'recommended')
  const upcoming = data
    .filter((r) => r.status === 'confirmed' && r.appointment && new Date(r.appointment.start_time) > now)
    .sort((a, b) => new Date(a.appointment.start_time) - new Date(b.appointment.start_time))
  const next = upcoming[0]?.appointment

  return (
    <>
      <PageHeader title={`Welcome, ${user.full_name.split(' ')[0]}`} subtitle="Track your requests and see when your next visit is."
        actions={<Link to="/patient/book" className="btn-primary"><CalendarPlus className="h-4 w-4" /> Book appointment</Link>} />

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Open requests" value={open.length} hint="Waiting to be scheduled" icon={Hourglass} tone="amber" />
        <StatCard label="Upcoming visits" value={upcoming.length} hint="Confirmed" icon={CalendarCheck} tone="green" />
        <StatCard label="Total requests" value={data.length} hint="All time" icon={Stethoscope} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="p-5 lg:col-span-2">
          <h2 className="font-bold">Next appointment</h2>
          {next ? (
            <div className="mt-3">
              <p className="text-xl font-extrabold">{fmtRange(next.start_time, next.end_time)}</p>
              <p className="mt-1 text-sm font-semibold">Dr. {next.doctor_name}</p>
              <p className="muted text-sm">{next.specialty}</p>
            </div>
          ) : (
            <Empty icon={CalendarCheck} title="Nothing booked yet" text="Once a slot is confirmed it appears here."
              action={<Link to="/patient/book" className="btn-soft btn-sm">Book appointment</Link>} />
          )}
        </Card>

        <Card className="p-5 lg:col-span-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold">Recent requests</h2>
            <Link to="/patient/appointments" className="text-sm font-semibold text-brand-600 hover:underline dark:text-brand-300">View all</Link>
          </div>
          {data.length === 0 ? (
            <Empty icon={CalendarPlus} title="No requests yet" text="Choose a specialty, date and time window to get started." />
          ) : (
            <ul className="mt-3 divide-y divide-brand-100 dark:divide-white/10">
              {data.slice(0, 5).map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div className="min-w-0">
                    <p className="font-semibold">{r.specialty}</p>
                    <p className="muted text-xs">Preferred {fmtDate(r.preferred_date)}, waiting {fmtWait(r.waiting_hours)}</p>
                  </div>
                  <div className="flex items-center gap-2"><UrgencyBadge level={r.urgency} /><StatusBadge status={r.status} /></div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  )
}
