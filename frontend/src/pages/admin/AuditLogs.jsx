import { useState } from 'react'
import { ChevronLeft, ChevronRight, History } from 'lucide-react'
import { api } from '../../api/client.js'
import { Card, DataTable, Empty, ErrorState, Loading, PageHeader } from '../../components/ui.jsx'
import { useFetch } from '../../hooks/useFetch.js'
import { fmtDateTime } from '../../utils/format.js'

const PAGE = 25
const ENTITIES = ['request', 'recommendation', 'appointment', 'availability', 'user', 'scheduler']

export default function AuditLogs() {
  const [q, setQ] = useState('')
  const [entity, setEntity] = useState('')
  const [page, setPage] = useState(0)
  const { data, loading, error, reload } = useFetch(
    () => api('/admin/audit-logs', { params: { q, entity_type: entity, limit: PAGE, offset: page * PAGE } }), [q, entity, page])

  const columns = [
    { key: 'time', header: 'Time', render: (l) => <span className="whitespace-nowrap">{fmtDateTime(l.created_at)}</span> },
    { key: 'actor', header: 'Actor', render: (l) => <div><p className="font-semibold">{l.actor_email || 'System'}</p><p className="muted text-xs capitalize">{l.actor_role}</p></div> },
    { key: 'action', header: 'Action', render: (l) => <code className="rounded-md bg-brand-100/80 px-2 py-0.5 text-xs font-semibold dark:bg-white/10">{l.action}</code> },
    { key: 'entity', header: 'Record', render: (l) => <span className="capitalize">{l.entity_type}{l.entity_id ? ` #${l.entity_id}` : ''}</span> },
    { key: 'details', header: 'Details', className: 'max-w-xs', render: (l) => Object.keys(l.details).length === 0 ? <span className="muted">None</span> : (
      <details>
        <summary className="cursor-pointer text-xs font-semibold text-brand-600 dark:text-brand-300">View</summary>
        <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-white/60 p-2 text-xs dark:bg-white/5">{JSON.stringify(l.details, null, 2)}</pre>
      </details>) },
  ]

  const total = data?.total || 0
  const pages = Math.max(1, Math.ceil(total / PAGE))

  return (
    <>
      <PageHeader title="Audit logs" subtitle="A permanent record of sign-ins, scheduling decisions, overrides and account changes." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input className="input max-w-xs" type="search" placeholder="Search actor, action or details" aria-label="Search audit logs" value={q} onChange={(e) => { setQ(e.target.value); setPage(0) }} />
        <select className="input !w-auto" aria-label="Filter by record type" value={entity} onChange={(e) => { setEntity(e.target.value); setPage(0) }}>
          <option value="">All records</option>
          {ENTITIES.map((x) => <option key={x} value={x} className="capitalize">{x}</option>)}
        </select>
      </div>

      {loading && !data ? <Loading /> : error && !data ? <ErrorState message={error} onRetry={reload} /> : (
        <Card className="overflow-hidden">
          <DataTable columns={columns} rows={data.items} empty={<Empty icon={History} title="No log entries match" text="Change the search or record filter." />} />
          <div className="flex items-center justify-between gap-3 border-t border-brand-100 px-4 py-3 text-sm dark:border-white/10">
            <span className="muted">{total} entries, page {page + 1} of {pages}</span>
            <div className="flex gap-2">
              <button className="btn-soft btn-sm" disabled={page === 0} onClick={() => setPage((p) => p - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
              <button className="btn-soft btn-sm" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
            </div>
          </div>
        </Card>
      )}
    </>
  )
}
