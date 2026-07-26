import { useCallback, useEffect, useMemo, useState } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8888'
const SIGNOZ = import.meta.env.VITE_SIGNOZ_URL || 'http://localhost:8080'

async function apiGet(path) {
  try {
    const r = await fetch(`${API}${path}`)
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return await r.json()
  } catch (e) {
    console.error('GET', path, e)
    return null
  }
}

async function apiPost(path, body) {
  const r = await fetch(`${API}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    let detail = await r.text()
    try { detail = JSON.parse(detail).detail || detail } catch { /* keep text */ }
    throw new Error(detail || `HTTP ${r.status}`)
  }
  return r.json()
}

/* ── SVG Icons ─────────────────────────────────────────────────────── */
const I = {
  grid: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </svg>
  ),
  bolt: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M13 2L4 14h7l-1 8 10-14h-7l0-6z" strokeLinejoin="round" />
    </svg>
  ),
  shield: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 3l8 3v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6l8-3z" strokeLinejoin="round" />
      <path d="M9 12l2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  scope: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="12" cy="12" r="8" />
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3" strokeLinecap="round" />
    </svg>
  ),
  play: (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d="M8 5.5v13l11-6.5L8 5.5z" />
    </svg>
  ),
  external: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M14 5h5v5M19 5l-9 9" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M19 14v4a2 2 0 01-2 2H6a2 2 0 01-2-2V7a2 2 0 012-2h4" strokeLinecap="round" />
    </svg>
  ),
  loop: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M4 12a8 8 0 0113.7-5.6L20 4v6h-6" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M20 12a8 8 0 01-13.7 5.6L4 20v-6h6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  coins: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <ellipse cx="12" cy="6" rx="7" ry="3" />
      <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
      <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
    </svg>
  ),
  ghost: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M5 10a7 7 0 0114 0v9l-2.5-1.5L14 19l-2-1.5L10 19l-2.5-1.5L5 19V10z" strokeLinejoin="round" />
      <circle cx="9.5" cy="10.5" r="0.9" fill="currentColor" />
      <circle cx="14.5" cy="10.5" r="0.9" fill="currentColor" />
    </svg>
  ),
  alert: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M12 3l10 18H2L12 3z" strokeLinejoin="round" />
      <path d="M12 10v4M12 17.5h.01" strokeLinecap="round" />
    </svg>
  ),
  monitor: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="2" y="3" width="20" height="14" rx="2" />
      <path d="M8 21h8M12 17v4" strokeLinecap="round" />
    </svg>
  ),
  cpu: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <rect x="9" y="9" width="6" height="6" rx="1" />
      <path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 15h3M1 9h3M1 15h3" strokeLinecap="round" />
    </svg>
  ),
  database: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <ellipse cx="12" cy="5" rx="9" ry="3" />
      <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
      <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
    </svg>
  ),
  eye: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  ),
  activity: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M22 12h-4l-3 9L9 3l-3 9H2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  zap: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M13 2L4 14h7l-1 8 10-14h-7z" strokeLinejoin="round" />
    </svg>
  ),
}

const NAV = [
  { id: 'dashboard', label: 'Overview', icon: I.grid },
  { id: 'demo', label: 'Live Demo', icon: I.bolt },
  { id: 'watchdog', label: 'Watchdog', icon: I.shield },
]

function Dot({ ok, pulse }) {
  return <span className={`dot ${ok ? 'ok' : 'err'} ${pulse ? 'pulse' : ''}`} />
}

/* ── Sidebar ───────────────────────────────────────────────────────── */
function Sidebar({ page, setPage, health }) {
  const wd = health?.watchdog || {}
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">{I.scope}</div>
        <div className="brand-text">
          <div className="brand-name">AgentScope</div>
          <div className="brand-sub">Recursive Agent Ops</div>
        </div>
      </div>

      <nav className="nav">
        {NAV.map((n) => (
          <button
            key={n.id}
            className={`nav-btn ${page === n.id ? 'active' : ''}`}
            onClick={() => setPage(n.id)}
          >
            {n.icon}
            {n.label}
          </button>
        ))}
      </nav>

      <div className="sidebar-foot">
        <div className="status-row">
          <Dot ok={!!health} pulse={!health} />
          <span>{health ? 'API online' : 'API offline'}</span>
        </div>
        <div className="status-row">
          <Dot ok={!!wd.mcp_ok || !!wd.running} pulse={!!wd.running && !wd.mcp_ok} />
          <span>
            Watchdog {wd.running ? (wd.mcp_ok ? 'active' : 'connecting…') : 'stopped'}
            {wd.cycle_count ? ` · #${wd.cycle_count}` : ''}
          </span>
        </div>
        <div className="foot-links">
          <a href={SIGNOZ} target="_blank" rel="noopener noreferrer">SigNoz UI</a>
          <a href={`${SIGNOZ}/services`} target="_blank" rel="noopener noreferrer">Services</a>
        </div>
      </div>
    </aside>
  )
}

