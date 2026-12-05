import { useState } from 'react'
import { FlaskConical, ListChecks, ShieldCheck, Table2, Timer, TrendingUp, BarChart3 } from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, Legend, Line, LineChart,
  ReferenceArea, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api } from '../../api/client.js'
import { Card, DataTable, ErrorState, Loading, PageHeader, Segmented, StatCard } from '../../components/ui.jsx'
import { useTheme } from '../../context/ThemeContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'

// Categorical slots 1-3 of the validated palette (all-pairs safe in both modes).
// The light aqua sits under 3:1 on the card, so every chart also has a table view.
const PALETTE = {
  light: { proposed: '#2a78d6', fcfs: '#eb6834', priority_only: '#1baf7a', ink: '#456089', grid: 'rgba(24,79,174,0.12)', tipBg: '#ffffff', tipBorder: 'rgba(24,79,174,0.18)', tipText: '#0B2545' },
  dark: { proposed: '#3987e5', fcfs: '#d95926', priority_only: '#199e70', ink: '#9DB8E4', grid: 'rgba(255,255,255,0.08)', tipBg: '#0E2C55', tipBorder: 'rgba(255,255,255,0.14)', tipText: '#EEF5FF' },
}
const INVALID = '#d03b3b' // status "critical": a placement that breaks a hard rule

const CONFIGS = ['fcfs', 'priority_only', 'proposed']
const LABEL = { fcfs: 'FCFS', priority_only: 'Priority-only', proposed: 'Proposed engine' }
const URGENCIES = ['routine', 'soon', 'urgent', 'critical']
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1)
const fmt = (n) => Number(n).toLocaleString()
const signed = (n) => (n > 0 ? `+${n}` : `${n}`)

// Value label at the end of a horizontal bar, on one line (Recharts would wrap it to the bar's width).
const endLabel = (ink, format) => function EndLabel({ x, y, width, height, value }) {
  return <text x={x + width + 6} y={y + height / 2} dy={4} fontSize={11} fill={ink}>{format(value)}</text>
}

function useChartTheme() {
  const { isDark } = useTheme()
  const c = isDark ? PALETTE.dark : PALETTE.light
  return {
    c,
    tick: { fill: c.ink, fontSize: 12 },
    tooltip: {
      contentStyle: { background: c.tipBg, border: `1px solid ${c.tipBorder}`, borderRadius: 12, fontSize: 12, color: c.tipText },
      labelStyle: { color: c.tipText, fontWeight: 700 },
      itemStyle: { color: c.tipText },
      cursor: { fill: isDark ? 'rgba(255,255,255,0.05)' : 'rgba(24,79,174,0.06)' },
    },
    legend: { wrapperStyle: { fontSize: 12, color: c.ink } },
  }
}

function ChartCard({ title, subtitle, note, table, children, className = '' }) {
  const [showTable, setShowTable] = useState(false)
  return (
    <Card className={`min-w-0 p-5 ${className}`}>
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-bold">{title}</h3>
          {subtitle && <p className="muted text-sm">{subtitle}</p>}
        </div>
        {table && (
          <button type="button" className="btn-ghost btn-sm shrink-0" onClick={() => setShowTable((v) => !v)}
            aria-pressed={showTable}>
            {showTable ? <BarChart3 className="h-4 w-4" /> : <Table2 className="h-4 w-4" />}
            {showTable ? 'Chart' : 'Table'}
          </button>
        )}
      </div>
      {showTable && table ? <DataTable rowKey="key" {...table} /> : <div className="overflow-hidden">{children}</div>}
      {note && <p className="muted mt-3 text-xs">{note}</p>}
    </Card>
  )
}

function Section({ num, title, text, children }) {
  return (
    <section className="mt-10">
      <div className="mb-4">
        <p className="text-xs font-bold uppercase tracking-wider text-brand-600 dark:text-brand-300">Section {num}</p>
        <h2 className="text-xl font-extrabold tracking-tight">{title}</h2>
        {text && <p className="muted mt-1 max-w-3xl text-sm">{text}</p>}
      </div>
      {children}
    </section>
  )
}

function SwatchLegend({ items }) {
  return (
    <ul className="muted mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {items.map((i) => (
        <li key={i.label} className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color }} />{i.label}
        </li>
      ))}
    </ul>
  )
}

