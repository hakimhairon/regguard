import { useEffect, useState } from 'react'
import {
  PieChart, Pie, Cell, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  AreaChart, Area,
} from 'recharts'
import {
  Shield, LayoutDashboard, Gavel, Cloud, Radar, RefreshCw,
  Send, FileText, Wrench, CheckCircle2, AlertTriangle, HelpCircle, X, Sparkles, History as HistoryIcon, Clock,
  Server, Plus, Pencil, Trash2,
} from 'lucide-react'

// KimUI-Scape palette
const C = {
  orange: '#f97316', blue: '#3b82f6', blueL: '#60a5fa', emerald: '#10b981',
  emeraldL: '#34d399', violet: '#8b5cf6', violetL: '#a78bfa', rose: '#f43f7a',
  amber: '#f59e0b', ink: '#e6e9f2', muted: '#8b93a7', grid: 'rgba(255,255,255,.08)',
}
const GRAD = {
  orange: 'linear-gradient(135deg,#f97316,#fb923c)',
  blue: 'linear-gradient(135deg,#3b82f6,#60a5fa)',
  emerald: 'linear-gradient(135deg,#10b981,#34d399)',
  violet: 'linear-gradient(135deg,#8b5cf6,#a78bfa)',
  rose: 'linear-gradient(135deg,#f43f7a,#ff6b9d)',
}
const api = (p, opt) => fetch(`/api${p}`, opt).then(r => r.json())

function Stat({ icon: Icon, label, value, sub, grad, glow }) {
  return (
    <div className="glass rounded-3xl p-5 relative overflow-hidden">
      <div className="absolute -right-6 -top-6 w-24 h-24 rounded-full blur-2xl opacity-30" style={{ background: glow }} />
      <div className="flex items-center gap-3 mb-3">
        <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ background: grad }}>
          <Icon size={18} className="text-white" />
        </div>
        <span className="text-slate-400 text-sm font-semibold">{label}</span>
      </div>
      <div className="text-4xl font-extrabold font-display text-white leading-none">{value}</div>
      <div className="text-xs text-slate-400 mt-2">{sub}</div>
    </div>
  )
}

function Badge({ v }) {
  const m = {
    Gap: [C.rose, 'rgba(244,63,122,.14)'], 'Needs-review': [C.amber, 'rgba(245,158,11,.14)'],
    Compliant: [C.emerald, 'rgba(16,185,129,.14)'],
  }[v] || [C.muted, 'rgba(255,255,255,.08)']
  return <span style={{ color: m[0], background: m[1] }} className="text-[11px] font-bold px-2.5 py-1 rounded-full tracking-wide">{v.toUpperCase()}</span>
}