function Stat({ label, value, meta, color = 'var(--accent)' }) {
  return (
    <div className="stat" style={{ '--stat-color': color }}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {meta && <div className="stat-meta">{meta}</div>}
    </div>
  )
}

/* ── Architecture Diagram Component ────────────────────────────────── */
function ArchDiagram() {
  return (
    <div className="arch-diagram">
      <div className="arch-node" style={{ borderColor: 'rgba(108,158,255,0.25)' }}>
        <div className="arch-node-icon" style={{ background: 'var(--blue-soft)', color: 'var(--blue)' }}>
          {I.monitor}
        </div>
        <div className="arch-node-label" style={{ color: 'var(--blue)' }}>React UI</div>
        <div className="arch-node-sub">:3000</div>
      </div>

      <div className="arch-connector pulse-line" />

      <div className="arch-node" style={{ borderColor: 'var(--accent-border)' }}>
        <div className="arch-node-icon" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
          {I.cpu}
        </div>
        <div className="arch-node-label" style={{ color: 'var(--accent)' }}>Agent Pipeline</div>
        <div className="arch-node-sub">FastAPI :8888</div>
      </div>

      <div className="arch-connector pulse-line" />

      <div className="arch-node" style={{ borderColor: 'rgba(52,211,153,0.25)' }}>
        <div className="arch-node-icon" style={{ background: 'var(--green-soft)', color: 'var(--green)' }}>
          {I.database}
        </div>
        <div className="arch-node-label" style={{ color: 'var(--green)' }}>SigNoz</div>
        <div className="arch-node-sub">OTLP · MCP</div>
      </div>

      <div className="arch-connector pulse-line" style={{ transform: 'scaleX(-1)' }} />

      <div className="arch-node" style={{ borderColor: 'rgba(251,191,36,0.25)' }}>
        <div className="arch-node-icon" style={{ background: 'var(--amber-soft)', color: 'var(--amber)' }}>
          {I.eye}
        </div>
        <div className="arch-node-label" style={{ color: 'var(--amber)' }}>Watchdog</div>
        <div className="arch-node-sub">MCP polls</div>
      </div>
    </div>
  )
}

