import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, ShieldAlert } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, ErrorState, Field, Loading, PageHeader, Spinner } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { toDateInput } from '../../utils/format.js'

const URGENCIES = [
  { value: 'low', label: 'Routine', text: 'Can wait a week or more' },
  { value: 'medium', label: 'Soon', text: 'Within the next few days' },
  { value: 'high', label: 'Urgent', text: 'Needs attention in a day or two' },
  { value: 'critical', label: 'Critical', text: 'Severe or getting worse quickly' },
]
const DURATIONS = [15, 30, 45, 60, 90, 120]

const minutes = (t) => { const [h, m] = t.split(':').map(Number); return h * 60 + m }

export default function BookAppointment() {
  const toast = useToast()
  const { data: specialties, error, loading, reload } = useFetch(() => api('/specialties'))
  const tomorrow = new Date(Date.now() + 86400000)
  const [form, setForm] = useState({
    specialty_id: '', preferred_date: toDateInput(tomorrow), window_start: '09:00', window_end: '13:00',
    duration_minutes: 30, urgency: 'medium', flexibility_days: 2, reason: '',
  })
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)

  useEffect(() => {
    if (specialties?.length && !form.specialty_id) setForm((f) => ({ ...f, specialty_id: String(specialties[0].id) }))
  }, [specialties]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  let problem = ''
  if (form.window_start && form.window_end) {
    const span = minutes(form.window_end) - minutes(form.window_start)
    if (span <= 0) problem = 'The window must end after it starts.'
    else if (span < Number(form.duration_minutes)) problem = 'The window is shorter than the appointment duration.'
  }

  const submit = async (e) => {
    e.preventDefault()
    if (problem) return
    setBusy(true)
    try {
      const res = await api('/patient/requests', {
        method: 'POST',
        body: { ...form, specialty_id: Number(form.specialty_id), duration_minutes: Number(form.duration_minutes), flexibility_days: Number(form.flexibility_days) },
      })
      setCreated(res)
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (loading && !specialties) return <Loading />
  if (error && !specialties) return <ErrorState message={error} onRetry={reload} />

  if (created) {
    return (
      <Card className="mx-auto max-w-xl p-8 text-center">
        <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
        <h1 className="mt-4 text-2xl font-extrabold">Request received</h1>
        <p className="muted mx-auto mt-2 max-w-md text-sm">
          Your {created.specialty} request is in the queue. The clinic will propose a slot that fits your window, and you can follow its status at any time.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Link to="/patient/appointments" className="btn-primary">Track my appointment</Link>
          <button className="btn-soft" onClick={() => setCreated(null)}>Book another</button>
        </div>
      </Card>
    )
  }

  return (
    <>
      <PageHeader title="Book an appointment" subtitle="Tell us when you are free. Slots are matched to your specialty, window and visit length." />
      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-3">
        <Card className="space-y-5 p-5 sm:p-6 lg:col-span-2">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Specialty" htmlFor="spec">
              <select id="spec" className="input" required value={form.specialty_id} onChange={set('specialty_id')}>
                {specialties.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
            <Field label="Appointment length" htmlFor="dur">
              <select id="dur" className="input" value={form.duration_minutes} onChange={set('duration_minutes')}>
                {DURATIONS.map((d) => <option key={d} value={d}>{d} minutes</option>)}
              </select>
            </Field>
            <Field label="Preferred date" htmlFor="date">
              <input id="date" type="date" className="input" required min={toDateInput(new Date())} value={form.preferred_date} onChange={set('preferred_date')} />
            </Field>
            <Field label="If that day is full, I can go up to" htmlFor="flex">
              <select id="flex" className="input" value={form.flexibility_days} onChange={set('flexibility_days')}>
                <option value={0}>No extra days</option>
                {[1, 2, 3, 5, 7].map((d) => <option key={d} value={d}>{d} day{d > 1 ? 's' : ''} later</option>)}
              </select>
            </Field>
            <Field label="Earliest start" htmlFor="ws"><input id="ws" type="time" className="input" required value={form.window_start} onChange={set('window_start')} /></Field>
            <Field label="Latest finish" htmlFor="we"><input id="we" type="time" className="input" required value={form.window_end} onChange={set('window_end')} /></Field>
          </div>
          {problem && <p role="alert" className="text-sm font-semibold text-rose-600 dark:text-rose-300">{problem}</p>}

          <fieldset>
            <legend className="label">How urgent is it?</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {URGENCIES.map((u) => (
                <label key={u.value}
                  className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition-colors ${form.urgency === u.value
                    ? 'border-brand-500 bg-brand-100/80 dark:bg-brand-400/20'
                    : 'border-brand-200/70 bg-white/50 hover:bg-brand-50 dark:border-white/10 dark:bg-white/5'}`}>
                  <input type="radio" name="urgency" className="mt-1 accent-brand-600" value={u.value} checked={form.urgency === u.value} onChange={set('urgency')} />
                  <span><span className="block text-sm font-bold">{u.label}</span><span className="muted block text-xs">{u.text}</span></span>
                </label>
              ))}
            </div>
          </fieldset>

          <Field label="Reason for visit" hint="Optional. Helps the clinic prepare." htmlFor="reason">
            <textarea id="reason" className="input min-h-[96px]" maxLength={1000} value={form.reason} onChange={set('reason')} />
          </Field>

          <button className="btn-primary w-full sm:w-auto" disabled={busy || Boolean(problem)}>
            {busy && <Spinner className="h-4 w-4" />} Submit request
          </button>
        </Card>

        <aside className="space-y-4">
          <Card className="p-5">
            <h2 className="font-bold">How slots are chosen</h2>
            <ol className="muted mt-3 space-y-2 text-sm">
              <li>The doctor must match your specialty and be free for the full visit.</li>
              <li>The slot must sit inside your time window with no overlap.</li>
              <li>Requests are then ranked by urgency, how long you have waited, and how well the slot fits your preferences.</li>
            </ol>
          </Card>
          <Card className="flex gap-3 border-rose-200/70 p-5 dark:border-rose-400/30">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-500" />
            <p className="text-sm">In a medical emergency, call your local emergency number instead of using this form.</p>
          </Card>
        </aside>
      </form>
    </>
  )
}
