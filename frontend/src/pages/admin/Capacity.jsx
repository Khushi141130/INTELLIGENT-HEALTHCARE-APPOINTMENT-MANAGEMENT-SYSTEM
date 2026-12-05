import { Link } from 'react-router-dom'
import { AlertTriangle, CalendarClock, CheckCircle2, Hourglass, ListOrdered, Siren } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Loading, PageHeader, StatCard, UrgencyBadge } from '../../components/ui.jsx'
import { useTheme } from '../../context/ThemeContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtShortDate, fmtWait } from '../../utils/format.js'

// One color per blocking reason. Reasons that more provider time would fix use the warm colors.
const REASON_COLORS = {
  outranked: '#F59E0B',
  fully_booked: '#F43F5E',
  no_availability: '#FB923C',
  no_doctor: '#9F1239',
  window_too_short: '#4F93F7',
  rejected_slots: '#94A3B8',
  past: '#64748B',
}

function UtilBar({ value }) {
  if (value === null || value === undefined) return <span className="muted">No hours</span>
  const tone = value >= 85 ? 'bg-rose-500' : value >= 65 ? 'bg-amber-500' : 'bg-emerald-500'
  return (
    <div className="min-w-[6rem]">
      <p className="font-bold tabular-nums">{value.toFixed(0)}%</p>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-brand-100 dark:bg-white/10">
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
    </div>
  )
}