/* ---------------------------------------------------------------- 9.2 validity */
function ValidityChart({ load }) {
  const { c, tick, tooltip } = useChartTheme()
  const rows = CONFIGS.map((k) => {
    const x = load.configs[k]
    return {
      key: k, name: LABEL[k], valid: x.valid_placed_pct, invalid: +(x.placed_pct - x.valid_placed_pct).toFixed(1),
      placed: x.placed_pct, invalidCount: x.invalid, placedCount: x.placed, requests: x.requests,
    }
  })
  return (
    <ChartCard title="Placed, and placed validly" className="xl:col-span-2"
      subtitle="Bar length is the share of requests that got a slot. The red part broke at least one hard rule (Table 8)."
      note="The priority-only method was built to skip the checks, so its violations are expected. It shows what the checks prevent."
      table={{
        rows,
        columns: [
          { key: 'name', header: 'Configuration' },
          { key: 'requests', header: 'Requests', render: (r) => fmt(r.requests), className: 'text-right tabular-nums' },
          { key: 'placed', header: 'Placed', render: (r) => `${fmt(r.placedCount)} (${r.placed}%)`, className: 'text-right tabular-nums' },
          { key: 'valid', header: 'Valid', render: (r) => `${r.valid}%`, className: 'text-right tabular-nums' },
          { key: 'invalidCount', header: 'Break a rule', render: (r) => fmt(r.invalidCount), className: 'text-right tabular-nums' },
        ],
      }}>
      <SwatchLegend items={[
        ...CONFIGS.map((k) => ({ label: `${LABEL[k]}, valid`, color: c[k] })),
        { label: 'Breaks a hard rule', color: INVALID },
      ]} />
      <div className="h-48" role="img" aria-label="Stacked bar chart of valid and invalid placements per configuration">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 96, left: 8, bottom: 0 }} barCategoryGap={14}>
            <CartesianGrid stroke={c.grid} horizontal={false} />
            <XAxis type="number" domain={[0, 100]} tick={tick} tickLine={false} axisLine={false} unit="%" />
            <YAxis type="category" dataKey="name" width={120} tick={tick} tickLine={false} axisLine={false} />
            <Tooltip {...tooltip} formatter={(v, n) => [`${v}%`, n]} />
            <Bar dataKey="valid" name="Valid" stackId="p" barSize={22}>
              {rows.map((r) => <Cell key={r.key} fill={c[r.key]} />)}
            </Bar>
            <Bar dataKey="invalid" name="Breaks a hard rule" stackId="p" fill={INVALID} radius={[0, 4, 4, 0]} barSize={22}>
              <LabelList dataKey="placed" position="right" formatter={(v) => `${v}% placed`} fill={c.ink} fontSize={12} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function HorizontalCounts({ title, subtitle, note, rows, labelKey, color, labelHeader, ariaLabel }) {
  const { c, tick, tooltip } = useChartTheme()
  const total = rows.reduce((s, r) => s + r.count, 0)
  const data = rows.map((r) => ({ key: r[labelKey], label: r[labelKey], count: r.count, pct: +((100 * r.count) / total).toFixed(1) }))
  return (
    <ChartCard title={title} subtitle={subtitle} note={note}
      table={{
        rows: data,
        columns: [
          { key: 'label', header: labelHeader, render: (r) => cap(r.label) },
          { key: 'count', header: 'Count', render: (r) => fmt(r.count), className: 'text-right tabular-nums' },
          { key: 'pct', header: 'Share', render: (r) => `${r.pct}%`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div style={{ height: Math.max(150, data.length * 44) }} role="img" aria-label={ariaLabel}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 72, left: 8, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} horizontal={false} />
            <XAxis type="number" tick={tick} tickLine={false} axisLine={false} />
            <YAxis type="category" dataKey="label" width={150} tick={{ ...tick, fontSize: 11 }} tickLine={false} axisLine={false}
              tickFormatter={cap} />
            <Tooltip {...tooltip} formatter={(v, _n, item) => [`${fmt(v)} (${item.payload.pct}%)`, 'Count']} labelFormatter={cap} />
            <Bar dataKey="count" fill={color} radius={[0, 4, 4, 0]} barSize={18}>
              <LabelList dataKey="count" content={endLabel(c.ink, fmt)} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

/* ---------------------------------------------------------------- 9.3 priority */
function UrgencyChart({ load }) {
  const { c, tick, tooltip, legend } = useChartTheme()
  const rows = URGENCIES.map((u) => ({
    key: u, urgency: cap(u),
    ...Object.fromEntries(CONFIGS.map((k) => [k, load.configs[k].by_urgency[u].valid_placed_pct])),
    requests: load.configs.proposed.by_urgency[u].requests,
  }))
  return (
    <ChartCard title="Valid slot by urgency" className="xl:col-span-2"
      subtitle="Share of requests at each urgency that got a slot breaking no rule (Table 9, Figure 2)."
      table={{
        rows,
        columns: [
          { key: 'urgency', header: 'Urgency' },
          { key: 'requests', header: 'Requests', render: (r) => fmt(r.requests), className: 'text-right tabular-nums' },
          ...CONFIGS.map((k) => ({ key: k, header: LABEL[k], render: (r) => `${r[k]}%`, className: 'text-right tabular-nums' })),
        ],
      }}>
      <div className="h-72" role="img" aria-label="Grouped bar chart of valid placement by urgency and configuration">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 16, right: 8, left: -16, bottom: 0 }} barGap={2} barCategoryGap="22%">
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="urgency" tick={tick} tickLine={false} axisLine={false} />
            <YAxis domain={[0, 100]} tick={tick} tickLine={false} axisLine={false} unit="%" />
            <Tooltip {...tooltip} formatter={(v, n) => [`${v}%`, n]} />
            <Legend {...legend} />
            {CONFIGS.map((k) => (
              <Bar key={k} dataKey={k} name={LABEL[k]} fill={c[k]} radius={[4, 4, 0, 0]} maxBarSize={26}>
                <LabelList dataKey={k} position="top" formatter={(v) => Math.round(v)} fill={c.ink} fontSize={10} />
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function PairedCard({ load }) {
  const items = [
    ['critical', 'Critical requests'], ['urgent_or_critical', 'Urgent or critical'], ['routine', 'Routine requests'],
  ]
  return (
    <Card className="p-5">
      <h3 className="font-bold">Engine minus FCFS</h3>
      <p className="muted mb-4 text-sm">Difference in share placed, paired by seed, with a bootstrap 95% interval.</p>
      <ul className="space-y-4">
        {items.map(([k, label]) => {
          const p = load.paired[k]
          const up = p.mean_diff_points > 0
          return (
            <li key={k}>
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-sm font-semibold">{label}</span>
                <span className={`text-2xl font-extrabold tabular-nums ${up ? 'text-emerald-700 dark:text-emerald-300' : p.mean_diff_points < 0 ? 'text-rose-700 dark:text-rose-300' : ''}`}>
                  {signed(p.mean_diff_points)} pts
                </span>
              </div>
              <p className="muted text-xs">
                95% CI {p.ci[0]} to {p.ci[1]} · better in {p.better}, equal in {p.equal}, worse in {p.worse} of {p.seeds} seeds
              </p>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

/* ---------------------------------------------------------------- 9.7 breakdowns (overload) */
function PerSeedChart({ seeds, paired }) {
  const { c, tick, tooltip } = useChartTheme()
  const mean = paired.mean_diff_points
  return (
    <ChartCard title="Critical requests placed, seed by seed" className="xl:col-span-2"
      subtitle={`Each dot is one workload of 400 requests: engine minus FCFS. Line = mean ${signed(mean)} points; band = 95% CI ${paired.ci[0]} to ${paired.ci[1]} (Figure 7).`}
      note={`No seed favored FCFS: ${paired.better} better, ${paired.equal} equal, ${paired.worse} worse.`}
      table={{
        rows: seeds.map((s) => ({ ...s, key: s.seed })),
        columns: [
          { key: 'seed', header: 'Seed', className: 'tabular-nums' },
          { key: 'critical_requests', header: 'Critical requests', className: 'text-right tabular-nums' },
          { key: 'fcfs', header: 'FCFS placed', render: (r) => `${r.fcfs}%`, className: 'text-right tabular-nums' },
          { key: 'proposed', header: 'Engine placed', render: (r) => `${r.proposed}%`, className: 'text-right tabular-nums' },
          { key: 'diff', header: 'Difference', render: (r) => `${signed(r.diff)} pts`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div className="h-64" role="img" aria-label="Dot chart of the per-seed difference in critical placement">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis type="number" dataKey="seed" name="Seed" domain={[0, 31]} ticks={[1, 5, 10, 15, 20, 25, 30]} tick={tick} tickLine={false} axisLine={false} />
            <YAxis type="number" dataKey="diff" name="Difference" domain={[-5, 35]} tick={tick} tickLine={false} axisLine={false} tickFormatter={(v) => `${v} pts`} width={62} />
            <ReferenceArea y1={paired.ci[0]} y2={paired.ci[1]} fill={c.proposed} fillOpacity={0.14} stroke="none" />
            <ReferenceLine y={0} stroke={c.ink} strokeOpacity={0.6} />
            <ReferenceLine y={mean} stroke={c.proposed} strokeWidth={2}
              label={{ value: `Mean ${signed(mean)}`, position: 'insideTopRight', fill: c.ink, fontSize: 11 }} />
            <Tooltip {...tooltip} cursor={false} labelFormatter={() => 'Critical requests placed'}
              formatter={(v, n) => (n === 'Difference' ? [`${signed(v)} pts`, 'Engine minus FCFS'] : [v, n])} />
            <Scatter data={seeds} fill={c.proposed} stroke={c.tipBg} strokeWidth={1.5} shape="circle" />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function WaitingBandCharts({ rows }) {
  const { c, tick, tooltip } = useChartTheme()
  return (
    <ChartCard title="Placed, by urgency and time already waited" className="xl:col-span-3"
      subtitle="Overload, 12,000 requests per method. The engine's gain sits where FCFS is weakest: urgent and critical requests that just arrived (Table 13, Figure 8)."
      note="Routine requests pay most after 1 to 7 days of waiting. After a week, the waiting score lifts them back up."
      table={{
        rows: rows.map((r) => ({ ...r, key: `${r.urgency}-${r.band}` })),
        columns: [
          { key: 'urgency', header: 'Urgency', render: (r) => cap(r.urgency) },
          { key: 'band', header: 'Waited before the run' },
          { key: 'requests', header: 'Requests', render: (r) => fmt(r.requests), className: 'text-right tabular-nums' },
          { key: 'fcfs', header: 'FCFS', render: (r) => `${r.fcfs}%`, className: 'text-right tabular-nums' },
          { key: 'proposed', header: 'Engine', render: (r) => `${r.proposed}%`, className: 'text-right tabular-nums' },
          { key: 'diff', header: 'Difference', render: (r) => `${signed(r.diff)} pts`, className: 'text-right tabular-nums' },
        ],
      }}>
      <SwatchLegend items={[{ label: 'FCFS', color: c.fcfs }, { label: 'Proposed engine', color: c.proposed }]} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {URGENCIES.map((u) => {
          const data = rows.filter((r) => r.urgency === u).map((r) => ({ ...r, short: r.band.replace(' or more', '+').replace('Under ', '<').replace(' days', 'd').replace(' day', 'd').replace(' to ', '–') }))
          return (
            <div key={u}>
              <p className="mb-1 text-sm font-bold">{cap(u)}</p>
              <div className="h-48" role="img" aria-label={`${u} requests placed by waiting time`}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data} margin={{ top: 16, right: 0, left: -28, bottom: 0 }} barGap={2} barCategoryGap="18%">
                    <CartesianGrid stroke={c.grid} vertical={false} />
                    <XAxis dataKey="short" tick={{ ...tick, fontSize: 10 }} tickLine={false} axisLine={false} interval={0} />
                    <YAxis domain={[0, 100]} ticks={[0, 50, 100]} tick={{ ...tick, fontSize: 10 }} tickLine={false} axisLine={false} />
                    <Tooltip {...tooltip} labelFormatter={(_l, p) => p?.[0]?.payload.band}
                      formatter={(v, n) => [`${v}%`, n]} />
                    <Bar dataKey="fcfs" name="FCFS" fill={c.fcfs} radius={[4, 4, 0, 0]} maxBarSize={18}>
                      <LabelList dataKey="fcfs" position="top" formatter={(v) => Math.round(v)} fill={c.ink} fontSize={9} />
                    </Bar>
                    <Bar dataKey="proposed" name="Proposed engine" fill={c.proposed} radius={[4, 4, 0, 0]} maxBarSize={18}>
                      <LabelList dataKey="proposed" position="top" formatter={(v) => Math.round(v)} fill={c.ink} fontSize={9} />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )
        })}
      </div>
    </ChartCard>
  )
}

function SpecialtyChart({ rows }) {
  const { c, tick, tooltip, legend } = useChartTheme()
  return (
    <ChartCard title="Placed, by specialty (overload)"
      subtitle="Both methods hit the same wall: specialties with one or two doctors place far fewer requests (Table 10)."
      table={{
        rows: rows.map((r) => ({ ...r, key: r.specialty })),
        columns: [
          { key: 'specialty', header: 'Specialty' },
          { key: 'requests', header: 'Requests', render: (r) => fmt(r.requests), className: 'text-right tabular-nums' },
          { key: 'fcfs', header: 'FCFS', render: (r) => `${r.fcfs}%`, className: 'text-right tabular-nums' },
          { key: 'proposed', header: 'Engine', render: (r) => `${r.proposed}%`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div className="h-80" role="img" aria-label="Grouped bar chart of placement by specialty">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 36, left: 8, bottom: 0 }} barGap={2} barCategoryGap="24%">
            <CartesianGrid stroke={c.grid} horizontal={false} />
            <XAxis type="number" domain={[0, 100]} tick={tick} tickLine={false} axisLine={false} unit="%" />
            <YAxis type="category" dataKey="specialty" width={112} tick={{ ...tick, fontSize: 11 }} tickLine={false} axisLine={false} />
            <Tooltip {...tooltip} formatter={(v, n) => [`${v}%`, n]} />
            <Legend {...legend} />
            <Bar dataKey="fcfs" name="FCFS" fill={c.fcfs} radius={[0, 4, 4, 0]} maxBarSize={14} />
            <Bar dataKey="proposed" name="Proposed engine" fill={c.proposed} radius={[0, 4, 4, 0]} maxBarSize={14}>
              <LabelList dataKey="proposed" content={endLabel(c.ink, (v) => `${Math.round(v)}%`)} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function TimeToSlotChart({ rows }) {
  const { c } = useChartTheme()
  const [hover, setHover] = useState(null)
  const W = 640, left = 150, right = 16, rowH = 26, gap = 14, top = 8
  const maxH = 288
  const x = (h) => left + ((W - left - right) * h) / maxH
  const series = rows.flatMap((r) => ['fcfs', 'proposed'].map((k) => ({ urgency: r.urgency, cfg: k, ...r[k] })))
  const H = top + rows.length * (2 * rowH + gap) + 24
  const y = (i) => top + Math.floor(i / 2) * (2 * rowH + gap) + (i % 2) * rowH + rowH / 2
  const active = hover !== null ? series[hover] : null
  return (
    <ChartCard title="How soon the slot starts (overload)" className="xl:col-span-3"
      subtitle="Hours from Monday 07:00 to the assigned slot. Box = middle half, thick line = median, whiskers = 5th to 95th percentile (Figure 9)."
      note="Medians stay within three hours of FCFS at every urgency. Under overload, ranking decides who gets a slot more than how soon."
      table={{
        rows: series.map((s) => ({ ...s, key: `${s.urgency}-${s.cfg}` })),
        columns: [
          { key: 'urgency', header: 'Urgency', render: (r) => cap(r.urgency) },
          { key: 'cfg', header: 'Method', render: (r) => LABEL[r.cfg] },
          { key: 'n', header: 'Slots', render: (r) => fmt(r.n), className: 'text-right tabular-nums' },
          { key: 'q1', header: 'Lower quartile', render: (r) => `${r.q1} h`, className: 'text-right tabular-nums' },
          { key: 'median', header: 'Median', render: (r) => `${r.median} h`, className: 'text-right tabular-nums' },
          { key: 'q3', header: 'Upper quartile', render: (r) => `${r.q3} h`, className: 'text-right tabular-nums' },
        ],
      }}>
      <SwatchLegend items={[{ label: 'FCFS', color: c.fcfs }, { label: 'Proposed engine', color: c.proposed }]} />
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Box plot of hours to the assigned slot by urgency and method"
        onMouseLeave={() => setHover(null)}>
        {[0, 48, 96, 144, 192, 240, 288].map((h) => (
          <g key={h}>
            <line x1={x(h)} x2={x(h)} y1={top} y2={H - 22} stroke={c.grid} />
            <text x={x(h)} y={H - 6} textAnchor="middle" fontSize="11" fill={c.ink}>{h} h</text>
          </g>
        ))}
        {rows.map((r, i) => (
          <text key={r.urgency} x={0} y={y(2 * i) + rowH / 2 + 4} fontSize="12" fontWeight="700" fill={c.ink}>{cap(r.urgency)}</text>
        ))}
        {series.map((s, i) => {
          const cy = y(i), col = c[s.cfg], dim = hover !== null && hover !== i
          return (
            <g key={i} opacity={dim ? 0.35 : 1} onMouseEnter={() => setHover(i)} style={{ cursor: 'default' }}>
              <rect x={left - 60} y={cy - rowH / 2} width={W - left + 60} height={rowH} fill="transparent" />
              <text x={left - 8} y={cy + 4} textAnchor="end" fontSize="11" fill={c.ink}>{s.cfg === 'fcfs' ? 'FCFS' : 'Engine'}</text>
              <line x1={x(s.p5)} x2={x(s.p95)} y1={cy} y2={cy} stroke={col} strokeWidth="2" />
              <rect x={x(s.q1)} y={cy - 8} width={x(s.q3) - x(s.q1)} height={16} rx="4" fill={col} fillOpacity="0.22" stroke={col} strokeWidth="2" />
              <line x1={x(s.median)} x2={x(s.median)} y1={cy - 8} y2={cy + 8} stroke={col} strokeWidth="4" strokeLinecap="round" />
            </g>
          )
        })}
      </svg>
      <p className="mt-2 min-h-[1.25rem] text-xs font-semibold tabular-nums" aria-live="polite">
        {active
          ? `${cap(active.urgency)} · ${LABEL[active.cfg]}: median ${active.median} h, middle half ${active.q1} to ${active.q3} h, 5th to 95th ${active.p5} to ${active.p95} h (${fmt(active.n)} slots)`
          : <span className="muted font-normal">Hover a row for its numbers.</span>}
      </p>
    </ChartCard>
  )
}

/* ---------------------------------------------------------------- 9.5 / 9.6 runtime */
function ControlChart({ batches, cc: raw }) {
  const { c, tick, tooltip } = useChartTheme()
  const cc = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, Math.round(v * 10) / 10]))
  return (
    <ChartCard title="Engine time per 100-request batch" className="xl:col-span-2"
      subtitle={`30 batches in run order with control limits (Figures 4 and 5). Median 91.3 ms; no batch fell outside ${cc.lcl} to ${cc.ucl} ms, so the process was stable.`}
      table={{
        rows: batches.map((b) => ({ ...b, key: b.seed })),
        columns: [
          { key: 'seed', header: 'Batch (seed)', className: 'tabular-nums' },
          { key: 'ms', header: 'Runtime', render: (r) => `${r.ms} ms`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div className="h-64" role="img" aria-label="Control chart of engine runtime per batch">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={batches} margin={{ top: 8, right: 72, left: -12, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis dataKey="seed" tick={tick} tickLine={false} axisLine={false} ticks={[1, 5, 10, 15, 20, 25, 30]} />
            <YAxis domain={[40, 140]} tick={tick} tickLine={false} axisLine={false} unit=" ms" width={62} />
            {[['UCL', cc.ucl], ['Center', cc.center], ['LCL', cc.lcl]].map(([n, v]) => (
              <ReferenceLine key={n} y={v} stroke={c.ink} strokeDasharray={n === 'Center' ? undefined : '5 4'} strokeOpacity={0.7}
                label={{ value: `${n} ${v}`, position: 'right', fill: c.ink, fontSize: 11 }} />
            ))}
            <Tooltip {...tooltip} cursor={{ stroke: c.ink, strokeOpacity: 0.3 }} labelFormatter={(l) => `Batch ${l}`} formatter={(v) => [`${v} ms`, 'Runtime']} />
            <Line type="linear" dataKey="ms" stroke={c.proposed} strokeWidth={2} dot={{ r: 4, fill: c.proposed, strokeWidth: 0 }} activeDot={{ r: 6 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function ScalingChart({ points, fit, summary }) {
  const { c, tick, tooltip, legend } = useChartTheme()
  const curve = [25, 50, 100, 150, 200, 250, 300, 350, 400].map((n) => ({
    requests: n,
    linear: +(fit.linear.slope * n + fit.linear.intercept).toFixed(1),
    quadratic: +(fit.quadratic.a * n * n + fit.quadratic.b * n + fit.quadratic.c).toFixed(1),
  }))
  return (
    <ChartCard title="Runtime grows with batch size"
      subtitle={`50 runs from 25 to 400 requests (Figure 6). Linear R² ${fit.linear.r2.toFixed(3)}, quadratic R² ${fit.quadratic.r2.toFixed(3)}: slightly faster than linear.`}
      table={{
        rows: Object.entries(summary.median_ms_by_size).map(([n, ms]) => ({ key: n, n, ms })),
        columns: [
          { key: 'n', header: 'Requests in batch', className: 'tabular-nums' },
          { key: 'ms', header: 'Median runtime', render: (r) => `${r.ms} ms`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div className="h-64" role="img" aria-label="Scatter chart of runtime versus batch size with fitted lines">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={curve} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} vertical={false} />
            <XAxis type="number" dataKey="requests" domain={[0, 420]} ticks={[25, 100, 200, 300, 400]} tick={tick} tickLine={false} axisLine={false} />
            <YAxis tick={tick} tickLine={false} axisLine={false} tickFormatter={(v) => `${v} ms`} width={62} />
            <Tooltip {...tooltip} cursor={{ stroke: c.ink, strokeOpacity: 0.3 }} labelFormatter={(l) => `${l} requests`}
              formatter={(v, n) => (n === 'requests' ? [v, 'Requests'] : [`${v} ms`, n === 'ms' ? 'Runtime' : n])} />
            <Legend {...legend} />
            <Scatter name="Runs" data={points} dataKey="ms" fill={c.proposed} shape="circle" />
            <Line name="Linear fit" dataKey="linear" stroke={c.ink} strokeDasharray="5 4" strokeWidth={2} dot={false} />
            <Line name="Quadratic fit" dataKey="quadratic" stroke={c.ink} strokeWidth={2} dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

function ApiLatencyChart({ rows }) {
  const { c, tick, tooltip } = useChartTheme()
  const data = [...rows].sort((a, b) => b.median_ms - a.median_ms).map((r) => ({ ...r, key: r.endpoint, label: r.endpoint.replace(' (75 pending)', '') }))
  return (
    <ChartCard title="API response time by screen" className="xl:col-span-3"
      subtitle="Median of 50 calls on a private copy of the clinic (Table 12). Every interactive call stays under one second; sign-in is slow on purpose (bcrypt)."
      table={{
        rows: data,
        columns: [
          { key: 'endpoint', header: 'Endpoint' },
          { key: 'calls', header: 'Calls', className: 'text-right tabular-nums' },
          { key: 'median_ms', header: 'Median', render: (r) => `${r.median_ms} ms`, className: 'text-right tabular-nums' },
          { key: 'p95_ms', header: '95th percentile', render: (r) => `${r.p95_ms} ms`, className: 'text-right tabular-nums' },
        ],
      }}>
      <div style={{ height: data.length * 34 + 20 }} role="img" aria-label="Bar chart of API median response time per endpoint">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 64, left: 8, bottom: 0 }}>
            <CartesianGrid stroke={c.grid} horizontal={false} />
            <XAxis type="number" tick={tick} tickLine={false} axisLine={false} unit=" ms" />
            <YAxis type="category" dataKey="label" width={200} tick={{ ...tick, fontSize: 11 }} tickLine={false} axisLine={false} />
            <Tooltip {...tooltip} formatter={(v, _n, item) => [`${v} ms (95th ${item.payload.p95_ms} ms)`, 'Median']} />
            <Bar dataKey="median_ms" fill={c.proposed} radius={[0, 4, 4, 0]} barSize={14}>
              <LabelList dataKey="median_ms" content={endLabel(c.ink, (v) => `${v} ms`)} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  )
}

/* ---------------------------------------------------------------- findings */
const FINDINGS = [
  ['Every placement was valid', 'The independent validator found no invalid placement among the engine’s 12,366. The priority-only method broke a rule in 89.7% (normal) and 97.5% (overload) of its placements.'],
  ['Priority matters only when slots run out', 'At normal load the methods differ by under 2 points. Under overload the engine places 12.6 points more critical and 9.8 fewer routine requests, at almost the same total.'],
  ['Repeatable and explained', 'All 180 reruns and 48 scenario runs gave identical output, and all 15,000 decisions carried a full explanation, including a reason for each unplaced request.'],
  ['Staffing limits placement more than ranking', 'Most unplaced requests lost to higher-priority ones, and one- or two-doctor specialties placed only 46% to 63% under either method.'],
  ['Fast enough for interactive use', 'All 46 end-to-end tests passed. A 100-request batch takes a median of 91 ms; the slowest screen answers in 286 ms.'],
  ['No public data set can drive the scheduler', 'The best-known public set has no doctors, hours, visit lengths or urgency, so the evaluation uses a synthetic clinic.'],
  ['The gain goes to newly arrived urgent cases', 'Critical requests under a day old were placed 24.1 points more often than with FCFS; after a week both methods are equal. Slot timing barely changes.'],
]

/* ---------------------------------------------------------------- page */
export default function Insights() {
  const { data, loading, error, reload } = useFetch(() => api('/admin/insights'))
  const [loadKey, setLoadKey] = useState('overload')
  const { c } = useChartTheme()
  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const load = data.loads[loadKey]
  const over = data.loads.overload
  const ob = data.overload_breakdown
  const engineValid = data.loads.normal.configs.proposed.valid_placed + over.configs.proposed.valid_placed
  const engineInvalid = data.loads.normal.configs.proposed.invalid + over.configs.proposed.invalid
  const unplacedTotal = load.unplaced_reasons.reduce((s, r) => s + r.count, 0)
  const violationTotal = load.violations.reduce((s, r) => s + r.count, 0)

  return (
    <>
      <PageHeader title="Evaluation insights"
        subtitle={`Data analysis: the proposed engine against first-come-first-served (FCFS) and a priority-only method, on ${data.seeds} synthetic workloads per load in a ${data.doctors}-doctor clinic. These are saved evaluation results, not the live clinic on the Analytics page.`} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Invalid engine placements" value={engineInvalid} hint={`of ${fmt(engineValid)} placements checked`} icon={ShieldCheck} tone="green" />
        <StatCard label="Critical placed vs FCFS" value={`${signed(over.paired.critical.mean_diff_points)} pts`} hint={`Overload · 95% CI ${over.paired.critical.ci[0]} to ${over.paired.critical.ci[1]}`} icon={TrendingUp} />
        <StatCard label="Known-answer scenarios" value={`${data.known_answer.passed}/${data.known_answer.runs}`} hint={`${data.known_answer.distinct_output_hashes} output hash across reruns`} icon={ListChecks} tone="teal" />
        <StatCard label="End-to-end tests" value={`${data.e2e.passed}/${data.e2e.passed + data.e2e.failed}`} hint={`Passed in ${data.e2e.seconds} s, none flaky`} icon={FlaskConical} tone="amber" />
        <StatCard label="Engine, 100 requests" value={`${Math.round(data.loads.normal.configs.proposed.runtime_ms_median)} ms`} hint="Median of 30 batches" icon={Timer} />
      </div>

      <Card className="mt-6 flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <p className="text-sm font-bold">Workload for Sections 9.2 to 9.4</p>
          <p className="muted text-xs">
            {loadKey === 'normal'
              ? `Normal: ${data.loads.normal.requests_per_run} requests per run, enough room for almost everyone.`
              : `Overload: ${over.requests_per_run} requests per run, more demand than free slots. This is where ranking matters.`}
          </p>
        </div>
        <Segmented value={loadKey} onChange={setLoadKey} options={[
          { value: 'normal', label: `Normal (${data.loads.normal.requests_per_run})` },
          { value: 'overload', label: `Overload (${over.requests_per_run})` },
        ]} />
      </Card>

      <Section num="9.2" title="Validity: placing more is not the same as placing correctly"
        text="Counting placements alone would rank the priority-only method first. The validator, written separately from the engine, shows almost all of its placements break a rule.">
        <div className="grid gap-6 xl:grid-cols-3">
          <ValidityChart load={load} />
          <HorizontalCounts title="Which rules the priority-only method broke"
            subtitle={`${fmt(violationTotal)} violations (Figure 1). Overlaps matter most when demand is high.`}
            note="One placement can break more than one rule."
            rows={load.violations} labelKey="rule" labelHeader="Rule" color={c.priority_only}
            ariaLabel="Bar chart of hard-rule violations by rule" />
        </div>
      </Section>

      <Section num="9.3" title="Priority: who gets a valid slot"
        text="Total placements stay almost equal, so the engine moves capacity toward higher urgency rather than adding any.">
        <div className="grid gap-6 xl:grid-cols-3">
          <UrgencyChart load={load} />
          <PairedCard load={load} />
        </div>
      </Section>

      <Section num="9.4" title="Capacity: why requests were not placed"
        text="Every unplaced request gets a stated reason, so staff can see where the clinic is short of doctors.">
        <div className="grid gap-6 xl:grid-cols-2">
          <HorizontalCounts title="Reasons the engine left a request unplaced"
            subtitle={`${fmt(unplacedTotal)} unplaced requests, grouped by the engine's own explanation (Figure 3).`}
            rows={load.unplaced_reasons} labelKey="reason" labelHeader="Reason" color={c.proposed}
            ariaLabel="Bar chart of reasons requests were not placed" />
          <SpecialtyChart rows={ob.by_specialty} />
        </div>
      </Section>

      <Section num="9.7" title="Where the gain comes from (overload)"
        text="The overload outcomes of FCFS and the engine (24,000 rows), split by seed, by how long each request had waited, and by when its slot starts.">
        <div className="grid gap-6 xl:grid-cols-3">
          <PerSeedChart seeds={ob.critical_per_seed} paired={over.paired.critical} />
          <Card className="p-5">
            <h3 className="font-bold">Reading these charts</h3>
            <ul className="muted mt-3 list-disc space-y-2 pl-4 text-sm">
              <li>FCFS already favors old requests, so its rate climbs with waiting time at every urgency.</li>
              <li>The engine lifts critical requests under a day old from 65.2% to 89.3%.</li>
              <li>After a week of waiting, both methods place 93.8% of critical requests.</li>
              <li>Routine requests carry the cost, most after 1 to 7 days of waiting.</li>
            </ul>
          </Card>
          <WaitingBandCharts rows={ob.by_waiting_band} />
          <TimeToSlotChart rows={ob.time_to_slot} />
        </div>
      </Section>

      <Section num="9.5–9.6" title="Speed and stability"
        text="Engine timings come from one laptop; API times from a single client on the same machine.">
        <div className="grid gap-6 xl:grid-cols-3">
          <ControlChart batches={data.batches_100} cc={data.loads.normal.control_chart} />
          <ScalingChart points={data.scaling} fit={data.fit} summary={data.scaling_summary} />
          <ApiLatencyChart rows={data.api_latency} />
        </div>
      </Section>

      <Section num="10" title="Findings" text="Each finding describes how the software behaved on synthetic workloads. None is a clinical claim.">
        <ol className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {FINDINGS.map(([title, text], i) => (
            <li key={title}>
              <Card className="h-full p-5">
                <p className="text-xs font-bold text-brand-600 dark:text-brand-300">Finding {i + 1}</p>
                <h3 className="mt-1 font-bold">{title}</h3>
                <p className="muted mt-1 text-sm">{text}</p>
              </Card>
            </li>
          ))}
        </ol>
      </Section>

      <p className="muted mt-8 text-xs">
        All data are synthetic; nothing here measures a real clinic or person. Source: datasets/results (summary.json,
        request_outcomes.csv, workload_runs.csv, scaling_runs.csv, api_latency.json), generated {data.generated.replace('T', ' ')}.
      </p>
    </>
  )
}