/* ── DASHBOARD PAGE ────────────────────────────────────────────────── */
function DashboardPage() {
  const [metrics, setMetrics] = useState(null)
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    const [m, s] = await Promise.all([
      apiGet('/api/metrics/summary'),
      apiGet('/api/pipeline/sessions'),
    ])
    if (m) setMetrics(m)
    if (s) setSessions(s.sessions || [])
    setLoading(false)
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 6000)
    return () => clearInterval(id)
  }, [refresh])

  const tokens = metrics?.total_tokens?.combined || 0

  return (
    <>
      {/* Hero */}
      <div className="hero-section">
        <div className="hero-tagline">Agents of SigNoz · Track 01</div>
        <h1 className="hero-title">
          Your agent looks healthy.{' '}
          <span className="highlight">It isn't.</span>
        </h1>
        <p className="hero-desc">
          AgentScope catches AI failures that <strong>standard APM misses</strong> —
          tool loops, token burns, silent garbage — using a Watchdog meta-agent that reads
          SigNoz traces over <strong>MCP</strong> and writes its own spans back. The monitor is itself monitored.
        </p>
      </div>

      <div className="page-head" style={{ animationDelay: '0.15s' }}>
        <div>
          <h2 className="page-title">Overview</h2>
          <p className="page-sub">
            Multi-agent pipeline instrumented with OpenTelemetry GenAI semantic conventions.
          </p>
        </div>
        <div className="page-actions">
          <a className="btn btn-ghost" href={`${SIGNOZ}/traces-explorer`} target="_blank" rel="noopener noreferrer">
            {I.external} Traces
          </a>
          <a className="btn btn-primary" href={SIGNOZ} target="_blank" rel="noopener noreferrer">
            Open SigNoz
          </a>
        </div>
      </div>

      <div className="grid-4">
        <Stat
          label="Sessions"
          value={loading ? '—' : (metrics?.total_sessions ?? 0)}
          meta="pipeline runs"
          color="var(--blue)"
        />
        <Stat
          label="Tokens"
          value={loading ? '—' : tokens.toLocaleString()}
          meta={`${metrics?.total_tokens?.input || 0} in · ${metrics?.total_tokens?.output || 0} out`}
          color="var(--violet)"
        />
        <Stat
          label="Watchdog hits"
          value={loading ? '—' : (metrics?.watchdog_interventions ?? 0)}
          meta="unique detections"
          color="var(--amber)"
        />
        <Stat
          label="Chaos runs"
          value={loading ? '—' : (metrics?.failure_injections ?? 0)}
          meta="injected failures"
          color="var(--red)"
        />
      </div>

      {/* Architecture diagram */}
      <div className="panel" style={{ animationDelay: '0.2s' }}>
        <div className="panel-title">System Architecture</div>
        <ArchDiagram />
        <hr className="glow-divider" />
        <div className="flow" style={{ justifyContent: 'center' }}>
          <span className="flow-node">HTTP</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node accent">invoke_workflow</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node blue">Planner</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node blue">Researcher</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node blue">Summarizer</span>
          <span className="flow-arrow" style={{ opacity: 0.3 }}>│</span>
          <span className="flow-node accent">Watchdog (MCP)</span>
        </div>
        <p className="hint" style={{ textAlign: 'center' }}>
          Each span carries <code>gen_ai.agent.name</code>, <code>gen_ai.usage.input_tokens</code>,
          and <code>gen_ai.conversation.id</code>. Watchdog detectors emit <code>execute_tool signoz_loop_check</code>.
        </p>
      </div>

      {/* Recent sessions */}
      <div className="panel" style={{ animationDelay: '0.25s' }}>
        <div className="panel-title">Recent sessions</div>
        {sessions.length === 0 ? (
          <div className="empty">
            <strong>No sessions yet</strong>
            Open Live Demo → run the pipeline or inject a failure to see data here.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Query</th>
                  <th>Tokens</th>
                  <th>Mode</th>
                  <th>Trace</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.session_id}>
                    <td className="mono sm">{new Date(s.timestamp).toLocaleTimeString()}</td>
                    <td className="truncate">{s.query}</td>
                    <td className="mono">{s.tokens?.total?.toLocaleString()}</td>
                    <td>
                      {s.failure_type
                        ? <span className="badge badge-red">{s.failure_type}</span>
                        : <span className="badge badge-green">normal</span>}
                    </td>
                    <td>
                      <a href={`${SIGNOZ}/traces-explorer`} target="_blank" rel="noopener noreferrer">
                        view →
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Problem statement */}
      <div className="banner" style={{ animationDelay: '0.3s' }}>
        <div>
          <h3>Why standard APM fails for AI agents</h3>
          <p>
            Tool loops, token burns, and silent hallucinations all return <code className="inline">HTTP 200</code>.
            Error rate = 0%. Latency = normal. Your agent is broken and every dashboard says it's fine.
            AgentScope fills that gap.
          </p>
        </div>
      </div>
    </>
  )
}

