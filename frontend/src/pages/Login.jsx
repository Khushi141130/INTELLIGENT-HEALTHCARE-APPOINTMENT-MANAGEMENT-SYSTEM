import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Moon, Sun } from 'lucide-react'
import { Brand } from '../components/Logo.jsx'
import { Field, Spinner } from '../components/ui.jsx'
import { roleHome, useAuth } from '../context/AuthContext.jsx'
import { useTheme } from '../context/ThemeContext.jsx'

const DEMOS = [
  { label: 'Patient', email: 'patient@khushi.health', password: 'Patient@123' },
  { label: 'Doctor', email: 'aarav.mehta@khushi.health', password: 'Doctor@123' },
  { label: 'Administrator', email: 'admin@khushi.health', password: 'Admin@123' },
]

/** A static example of the product's one idea: every slot comes with its reasoning. */
function ScoreSample() {
  const parts = [
    { label: 'Urgency', w: 50, fill: 75, pts: '37.50', bar: 'bg-brand-700 dark:bg-brand-300' },
    { label: 'Waiting', w: 30, fill: 46, pts: '13.80', bar: 'bg-sky-400' },
    { label: 'Fit', w: 20, fill: 92, pts: '18.40', bar: 'bg-teal-400' },
  ]
  return (
    <div className="glass rounded-3xl p-6">
      <p className="muted text-sm font-semibold">Recommended for Ananya V., Cardiology</p>
      <p className="mt-1 text-xl font-extrabold">Dr. Mehta, Tue 9:00 AM</p>
      <div className="mt-5 flex items-end justify-between">
        <p className="text-sm font-bold">Priority score</p>
        <p className="text-4xl font-extrabold tabular-nums leading-none">69.70</p>
      </div>
      <div className="mt-3 flex gap-1">
        {parts.map((p) => (
          <div key={p.label} style={{ width: `${p.w}%` }}>
            <div className="h-3.5 overflow-hidden rounded-md bg-brand-100 dark:bg-white/10">
              <div className={`h-full rounded-md ${p.bar}`} style={{ width: `${p.fill}%` }} />
            </div>
          </div>
        ))}
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
        {parts.map((p) => (
          <div key={p.label}><p className="muted font-semibold">{p.label}</p><p className="font-bold tabular-nums">+{p.pts}</p></div>
        ))}
      </div>
    </div>
  )
}

export default function Login() {
  const { login } = useAuth()
  const { isDark, toggle } = useTheme()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const user = await login(email, password)
      const from = location.state?.from
      navigate(from && from.startsWith(roleHome[user.role]) ? from : roleHome[user.role], { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="app-bg min-h-screen">
      <div className="mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-5 py-10 lg:grid-cols-2">
        <div className="hidden lg:block">
          <Brand />
          <h1 className="mt-10 max-w-md text-4xl font-extrabold leading-tight tracking-tight">
            The right appointment, and the reason behind it.
          </h1>
          <p className="muted mt-4 max-w-md">
            Requests are ranked by urgency, waiting time and availability. Every recommendation shows its scores,
            so staff and patients can see why a slot was chosen.
          </p>
          <div className="mt-8 max-w-md"><ScoreSample /></div>
        </div>

        <div className="mx-auto w-full max-w-md">
          <div className="mb-6 flex items-center justify-between lg:hidden"><Brand /></div>
          <div className="glass-strong rounded-3xl p-6 sm:p-8">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-2xl font-extrabold tracking-tight">Sign in</h2>
                <p className="muted mt-1 text-sm">Use your Jeevan HealthCare account.</p>
              </div>
              <button className="btn-soft !px-2.5" onClick={toggle} aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}>
                {isDark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
              </button>
            </div>

            <form onSubmit={submit} className="mt-6 space-y-4">
              <Field label="Email" htmlFor="email">
                <input id="email" type="email" className="input" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </Field>
              <Field label="Password" htmlFor="password">
                <input id="password" type="password" className="input" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
              </Field>
              {error && <p role="alert" className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/15 dark:text-rose-200">{error}</p>}
              <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner className="h-4 w-4" />} Sign in</button>
            </form>

            <p className="muted mt-5 text-center text-sm">
              New patient? <Link to="/register" className="font-bold text-brand-600 hover:underline dark:text-brand-300">Create an account</Link>
            </p>

            <div className="mt-6 border-t border-brand-100 pt-4 dark:border-white/10">
              <p className="muted mb-2 text-xs font-semibold">Demo accounts (fills the form)</p>
              <div className="flex flex-wrap gap-2">
                {DEMOS.map((d) => (
                  <button key={d.label} type="button" className="btn-soft btn-sm" onClick={() => { setEmail(d.email); setPassword(d.password) }}>{d.label}</button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