export default function Capacity() {
  const { isDark } = useTheme()
  const { data, loading, error, reload } = useFetch(() => api('/admin/capacity'))
  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const { totals, specialties, blocked_requests: blocked, reason_labels: labels } = data
  const axis = isDark ? '#9DB8E4' : '#456089'
  const grid = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(24,79,174,0.12)'
  const tick = { fill: axis, fontSize: 12 }

  const usedCodes = Object.keys(REASON_COLORS).filter((c) => specialties.some((s) => s.reasons.some((r) => r.code === c)))
  const chartRows = specialties.filter((s) => s.blocked > 0).map((s) => ({
    specialty: s.specialty,
    ...Object.fromEntries(s.reasons.map((r) => [r.code, r.count])),
  }))

  const columns = [
    { key: 'specialty', header: 'Specialty', render: (s) => <div><p className="font-semibold">{s.specialty}</p><p className="muted text-xs">{s.doctors} doctor{s.doctors === 1 ? '' : 's'}</p></div> },
    { key: 'hours', header: `Hours, next ${data.horizon_days} days`, render: (s) => (
      <div className="tabular-nums"><p className="font-semibold">{s.free_hours} h free</p><p className="muted text-xs">{s.booked_hours} of {s.available_hours} h booked</p></div>) },
    { key: 'util', header: 'Booked', render: (s) => <UtilBar value={s.utilization} /> },
    { key: 'pending', header: 'Pending', render: (s) => <span className="font-bold tabular-nums">{s.pending}</span> },
    { key: 'blocked', header: 'Cannot be placed', render: (s) => (
      <div className="tabular-nums">
        <p className={`font-bold ${s.blocked ? 'text-rose-600 dark:text-rose-300' : ''}`}>{s.blocked}{s.pending ? <span className="muted ml-1 text-xs font-medium">({s.blocked_pct}%)</span> : null}</p>
        {s.blocked_critical > 0 && <p className="text-xs font-semibold text-rose-600 dark:text-rose-300">{s.blocked_critical} critical</p>}
      </div>) },
    { key: 'reasons', header: 'Why', render: (s) => s.reasons.length ? (
      <ul className="space-y-1">
        {s.reasons.map((r) => (
          <li key={r.code} className="flex items-center gap-2 text-xs">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: REASON_COLORS[r.code] }} />
            <span><span className="font-bold tabular-nums">{r.count}</span> {r.label}</span>
          </li>
        ))}
      </ul>) : <span className="muted text-sm">None</span> },
    { key: 'advice', header: 'What would help', className: 'min-w-[14rem]', render: (s) => (
      <p className={`text-sm ${s.capacity_blocked >= s.blocked / 2 && s.blocked ? 'font-semibold text-amber-800 dark:text-amber-200' : 'muted'}`}>{s.advice}</p>) },
  ]

  const blockedColumns = [
    { key: 'patient', header: 'Request', render: (b) => <div><p className="font-semibold">#{b.request_id} {b.patient_name}</p><p className="muted text-xs">{b.specialty}, {b.duration_minutes} min</p></div> },
    { key: 'urgency', header: 'Urgency', render: (b) => <UrgencyBadge level={b.urgency} /> },
    { key: 'wait', header: 'Waiting', render: (b) => fmtWait(b.waiting_hours) },
    { key: 'date', header: 'Wants', render: (b) => fmtShortDate(b.preferred_date) },
    { key: 'why', header: 'Blocked because', className: 'min-w-[16rem]', render: (b) => (
      <div>
        <p className="flex items-center gap-2 text-sm font-semibold">
          <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: REASON_COLORS[b.code] }} />{labels[b.code]}
        </p>
        <p className="muted mt-0.5 text-xs">{b.reason}</p>
      </div>) },
  ]

  return (
    <>
      <PageHeader title="Capacity report"
        subtitle={`Why pending requests cannot be placed, grouped by specialty, beside each specialty's provider hours for the next ${data.horizon_days} days. A dry run of the engine: nothing is booked.`}
        actions={<Link to="/admin/queue" className="btn-soft"><ListOrdered className="h-4 w-4" /> Open queue</Link>} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Pending requests" value={totals.pending} icon={Hourglass} />
        <StatCard label="Can be placed now" value={totals.placeable} icon={CheckCircle2} tone="green" />
        <StatCard label="Cannot be placed" value={totals.blocked} hint="Each with the engine's reason" icon={AlertTriangle} tone="rose" />
        <StatCard label="Short of provider time" value={totals.capacity_blocked} hint="More hours would let these be placed" icon={CalendarClock} tone="amber" />
        <StatCard label="Critical and blocked" value={totals.blocked_critical} icon={Siren} tone="rose" />
      </div>

      {chartRows.length > 0 && (
        <Card className="mt-6 p-5">
          <h2 className="font-bold">Blocking reasons by specialty</h2>
          <p className="muted mb-4 text-sm">Warm colors are reasons that more provider time would fix. A higher urgency score cannot help when a specialty has no free time.</p>
          <div style={{ height: Math.max(180, chartRows.length * 56 + 70) }} role="img"
            aria-label={`Stacked bar chart of blocked requests by specialty: ${chartRows.map((r) => r.specialty).join(', ')}`}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartRows} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid stroke={grid} horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
                <YAxis type="category" dataKey="specialty" width={120} tick={tick} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fill: grid }} />
                <Legend wrapperStyle={{ fontSize: 12, color: axis }} />
                {usedCodes.map((c) => (
                  <Bar key={c} dataKey={c} name={labels[c]} stackId="r" fill={REASON_COLORS[c]} radius={2} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      <Card className="mt-6 overflow-hidden">
        <div className="px-5 pt-5"><h2 className="font-bold">Specialties</h2></div>
        <DataTable columns={columns} rows={specialties} rowKey="specialty_id" />
      </Card>

      <Card className="mt-6 overflow-hidden">
        <div className="px-5 pt-5">
          <h2 className="font-bold">Requests that cannot be placed</h2>
          <p className="muted text-sm">Most urgent first. Staff can widen a window, add hours, or override from the queue.</p>
        </div>
        <DataTable columns={blockedColumns} rows={blocked} rowKey="request_id"
          empty={<Empty icon={CheckCircle2} title="Every pending request can be placed" text="No specialty is short of provider time right now." />} />
      </Card>

      <p className="muted mt-4 text-xs">
        Scored with weights {data.weights.urgency.toFixed(2)} / {data.weights.waiting.toFixed(2)} / {data.weights.availability.toFixed(2)}, engine version {data.algorithm_version}.
        Utilization counts confirmed visits and proposed slots.
      </p>
    </>
  )
}