/* ── DEMO PAGE ─────────────────────────────────────────────────────── */
function DemoPage() {
  const [query, setQuery] = useState(
    'What is LangGraph and how does multi-agent observability work with SigNoz?'
  )
  const [loading, setLoading] = useState(false)
  const [failureLoading, setFailureLoading] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [step, setStep] = useState(null)

  const STEPS = ['Planning', 'Researching', 'Summarizing']
  const stepIndex =
    step === 'Planning' ? 0
      : step === 'Researching' ? 1
        : step === 'Summarizing' ? 2
          : step === 'done' ? 3 : -1

  async function runPipeline() {
    if (!query.trim() || loading) return
    setLoading(true)
    setError(null)
    setResult(null)
    setStep('Planning')
    const t1 = setTimeout(() => setStep('Researching'), 1800)
    const t2 = setTimeout(() => setStep('Summarizing'), 4500)
    try {
      const r = await apiPost('/api/pipeline/run', { query })
      clearTimeout(t1); clearTimeout(t2)
      setResult(r)
      setStep('done')
    } catch (e) {
      clearTimeout(t1); clearTimeout(t2)
      setError(e.message)
      setStep(null)
    }
    setLoading(false)
  }

  async function injectFailure(type) {
    if (failureLoading || loading) return
    setFailureLoading(type)
    setError(null)
    setResult(null)
    setStep('Researching')
    try {
      const r = await apiPost('/api/pipeline/inject-failure', { failure_type: type })
      setResult(r)
      setStep('done')
    } catch (e) {
      setError(e.message)
      setStep(null)
    }
    setFailureLoading(null)
  }

  const busy = loading || !!failureLoading

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Live Demo</h1>
          <p className="page-sub">
            Run a healthy pipeline, or inject a failure that looks green in standard APM.
            Then watch the Watchdog catch it from SigNoz traces.
          </p>
        </div>
      </div>

      <div className="grid-2">
        <div className="stack">
          {/* Run pipeline */}
          <div className="panel" style={{ animationDelay: '0.05s' }}>
            <div className="panel-title">Run pipeline</div>
            <textarea
              className="field"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Research query…"
              style={{ marginBottom: '0.85rem' }}
            />
            <button className="btn btn-primary btn-lg btn-block" onClick={runPipeline} disabled={busy}>
              {loading ? <><span className="spinner" /> Running pipeline…</> : <>{I.play} Run pipeline</>}
            </button>
          </div>

          {/* Chaos injection */}
          <div className="panel" style={{ animationDelay: '0.1s' }}>
            <div className="panel-title">Chaos injection</div>
            <div className="banner" style={{ marginBottom: '0.85rem', padding: '0.7rem 0.9rem' }}>
              <div className="row" style={{ gap: '0.6rem', alignItems: 'flex-start' }}>
                <span style={{ color: 'var(--amber)', flexShrink: 0 }}>{I.alert}</span>
                <p className="sm" style={{ margin: 0, lineHeight: 1.5 }}>
                  <strong>Demo tip:</strong> after injecting, wait <strong>~20–40 sec</strong> for OTLP → ClickHouse lag,
                  then open <strong>Watchdog</strong> tab. The delay is real SigNoz ingestion — not a bug.
                </p>
              </div>
            </div>
            <p className="sm dim" style={{ marginBottom: '0.9rem' }}>
              These create real OTel span patterns. HTTP stays <span style={{ color: 'var(--green)' }}>200 OK</span>; Watchdog finds the semantic failure via MCP.
            </p>
            <div className="chaos-grid">
              <div className="chaos-card">
                <h4 style={{ color: 'var(--amber)' }}>{I.loop} Tool loop</h4>
                <p>Researcher calls <code className="inline">web_search</code> 10× in one trace. No HTTP errors — just a spinning agent.</p>
                <button className="btn btn-amber btn-block" onClick={() => injectFailure('loop')} disabled={busy}>
                  {failureLoading === 'loop' ? <><span className="spinner" /> Injecting…</> : 'Inject loop · wait ~30s'}
                </button>
              </div>
              <div className="chaos-card">
                <h4 style={{ color: 'var(--red)' }}>{I.coins} Cost spike</h4>
                <p>Pads the researcher prompt with ~5k filler tokens so the session burns budget silently.</p>
                <button className="btn btn-danger btn-block" onClick={() => injectFailure('cost_spike')} disabled={busy}>
                  {failureLoading === 'cost_spike' ? <><span className="spinner" /> Injecting…</> : 'Inject cost · wait ~30s'}
                </button>
              </div>
              <div className="chaos-card">
                <h4 style={{ color: 'var(--violet)' }}>{I.ghost} Silent failure</h4>
                <p>Tools return garbage + <code className="inline">semantic_failure</code> span. Agent still 200s — wrong but green.</p>
                <button className="btn btn-violet btn-block" onClick={() => injectFailure('silent_failure')} disabled={busy}>
                  {failureLoading === 'silent_failure' ? <><span className="spinner" /> Injecting…</> : 'Inject silent · wait ~30s'}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="stack">
          {/* Pipeline status */}
          <div className="panel" style={{ animationDelay: '0.15s' }}>
            <div className="panel-title">Pipeline status</div>
            <div className="steps">
              {STEPS.map((s, i) => {
                const cls = stepIndex > i ? 'done' : stepIndex === i ? 'on' : ''
                return (
                  <span key={s} style={{ display: 'contents' }}>
                    <span className={`step ${cls}`}>{cls === 'done' ? '✓ ' : ''}{s}</span>
                    {i < STEPS.length - 1 && <span className="step-sep">→</span>}
                  </span>
                )
              })}
            </div>

            {!step && !result && !error && (
              <div className="dim sm" style={{ padding: '0.5rem 0' }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  {I.activity}
                  <span>Waiting for a run…</span>
                </span>
              </div>
            )}
            {step === 'done' && result && (
              <div className="row" style={{ marginBottom: '0.5rem' }}>
                <Dot ok />
                <span style={{ color: 'var(--green)', fontWeight: 700, fontSize: 13 }}>Complete</span>
                {result.failure_type && (
                  <span className="badge badge-red">{result.failure_type}</span>
                )}
              </div>
            )}
            {result && (
              <div className="row sm muted" style={{ flexWrap: 'wrap' }}>
                <span className="mono">
                  {result.tokens?.input ?? 0} in / {result.tokens?.output ?? 0} out
                </span>
                <span className="mono">{result.session_id?.slice(0, 8)}…</span>
              </div>
            )}
            {error && <div className="err-text">Error: {error}</div>}
          </div>

          {/* Agent output */}
          {result?.summary && (
            <div className="panel" style={{ flex: 1, animationDelay: '0.2s' }}>
              <div className="panel-head">
                <div className="panel-title">Agent output</div>
                <a className="btn btn-ghost" href={`${SIGNOZ}/traces-explorer`} target="_blank" rel="noopener noreferrer">
                  {I.external} Traces
                </a>
              </div>
              <div className="output">{result.summary}</div>
            </div>
          )}

          {/* What just happened */}
          {result?.failure_type && (
            <div className="panel" style={{ animationDelay: '0.25s' }}>
              <div className="panel-title">What just happened</div>
              <p className="sm dim" style={{ marginBottom: '0.6rem' }}>
                {result.failure_type === 'loop' && (
                  <>
                    Ten <code className="inline">execute_tool web_search</code> spans under one trace.
                    Error rate stays <span style={{ color: 'var(--green)' }}>0%</span>.
                    The pipeline returned a 200 — a human checking Grafana or DataDog would see nothing wrong.
                  </>
                )}
                {result.failure_type === 'cost_spike' && (
                  <>
                    Researcher prompt padded with ~5k filler tokens. Session looks healthy on latency/errors
                    while token cost spikes to <span style={{ color: 'var(--red)' }}>5× normal</span>.
                  </>
                )}
                {result.failure_type === 'silent_failure' && (
                  <>
                    Tool results were garbage; span tree includes{' '}
                    <code className="inline">semantic_failure silent_output</code>.
                    No HTTP error — quality failed silently. APM stayed <span style={{ color: 'var(--green)' }}>green</span>.
                  </>
                )}
              </p>
              <div style={{
                padding: '0.7rem 0.85rem',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--accent-border)',
                background: 'var(--accent-soft)',
              }}>
                <p className="sm" style={{ color: 'var(--accent-bright)', fontWeight: 700, margin: 0 }}>
                  ⏱ Next: wait ~20–40s → open Watchdog tab → look for the detection,
                  then filter SigNoz for <code className="inline">invoke_agent Watchdog</code> to see recursive spans.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  )
}

/* ── WATCHDOG PAGE ─────────────────────────────────────────────────── */
function WatchdogPage() {
  const [interventions, setInterventions] = useState([])
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState(null)

  const refresh = useCallback(async () => {
    const data = await apiGet('/api/watchdog/interventions')
    if (data) {
      setInterventions(data.interventions || [])
      setStatus(data.status || null)
    }
    setLastRefresh(new Date())
    setLoading(false)
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 4000)
    return () => clearInterval(id)
  }, [refresh])

  const counts = useMemo(() => ({
    loop: interventions.filter((i) => i.type === 'loop').length,
    cost: interventions.filter((i) => i.type === 'cost_spike').length,
    silent: interventions.filter((i) => i.type === 'silent_failure').length,
    err: interventions.filter((i) => i.type === 'error_cascade').length,
  }), [interventions])

  const iconFor = (type) => {
    if (type === 'loop') return I.loop
    if (type === 'cost_spike') return I.coins
    if (type === 'silent_failure') return I.ghost
    return I.alert
  }
  const colorFor = (type) => {
    if (type === 'loop') return 'amber'
    if (type === 'cost_spike') return 'red'
    if (type === 'silent_failure') return 'violet'
    return 'red'
  }

  const isActive = status?.running !== false

  return (
    <>
      <div className="page-head">
        <div>
          <h1 className="page-title">Watchdog</h1>
          <p className="page-sub">
            Background meta-agent polling SigNoz MCP every ~10s.
            Detectors run ClickHouse aggregate queries, then emit their own spans back into SigNoz.
          </p>
        </div>
        <div className="page-actions">
          <a
            className="btn btn-ghost"
            href={`${SIGNOZ}/traces-explorer`}
            target="_blank"
            rel="noopener noreferrer"
          >
            {I.external} Watchdog traces
          </a>
        </div>
      </div>

      {/* Status banner with pulse */}
      <div className={`watchdog-status-banner ${isActive ? 'active' : ''}`}>
        <div className="row" style={{ gap: '0.85rem' }}>
          <Dot ok={isActive} pulse />
          <div>
            <h3 style={{ fontSize: 15, fontWeight: 700 }}>
              {isActive ? 'Watchdog active' : 'Watchdog stopped'}
              {status?.mcp_ok === false ? ' · MCP not ready' : ''}
            </h3>
            <p className="sm dim" style={{ marginTop: '0.15rem' }}>
              Poll every {status?.poll_interval_s ?? 10}s · cycle #{status?.cycle_count ?? 0}
              {lastRefresh ? ` · refreshed ${lastRefresh.toLocaleTimeString()}` : ''}
              {status?.last_error ? ` · error: ${status.last_error}` : ''}
            </p>
          </div>
        </div>
        {isActive && (
          <div className="watchdog-pulse-ring">
            <div className="ring" />
            <div className="ring" />
            <div className="ring" />
            <div className="core" />
          </div>
        )}
      </div>

      <div className="grid-3">
        <Stat label="Loop detections" value={counts.loop} color="var(--amber)" meta="tool called >5× / trace" />
        <Stat label="Cost spikes" value={counts.cost} color="var(--red)" meta="token threshold breach" />
        <Stat label="Silent failures" value={counts.silent} color="var(--violet)" meta="semantic_failure span" />
      </div>
      {counts.err > 0 && (
        <div className="sm dim" style={{ marginBottom: '0.85rem' }}>
          Also: {counts.err} error-cascade finding(s).
        </div>
      )}

      {/* Intervention log */}
      <div className="panel" style={{ animationDelay: '0.1s' }}>
        <div className="panel-head">
          <div className="panel-title">Intervention log</div>
          <span className="badge badge-blue">{interventions.length} total</span>
        </div>

        {loading ? (
          <div className="row muted"><span className="spinner" /> Loading…</div>
        ) : interventions.length === 0 ? (
          <div className="empty">
            <strong>No interventions yet</strong>
            <div style={{ marginTop: '0.35rem' }}>
              Inject a loop from Live Demo → wait ~20–40s for OTLP → ClickHouse lag → detections appear here.
            </div>
          </div>
        ) : (
          interventions.map((item, i) => (
            <div key={`${item.trace_id}-${item.type}-${i}`} className="intervention" style={{ animationDelay: `${i * 0.05}s` }}>
              <div
                className="intervention-icon"
                style={{
                  color: `var(--${colorFor(item.type)})`,
                  borderColor: `var(--${colorFor(item.type)}-soft)`,
                  background: `var(--${colorFor(item.type)}-soft)`,
                }}
              >
                {iconFor(item.type)}
              </div>
              <div>
                <div className="row" style={{ gap: '0.4rem' }}>
                  <span className={`badge badge-${colorFor(item.type)}`}>{item.type}</span>
                  <span className={`badge badge-${item.severity === 'critical' ? 'red' : item.severity === 'high' ? 'amber' : 'blue'}`}>
                    {item.severity || 'medium'}
                  </span>
                </div>
                <div className="intervention-title">{item.description}</div>
                <div className="intervention-meta">
                  <span>{new Date(item.timestamp).toLocaleTimeString()}</span>
                  <span>action: {item.action}</span>
                  {item.trace_id && item.trace_id !== 'unknown' && (
                    <a href={`${SIGNOZ}/trace/${item.trace_id}`} target="_blank" rel="noopener noreferrer">
                      {item.trace_id.slice(0, 12)}…
                    </a>
                  )}
                </div>
              </div>
              <div className="mono sm muted">#{item.cycle}</div>
            </div>
          ))
        )}
      </div>

      {/* Detection path */}
      <div className="panel" style={{ animationDelay: '0.15s' }}>
        <div className="panel-title">Detection path</div>
        <div className="flow" style={{ marginBottom: '0.85rem', justifyContent: 'center' }}>
          <span className="flow-node">OTLP spans</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node">SigNoz / ClickHouse</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node blue">MCP aggregate_traces</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node accent">Watchdog decision</span>
          <span className="flow-arrow">→</span>
          <span className="flow-node green">intervention + own spans</span>
        </div>
        <p className="hint" style={{ textAlign: 'center' }}>
          Loop detector groups <code>execute_tool *</code> by <code>traceID, name</code> and flags
          counts above 5 — excluding Watchdog&apos;s own <code>signoz_*_check</code> spans so it doesn&apos;t alert on itself.
        </p>
      </div>

      {/* Recursive proof */}
      <div className="banner" style={{ animationDelay: '0.2s' }}>
        <div>
          <h3>🔄 Recursive proof</h3>
          <p>
            Open SigNoz → Traces → filter for <code className="inline">invoke_agent Watchdog</code> and
            <code className="inline">execute_tool signoz_loop_check</code>. These spans prove the monitor
            ran and used MCP — living alongside the pipeline spans it was inspecting.
          </p>
        </div>
      </div>
    </>
  )
}

/* ── APP ROOT ──────────────────────────────────────────────────────── */
export default function App() {
  const [page, setPage] = useState('dashboard')
  const [health, setHealth] = useState(null)

  useEffect(() => {
    const check = async () => {
      const h = await apiGet('/api/health')
      setHealth(h)
    }
    check()
    const id = setInterval(check, 8000)
    return () => clearInterval(id)
  }, [])

  const pages = { dashboard: DashboardPage, demo: DemoPage, watchdog: WatchdogPage }
  const Page = pages[page]

  return (
    <div className="shell">
      <Sidebar page={page} setPage={setPage} health={health} />
      <main className="main">
        <Page />
      </main>
    </div>
  )
}
