import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Brand } from '../components/Logo.jsx'
import { Field, Spinner } from '../components/ui.jsx'
import { roleHome, useAuth } from '../context/AuthContext.jsx'

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const user = await register({ ...form, phone: form.phone || null })
      navigate(roleHome[user.role], { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="app-bg flex min-h-screen items-center justify-center px-5 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6"><Brand /></div>
        <div className="glass-strong rounded-3xl p-6 sm:p-8">
          <h1 className="text-2xl font-extrabold tracking-tight">Create a patient account</h1>
          <p className="muted mt-1 text-sm">Book and track appointments in one place.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <Field label="Full name" htmlFor="name"><input id="name" className="input" required minLength={2} value={form.full_name} onChange={set('full_name')} autoComplete="name" /></Field>
            <Field label="Email" htmlFor="email"><input id="email" type="email" className="input" required value={form.email} onChange={set('email')} autoComplete="email" /></Field>
            <Field label="Phone" hint="Optional" htmlFor="phone"><input id="phone" type="tel" className="input" value={form.phone} onChange={set('phone')} autoComplete="tel" /></Field>
            <Field label="Password" hint="At least 8 characters" htmlFor="password"><input id="password" type="password" className="input" required minLength={8} value={form.password} onChange={set('password')} autoComplete="new-password" /></Field>
            {error && <p role="alert" className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/15 dark:text-rose-200">{error}</p>}
            <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner className="h-4 w-4" />} Create account</button>
          </form>
          <p className="muted mt-5 text-center text-sm">
            Already registered? <Link to="/login" className="font-bold text-brand-600 hover:underline dark:text-brand-300">Sign in</Link>
          </p>
        </div>
      </div>
    </div>
  )
}
