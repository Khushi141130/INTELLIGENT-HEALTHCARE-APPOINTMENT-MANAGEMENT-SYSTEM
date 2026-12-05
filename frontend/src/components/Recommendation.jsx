import { CalendarClock, Info, ShieldCheck, Stethoscope, UserRound } from 'lucide-react'
import { fmtRange } from '../utils/format.js'
import { Card, StatusBadge, UrgencyBadge } from './ui.jsx'

const PARTS = [
  { key: 'urgency', label: 'Urgency', score: 'urgency_score', bar: 'bg-brand-700 dark:bg-brand-400', dot: 'bg-brand-700 dark:bg-brand-400' },
  { key: 'waiting', label: 'Waiting time', score: 'waiting_score', bar: 'bg-sky-400', dot: 'bg-sky-400' },
  { key: 'availability', label: 'Availability fit', score: 'availability_score', bar: 'bg-teal-400', dot: 'bg-teal-400' },
]
const DEFAULT_WEIGHTS = { urgency: 0.5, waiting: 0.3, availability: 0.2 }

/**
 * The signature element: three tracks sized by the weights stored with the recommendation
 * (50 / 30 / 20 by default). Each track fills according to its 0-100 score, so the filled length
 * across the whole bar IS the total priority score.
 */
export function ScoreBreakdown({ rec }) {
  const pts = rec.weighted || {}
  const weights = rec.weights || DEFAULT_WEIGHTS
  return (
    <div>
      <div className="flex items-end justify-between gap-3">
        <p className="text-sm font-bold">How the priority score was built</p>
        <p className="text-right">
          <span className="text-3xl font-extrabold tabular-nums leading-none">{Number(rec.total_score).toFixed(2)}</span>
          <span className="muted ml-1 text-xs font-semibold">of 100</span>
        </p>
      </div>
      <div className="mt-3 flex gap-1" role="img"
        aria-label={`Total ${rec.total_score} out of 100: urgency ${pts.urgency}, waiting ${pts.waiting}, availability ${pts.availability}`}>
        {PARTS.map((p) => (
          <div key={p.key} style={{ width: `${weights[p.key] * 100}%` }} className={weights[p.key] ? '' : 'hidden'}>
            <div className="h-3.5 overflow-hidden rounded-md bg-brand-100 dark:bg-white/10">
              <div className={`h-full rounded-md ${p.bar}`} style={{ width: `${Math.min(100, rec[p.score] ?? 0)}%` }} />
            </div>
          </div>
        ))}
      </div>
      <dl className="mt-3 grid gap-2 sm:grid-cols-3">
        {PARTS.map((p) => (
          <div key={p.key} className="rounded-xl bg-white/50 px-3 py-2 dark:bg-white/5">
            <dt className="flex items-center gap-2 text-xs font-semibold">
              <span className={`h-2.5 w-2.5 rounded-sm ${p.dot}`} />{p.label}
            </dt>
            <dd className="mt-1 flex items-baseline justify-between gap-2">
              <span className="text-lg font-extrabold tabular-nums">{rec[p.score] === null || rec[p.score] === undefined ? 'n/a' : Number(rec[p.score]).toFixed(1)}</span>
              <span className="muted text-xs tabular-nums">x {weights[p.key].toFixed(2)} = {(pts[p.key] ?? 0).toFixed(2)}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="muted mt-2 text-xs tabular-nums" data-testid="weights-used">
        Weights {weights.urgency.toFixed(2)} / {weights.waiting.toFixed(2)} / {weights.availability.toFixed(2)}
        {rec.algorithm_version && <>, engine version {rec.algorithm_version}</>}
      </p>
    </div>
  )
}

/** Full explainable recommendation. Works for saved recommendations and queue previews. */
export function RecommendationCard({ rec, showPatient = false, actions, footerNote }) {
  const placed = Boolean(rec.doctor_name)
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            {rec.status && <StatusBadge status={rec.status} />}
            {rec.urgency && <UrgencyBadge level={rec.urgency} />}
            {rec.source === 'admin_override' && (
              <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-2.5 py-1 text-xs font-semibold text-violet-800 dark:bg-violet-400/15 dark:text-violet-200">
                <ShieldCheck className="h-3.5 w-3.5" /> Admin override
              </span>
            )}
            {rec.queue_rank && <span className="muted text-xs font-semibold">Queue position {rec.queue_rank}</span>}
          </div>
          {showPatient && rec.patient_name && (
            <p className="mt-2 flex items-center gap-2 text-sm font-semibold"><UserRound className="h-4 w-4" /> {rec.patient_name}
              {rec.specialty && <span className="muted font-medium">for {rec.specialty}</span>}</p>
          )}
        </div>
      </div>

      {placed && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="flex items-start gap-3 rounded-xl bg-white/50 p-3 dark:bg-white/5">
            <Stethoscope className="mt-0.5 h-5 w-5 shrink-0 text-brand-600 dark:text-brand-300" />
            <div>
              <p className="muted text-xs font-semibold">Selected doctor</p>
              <p className="font-bold">Dr. {rec.doctor_name}</p>
            </div>
          </div>
          <div className="flex items-start gap-3 rounded-xl bg-white/50 p-3 dark:bg-white/5">
            <CalendarClock className="mt-0.5 h-5 w-5 shrink-0 text-brand-600 dark:text-brand-300" />
            <div>
              <p className="muted text-xs font-semibold">Selected slot</p>
              <p className="font-bold">{fmtRange(rec.slot_start, rec.slot_end)}</p>
            </div>
          </div>
        </div>
      )}

      <div className="mt-5"><ScoreBreakdown rec={rec} /></div>

      {rec.reason && (
        <div className="mt-5 rounded-xl border border-brand-200/70 bg-brand-50/70 p-3.5 dark:border-white/10 dark:bg-white/5">
          <p className="mb-1 flex items-center gap-2 text-sm font-bold"><Info className="h-4 w-4 text-brand-600 dark:text-brand-300" /> Reason for recommendation</p>
          <p className="max-w-prose text-sm leading-relaxed">{rec.reason}</p>
        </div>
      )}
      {rec.decision_note && (
        <p className="muted mt-3 text-sm">Note{rec.decided_by ? ` from ${rec.decided_by}` : ''}: {rec.decision_note}</p>
      )}
      {footerNote && <p className="muted mt-3 text-sm">{footerNote}</p>}
      {actions && <div className="mt-5 flex flex-wrap gap-2 border-t border-brand-100 pt-4 dark:border-white/10">{actions}</div>}
    </Card>
  )
}
