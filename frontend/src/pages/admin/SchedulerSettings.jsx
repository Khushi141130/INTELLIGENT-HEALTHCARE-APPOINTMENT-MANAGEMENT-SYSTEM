import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { History, Save, SlidersHorizontal } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Field, Loading, PageHeader, Spinner } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtDateTime } from '../../utils/format.js'

// Named settings from Table 14 of the report.
const PRESETS = [
  { label: 'Default', w: [0.5, 0.3, 0.2] },
  { label: 'Urgency-heavy', w: [0.7, 0.2, 0.1] },
  { label: 'Waiting-heavy', w: [0.3, 0.5, 0.2] },
  { label: 'Fit-heavy', w: [0.3, 0.2, 0.5] },
]

const FIELDS = [
  { key: 'urgency', label: 'Urgency weight', hint: 'Administrative urgency: routine 25, soon 50, urgent 75, critical 100 points.' },
  { key: 'waiting', label: 'Waiting-time weight', hint: 'Hours since the request, scaled to 100 after seven days.' },
  { key: 'availability', label: 'Availability-fit weight', hint: 'Closeness to the preferred date and earliness in the window.' },
]

const METRICS = [
  { key: 'placed_pct', label: 'All requests placed' },
  { key: 'critical_placed_pct', label: 'Critical requests placed' },
  { key: 'critical_new_placed_pct', label: 'Critical requests under a day old placed' },
  { key: 'routine_placed_pct', label: 'Routine requests placed' },
  { key: 'routine_7d_placed_pct', label: 'Routine requests waiting 7+ days placed' },
]

const num = (v) => (v === '' || v === null || v === undefined ? NaN : Number(v))
const fmtW = (w) => `${w.urgency.toFixed(2)} / ${w.waiting.toFixed(2)} / ${w.availability.toFixed(2)}`

function Delta({ v }) {
  if (v === undefined || v === null) return null
  if (Math.abs(v) < 0.05) return <span className="muted text-xs">same as default</span>
  const up = v > 0
  return <span className={`text-xs font-semibold ${up ? 'text-emerald-700 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'}`}>{up ? '+' : ''}{v.toFixed(1)} pts vs default</span>
}

