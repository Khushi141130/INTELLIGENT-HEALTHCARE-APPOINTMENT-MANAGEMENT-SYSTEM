"""Read-only database explorer for the Jeevan HealthCare SQLite file, in the browser.

Like MongoDB Compass or DB Browser for SQLite, with nothing to install: it uses only
Python's standard library. The database is opened read-only, so nothing can change it,
and it is safe to use while the app is running.

    backend/.venv/bin/python datasets/tools/db_viewer.py          # opens http://localhost:8090
    backend/.venv/bin/python datasets/tools/db_viewer.py --db path/to/other.db --port 8091

Views: an overview of all 10 tables, each table's rows (as a table or as JSON documents),
its columns and links to other tables, and a box for SELECT queries with ready-made examples.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "backend" / "khushi_healthcare.db"
MAX_ROWS = 500
QUERY_SECONDS = 5

ABOUT = {
    "users": "Every account: patients, doctors and the administrator. Passwords are stored only as bcrypt hashes.",
    "patients": "Patient profile (phone, date of birth), linked to one user.",
    "doctors": "Doctor profile and specialty, linked to one user.",
    "specialties": "The six specialties, such as Cardiology and Neurology.",
    "availability": "Doctors' working hours: weekly blocks or one-day blocks.",
    "appointment_requests": "What patients ask for: specialty, preferred date and window, visit length, urgency.",
    "appointments": "Booked visits: confirmed, completed or cancelled.",
    "scheduling_recommendations": "The engine's proposals: slot, the three scores, weights, engine version and the reason.",
    "audit_logs": "Every change: who did what, to which record, and when.",
    "scheduler_settings": "The current scoring weights (one row), who changed them last and why.",
}

EXAMPLES = [
    ("Pending requests by urgency",
     "SELECT urgency, COUNT(*) AS requests\nFROM appointment_requests\nWHERE status = 'pending'\nGROUP BY urgency\nORDER BY requests DESC"),
    ("Doctors and their specialty",
     "SELECT u.full_name AS doctor, s.name AS specialty, d.years_experience\nFROM doctors d\nJOIN users u ON u.id = d.user_id\nJOIN specialties s ON s.id = d.specialty_id\nORDER BY s.name, u.full_name"),
    ("Next 20 appointments",
     "SELECT a.start_time, pu.full_name AS patient, du.full_name AS doctor, a.status\nFROM appointments a\nJOIN patients p ON p.id = a.patient_id\nJOIN users pu ON pu.id = p.user_id\nJOIN doctors d ON d.id = a.doctor_id\nJOIN users du ON du.id = d.user_id\nWHERE a.start_time > datetime('now') AND a.status = 'confirmed'\nORDER BY a.start_time\nLIMIT 20"),
    ("Latest recommendations with scores",
     "SELECT request_id, queue_rank, urgency_score, waiting_score, availability_score, total_score,\n       weight_urgency, weight_waiting, weight_fit, algorithm_version, status, reason\nFROM scheduling_recommendations\nORDER BY id DESC\nLIMIT 20"),
    ("Proof: no double bookings",
     "-- Two live visits for the same doctor that overlap in time. Expect no rows.\nSELECT a.id, b.id AS clashes_with, a.doctor_id, a.start_time\nFROM appointments a\nJOIN appointments b ON a.doctor_id = b.doctor_id AND a.id < b.id\nWHERE a.status != 'cancelled' AND b.status != 'cancelled'\n  AND a.start_time < b.end_time AND b.start_time < a.end_time"),
    ("Proof: passwords are hashed",
     "SELECT email, role, substr(hashed_password, 1, 29) || '...' AS stored_password\nFROM users\nLIMIT 8"),
    ("Who did what (audit log)",
     "SELECT created_at, actor_email, actor_role, action, entity_type, entity_id\nFROM audit_logs\nORDER BY id DESC\nLIMIT 30"),
]


def connect(db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def tables(db: Path) -> list[dict]:
    with connect(db) as con:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out = []
        for n in names:
            cols = [{"name": c["name"], "type": c["type"], "pk": bool(c["pk"]), "required": bool(c["notnull"])}
                    for c in con.execute(f'PRAGMA table_info("{n}")')]
            fks = [{"from": f["from"], "table": f["table"], "to": f["to"]}
                   for f in con.execute(f'PRAGMA foreign_key_list("{n}")')]
            count = con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
            out.append({"name": n, "rows": count, "columns": cols, "links": fks, "about": ABOUT.get(n, "")})
        return out


def rows(db: Path, table: str, limit: int, offset: int, q: str) -> dict:
    known = {t["name"]: t for t in tables(db)}
    if table not in known:
        raise ValueError("Unknown table")
    cols = [c["name"] for c in known[table]["columns"]]
    where, args = "", []
    if q:
        where = "WHERE " + " OR ".join(f'CAST("{c}" AS TEXT) LIKE ?' for c in cols)
        args = [f"%{q}%"] * len(cols)
    with connect(db) as con:
        total = con.execute(f'SELECT COUNT(*) FROM "{table}" {where}', args).fetchone()[0]
        data = con.execute(f'SELECT * FROM "{table}" {where} ORDER BY rowid LIMIT ? OFFSET ?',
                           [*args, limit, offset]).fetchall()
    return {"columns": cols, "rows": [list(r) for r in data], "total": total}


def query(db: Path, sql: str) -> dict:
    body = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--")).strip().rstrip(";")
    if not body.lower().startswith(("select", "with", "pragma", "explain")):
        raise ValueError("Only SELECT queries are allowed here: this viewer is read-only.")
    started = time.monotonic()
    with connect(db) as con:
        con.set_progress_handler(lambda: 1 if time.monotonic() - started > QUERY_SECONDS else 0, 10_000)
        cur = con.execute(body)
        cols = [d[0] for d in cur.description or []]
        data = cur.fetchmany(MAX_ROWS + 1)
    return {"columns": cols, "rows": [list(r) for r in data[:MAX_ROWS]], "truncated": len(data) > MAX_ROWS,
            "ms": round((time.monotonic() - started) * 1000, 1)}


class Handler(BaseHTTPRequestHandler):
    db: Path = DEFAULT_DB

    def log_message(self, *args):  # keep the terminal quiet
        pass

    def send(self, code: int, body: bytes, kind: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reply(self, fn):
        try:
            self.send(200, json.dumps(fn(), default=str).encode())
        except (ValueError, sqlite3.Error) as e:
            self.send(400, json.dumps({"error": str(e)}).encode())

    def do_GET(self):
        url = urlparse(self.path)
        p = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            self.send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif url.path == "/api/meta":
            st = self.db.stat()
            self.reply(lambda: {"path": str(self.db), "size_kb": round(st.st_size / 1024),
                                "modified": time.strftime("%d %b %Y, %H:%M", time.localtime(st.st_mtime)),
                                "examples": EXAMPLES, "tables": tables(self.db)})
        elif url.path == "/api/rows":
            self.reply(lambda: rows(self.db, p.get("table", ""), min(int(p.get("limit", 50)), 200),
                                    max(int(p.get("offset", 0)), 0), p.get("q", "").strip()))
        else:
            self.send(404, b'{"error":"not found"}')

    def do_POST(self):
        if urlparse(self.path).path != "/api/query":
            return self.send(404, b'{"error":"not found"}')
        n = int(self.headers.get("Content-Length", 0))
        sql = json.loads(self.rfile.read(n) or b"{}").get("sql", "")
        self.reply(lambda: query(self.db, sql))


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jeevan HealthCare Database</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#06142a);--ink:light-dark(#0b1a33,#e8f0ff);--mute:light-dark(#4a5d7c,#9db8e4);--line:light-dark(#d9e3f2,#1c3560);--panel:light-dark(#eef5ff,#0a2142);--side:#0a2142;--brand:#1d63d6;--key:light-dark(#184fae,#86b6ff);--str:light-dark(#0f766e,#5eead4);--num:light-dark(#b45309,#fbbf24)}
*{box-sizing:border-box;min-width:0}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Manrope,ui-sans-serif,system-ui,-apple-system,sans-serif;display:grid;grid-template-columns:270px minmax(0,1fr);grid-template-rows:auto minmax(0,1fr)}
header{grid-column:1/-1;background:#06142a;color:#e8f0ff;display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;padding:12px 18px}
header h1{font-size:19px;margin:0;letter-spacing:-.01em}
header .p{font-size:13px;color:#9db8e4;overflow-wrap:anywhere}
.ro{font-size:12px;font-weight:700;background:#0f766e;color:#fff;border-radius:6px;padding:2px 8px;white-space:nowrap}
aside{background:var(--side);color:#e8f0ff;overflow:auto;padding:12px 10px}
aside input{width:100%;font:inherit;font-size:16px;padding:8px 10px;border-radius:8px;border:1px solid #1f4a8a;background:#06142a;color:#fff;margin-bottom:8px}
.nav{display:flex;justify-content:space-between;gap:8px;width:100%;text-align:left;background:transparent;color:#d9e8ff;border:0;border-radius:8px;padding:9px 10px;font:inherit;font-weight:600;cursor:pointer;min-height:40px}
.nav:hover{background:#0e2c55}.nav.on{background:#1d63d6;color:#fff}
.nav span:last-child{color:#9db8e4;font-variant-numeric:tabular-nums;font-weight:500}.nav.on span:last-child{color:#d9e8ff}
.sep{font-size:12px;color:#86b6ff;margin:12px 10px 4px;font-weight:700}
main{overflow:auto;padding:18px 22px 40px}
h2{font-size:26px;letter-spacing:-.02em;margin:0 0 4px}
.sub{color:var(--mute);margin:0 0 14px;max-width:75ch}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 14px;border-bottom:1px solid var(--line)}
.tabs button{font:inherit;font-weight:700;background:transparent;color:var(--mute);border:0;border-bottom:3px solid transparent;padding:8px 12px;cursor:pointer;min-height:40px}
.tabs button.on{color:var(--brand);border-bottom-color:var(--brand)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
.card{background:var(--panel);border-radius:14px;padding:14px 16px;cursor:pointer;border:1px solid transparent}
.card:hover{border-color:var(--brand)}
.card b{font-size:16px}.card .n{font-size:28px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.card p{margin:4px 0 0;color:var(--mute);font-size:14px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
.bar input{font:inherit;font-size:16px;padding:8px 10px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);flex:1 1 220px}
button.b{font:inherit;font-weight:700;border:0;border-radius:8px;padding:8px 14px;background:var(--brand);color:#fff;cursor:pointer;min-height:40px}
button.g{background:var(--panel);color:var(--ink)}
button:disabled{opacity:.45;cursor:default}
button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid #38bdf8;outline-offset:2px}
.info{color:var(--mute);font-size:14px;font-variant-numeric:tabular-nums}
.scroll{overflow:auto;border:1px solid var(--line);border-radius:10px;max-height:62vh}
table{border-collapse:collapse;font-size:13.5px;width:max-content;min-width:100%}
th{position:sticky;top:0;background:var(--panel);text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:7px 10px;border-bottom:1px solid var(--line);max-width:340px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;vertical-align:top}
tr.r{cursor:pointer}tr.r:hover td{background:var(--panel)}
td.null{color:var(--mute);font-style:italic}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.docs{display:grid;gap:10px}
pre.doc{margin:0;background:var(--panel);border-radius:10px;padding:12px 14px;font:13px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
.k{color:var(--key)}.s{color:var(--str)}.d{color:var(--num)}.z{color:var(--mute)}
.schema td{white-space:normal}
.tag{font-size:12px;font-weight:700;border-radius:6px;padding:1px 7px;background:var(--panel);white-space:nowrap}
.link{color:var(--brand);cursor:pointer;font-weight:700;text-decoration:underline}
.rel{display:grid;gap:8px}
.rel div{background:var(--panel);border-radius:10px;padding:10px 14px;font-size:14px}
textarea{width:100%;min-height:150px;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink)}
.ex{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}
.ex button{font:inherit;font-size:13px;font-weight:600;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:999px;padding:5px 12px;cursor:pointer;min-height:34px}
.ex button:hover{border-color:var(--brand)}
.err{color:#e11d48;font-weight:600}
dialog{border:0;border-radius:14px;padding:0;max-width:min(720px,94vw);width:100%;background:var(--bg);color:var(--ink)}
dialog::backdrop{background:#06142a99}
dialog header{border-radius:14px 14px 0 0}
dialog .in{padding:14px}
@media(max-width:760px){body{grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto minmax(0,1fr)}aside{max-height:210px}main{padding:14px 16px 30px}}
</style></head><body>
<header><h1>Jeevan HealthCare database</h1><span class="ro">Read-only</span><span class="p" id="path">Loading</span></header>
<aside><input id="filter" placeholder="Filter tables" aria-label="Filter tables">
<button class="nav on" data-v="overview"><span>Overview</span><span></span></button>
<button class="nav" data-v="relations"><span>How tables link</span><span></span></button>
<button class="nav" data-v="query"><span>Run a query</span><span></span></button>
<div class="sep">Tables</div><div id="tlist"></div></aside>
<main id="main"></main>
<dialog id="dlg"><header><b id="dlgt">Row</b></header><div class="in"><pre class="doc" id="dlgb"></pre><p style="margin:12px 0 0"><button class="b" id="dlgc">Close</button></p></div></dialog>
<script>
{
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtN = (n) => Number(n).toLocaleString();
let META = null, view = 'overview', cur = {table: null, tab: 'rows', offset: 0, q: '', mode: 'table'};
const PAGE_SIZE = 50;

function json(obj) {
  const v = (x) => x === null ? '<span class="z">null</span>' : typeof x === 'number' ? `<span class="d">${x}</span>` : `<span class="s">"${esc(x)}"</span>`;
  return '{\n' + Object.entries(obj).map(([k, x]) => `  <span class="k">"${esc(k)}"</span>: ${v(x)}`).join(',\n') + '\n}';
}
function rowObj(cols, r) { const o = {}; cols.forEach((c, i) => { o[c] = r[i]; }); return o; }
function grid(cols, rs, clickable) {
  if (!rs.length) return '<p class="info">No rows.</p>';
  return `<div class="scroll"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rs.map((r, i) => `<tr class="${clickable ? 'r' : ''}" data-i="${i}">${r.map((x) => x === null ? '<td class="null">null</td>' : typeof x === 'number' ? `<td class="num">${x}</td>` : `<td title="${esc(x)}">${esc(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function api(path, opts) { return fetch(path, opts).then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.error || r.statusText); return d; }); }
function nav() {
  document.querySelectorAll('.nav').forEach((b) => b.classList.toggle('on', view === 'table' ? b.dataset.t === cur.table : b.dataset.v === view));
}
function drawList() {
  const f = $('filter').value.toLowerCase();
  $('tlist').innerHTML = META.tables.filter((t) => t.name.includes(f)).map((t) => `<button class="nav" data-t="${esc(t.name)}"><span>${esc(t.name)}</span><span>${fmtN(t.rows)}</span></button>`).join('');
  nav();
}
function overview() {
  const total = META.tables.reduce((n, t) => n + t.rows, 0);
  $('main').innerHTML = `<h2>${META.tables.length} tables, ${fmtN(total)} rows</h2>
  <p class="sub">This is the app's real database: one SQLite file, created and filled by the FastAPI backend through SQLAlchemy. Click a table to see its rows. Urgency is stored as low, medium, high and critical, which the screens show as routine, soon, urgent and critical.</p>
  <div class="cards">${META.tables.map((t) => `<div class="card" data-t="${esc(t.name)}" tabindex="0"><b>${esc(t.name)}</b><div class="n">${fmtN(t.rows)}</div><p>${esc(t.about)}</p></div>`).join('')}</div>`;
}
function relations() {
  const links = META.tables.flatMap((t) => t.links.map((l) => ({...l, owner: t.name})));
  $('main').innerHTML = `<h2>How the tables link</h2>
  <p class="sub">Each line is a foreign key: a column that points to a row in another table. SQLite enforces these, so an appointment can never point to a doctor who does not exist.</p>
  <div class="rel">${links.map((l) => `<div><span class="link" data-t="${esc(l.owner)}">${esc(l.owner)}</span>.<b>${esc(l.from)}</b> &rarr; <span class="link" data-t="${esc(l.table)}">${esc(l.table)}</span>.${esc(l.to)}</div>`).join('')}</div>`;
}
function queryView(sql) {
  $('main').innerHTML = `<h2>Run a query</h2>
  <p class="sub">Type SQL or press an example. Only SELECT queries run, because the file is opened read-only. Up to 500 rows are shown.</p>
  <div class="ex">${META.examples.map(([n], i) => `<button data-x="${i}">${esc(n)}</button>`).join('')}</div>
  <textarea id="sql" spellcheck="false" aria-label="SQL query">${esc(sql || META.examples[0][1])}</textarea>
  <div class="bar" style="margin-top:8px"><button class="b" id="runq">Run query</button><span class="info" id="qinfo">Cmd + Enter also runs it</span></div><div id="qout"></div>`;
}
function runQuery() {
  $('qinfo').textContent = 'Running';
  api('/api/query', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({sql: $('sql').value})})
    .then((d) => { $('qinfo').textContent = `${fmtN(d.rows.length)} row${d.rows.length === 1 ? '' : 's'}${d.truncated ? ' (first 500)' : ''} in ${d.ms} ms`; $('qout').innerHTML = grid(d.columns, d.rows, false); })
    .catch((e) => { $('qinfo').innerHTML = `<span class="err">${esc(e.message)}</span>`; $('qout').innerHTML = ''; });
}
function tableView() {
  const t = META.tables.find((x) => x.name === cur.table);
  $('main').innerHTML = `<h2>${esc(t.name)}</h2><p class="sub">${esc(t.about)} ${fmtN(t.rows)} rows.</p>
  <div class="tabs"><button data-tab="rows" class="${cur.tab === 'rows' ? 'on' : ''}">Rows</button><button data-tab="schema" class="${cur.tab === 'schema' ? 'on' : ''}">Columns (${t.columns.length})</button></div><div id="body"></div>`;
  if (cur.tab === 'schema') {
    const fk = Object.fromEntries(t.links.map((l) => [l.from, l]));
    $('body').innerHTML = `<div class="scroll schema"><table><thead><tr><th>Column</th><th>Type</th><th>Key</th><th>Required</th><th>Points to</th></tr></thead><tbody>${t.columns.map((c) => `<tr><td><b>${esc(c.name)}</b></td><td>${esc(c.type)}</td><td>${c.pk ? '<span class="tag">primary key</span>' : fk[c.name] ? '<span class="tag">foreign key</span>' : ''}</td><td>${c.required ? 'yes' : 'no'}</td><td>${fk[c.name] ? `<span class="link" data-t="${esc(fk[c.name].table)}">${esc(fk[c.name].table)}</span>.${esc(fk[c.name].to)}` : ''}</td></tr>`).join('')}</tbody></table></div>`;
    return;
  }
  $('body').innerHTML = `<div class="bar"><input id="q" placeholder="Search every column" value="${esc(cur.q)}" aria-label="Search rows"><button class="b g" id="mode">${cur.mode === 'table' ? 'Show as JSON documents' : 'Show as table'}</button></div>
  <div class="bar"><button class="b g" id="pv">Previous</button><button class="b g" id="nx">Next</button><span class="info" id="pinfo">Loading</span></div><div id="out"></div>`;
  loadRows();
}
let lastRows = null;
function loadRows() {
  const qs = new URLSearchParams({table: cur.table, limit: PAGE_SIZE, offset: cur.offset, q: cur.q});
  api('/api/rows?' + qs).then((d) => {
    lastRows = d;
    const end = Math.min(cur.offset + PAGE_SIZE, d.total);
    $('pinfo').textContent = d.total ? `${fmtN(cur.offset + 1)} to ${fmtN(end)} of ${fmtN(d.total)}${cur.q ? ' matching' : ''}` : 'No rows';
    $('pv').disabled = cur.offset === 0; $('nx').disabled = end >= d.total;
    $('out').innerHTML = cur.mode === 'table' ? grid(d.columns, d.rows, true)
      : `<div class="docs">${d.rows.map((r) => `<pre class="doc">${json(rowObj(d.columns, r))}</pre>`).join('')}</div>`;
  }).catch((e) => { $('pinfo').innerHTML = `<span class="err">${esc(e.message)}</span>`; });
}
function go(v, table) {
  view = v;
  if (table) { cur = {table, tab: 'rows', offset: 0, q: '', mode: cur.mode}; }
  nav();
  if (v === 'overview') overview(); else if (v === 'relations') relations(); else if (v === 'query') queryView(); else tableView();
  $('main').scrollTop = 0;
}

document.addEventListener('click', (e) => {
  const n = e.target.closest('[data-v]'); if (n) return go(n.dataset.v);
  const t = e.target.closest('[data-t]'); if (t) return go('table', t.dataset.t);
  const tab = e.target.closest('[data-tab]'); if (tab) { cur.tab = tab.dataset.tab; return tableView(); }
  const x = e.target.closest('[data-x]'); if (x) { $('sql').value = META.examples[Number(x.dataset.x)][1]; return runQuery(); }
  if (e.target.id === 'runq') return runQuery();
  if (e.target.id === 'mode') { cur.mode = cur.mode === 'table' ? 'json' : 'table'; e.target.textContent = cur.mode === 'table' ? 'Show as JSON documents' : 'Show as table'; return loadRows(); }
  if (e.target.id === 'pv') { cur.offset = Math.max(0, cur.offset - PAGE_SIZE); return loadRows(); }
  if (e.target.id === 'nx') { cur.offset += PAGE_SIZE; return loadRows(); }
  if (e.target.id === 'dlgc') return $('dlg').close();
  const r = e.target.closest('tr.r'); if (r && lastRows) { $('dlgt').textContent = `${cur.table}, row ${lastRows.rows[r.dataset.i][0]}`; $('dlgb').innerHTML = json(rowObj(lastRows.columns, lastRows.rows[r.dataset.i])); $('dlg').showModal(); }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && e.target.classList.contains('card')) go('table', e.target.dataset.t);
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && e.target.id === 'sql') runQuery();
});
let qt = null;
document.addEventListener('input', (e) => {
  if (e.target.id === 'filter') drawList();
  if (e.target.id === 'q') { clearTimeout(qt); qt = setTimeout(() => { cur.q = e.target.value.trim(); cur.offset = 0; loadRows(); }, 250); }
});

api('/api/meta').then((m) => { META = m; $('path').textContent = `${m.path}  ·  ${fmtN(m.size_kb)} KB  ·  changed ${m.modified}`; drawList(); overview(); })
  .catch((e) => { $('main').innerHTML = `<p class="err">Could not open the database: ${esc(e.message)}</p>`; });
}
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    db = Path(args.db).resolve()
    if not db.exists():
        raise SystemExit(f"No database at {db}. Start the app once, or run datasets/tools/load_dataset.py --reset.")
    Handler.db = db
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://localhost:{args.port}"
    print(f"Database explorer for {db}\nOpen {url}  (read-only; press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