export default function App() {
  const [score, setScore] = useState(null)
  const [gaps, setGaps] = useState([])
  const [controls, setControls] = useState([])
  const [tab, setTab] = useState('gaps')
  const [busy, setBusy] = useState(false)
  const [scanOpen, setScanOpen] = useState(false)
  const [chat, setChat] = useState(() => { try { return JSON.parse(localStorage.getItem('cortx_chat') || '[]') } catch { return [] } }); const [qv, setQv] = useState(''); const [chatting, setChatting] = useState(false)
  const [runs, setRuns] = useState([]); const [detail, setDetail] = useState(null)
  const [accounts, setAccounts] = useState([]); const [addOpen, setAddOpen] = useState(false); const [scanningId, setScanningId] = useState(null)
  const [runOpen, setRunOpen] = useState(false)
  const [view, setView] = useState('overview'); const [editAcct, setEditAcct] = useState(null)
  const [acctResult, setAcctResult] = useState(null)
  const [byAcct, setByAcct] = useState([]); const [botOpen, setBotOpen] = useState(false)
  const [rem, setRem] = useState([])
  const loadRem = async () => setRem(await api('/remediations'))
  const setRemStatus = async (it, status) => {
    await fetch('/api/remediations/status', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ acct_id: it.ACCT_ID, control_id: it.CONTROL_ID, status }) })
    setRem(rs => rs.map(x => (x.ACCT_ID === it.ACCT_ID && x.CONTROL_ID === it.CONTROL_ID) ? { ...x, STATUS: status } : x))
  }

  const load = async () => { setScore(await api('/score')); setGaps(await api('/gaps')); setControls(await api('/controls')); setByAcct(await api('/by-account')) }
  const loadHistory = async () => setRuns(await api('/history'))
  const loadAccounts = async () => setAccounts(await api('/accounts'))
  useEffect(() => { load(); loadHistory(); loadAccounts() }, [])
  useEffect(() => { if (tab === 'history') loadHistory() }, [tab])
  useEffect(() => { try { localStorage.setItem('cortx_chat', JSON.stringify(chat)) } catch { /* ignore quota */ } }, [chat])
  useEffect(() => { if (view === 'remediation') loadRem() }, [view])
  const regrade = async () => { setBusy(true); await api('/grade', { method: 'POST' }); await load(); await loadHistory(); setBusy(false) }
  const rerun = async (id) => {
    setScanningId(id)
    try {
      const r = await fetch(`/api/accounts/${id}/scan`, { method: 'POST' }).then(x => x.json())
      if (r.status !== 'ok') throw new Error(r.detail || 'scan failed')
      await load(); await loadHistory(); await loadAccounts()
    } catch (e) { alert('Scan failed: ' + (e.message || e)) }
    setScanningId(null)
  }
  const deleteAccount = async (a) => {
    if (!window.confirm(`Delete account "${a.label}"? This removes its stored credentials locally. Historical scans are kept.`)) return
    await fetch(`/api/accounts/${a.id}`, { method: 'DELETE' })
    await loadAccounts(); await load(); await loadHistory()
  }
  const openAccount = async (a) => { setView('account'); setAcctResult(null); setAcctResult(await api(`/accounts/${a.id}/results`)) }
  const scanAccount = async (id) => { await rerun(id); if (view === 'account') setAcctResult(await api(`/accounts/${id}/results`)) }

  const pct = score?.PCT ?? 0
  const ring = pct >= 70 ? C.emerald : pct >= 40 ? C.amber : C.rose
  const donut = [{ v: pct }, { v: 100 - pct }]
  const bars = [
    { name: 'Compliant', v: score?.COMPLIANT ?? 0, c: C.emerald },
    { name: 'Gap', v: score?.GAPS ?? 0, c: C.rose },
    { name: 'Needs review', v: score?.REVIEW ?? 0, c: C.amber },
  ]
  const trend = [...runs].reverse().map(r => ({
    t: (() => { try { return new Date(r.SCANNED_AT.replace(' ', 'T')).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) } catch { return r.SCANNED_AT } })(),
    pct: r.PCT,
  }))

  const ask = async () => {
    if (!qv.trim()) return
    const q = qv; setQv(''); setChat(c => [...c, { role: 'user', text: q }]); setChatting(true)
    const r = await api('/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: q }) })
    setChat(c => [...c, { role: 'bot', text: r.answer }]); setChatting(false)
  }

  const NavItem = ({ icon: Icon, label, active, onClick }) => (
    <div onClick={onClick} className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold cursor-pointer transition
      ${active ? 'text-white glass-hi' : 'text-slate-400 hover:text-slate-200'}`}>
      <Icon size={18} /> {label}
    </div>
  )

  return (
    <div className="min-h-screen flex">
      {/* sidebar */}
      <aside className="w-64 shrink-0 p-4 flex flex-col gap-2 border-r border-white/5">
        <div className="flex items-center gap-3 px-2 py-3 mb-2">
          <div className="w-10 h-10 rounded-xl flex items-center justify-center" style={{ background: GRAD.orange }}>
            <Shield size={20} className="text-white" />
          </div>
          <div>
            <div className="font-extrabold font-display text-white text-lg leading-none">Cortx</div>
            <div className="text-[11px] text-slate-500">RMiT Compliance</div>
          </div>
        </div>
        <NavItem icon={LayoutDashboard} label="Overview" active={view === 'overview'} onClick={() => setView('overview')} />
        <NavItem icon={Server} label="Accounts" active={view === 'accounts'} onClick={() => setView('accounts')} />
        <NavItem icon={Gavel} label="RMiT C10 & C11" active={view === 'rmit'} onClick={() => setView('rmit')} />
        <NavItem icon={Wrench} label="Remediation" active={view === 'remediation'} onClick={() => setView('remediation')} />
        <NavItem icon={FileText} label="Reports" active={view === 'reports'} onClick={() => setView('reports')} />

        <div className="mt-auto flex items-center gap-2 text-[11px] text-slate-500 px-2">
          <Sparkles size={13} /> Powered by Snowflake Cortex
        </div>
      </aside>

      {/* main */}
      <main className="flex-1 p-8 max-w-[1500px] mx-auto w-full">
        {view === 'accounts' && (
          <AccountsPage accounts={accounts} scanningId={scanningId}
            onAdd={() => setAddOpen(true)} onEdit={(a) => setEditAcct(a)}
            onDelete={deleteAccount} onScan={rerun} onOpen={openAccount} />
        )}
        {view === 'account' && (
          <AccountResultPage data={acctResult} scanningId={scanningId}
            onBack={() => setView('accounts')} onScan={scanAccount} />
        )}
        {view === 'rmit' && <RmitPage />}
        {view === 'remediation' && <RemediationPage items={rem} onStatus={setRemStatus} />}
        {view === 'reports' && <ReportsPage score={score} controls={controls} gaps={gaps} byAcct={byAcct} />}
        {view === 'overview' && (<>
        {/* hero */}
        <div className="glass rounded-3xl p-7 mb-6 flex justify-between items-center relative overflow-hidden">
          <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.orange }} />
          <div className="absolute right-10 -bottom-20 w-64 h-64 rounded-full blur-3xl opacity-20" style={{ background: GRAD.violet }} />
          <div className="relative">
            <h1 className="text-3xl font-extrabold font-display text-white">Compliance Overview</h1>
            <p className="text-sm text-slate-400 mt-1.5">Bank Negara Malaysia · RMiT C10 &amp; C11 · AWS control assurance, graded by Snowflake Cortex</p>
          </div>
          <button onClick={() => setRunOpen(true)}
            className="relative glass-hi hover:bg-white/10 text-white px-5 py-2.5 rounded-xl text-sm font-semibold flex items-center gap-2">
            <RefreshCw size={16} /> Run grading
          </button>
        </div>

        {/* KPIs */}
        <div className="grid grid-cols-4 gap-5 mb-6">
          <Stat icon={FileText} label="Compliance" value={`${pct}%`} sub={`${score?.COMPLIANT ?? 0} of ${score?.TOTAL ?? 0} controls · ${score?.ACCOUNTS ?? 0} account${(score?.ACCOUNTS ?? 0) === 1 ? '' : 's'}`} grad={GRAD.orange} glow={C.orange} />
          <Stat icon={CheckCircle2} label="Compliant" value={score?.COMPLIANT ?? 0} sub="meeting RMiT" grad={GRAD.emerald} glow={C.emerald} />
          <Stat icon={AlertTriangle} label="Gaps" value={score?.GAPS ?? 0} sub="need remediation" grad={GRAD.rose} glow={C.rose} />
          <Stat icon={HelpCircle} label="Needs review" value={score?.REVIEW ?? 0} sub="manual attestation" grad={GRAD.violet} glow={C.violet} />
        </div>

        {/* charts */}
        <div className="grid grid-cols-[380px_1fr] gap-5 mb-6">
          <div className="glass rounded-3xl p-6">
            <div className="font-bold font-display text-white mb-2">Compliance score</div>
            <div className="relative h-[220px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={donut} dataKey="v" innerRadius={74} outerRadius={100} startAngle={90} endAngle={-270} stroke="none">
                    <Cell fill={ring} /><Cell fill="rgba(255,255,255,.07)" />
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <div className="text-5xl font-extrabold font-display text-white">{pct}%</div>
                <div className="text-xs text-slate-400 mt-1">compliant</div>
              </div>
            </div>
          </div>
          <div className="glass rounded-3xl p-6">
            <div className="font-bold font-display text-white mb-2">Controls by verdict</div>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={bars} layout="vertical" margin={{ left: 24, right: 24 }}>
                <CartesianGrid horizontal={false} stroke={C.grid} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: C.muted }} axisLine={{ stroke: C.grid }} tickLine={false} />
                <YAxis type="category" dataKey="name" width={96} tick={{ fontSize: 12, fill: C.muted }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: 'rgba(255,255,255,.04)' }} contentStyle={{ background: '#0f1424', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, color: '#fff' }} />
                <Bar dataKey="v" radius={[0, 8, 8, 0]} barSize={26}>{bars.map((b, i) => <Cell key={i} fill={b.c} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* per-account analysis */}
        <div className="grid grid-cols-2 gap-5 mb-6">
          <div className="glass rounded-3xl p-6">
            <div className="font-bold font-display text-white mb-2">Compliance by account</div>
            {byAcct.length === 0 ? (
              <div className="text-sm text-slate-500 py-12 text-center">No scanned accounts yet. Add an account and run grading.</div>
            ) : (
              <ResponsiveContainer width="100%" height={Math.max(180, byAcct.length * 46)}>
                <BarChart data={byAcct} layout="vertical" margin={{ left: 16, right: 28 }}>
                  <CartesianGrid horizontal={false} stroke={C.grid} />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 12, fill: C.muted }} axisLine={{ stroke: C.grid }} tickLine={false} unit="%" />
                  <YAxis type="category" dataKey="LABEL" width={120} tick={{ fontSize: 12, fill: C.muted }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: 'rgba(255,255,255,.04)' }} contentStyle={{ background: '#0f1424', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, color: '#fff' }} formatter={(v) => [`${v}%`, 'Compliance']} />
                  <Bar dataKey="PCT" radius={[0, 8, 8, 0]} barSize={22}>
                    {byAcct.map((a, i) => <Cell key={i} fill={a.PCT >= 70 ? C.emerald : a.PCT >= 40 ? C.amber : C.rose} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="glass rounded-3xl p-6">
            <div className="font-bold font-display text-white mb-2">Verdict breakdown by account</div>
            {byAcct.length === 0 ? (
              <div className="text-sm text-slate-500 py-12 text-center">Run grading to see per-account verdicts.</div>
            ) : (
              <ResponsiveContainer width="100%" height={Math.max(180, byAcct.length * 46)}>
                <BarChart data={byAcct} layout="vertical" margin={{ left: 16, right: 16 }}>
                  <CartesianGrid horizontal={false} stroke={C.grid} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: C.muted }} axisLine={{ stroke: C.grid }} tickLine={false} />
                  <YAxis type="category" dataKey="LABEL" width={120} tick={{ fontSize: 12, fill: C.muted }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: 'rgba(255,255,255,.04)' }} contentStyle={{ background: '#0f1424', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, color: '#fff' }} />
                  <Bar dataKey="COMPLIANT" stackId="v" fill={C.emerald} radius={[8, 0, 0, 8]} barSize={22} name="Compliant" />
                  <Bar dataKey="GAPS" stackId="v" fill={C.rose} barSize={22} name="Gap" />
                  <Bar dataKey="REVIEW" stackId="v" fill={C.amber} radius={[0, 8, 8, 0]} barSize={22} name="Needs review" />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        </>)}
      </main>

      {addOpen && <AddAccountModal onClose={() => setAddOpen(false)}
        onAdded={async () => { setAddOpen(false); await loadAccounts() }} />}
      {runOpen && <RunModal accounts={accounts} onClose={() => setRunOpen(false)}
        onDone={async () => { setRunOpen(false); await load(); await loadHistory(); await loadAccounts() }} />}
      {editAcct && <EditAccountModal acct={editAcct} onClose={() => setEditAcct(null)}
        onSaved={async () => { setEditAcct(null); await loadAccounts(); await load() }} />}
      {detail && <RunDetail data={detail} onClose={() => setDetail(null)} />}

      {/* Cortx Copilot — floating data chatbot */}
      <div className="fixed bottom-6 right-6 z-50">
        {botOpen ? (
          <div className="glass-hi rounded-3xl w-[380px] h-[520px] flex flex-col shadow-2xl overflow-hidden" style={{ background: 'rgba(15,20,36,.96)' }}>
            <div className="flex items-center justify-between px-5 py-4 border-b border-white/10">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl flex items-center justify-center" style={{ background: GRAD.violet }}><Sparkles size={17} className="text-white" /></div>
                <div>
                  <div className="font-bold font-display text-white leading-none">Cortx Copilot</div>
                  <div className="text-[10px] text-slate-400 mt-1">Ask about your compliance data</div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                {chat.length > 0 && <button onClick={() => setChat([])} title="Clear chat" className="text-[11px] text-slate-400 hover:text-white">Clear</button>}
                <button onClick={() => setBotOpen(false)}><X size={18} className="text-slate-400 hover:text-white" /></button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto flex flex-col gap-3 p-4">
              {chat.length === 0 && (
                <div className="text-slate-400 text-sm leading-relaxed">
                  Hi, I’m <b className="text-white">Cortx</b> 👋<br />
                  Ask me things like <span className="text-slate-300">“Which accounts have the most gaps?”</span> or <span className="text-slate-300">“Which clause 11 controls are we failing?”</span> — grounded in RMiT and your latest scan data.
                </div>
              )}
              {chat.map((m, i) => (
                <div key={i} className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${m.role === 'user' ? 'self-end text-white' : 'self-start glass-hi text-slate-200'}`}
                  style={m.role === 'user' ? { background: GRAD.violet } : {}}>{m.text}</div>
              ))}
              {chatting && <div className="self-start glass-hi rounded-2xl px-4 py-2.5 text-sm text-slate-400">Thinking…</div>}
            </div>
            <div className="flex gap-2 p-3 border-t border-white/10">
              <input value={qv} onChange={e => setQv(e.target.value)} onKeyDown={e => e.key === 'Enter' && ask()}
                placeholder="Ask Cortx…"
                className="flex-1 glass rounded-xl px-4 py-2.5 text-sm text-white outline-none placeholder:text-slate-500 focus:border-white/25" />
              <button onClick={ask} disabled={chatting} className="text-white px-4 rounded-xl disabled:opacity-50" style={{ background: GRAD.violet }}><Send size={16} /></button>
            </div>
          </div>
        ) : (
          <button onClick={() => setBotOpen(true)} title="Ask Cortx"
            className="w-14 h-14 rounded-full flex items-center justify-center shadow-2xl hover:opacity-90 transition" style={{ background: GRAD.violet }}>
            <Sparkles size={22} className="text-white" />
          </button>
        )}
      </div>
    </div>
  )
}

