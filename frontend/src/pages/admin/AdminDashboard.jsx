import { CalendarCheck, CalendarRange, Gauge, Hourglass, XCircle } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../../api/client.js'
import { Card, ErrorState, Loading, PageHeader, StatCard } from '../../components/ui.jsx'
import { useTheme } from '../../context/ThemeContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { STATUS, URGENCY } from '../../utils/format.js'

const PIE_COLORS = { pending: '#F59E0B', recommended: '#4F93F7', confirmed: '#10B981', rejected: '#F43F5E', cancelled: '#94A3B8' }

function ChartCard({ title, subtitle, children, className = '' }) {
  return (
    <Card className={`p-5 ${className}`}>
      <h2 className="font-bold">{title}</h2>
      {subtitle && <p className="muted mb-4 text-sm">{subtitle}</p>}
      {children}
    </Card>
  )
}

export default function AdminDashboard() {
  const { isDark } = useTheme()
  const { data, loading, error, reload } = useFetch(() => api('/admin/analytics'))
  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const { kpis } = data
  const axis = isDark ? '#9DB8E4' : '#456089'
  const grid = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(24,79,174,0.12)'
  const tick = { fill: axis, fontSize: 12 }

  return (
    <>
      <PageHeader title="Analytics" subtitle="Queue health, doctor load and how long patients wait." />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Total appointments" value={kpis.total_appointments} hint={`${kpis.total_requests} requests received`} icon={CalendarRange} />
        <StatCard label="Pending requests" value={kpis.pending_requests} hint={`${kpis.recommended_requests} awaiting confirmation`} icon={Hourglass} tone="amber" />
        <StatCard label="Confirmed appointments" value={kpis.confirmed_appointments} hint={`${kpis.upcoming_appointments} still upcoming`} icon={CalendarCheck} tone="green" />
        <StatCard label="Rejected requests" value={kpis.rejected_requests} hint={`${kpis.cancelled_requests} cancelled by patients`} icon={XCircle} tone="rose" />
        <StatCard label="Doctor utilization" value={`${kpis.avg_utilization}%`} hint="Next 14 days, all doctors" icon={Gauge} tone="teal" />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <ChartCard className="xl:col-span-2" title="Waiting time trend"
          subtitle={`Average hours from request to confirmation, by the day the request was made. Overall average ${kpis.avg_wait_hours} h.`}>
          <div className="h-72" role="img" aria-label="Line chart of average waiting time over the last 14 days">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.waiting_trend} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid stroke={grid} vertical={false} />
                <XAxis dataKey="label" tick={tick} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                <YAxis tick={tick} tickLine={false} axisLine={false} unit=" h" />
                <Tooltip formatter={(v) => (v === null ? 'None' : `${v} h`)} />
                <Legend wrapperStyle={{ fontSize: 12, color: axis }} />
                <Line type="monotone" name="Confirmed requests" dataKey="avg_wait_confirmed_h" stroke="#1D63D6" strokeWidth={3} dot={{ r: 3 }} connectNulls />
                <Line type="monotone" name="Still waiting" dataKey="avg_wait_pending_h" stroke="#F59E0B" strokeWidth={3} dot={{ r: 3 }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard title="Request status" subtitle="All requests received">
          <div className="h-72" role="img" aria-label="Donut chart of requests by status">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data.status_breakdown} dataKey="count" nameKey="status" innerRadius={62} outerRadius={96} paddingAngle={3} stroke="none">
                  {data.status_breakdown.map((s) => <Cell key={s.status} fill={PIE_COLORS[s.status] || '#64748B'} />)}
                </Pie>
                <Tooltip formatter={(v, n) => [v, STATUS[n]?.label || n]} />
                <Legend formatter={(v) => STATUS[v]?.label || v} wrapperStyle={{ fontSize: 12, color: axis }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard className="xl:col-span-2" title="Doctor utilization" subtitle="Booked hours as a share of available hours over the next 14 days">
          <div style={{ height: Math.max(220, data.doctor_utilization.length * 42) }} role="img" aria-label="Bar chart of utilization per doctor">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.doctor_utilization} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid stroke={grid} horizontal={false} />
                <XAxis type="number" domain={[0, 100]} tick={tick} tickLine={false} axisLine={false} unit="%" />
                <YAxis type="category" dataKey="doctor" width={118} tick={tick} tickLine={false} axisLine={false} />
                <Tooltip formatter={(v, _n, item) => [`${v}% (${item.payload.booked_hours} of ${item.payload.available_hours} h)`, 'Utilization']} />
                <Bar dataKey="utilization" fill="#2A78EE" radius={[0, 8, 8, 0]} barSize={18} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <div className="space-y-6">
          <ChartCard title="Requests by specialty">
            <div className="h-44" role="img" aria-label="Bar chart of requests by specialty">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.requests_by_specialty} margin={{ top: 4, right: 0, left: -24, bottom: 0 }}>
                  <CartesianGrid stroke={grid} vertical={false} />
                  <XAxis dataKey="specialty" tick={{ ...tick, fontSize: 10 }} tickLine={false} axisLine={false} interval={0} tickFormatter={(v) => v.split(' ')[0]} />
                  <YAxis tick={tick} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" name="Requests" fill="#4F93F7" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
          <ChartCard title="Pending by urgency">
            <ul className="space-y-2.5">
              {data.pending_by_urgency.map((u) => (
                <li key={u.urgency} className="flex items-center gap-3 text-sm">
                  <span className="w-16 font-semibold">{URGENCY[u.urgency]?.label ?? u.urgency}</span>
                  <span className="h-2.5 flex-1 overflow-hidden rounded-full bg-brand-100 dark:bg-white/10">
                    <span className="block h-full rounded-full bg-brand-600" style={{ width: `${kpis.pending_requests ? (u.count / kpis.pending_requests) * 100 : 0}%` }} />
                  </span>
                  <span className="w-6 text-right font-bold tabular-nums">{u.count}</span>
                </li>
              ))}
            </ul>
          </ChartCard>
        </div>
      </div>
    </>
  )
}
