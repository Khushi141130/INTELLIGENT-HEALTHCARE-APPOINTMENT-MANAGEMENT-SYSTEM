import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, ErrorState, Loading, PageHeader, UrgencyBadge } from '../../components/ui.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtClock, fmtTime, toDateInput } from '../../utils/format.js'

function mondayOf(d) {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7))
  return x
}

export default function Schedule() {
  const [start, setStart] = useState(() => mondayOf(new Date()))
  const startStr = toDateInput(start)
  const { data, loading, error, reload } = useFetch(() => api('/doctor/schedule', { params: { start: startStr, days: 7 } }), [startStr])
  const todayStr = useMemo(() => toDateInput(new Date()), [])

  const shift = (days) => setStart((s) => { const n = new Date(s); n.setDate(n.getDate() + days); return n })
  const end = new Date(start); end.setDate(end.getDate() + 6)
  const label = `${start.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })} to ${end.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}`

  return (
    <>
      <PageHeader title="Schedule" subtitle="Your working hours and booked visits, week by week."
        actions={<>
          <button className="btn-soft" onClick={() => shift(-7)} aria-label="Previous week"><ChevronLeft className="h-4 w-4" /></button>
          <span className="min-w-[11rem] text-center text-sm font-bold">{label}</span>
          <button className="btn-soft" onClick={() => shift(7)} aria-label="Next week"><ChevronRight className="h-4 w-4" /></button>
          <button className="btn-ghost" onClick={() => setStart(mondayOf(new Date()))}>This week</button>
        </>} />

      {loading && !data ? <Loading /> : error && !data ? <ErrorState message={error} onRetry={reload} /> : (
        <div className="space-y-3">
          {data.days.map((day) => {
            const d = new Date(`${day.date}T00:00:00`)
            const isToday = day.date === todayStr
            return (
              <Card key={day.date} className={`flex flex-col gap-4 p-4 sm:flex-row sm:p-5 ${isToday ? 'ring-2 ring-brand-500/60' : ''}`}>
                <div className="sm:w-28 sm:shrink-0">
                  <p className="text-sm font-bold">{d.toLocaleDateString(undefined, { weekday: 'long' })}</p>
                  <p className="muted text-sm">{d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}</p>
                  {isToday && <p className="mt-1 text-xs font-bold text-brand-600 dark:text-brand-300">Today</p>}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap gap-2">
                    {day.availability.length === 0
                      ? <span className="muted text-sm">Not working</span>
                      : day.availability.map((b) => (
                        <span key={b.start} className="rounded-lg bg-brand-100 px-2.5 py-1 text-xs font-semibold text-brand-800 dark:bg-brand-400/20 dark:text-brand-100">
                          Available {fmtClock(b.start)} to {fmtClock(b.end)}
                        </span>))}
                  </div>
                  {day.appointments.length > 0 && (
                    <ul className="mt-3 space-y-2">
                      {day.appointments.map((a) => (
                        <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-l-4 border-brand-600 bg-white/60 px-3 py-2 dark:bg-white/5">
                          <div>
                            <p className="text-sm font-bold">{fmtTime(a.start_time)} to {fmtTime(a.end_time)}, {a.patient_name}</p>
                            <p className="muted text-xs">{a.status === 'completed' ? 'Completed' : 'Confirmed'}{a.source === 'admin_override' ? ', placed by administrator' : ''}</p>
                          </div>
                          <UrgencyBadge level={a.urgency} />
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </>
  )
}
