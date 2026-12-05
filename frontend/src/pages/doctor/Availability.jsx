import { useState } from 'react'
import { Clock, Plus, Trash2 } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Field, Loading, PageHeader, Spinner } from '../../components/ui.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { WEEKDAYS, fmtClock, fmtDate, toDateInput } from '../../utils/format.js'

export default function Availability() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch(() => api('/doctor/availability'))
  const [form, setForm] = useState({ mode: 'weekly', day_of_week: 0, specific_date: toDateInput(new Date()), start_time: '09:00', end_time: '13:00' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  if (loading && !data) return <Loading />
  if (error && !data) return <ErrorState message={error} onRetry={reload} />

  const add = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/doctor/availability', { method: 'POST', body: {
        day_of_week: form.mode === 'weekly' ? Number(form.day_of_week) : null,
        specific_date: form.mode === 'date' ? form.specific_date : null,
        start_time: form.start_time, end_time: form.end_time } })
      toast.success('Availability added')
      reload()
    } catch (err) { toast.error(err.message) } finally { setBusy(false) }
  }
  const toggle = async (row) => {
    try { await api(`/doctor/availability/${row.id}`, { method: 'PATCH', body: { is_active: !row.is_active } }); reload() }
    catch (err) { toast.error(err.message) }
  }
  const remove = async (row) => {
    try { await api(`/doctor/availability/${row.id}`, { method: 'DELETE' }); toast.success('Block removed'); reload() }
    catch (err) { toast.error(err.message) }
  }

  const sorted = [...data].sort((a, b) =>
    (a.specific_date ? 1 : 0) - (b.specific_date ? 1 : 0) ||
    (a.day_of_week ?? 0) - (b.day_of_week ?? 0) || a.start_time.localeCompare(b.start_time))

  const columns = [
    { key: 'when', header: 'When', render: (r) => <span className="font-semibold">{r.specific_date ? `${fmtDate(r.specific_date)} (one day)` : `Every ${WEEKDAYS[r.day_of_week]}`}</span> },
    { key: 'hours', header: 'Hours', render: (r) => `${fmtClock(r.start_time)} to ${fmtClock(r.end_time)}` },
    { key: 'active', header: 'Bookable', render: (r) => (
      <button role="switch" aria-checked={r.is_active} onClick={() => toggle(r)} aria-label={r.is_active ? 'Pause this block' : 'Resume this block'}
        className={`relative h-6 w-11 rounded-full transition-colors ${r.is_active ? 'bg-brand-600' : 'bg-slate-300 dark:bg-white/20'}`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${r.is_active ? 'left-[22px]' : 'left-0.5'}`} />
      </button>) },
    { key: 'actions', header: '', render: (r) => <button className="btn-danger btn-sm" onClick={() => remove(r)} aria-label="Remove block"><Trash2 className="h-4 w-4" /></button> },
  ]

  return (
    <>
      <PageHeader title="Manage availability" subtitle="The scheduler only proposes slots inside these hours. Pause a block to stop new bookings without deleting it." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="overflow-hidden lg:col-span-2">
          <DataTable columns={columns} rows={sorted}
            empty={<Empty icon={Clock} title="No availability set" text="Add your working hours so patients can be scheduled with you." />} />
        </Card>

        <Card className="h-fit p-5">
          <h2 className="font-bold">Add hours</h2>
          <form onSubmit={add} className="mt-4 space-y-4">
            <Field label="Repeats" htmlFor="mode">
              <select id="mode" className="input" value={form.mode} onChange={set('mode')}>
                <option value="weekly">Every week</option>
                <option value="date">One specific date</option>
              </select>
            </Field>
            {form.mode === 'weekly' ? (
              <Field label="Weekday" htmlFor="dow">
                <select id="dow" className="input" value={form.day_of_week} onChange={set('day_of_week')}>
                  {WEEKDAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
                </select>
              </Field>
            ) : (
              <Field label="Date" htmlFor="sdate">
                <input id="sdate" type="date" className="input" min={toDateInput(new Date())} value={form.specific_date} onChange={set('specific_date')} required />
              </Field>
            )}
            <div className="grid grid-cols-2 gap-3">
              <Field label="From" htmlFor="from"><input id="from" type="time" className="input" value={form.start_time} onChange={set('start_time')} required /></Field>
              <Field label="To" htmlFor="to"><input id="to" type="time" className="input" value={form.end_time} onChange={set('end_time')} required /></Field>
            </div>
            <button className="btn-primary w-full" disabled={busy}>{busy ? <Spinner className="h-4 w-4" /> : <Plus className="h-4 w-4" />} Add hours</button>
          </form>
        </Card>
      </div>
    </>
  )
}
