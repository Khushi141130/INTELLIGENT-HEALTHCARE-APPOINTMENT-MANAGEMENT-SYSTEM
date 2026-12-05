import { useState } from 'react'
import { Plus, Users as UsersIcon } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Field, Loading, Modal, PageHeader, Segmented, Spinner } from '../../components/ui.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { useToast } from '../../context/ToastContext.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtDate } from '../../utils/format.js'

const ROLE_CLS = {
  admin: 'bg-violet-100 text-violet-800 dark:bg-violet-400/15 dark:text-violet-200',
  doctor: 'bg-brand-100 text-brand-800 dark:bg-brand-400/20 dark:text-brand-100',
  patient: 'bg-teal-100 text-teal-800 dark:bg-teal-400/15 dark:text-teal-200',
}
const EMPTY = { full_name: '', email: '', password: '', role: 'doctor', specialty_id: '' }

export default function Users() {
  const toast = useToast()
  const { user: me } = useAuth()
  const [role, setRole] = useState('')
  const [q, setQ] = useState('')
  const { data, loading, error, reload } = useFetch(() => api('/admin/users', { params: { role, q } }), [role, q])
  const specs = useFetch(() => api('/specialties'))
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const toggle = async (u) => {
    try { await api(`/admin/users/${u.id}`, { method: 'PATCH', body: { is_active: !u.is_active } }); toast.success(u.is_active ? 'Account deactivated' : 'Account reactivated'); reload() }
    catch (e) { toast.error(e.message) }
  }

  const create = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/admin/users', { method: 'POST', body: { ...form, specialty_id: form.role === 'doctor' ? Number(form.specialty_id) : null } })
      toast.success('User created'); setOpen(false); setForm(EMPTY); reload()
    } catch (err) { toast.error(err.message) } finally { setBusy(false) }
  }

  const columns = [
    { key: 'name', header: 'Name', render: (u) => <div><p className="font-semibold">{u.full_name}</p><p className="muted text-xs">{u.email}</p></div> },
    { key: 'role', header: 'Role', render: (u) => <span className={`rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${ROLE_CLS[u.role]}`}>{u.role}</span> },
    { key: 'detail', header: 'Details', render: (u) => u.specialty || u.phone || 'None' },
    { key: 'created', header: 'Joined', render: (u) => fmtDate(u.created_at) },
    { key: 'status', header: 'Status', render: (u) => (
      <span className={`text-sm font-semibold ${u.is_active ? 'text-emerald-600 dark:text-emerald-300' : 'text-rose-600 dark:text-rose-300'}`}>{u.is_active ? 'Active' : 'Deactivated'}</span>) },
    { key: 'actions', header: '', render: (u) => u.id !== me.id && (
      <button className={u.is_active ? 'btn-danger btn-sm' : 'btn-soft btn-sm'} onClick={() => toggle(u)}>{u.is_active ? 'Deactivate' : 'Reactivate'}</button>) },
  ]

  return (
    <>
      <PageHeader title="Users" subtitle="Create doctor and staff accounts and control who can sign in."
        actions={<button className="btn-primary" onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> Add user</button>} />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Segmented value={role} onChange={setRole} options={[{ value: '', label: 'Everyone' }, { value: 'patient', label: 'Patients' }, { value: 'doctor', label: 'Doctors' }, { value: 'admin', label: 'Admins' }]} />
        <input className="input max-w-xs" type="search" placeholder="Search name or email" aria-label="Search users" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      {loading && !data ? <Loading /> : error && !data ? <ErrorState message={error} onRetry={reload} /> : (
        <Card className="overflow-hidden"><DataTable columns={columns} rows={data} empty={<Empty icon={UsersIcon} title="No users match" text="Try a different role or search term." />} /></Card>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title="Add user"
        footer={<>
          <button className="btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          <button className="btn-primary" form="user-form" disabled={busy}>{busy && <Spinner className="h-4 w-4" />} Create user</button>
        </>}>
        <form id="user-form" onSubmit={create} className="space-y-4">
          <Field label="Full name" htmlFor="u-name"><input id="u-name" className="input" required minLength={2} value={form.full_name} onChange={set('full_name')} /></Field>
          <Field label="Email" htmlFor="u-email"><input id="u-email" type="email" className="input" required value={form.email} onChange={set('email')} /></Field>
          <Field label="Temporary password" hint="At least 8 characters" htmlFor="u-pass"><input id="u-pass" type="password" className="input" required minLength={8} value={form.password} onChange={set('password')} autoComplete="new-password" /></Field>
          <Field label="Role" htmlFor="u-role">
            <select id="u-role" className="input" value={form.role} onChange={set('role')}>
              <option value="doctor">Doctor</option><option value="admin">Administrator</option><option value="patient">Patient</option>
            </select>
          </Field>
          {form.role === 'doctor' && (
            <Field label="Specialty" htmlFor="u-spec">
              <select id="u-spec" className="input" required value={form.specialty_id} onChange={set('specialty_id')}>
                <option value="">Select a specialty</option>
                {(specs.data || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
          )}
        </form>
      </Modal>
    </>
  )
}