function AddAccountModal({ onClose, onAdded }) {
  const [f, setF] = useState({ label: '', access_key: '', secret_key: '', session_token: '', region: 'ap-southeast-1' })
  const [busy, setBusy] = useState(false); const [msg, setMsg] = useState(null)
  const submit = async () => {
    if (!f.label || !f.access_key || !f.secret_key) { setMsg({ ok: false, text: 'Label, access key and secret key are required.' }); return }
    setBusy(true); setMsg(null)
    try {
      const r = await fetch('/api/accounts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(f) })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || 'Validation failed')
      onAdded(d.id)
    } catch (e) { setMsg({ ok: false, text: String(e.message || e) }); setBusy(false) }
  }
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50" onClick={onClose}>
      <div className="glass-hi rounded-3xl p-6 w-[460px]" style={{ background: 'rgba(15,20,36,.9)' }} onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-1">
          <div className="flex items-center gap-2 font-bold font-display text-lg text-white">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: GRAD.orange }}><Cloud size={16} className="text-white" /></div>
            Add AWS account
          </div>
          <button onClick={onClose}><X size={18} className="text-slate-400" /></button>
        </div>
        <p className="text-xs text-slate-400 mb-4">Use temporary STS read-only credentials (AWS SecurityAudit / ReadOnlyAccess). Stored locally only; credentials are validated on add. Run a scan later from the Accounts page.</p>
        <input placeholder="account label (e.g. Acme Prod)" value={f.label} onChange={e => setF({ ...f, label: e.target.value })}
          className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-2.5 outline-none placeholder:text-slate-500 focus:border-white/25" />
        {['access_key', 'secret_key', 'session_token'].map(k => (
          <input key={k} type={k === 'session_token' ? 'text' : 'password'} placeholder={k.replace('_', ' ')}
            value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })}
            className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-2.5 outline-none placeholder:text-slate-500 focus:border-white/25" />
        ))}
        <select value={f.region} onChange={e => setF({ ...f, region: e.target.value })}
          className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-4 outline-none">
          {['ap-southeast-1', 'us-east-1', 'us-west-2', 'eu-west-1', 'ap-southeast-2'].map(r => <option key={r} className="bg-slate-900">{r}</option>)}
        </select>
        {msg && <div className={`text-sm mb-3 ${msg.ok ? 'text-emerald-400' : 'text-rose-400'}`}>{msg.text}</div>}
        <button onClick={submit} disabled={busy}
          className="w-full text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2 hover:opacity-90" style={{ background: GRAD.orange }}>
          {busy ? <RefreshCw size={16} className="animate-spin" /> : <Plus size={16} />} {busy ? 'Validating…' : 'Add account'}
        </button>
      </div>
    </div>
  )
}