export default function SchedulerSettings() {
  const toast = useToast()
  const settings = useFetch(() => api('/admin/settings/scheduler'))
  const history = useFetch(() => api('/admin/settings/scheduler/history'))
  const [form, setForm] = useState(null)
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [preview, setPreview] = useState(undefined)

  useEffect(() => {
    if (settings.data && !form) {
      const w = settings.data.weights
      setForm({ urgency: String(w.urgency), waiting: String(w.waiting), availability: String(w.availability) })
    }
  }, [settings.data, form])

  const vals = form ? FIELDS.map((f) => num(form[f.key])) : []
  const sum = vals.reduce((a, b) => a + b, 0)
  const valid = form && vals.every((v) => v >= 0 && v <= 1) && Math.abs(sum - 1) <= 0.001
  const current = settings.data?.weights
  const unchanged = valid && current && Math.abs(vals[0] - current.urgency) < 1e-6 && Math.abs(vals[1] - current.waiting) < 1e-6 && Math.abs(vals[2] - current.availability) < 1e-6

  // What the sensitivity runs measured for the weights in the form (0.1 grid only).
  const key = valid ? vals.join(',') : ''
  useEffect(() => {
    if (!key) { setPreview(undefined); return undefined }
    let live = true
    const [u, w, a] = key.split(',')
    api('/admin/settings/scheduler/sensitivity', { params: { urgency: u, waiting: w, availability: a } })
      .then((r) => live && setPreview(r.sensitivity))
      .catch(() => live && setPreview(null))
    return () => { live = false }
  }, [key])

  if (settings.loading && !settings.data) return <Loading />
  if (settings.error && !settings.data) return <ErrorState message={settings.error} onRetry={settings.reload} />
  if (!form) return <Loading />

  const save = async () => {
    setSaving(true)
    try {
      await api('/admin/settings/scheduler', { method: 'PUT', body: { urgency: vals[0], waiting: vals[1], availability: vals[2], reason: reason.trim() } })
      toast.success('Weights saved and logged')
      setReason('')
      settings.reload(); history.reload()
    } catch (e) { toast.error(e.message) } finally { setSaving(false) }
  }

  const s = settings.data
  const historyCols = [
    { key: 'when', header: 'When', render: (h) => fmtDateTime(h.created_at) },
    { key: 'who', header: 'Changed by', render: (h) => h.actor_email },
    { key: 'change', header: 'Weights (urgency / waiting / fit)', render: (h) => (
      <span className="tabular-nums">{fmtW(h.details.from)} <span className="muted">to</span> <span className="font-bold">{fmtW(h.details.to)}</span></span>) },
    { key: 'reason', header: 'Reason', className: 'min-w-[14rem]', render: (h) => h.details.reason },
  ]

  return (
    <>
      <PageHeader title="Scheduler settings"
        subtitle="The weights that rank feasible slots. Hard constraints are always checked first, so no setting can produce an invalid booking." />

      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="p-5 xl:col-span-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-bold">Priority score weights</h2>
              <p className="muted text-sm">Score = urgency weight x urgency + waiting weight x waiting + fit weight x availability fit.</p>
            </div>
            <div className="text-right text-sm">
              <p className="font-semibold tabular-nums">Now: {fmtW(current)}</p>
              <p className="muted text-xs">Engine version {s.algorithm_version}</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-2" aria-label="Presets">
            {PRESETS.map((p) => (
              <button key={p.label} type="button" className="btn-soft btn-sm"
                onClick={() => setForm({ urgency: String(p.w[0]), waiting: String(p.w[1]), availability: String(p.w[2]) })}>
                {p.label} <span className="muted tabular-nums">{p.w.map((x) => x.toFixed(1)).join('/')}</span>
              </button>
            ))}
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            {FIELDS.map((f) => (
              <Field key={f.key} label={f.label} hint={f.hint} htmlFor={`w-${f.key}`}>
                <input id={`w-${f.key}`} type="number" min="0" max="1" step="0.05" inputMode="decimal" className="input tabular-nums"
                  value={form[f.key]} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} />
              </Field>
            ))}
          </div>

          <p className={`mt-3 text-sm font-semibold tabular-nums ${valid ? 'text-emerald-700 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'}`} role="status">
            Total {Number.isFinite(sum) ? sum.toFixed(2) : 'n/a'} {valid ? 'adds up to 1' : 'must add up to 1, with each weight between 0 and 1'}
          </p>

          <Field className="mt-4" label="Reason for the change" hint="Required. Saved in the audit log with the old and new weights." htmlFor="w-reason">
            <textarea id="w-reason" className="input min-h-[80px]" value={reason} onChange={(e) => setReason(e.target.value)}
              placeholder="For example: protect routine requests that have waited a week" />
          </Field>

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button className="btn-primary" disabled={!valid || unchanged || reason.trim().length < 5 || saving} onClick={save}>
              {saving ? <Spinner className="h-4 w-4" /> : <Save className="h-4 w-4" />} Save weights
            </button>
            {unchanged && <span className="muted text-sm">These are the current weights.</span>}
          </div>
          <p className="muted mt-3 text-xs">
            New recommendations use the saved weights. Recommendations already made keep the weights and engine version stored with them, so each decision can be reproduced.
            {s.updated_by && <> Last changed by {s.updated_by} on {fmtDateTime(s.updated_at)}.</>}
          </p>
        </Card>

        <Card className="p-5 xl:col-span-2">
          <h2 className="flex items-center gap-2 font-bold"><SlidersHorizontal className="h-4 w-4" /> What these weights did in testing</h2>
          <p className="muted mb-4 text-sm">From the weight-sensitivity runs: 30 synthetic overload workloads of 400 requests each. Synthetic data, not a clinical prediction.</p>
          {!valid ? (
            <p className="muted text-sm">Enter weights that add up to 1 to see their results.</p>
          ) : preview === undefined ? (
            <Loading />
          ) : preview === null ? (
            <p className="muted text-sm">Results were recorded only for weights on a 0.1 grid (for example 0.6 / 0.2 / 0.2).</p>
          ) : (
            <dl className="space-y-3" aria-label="Sensitivity results">
              {METRICS.map((m) => (
                <div key={m.key} className="flex items-baseline justify-between gap-3 border-b border-brand-100 pb-2 last:border-0 dark:border-white/10">
                  <dt className="text-sm">{m.label}</dt>
                  <dd className="text-right">
                    <span className="text-lg font-extrabold tabular-nums">{preview[m.key].toFixed(1)}%</span>
                    <span className="ml-2"><Delta v={preview.vs_default?.[m.key]} /></span>
                  </dd>
                </div>
              ))}
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-sm">Same doctor and time as default</dt>
                <dd className="text-lg font-extrabold tabular-nums">{preview.same_as_default_pct.toFixed(1)}%</dd>
              </div>
              <p className="rounded-xl bg-emerald-50 p-3 text-sm font-semibold text-emerald-800 dark:bg-emerald-400/10 dark:text-emerald-200">
                {preview.invalid === 0 ? 'No invalid placement' : `${preview.invalid} invalid placements`} in {preview.runs} runs.
              </p>
            </dl>
          )}
        </Card>
      </div>

      <Card className="mt-6 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-5">
          <h2 className="flex items-center gap-2 font-bold"><History className="h-4 w-4" /> Change history</h2>
          <Link to="/admin/audit" className="btn-ghost btn-sm">Full audit log</Link>
        </div>
        <DataTable columns={historyCols} rows={history.data || []}
          empty={<Empty icon={History} title="No changes yet" text="The engine is using its default weights." />} />
      </Card>
    </>
  )
}
