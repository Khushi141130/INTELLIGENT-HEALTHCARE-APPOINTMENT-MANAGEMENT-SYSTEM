import { useEffect, useState } from 'react'
import { api } from '../api/client.js'
import { useToast } from '../context/ToastContext.jsx'
import { fmtShortDate, fmtTime, toLocalInput } from '../utils/format.js'
import { Field, Loading, Modal, Spinner } from './ui.jsx'

/** Administrator override: pick a suggested slot or enter any doctor and time. Overlaps are always blocked. */
export default function OverrideModal({ request, onClose, onDone }) {
  const toast = useToast()
  const [doctors, setDoctors] = useState([])
  const [cands, setCands] = useState(null)
  const [why, setWhy] = useState(null)
  const [doctorId, setDoctorId] = useState('')
  const [slot, setSlot] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!request) return
    setDoctorId(''); setSlot(''); setReason(''); setCands(null)
    Promise.all([api('/doctors'), api(`/admin/requests/${request.id}/candidates`)])
      .then(([d, c]) => { setDoctors(d); setCands(c.candidates); setWhy(c.reason) })
      .catch((e) => { toast.error(e.message); setCands([]) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request?.id])

  if (!request) return null
  const valid = doctorId && slot && reason.trim().length >= 5

  const submit = async () => {
    setBusy(true)
    try {
      await api(`/admin/requests/${request.id}/override`, {
        method: 'POST', body: { doctor_id: Number(doctorId), slot_start: slot, reason: reason.trim() } })
      toast.success('Override saved and logged')
      onDone()
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open onClose={onClose} wide title={`Override scheduling for ${request.patient_name}`}
      footer={<>
        <button className="btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn-primary" disabled={!valid || busy} onClick={submit}>
          {busy && <Spinner className="h-4 w-4" />} Confirm override
        </button>
      </>}>
      <p className="muted mb-4 text-sm">
        {request.specialty}, {request.duration_minutes} minutes
        {request.window_start ? `, prefers ${request.window_start} to ${request.window_end}` : ''}.
        An override replaces any current recommendation or appointment for this request. Double bookings are always blocked.
      </p>

      <p className="mb-2 text-sm font-bold">Best slots that satisfy every constraint</p>
      {cands === null ? <Loading label="Finding slots" /> : cands.length === 0 ? (
        <p className="muted mb-4 rounded-xl bg-white/50 p-3 text-sm dark:bg-white/5">{why || 'No slot satisfies the constraints.'}</p>
      ) : (
        <div className="mb-4 grid max-h-52 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
          {cands.map((c) => {
            const active = Number(doctorId) === c.doctor_id && slot === toLocalInput(new Date(c.slot_start))
            return (
              <button key={`${c.doctor_id}-${c.slot_start}`} type="button"
                onClick={() => { setDoctorId(String(c.doctor_id)); setSlot(toLocalInput(new Date(c.slot_start))) }}
                className={`rounded-xl border px-3 py-2 text-left text-sm transition-colors ${active
                  ? 'border-brand-500 bg-brand-100 dark:bg-brand-400/20'
                  : 'border-brand-200/70 bg-white/50 hover:bg-brand-50 dark:border-white/10 dark:bg-white/5 dark:hover:bg-white/10'}`}>
                <span className="font-bold">Dr. {c.doctor_name}</span>
                <span className="muted block text-xs">{fmtShortDate(c.slot_start)}, {fmtTime(c.slot_start)} to {fmtTime(c.slot_end)} (score {c.total_score.toFixed(1)})</span>
              </button>
            )
          })}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Doctor" htmlFor="ov-doc">
          <select id="ov-doc" className="input" value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
            <option value="">Select a doctor</option>
            {doctors.map((d) => <option key={d.id} value={d.id}>Dr. {d.name} ({d.specialty})</option>)}
          </select>
        </Field>
        <Field label="Start time" htmlFor="ov-slot">
          <input id="ov-slot" type="datetime-local" step={900} className="input" value={slot} onChange={(e) => setSlot(e.target.value)} />
        </Field>
      </div>
      <Field className="mt-4" label="Reason for override" hint="Required. Shown to the doctor and saved in the audit log." htmlFor="ov-reason">
        <textarea id="ov-reason" className="input min-h-[80px]" value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="For example: patient is travelling and can only attend on this day" />
      </Field>
    </Modal>
  )
}