function HistoryPanel({ runs, onOpen }) {
  const dt = (s) => { try { return new Date(s.replace(' ', 'T')).toLocaleString() } catch { return s } }
  return (
    <div className="glass rounded-2xl overflow-hidden">
      <table className="w-full text-sm">
        <thead className="text-slate-400 text-left bg-white/5">
          <tr>{['When', 'Source', 'Account', 'Region', 'Score', 'Gaps', ''].map(h =>
            <th key={h} className="px-5 py-3.5 font-semibold">{h}</th>)}</tr>
        </thead>
        <tbody>
          {runs.length === 0 && <tr><td className="px-5 py-6 text-slate-500" colSpan={7}>No scans yet. Run a scan or refresh grading.</td></tr>}
          {runs.map((r, i) => (
            <tr key={i} className="border-t border-white/5 hover:bg-white/5 cursor-pointer" onClick={() => onOpen(r.SCAN_ID)}>
              <td className="px-5 py-3.5 text-slate-200 flex items-center gap-2"><Clock size={14} className="text-slate-500" /> {dt(r.SCANNED_AT)}</td>
              <td className="px-5 py-3.5"><span className="text-[11px] font-bold px-2 py-1 rounded-full bg-white/8 text-slate-300 uppercase">{r.SOURCE}</span></td>
              <td className="px-5 py-3.5 font-mono text-slate-300">{r.ACCOUNT_ID || '—'}</td>
              <td className="px-5 py-3.5 text-slate-400">{r.REGION || '—'}</td>
              <td className="px-5 py-3.5 font-bold" style={{ color: r.PCT >= 70 ? C.emerald : r.PCT >= 40 ? C.amber : C.rose }}>{r.PCT}%</td>
              <td className="px-5 py-3.5 text-slate-300">{r.GAPS}</td>
              <td className="px-5 py-3.5 text-blue-400 text-xs font-semibold">Review →</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RunDetail({ data, onClose }) {
  const r = data.run || {}
  const dt = (s) => { try { return new Date(s.replace(' ', 'T')).toLocaleString() } catch { return s } }
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-6" onClick={onClose}>
      <div className="glass-hi rounded-3xl p-6 w-[720px] max-h-[85vh] overflow-y-auto" style={{ background: 'rgba(15,20,36,.92)' }} onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-start mb-4">
          <div>
            <div className="flex items-center gap-2 font-bold font-display text-lg text-white">
              <HistoryIcon size={18} className="text-orange-400" /> Scan {r.SCAN_ID}
            </div>
            <div className="text-xs text-slate-400 mt-1">{dt(r.SCANNED_AT)} · {r.SOURCE}{r.ACCOUNT_ID ? ` · ${r.ACCOUNT_ID}` : ''}{r.REGION ? ` · ${r.REGION}` : ''}</div>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-3xl font-extrabold font-display" style={{ color: r.PCT >= 70 ? C.emerald : r.PCT >= 40 ? C.amber : C.rose }}>{r.PCT}%</div>
            <button onClick={onClose}><X size={18} className="text-slate-400" /></button>
          </div>
        </div>
        <div className="flex flex-col gap-2.5">
          {data.items.map((it, i) => (
            <div key={i} className="glass rounded-xl p-4">
              <div className="flex items-center gap-3 mb-1.5">
                <span className="font-mono text-white font-bold">{it.RMIT_PARA}</span>
                <span className="text-slate-500 text-sm">{it.TITLE}</span>
                <Badge v={it.VERDICT} />
              </div>
              <div className="text-sm text-slate-300"><b className="text-white">Evidence</b> — {it.EVIDENCE}</div>
              {it.JUSTIFICATION && <div className="text-sm text-slate-400 mt-1">{it.JUSTIFICATION}</div>}
              {it.REMEDIATION && <div className="text-sm text-slate-400 mt-1"><b className="text-slate-300">Fix</b> — {it.REMEDIATION}</div>}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function RunModal({ accounts, onClose, onDone }) {
  const [sel, setSel] = useState(() => new Set(accounts.map(a => a.id)))
  const [busy, setBusy] = useState(false); const [res, setRes] = useState(null)
  const toggle = (id) => setSel(s => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const run = async () => {
    if (sel.size === 0) return
    setBusy(true); setRes(null)
    try {
      const r = await fetch('/api/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ account_ids: [...sel] }),
      }).then(x => x.json())
      setRes(r.results || [])
      await onDone()
    } catch (e) { setRes([{ ok: false, error: String(e.message || e) }]) }
    setBusy(false)
  }
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50" onClick={onClose}>
      <div className="glass-hi rounded-3xl p-6 w-[460px]" style={{ background: 'rgba(15,20,36,.92)' }} onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-1">
          <div className="flex items-center gap-2 font-bold font-display text-lg text-white">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: GRAD.orange }}><RefreshCw size={16} className="text-white" /></div>
            Run grading
          </div>
          <button onClick={onClose}><X size={18} className="text-slate-400" /></button>
        </div>
        <p className="text-xs text-slate-400 mb-4">Select which accounts to scan &amp; grade. The Overview aggregates the latest run across all accounts.</p>
        {accounts.length === 0 && <div className="text-sm text-slate-400 mb-3">No accounts yet — add one first.</div>}
        <div className="flex flex-col gap-2 mb-4 max-h-64 overflow-y-auto">
          {accounts.map(a => (
            <label key={a.id} className="glass rounded-xl px-3.5 py-2.5 flex items-center gap-3 cursor-pointer">
              <input type="checkbox" checked={sel.has(a.id)} onChange={() => toggle(a.id)} className="accent-orange-500 w-4 h-4" />
              <div className="flex-1 min-w-0">
                <div className="text-sm font-semibold text-white truncate">{a.label}</div>
                <div className="text-[10px] text-slate-500 font-mono">{a.account_id || a.region}</div>
              </div>
              {res && (() => { const rr = res.find(x => x.id === a.id); return rr ? <span className={`text-xs font-bold ${rr.ok ? 'text-emerald-400' : 'text-rose-400'}`}>{rr.ok ? rr.pct + '%' : 'failed'}</span> : null })()}
            </label>
          ))}
        </div>
        <button onClick={run} disabled={busy || sel.size === 0}
          className="w-full text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2 hover:opacity-90 disabled:opacity-50" style={{ background: GRAD.orange }}>
          {busy ? <RefreshCw size={16} className="animate-spin" /> : <RefreshCw size={16} />} {busy ? 'Scanning & grading…' : `Run grading (${sel.size})`}
        </button>
      </div>
    </div>
  )
}


function AccountsPage({ accounts, scanningId, onAdd, onEdit, onDelete, onScan, onOpen }) {
  const dt = (s) => { try { return new Date(s).toLocaleString() } catch { return s } }
  const stop = (fn) => (e) => { e.stopPropagation(); fn() }
  return (
    <div>
      {/* header */}
      <div className="glass rounded-3xl p-7 mb-6 flex justify-between items-center relative overflow-hidden">
        <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.blue }} />
        <div className="relative">
          <h1 className="text-3xl font-extrabold font-display text-white">AWS Accounts</h1>
          <p className="text-sm text-slate-400 mt-1.5">Register accounts with read-only STS credentials. Scan, edit or remove them here — credentials are stored locally only.</p>
        </div>
        <button onClick={onAdd}
          className="relative text-white px-5 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 hover:opacity-90" style={{ background: GRAD.orange }}>
          <Plus size={16} /> Add account
        </button>
      </div>

      {/* table */}
      <div className="glass rounded-2xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-slate-400 text-left bg-white/5">
            <tr>{['Label', 'Account ID', 'Region', 'Last score', 'Last scanned', 'Actions'].map(h =>
              <th key={h} className="px-5 py-3.5 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {accounts.length === 0 && (
              <tr><td colSpan={6} className="px-5 py-10 text-slate-500 text-center">
                No accounts yet. Click <b className="text-slate-300">Add account</b> to register one.
              </td></tr>
            )}
            {accounts.map(a => {
              const pc = a.last_pct == null ? C.muted : a.last_pct >= 70 ? C.emerald : a.last_pct >= 40 ? C.amber : C.rose
              return (
                <tr key={a.id} onClick={() => onOpen(a)} className="border-t border-white/5 hover:bg-white/5 cursor-pointer">
                  <td className="px-5 py-3.5 text-white font-semibold">{a.label}</td>
                  <td className="px-5 py-3.5 font-mono text-slate-300">{a.account_id || '—'}</td>
                  <td className="px-5 py-3.5 text-slate-400">{a.region}</td>
                  <td className="px-5 py-3.5 font-bold" style={{ color: pc }}>{a.last_pct == null ? '—' : a.last_pct + '%'}</td>
                  <td className="px-5 py-3.5 text-slate-400">{a.last_scanned ? dt(a.last_scanned) : '—'}</td>
                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-2">
                      <button onClick={stop(() => onScan(a.id))} disabled={scanningId === a.id} title="Scan & grade"
                        className="glass-hi hover:bg-white/10 text-slate-200 px-2.5 py-1.5 rounded-lg flex items-center gap-1 text-xs font-semibold disabled:opacity-50">
                        {scanningId === a.id ? <RefreshCw size={14} className="animate-spin" /> : <Radar size={14} />} Scan
                      </button>
                      <button onClick={stop(() => onEdit(a))} title="Edit"
                        className="glass-hi hover:bg-white/10 text-slate-200 px-2.5 py-1.5 rounded-lg flex items-center gap-1 text-xs font-semibold">
                        <Pencil size={14} /> Edit
                      </button>
                      <button onClick={stop(() => onDelete(a))} title="Delete"
                        className="text-rose-400 border border-rose-500/20 hover:bg-rose-500/15 px-2.5 py-1.5 rounded-lg flex items-center gap-1 text-xs font-semibold">
                        <Trash2 size={14} /> Delete
                      </button>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function EditAccountModal({ acct, onClose, onSaved }) {
  const [f, setF] = useState({ label: acct.label, region: acct.region, access_key: '', secret_key: '', session_token: '' })
  const [busy, setBusy] = useState(false); const [msg, setMsg] = useState(null)
  const submit = async () => {
    if (!f.label) { setMsg('Label is required.'); return }
    setBusy(true); setMsg(null)
    const body = { label: f.label, region: f.region }
    if (f.access_key || f.secret_key) {
      if (!(f.access_key && f.secret_key)) { setMsg('Provide both access key and secret key to rotate credentials.'); setBusy(false); return }
      body.access_key = f.access_key; body.secret_key = f.secret_key; body.session_token = f.session_token
    }
    try {
      const r = await fetch(`/api/accounts/${acct.id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || 'Update failed')
      onSaved()
    } catch (e) { setMsg(String(e.message || e)); setBusy(false) }
  }
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50" onClick={onClose}>
      <div className="glass-hi rounded-3xl p-6 w-[460px]" style={{ background: 'rgba(15,20,36,.9)' }} onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-1">
          <div className="flex items-center gap-2 font-bold font-display text-lg text-white">
            <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ background: GRAD.blue }}><Pencil size={16} className="text-white" /></div>
            Edit account
          </div>
          <button onClick={onClose}><X size={18} className="text-slate-400" /></button>
        </div>
        <p className="text-xs text-slate-400 mb-4">Update the label or region. Leave the credential fields blank to keep the current keys; fill them to rotate (re-validated against AWS).</p>
        <input placeholder="account label" value={f.label} onChange={e => setF({ ...f, label: e.target.value })}
          className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-2.5 outline-none placeholder:text-slate-500 focus:border-white/25" />
        <select value={f.region} onChange={e => setF({ ...f, region: e.target.value })}
          className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-2.5 outline-none">
          {['ap-southeast-1', 'us-east-1', 'us-west-2', 'eu-west-1', 'ap-southeast-2'].map(r => <option key={r} className="bg-slate-900">{r}</option>)}
        </select>
        {['access_key', 'secret_key', 'session_token'].map(k => (
          <input key={k} type={k === 'session_token' ? 'text' : 'password'} placeholder={`${k.replace('_', ' ')} (leave blank to keep)`}
            value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })}
            className="w-full glass rounded-xl px-3.5 py-2.5 text-sm text-white mb-2.5 outline-none placeholder:text-slate-500 focus:border-white/25" />
        ))}
        {msg && <div className="text-sm mb-3 text-rose-400">{msg}</div>}
        <button onClick={submit} disabled={busy}
          className="w-full text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2 hover:opacity-90 disabled:opacity-50" style={{ background: GRAD.blue }}>
          {busy ? <RefreshCw size={16} className="animate-spin" /> : <CheckCircle2 size={16} />} {busy ? 'Saving…' : 'Save changes'}
        </button>
      </div>
    </div>
  )
}


const RMIT_GROUPS = [
  { range: '10.7', title: 'Environment Segregation', desc: 'Workload deployed in correct AWS account/VPC, Security Groups, IAM isolation, subnet segregation, production/non-production separation.' },
  { range: '10.17–10.19', title: 'Patch & End-of-Life', desc: 'Amazon Inspector findings, Systems Manager Inventory, Patch Manager (if configured), AMI currency, OS version, package versions, unsupported software.' },
  { range: '10.20–10.23', title: 'Cryptography', desc: 'EBS encryption, RDS encryption, S3 SSE, EFS encryption, KMS CMKs, ACM certificates, TLS configuration, Secrets Manager/Parameter Store encryption.' },
  { range: '10.24–10.35', title: 'Infrastructure Resilience & Availability', desc: 'EC2 Auto Scaling, Multi-AZ, ALB/NLB, RDS Multi-AZ, ECS/EKS HA, Route 53 health checks, CloudWatch health monitoring, DR configuration.' },
  { range: '10.36–10.43', title: 'Network Security & Resilience', desc: 'VPC, Security Groups, NACLs, Route Tables, NAT Gateway, Internet Gateway, PrivateLink, VPC Endpoints, AWS Network Firewall (if applicable), VPC Flow Logs.' },
  { range: '10.44–10.45', title: 'Backup & Recovery', desc: 'AWS Backup jobs, Backup Vaults, RDS snapshots, EBS snapshots, backup retention, restore testing evidence.' },
  { range: '10.50–10.52', title: 'Cloud Services Security', desc: 'Resource configuration against AWS best practices, AWS Config compliance, Security Hub findings, service-specific security settings, AWS Artifact (shared responsibility reference).' },
  { range: '10.53–10.57', title: 'IAM & Access Control', desc: 'EC2 instance profiles, IAM roles, least privilege policies, IAM Access Analyzer, Secrets Manager, temporary credentials, MFA (where applicable), root account restrictions.' },
  { range: '11.1–11.3', title: 'Cyber Risk Management', desc: 'AWS Config, Security Hub, Systems Manager Inventory, Amazon Inspector, GuardDuty, resource inventory, compliance dashboards.' },
  { range: '11.8–11.11', title: 'Cyber Operations', desc: 'Amazon Inspector, GuardDuty, Security Hub, CloudTrail, CloudWatch, AWS Config, EventBridge security automation, vulnerability findings.' },
  { range: '11.12–11.17', title: 'Incident Response & Recovery', desc: 'CloudTrail, CloudWatch Logs, EventBridge, AWS Backup restore capability, Systems Manager Automation, recovery procedures (customer evidence), incident response integrations.' },
]

function RmitPage() {
  return (
    <div>
      <div className="glass rounded-3xl p-7 mb-6 relative overflow-hidden">
        <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.violet }} />
        <div className="relative">
          <h1 className="text-3xl font-extrabold font-display text-white">RMiT C10 &amp; C11</h1>
          <p className="text-sm text-slate-400 mt-1.5">Bank Negara Malaysia · Risk Management in Technology — the {RMIT_GROUPS.length} control groups Cortx assesses, mapped to AWS evidence.</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-4">
        {RMIT_GROUPS.map((g, i) => (
          <div key={i} className="glass rounded-2xl p-5 flex flex-col">
            <div className="flex items-center gap-3 mb-2">
              <span className="text-[11px] font-bold px-2.5 py-1 rounded-full font-mono text-white" style={{ background: GRAD.violet }}>C{g.range}</span>
              <span className="font-bold font-display text-white">{g.title}</span>
            </div>
            <p className="text-sm text-slate-400 leading-relaxed">{g.desc}</p>
          </div>
        ))}
      </div>
    </div>
  )
}


function AccountResultPage({ data, scanningId, onBack, onScan }) {
  const dt = (s) => { try { return new Date(String(s).replace(' ', 'T')).toLocaleString() } catch { return s } }
  if (!data) return <div className="glass rounded-2xl p-10 text-slate-500 text-sm text-center">Loading account results…</div>
  const a = data.account || {}
  const L = data.latest
  const items = data.items || []
  const busy = scanningId === a.id

  const header = (
    <div className="glass rounded-3xl p-7 mb-6 flex justify-between items-center relative overflow-hidden">
      <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.orange }} />
      <div className="relative">
        <button onClick={onBack} className="text-xs text-slate-400 hover:text-white mb-2 flex items-center gap-1">← Back to accounts</button>
        <h1 className="text-3xl font-extrabold font-display text-white">{a.label}</h1>
        <p className="text-sm text-slate-400 mt-1.5 font-mono">{a.account_id || '—'} · {a.region}{L ? ` · last scan ${dt(L.SCANNED_AT)}` : ''}</p>
      </div>
      <button onClick={() => onScan(a.id)} disabled={busy}
        className="relative text-white px-5 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 hover:opacity-90 disabled:opacity-50" style={{ background: GRAD.orange }}>
        {busy ? <RefreshCw size={16} className="animate-spin" /> : <Radar size={16} />} {busy ? 'Scanning…' : 'Scan & grade'}
      </button>
    </div>
  )

  if (!L) return <div>{header}<div className="glass rounded-2xl p-10 text-slate-500 text-sm text-center">No scans yet for this account. Click <b className="text-slate-300">Scan &amp; grade</b> to run the first assessment.</div></div>

  const pct = L.PCT ?? 0
  const ring = pct >= 70 ? C.emerald : pct >= 40 ? C.amber : C.rose
  const donut = [{ v: pct }, { v: 100 - pct }]
  const bars = [
    { name: 'Compliant', v: L.COMPLIANT ?? 0, c: C.emerald },
    { name: 'Gap', v: L.GAPS ?? 0, c: C.rose },
    { name: 'Needs review', v: L.REVIEW ?? 0, c: C.amber },
  ]
  const trend = [...(data.history || [])].reverse().map(r => ({
    t: (() => { try { return new Date(String(r.SCANNED_AT).replace(' ', 'T')).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) } catch { return r.SCANNED_AT } })(),
    pct: r.PCT,
  }))

  return (
    <div>
      {header}
      {/* KPIs */}
      <div className="grid grid-cols-4 gap-5 mb-6">
        <Stat icon={FileText} label="Compliance" value={`${pct}%`} sub={`${L.COMPLIANT ?? 0} of ${L.TOTAL ?? 0} controls`} grad={GRAD.orange} glow={C.orange} />
        <Stat icon={CheckCircle2} label="Compliant" value={L.COMPLIANT ?? 0} sub="meeting RMiT" grad={GRAD.emerald} glow={C.emerald} />
        <Stat icon={AlertTriangle} label="Gaps" value={L.GAPS ?? 0} sub="need remediation" grad={GRAD.rose} glow={C.rose} />
        <Stat icon={HelpCircle} label="Needs review" value={L.REVIEW ?? 0} sub="manual attestation" grad={GRAD.violet} glow={C.violet} />
      </div>

      {/* charts */}
      <div className="grid grid-cols-[380px_1fr] gap-5 mb-6">
        <div className="glass rounded-3xl p-6">
          <div className="font-bold font-display text-white mb-2">Compliance score</div>
          <div className="relative h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={donut} dataKey="v" innerRadius={74} outerRadius={100} startAngle={90} endAngle={-270} stroke="none">
                  <Cell fill={ring} /><Cell fill="rgba(255,255,255,.07)" />
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <div className="text-5xl font-extrabold font-display text-white">{pct}%</div>
              <div className="text-xs text-slate-400 mt-1">compliant</div>
            </div>
          </div>
        </div>
        <div className="glass rounded-3xl p-6">
          <div className="font-bold font-display text-white mb-2">Controls by verdict</div>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={bars} layout="vertical" margin={{ left: 24, right: 24 }}>
              <CartesianGrid horizontal={false} stroke={C.grid} />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: C.muted }} axisLine={{ stroke: C.grid }} tickLine={false} />
              <YAxis type="category" dataKey="name" width={96} tick={{ fontSize: 12, fill: C.muted }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: 'rgba(255,255,255,.04)' }} contentStyle={{ background: '#0f1424', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, color: '#fff' }} />
              <Bar dataKey="v" radius={[0, 8, 8, 0]} barSize={26}>{bars.map((b, i) => <Cell key={i} fill={b.c} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* trend */}
      <div className="glass rounded-3xl p-6 mb-6">
        <div className="flex items-center justify-between mb-2">
          <div className="font-bold font-display text-white">Compliance trend</div>
          <div className="text-xs text-slate-500">{trend.length} scan{trend.length === 1 ? '' : 's'}</div>
        </div>
        {trend.length < 2 ? (
          <div className="text-sm text-slate-500 py-8 text-center">Run more scans to see this account's trend over time.</div>
        ) : (
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={trend} margin={{ left: 4, right: 12, top: 8 }}>
              <defs>
                <linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={C.orange} stopOpacity={0.5} />
                  <stop offset="100%" stopColor={C.orange} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={C.grid} vertical={false} />
              <XAxis dataKey="t" tick={{ fontSize: 11, fill: C.muted }} axisLine={false} tickLine={false} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: C.muted }} axisLine={false} tickLine={false} width={32} />
              <Tooltip contentStyle={{ background: '#0f1424', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, color: '#fff' }} />
              <Area type="monotone" dataKey="pct" stroke={C.orange} strokeWidth={2.5} fill="url(#ga)" dot={{ r: 3, fill: C.orange }} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* controls */}
      <div className="font-bold font-display text-white mb-3">Control results</div>
      <div className="flex flex-col gap-3">
        {items.map((it, i) => (
          <div key={i} className="glass rounded-2xl p-5">
            <div className="flex items-center gap-3 mb-2">
              <span className="font-bold font-mono text-white">{it.RMIT_PARA}</span>
              <span className="text-slate-500 text-sm">· {it.TITLE}</span>
              <Badge v={it.VERDICT} />
            </div>
            <div className="text-sm flex gap-2 mb-1.5 text-slate-300"><FileText size={16} className="text-slate-500 mt-0.5 shrink-0" /><span><b className="text-white">Evidence</b> — {it.EVIDENCE}</span></div>
            {it.JUSTIFICATION && <div className="text-sm text-slate-400 mb-1">{it.JUSTIFICATION}</div>}
            {it.REMEDIATION && <div className="text-sm flex gap-2 text-slate-300"><Wrench size={16} className="text-slate-500 mt-0.5 shrink-0" /><span><b className="text-white">Remediation</b> — {it.REMEDIATION}</span></div>}
            {it.PARA_TEXT && (
              <details className="text-sm mt-1.5">
                <summary className="cursor-pointer font-medium" style={{ color: C.blueL }}>Citation — RMiT {it.RMIT_PARA} (p.{it.PAGE_NO})</summary>
                <p className="mt-2 text-slate-400 bg-white/5 rounded-xl p-3 leading-relaxed">{it.PARA_TEXT}</p>
              </details>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}


const REM_STATES = [['open', 'Open'], ['in_progress', 'In progress'], ['resolved', 'Resolved']]

function RemediationPage({ items, onStatus }) {
  const [filter, setFilter] = useState('all')
  const counts = {
    open: items.filter(i => i.STATUS === 'open').length,
    in_progress: items.filter(i => i.STATUS === 'in_progress').length,
    resolved: items.filter(i => i.STATUS === 'resolved').length,
  }
  const shown = filter === 'all' ? items : items.filter(i => i.STATUS === filter)
  const prC = (p) => p === 'High' ? [C.rose, 'rgba(244,63,122,.14)'] : [C.amber, 'rgba(245,158,11,.14)']
  const stC = (s) => s === 'resolved' ? C.emerald : s === 'in_progress' ? C.blue : C.muted

  return (
    <div>
      <div className="glass rounded-3xl p-7 mb-6 relative overflow-hidden">
        <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.rose }} />
        <div className="relative">
          <h1 className="text-3xl font-extrabold font-display text-white">Remediation</h1>
          <p className="text-sm text-slate-400 mt-1.5">Every non-compliant finding across accounts, with the AWS fix and a status workflow.</p>
        </div>
      </div>

      {/* summary + filter */}
      <div className="flex gap-2 mb-4 flex-wrap">
        {[['all', `All (${items.length})`], ['open', `Open (${counts.open})`], ['in_progress', `In progress (${counts.in_progress})`], ['resolved', `Resolved (${counts.resolved})`]].map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={`px-4 py-2 text-sm font-semibold rounded-xl transition ${filter === k ? 'text-white glass-hi' : 'text-slate-400 hover:text-slate-200'}`}>{l}</button>
        ))}
      </div>

      <div className="flex flex-col gap-3">
        {shown.length === 0 && <div className="glass rounded-2xl p-10 text-slate-500 text-sm text-center">Nothing here. {items.length === 0 ? 'Run a scan to surface findings.' : 'No items in this status.'}</div>}
        {shown.map((it, i) => {
          const [pc, pbg] = prC(it.PRIORITY)
          return (
            <div key={i} className="glass rounded-2xl p-5">
              <div className="flex items-center gap-3 mb-2 flex-wrap">
                <span style={{ color: pc, background: pbg }} className="text-[11px] font-bold px-2.5 py-1 rounded-full">{it.PRIORITY.toUpperCase()}</span>
                <span className="font-bold font-mono text-white">{it.RMIT_PARA}</span>
                <span className="text-slate-500 text-sm">· {it.TITLE}</span>
                {it.ACCT_LABEL && <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-white/8 text-slate-300">{it.ACCT_LABEL}</span>}
                <Badge v={it.VERDICT} />
                <div className="ml-auto flex items-center gap-1">
                  {REM_STATES.map(([k, l]) => (
                    <button key={k} onClick={() => onStatus(it, k)}
                      className="text-[11px] font-bold px-2.5 py-1 rounded-lg transition"
                      style={it.STATUS === k ? { color: '#fff', background: stC(k) } : { color: C.muted, background: 'rgba(255,255,255,.06)' }}>{l}</button>
                  ))}
                </div>
              </div>
              <div className="text-sm flex gap-2 mb-1.5 text-slate-300"><FileText size={16} className="text-slate-500 mt-0.5 shrink-0" /><span><b className="text-white">Evidence</b> — {it.EVIDENCE}</span></div>
              {it.REMEDIATION && <div className="text-sm flex gap-2 text-slate-200 bg-white/5 rounded-xl p-3"><Wrench size={16} className="text-emerald-400 mt-0.5 shrink-0" /><span><b className="text-white">Fix</b> — {it.REMEDIATION}</span></div>}
              {it.PARA_TEXT && (
                <details className="text-sm mt-2">
                  <summary className="cursor-pointer font-medium" style={{ color: C.blueL }}>Citation — RMiT {it.RMIT_PARA} (p.{it.PAGE_NO})</summary>
                  <p className="mt-2 text-slate-400 bg-white/5 rounded-xl p-3 leading-relaxed">{it.PARA_TEXT}</p>
                </details>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function ReportsPage({ score, controls, gaps, byAcct }) {
  const [scope, setScope] = useState('all')
  const labels = [...new Set(controls.map(c => c.ACCT_LABEL).filter(Boolean))]
  const fControls = scope === 'all' ? controls : controls.filter(c => c.ACCT_LABEL === scope)
  const fGaps = scope === 'all' ? gaps : gaps.filter(g => g.ACCT_LABEL === scope)
  const now = new Date().toLocaleString()

  const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  const csv = () => {
    const head = ['Account', 'Clause', 'Control', 'Verdict', 'Evidence']
    const rows = fControls.map(c => [c.ACCT_LABEL || '', c.RMIT_PARA, c.TITLE, c.VERDICT, c.EVIDENCE]
      .map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(','))
    const blob = new Blob([[head.join(','), ...rows].join('\n')], { type: 'text/csv' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = `cortx_rmit_report_${scope === 'all' ? 'all-accounts' : scope}.csv`; a.click(); URL.revokeObjectURL(a.href)
  }
  const printReport = () => {
    const gapRows = fGaps.map(g => `<tr><td>${esc(g.ACCT_LABEL)}</td><td class="mono">${esc(g.RMIT_PARA)}</td><td><span class="b ${g.VERDICT === 'Gap' ? 'r' : 'a'}">${esc(g.VERDICT)}</span></td><td>${esc(g.JUSTIFICATION)}</td><td>${esc(g.REMEDIATION)}</td><td class="cite">${esc(g.SECTION)} (p.${esc(g.PAGE_NO)})</td></tr>`).join('')
    const ctlRows = fControls.map(c => `<tr><td>${esc(c.ACCT_LABEL)}</td><td class="mono">${esc(c.RMIT_PARA)}</td><td>${esc(c.TITLE)}</td><td><span class="b ${c.VERDICT === 'Compliant' ? 'g' : c.VERDICT === 'Gap' ? 'r' : 'a'}">${esc(c.VERDICT)}</span></td><td>${esc(c.EVIDENCE)}</td></tr>`).join('')
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>Cortx RMiT Compliance Report</title>
      <style>
        body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a2332;margin:40px;font-size:12px}
        h1{font-size:22px;margin:0} h2{font-size:15px;margin:24px 0 8px;border-bottom:2px solid #eee;padding-bottom:4px}
        .sub{color:#667;margin-top:4px} .kpi{display:flex;gap:24px;margin:16px 0}
        .kpi div{background:#f4f6fa;border-radius:10px;padding:12px 18px} .kpi .n{font-size:24px;font-weight:800}
        table{width:100%;border-collapse:collapse;margin-top:6px} th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #eee;vertical-align:top}
        th{background:#f4f6fa;font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#667}
        .mono{font-family:ui-monospace,Menlo,monospace} .cite{color:#667}
        .b{font-size:10px;font-weight:700;padding:2px 7px;border-radius:20px} .g{background:#e6f6ee;color:#12a150} .r{background:#fdeaea;color:#e5484d} .a{background:#fef3e0;color:#b7791f}
        .foot{margin-top:32px;color:#889;font-size:10px}
      </style></head><body>
      <h1>🛡️ Cortx — RMiT C10 &amp; C11 Compliance Report</h1>
      <div class="sub">Bank Negara Malaysia · Risk Management in Technology · Scope: <b>${scope === 'all' ? 'All accounts' : esc(scope)}</b> · Generated ${esc(now)}</div>
      <div class="kpi">
        <div><div class="n">${score?.PCT ?? 0}%</div>compliance</div>
        <div><div class="n">${score?.COMPLIANT ?? 0}</div>compliant</div>
        <div><div class="n">${score?.GAPS ?? 0}</div>gaps</div>
        <div><div class="n">${score?.REVIEW ?? 0}</div>needs review</div>
      </div>
      <h2>Gaps &amp; needs-review (with citations)</h2>
      <table><thead><tr><th>Account</th><th>Clause</th><th>Verdict</th><th>Assessment</th><th>Remediation</th><th>Citation</th></tr></thead><tbody>${gapRows || '<tr><td colspan=6>No gaps.</td></tr>'}</tbody></table>
      <h2>All controls</h2>
      <table><thead><tr><th>Account</th><th>Clause</th><th>Control</th><th>Verdict</th><th>Evidence</th></tr></thead><tbody>${ctlRows || '<tr><td colspan=5>No controls scanned.</td></tr>'}</tbody></table>
      <div class="foot">Generated by Cortx · graded with Snowflake Cortex · evidence cited from BNM RMiT.</div>
      <script>window.onload=()=>window.print()</script></body></html>`
    const w = window.open('', '_blank'); if (w) { w.document.write(html); w.document.close() }
  }

  return (
    <div>
      <div className="glass rounded-3xl p-7 mb-6 flex justify-between items-center relative overflow-hidden">
        <div className="absolute -left-10 -top-16 w-64 h-64 rounded-full blur-3xl opacity-25" style={{ background: GRAD.blue }} />
        <div className="relative">
          <h1 className="text-3xl font-extrabold font-display text-white">Reports</h1>
          <p className="text-sm text-slate-400 mt-1.5">Auditor-ready RMiT compliance report with clause citations. Print to PDF or export CSV.</p>
        </div>
        <div className="relative flex items-center gap-2">
          <select value={scope} onChange={e => setScope(e.target.value)} className="glass rounded-xl px-3.5 py-2.5 text-sm text-white outline-none">
            <option value="all" className="bg-slate-900">All accounts</option>
            {labels.map(l => <option key={l} value={l} className="bg-slate-900">{l}</option>)}
          </select>
          <button onClick={csv} className="glass-hi hover:bg-white/10 text-white px-4 py-2.5 rounded-xl text-sm font-semibold">Export CSV</button>
          <button onClick={printReport} className="text-white px-4 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 hover:opacity-90" style={{ background: GRAD.blue }}>
            <FileText size={16} /> Print / Save PDF
          </button>
        </div>
      </div>

      {/* preview */}
      <div className="grid grid-cols-4 gap-5 mb-6">
        <Stat icon={FileText} label="Compliance" value={`${score?.PCT ?? 0}%`} sub={scope === 'all' ? 'all accounts' : scope} grad={GRAD.orange} glow={C.orange} />
        <Stat icon={CheckCircle2} label="Compliant" value={score?.COMPLIANT ?? 0} sub="meeting RMiT" grad={GRAD.emerald} glow={C.emerald} />
        <Stat icon={AlertTriangle} label="Gaps" value={score?.GAPS ?? 0} sub="need remediation" grad={GRAD.rose} glow={C.rose} />
        <Stat icon={HelpCircle} label="Needs review" value={score?.REVIEW ?? 0} sub="manual attestation" grad={GRAD.violet} glow={C.violet} />
      </div>
      <div className="glass rounded-2xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-slate-400 text-left bg-white/5">
            <tr>{['Account', 'Clause', 'Control', 'Verdict', 'Evidence'].map(h => <th key={h} className="px-5 py-3.5 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {fControls.length === 0 && <tr><td colSpan={5} className="px-5 py-8 text-slate-500 text-center">No controls scanned yet.</td></tr>}
            {fControls.map((c, i) => (
              <tr key={i} className="border-t border-white/5">
                <td className="px-5 py-3.5 text-slate-300">{c.ACCT_LABEL || '—'}</td>
                <td className="px-5 py-3.5 font-mono text-white whitespace-nowrap">{c.RMIT_PARA}</td>
                <td className="px-5 py-3.5 text-slate-200">{c.TITLE}</td>
                <td className="px-5 py-3.5"><Badge v={c.VERDICT} /></td>
                <td className="px-5 py-3.5 text-slate-400">{c.EVIDENCE}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
