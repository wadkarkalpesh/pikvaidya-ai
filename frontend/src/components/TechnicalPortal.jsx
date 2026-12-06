import React, { useState, useEffect } from 'react';
import { Cpu, Database, Server, Terminal, LogOut, Play } from 'lucide-react';

const TECH_ROLES = new Set(['AI_ENGINEER', 'DEVELOPER', 'DEVOPS_ENGINEER', 'DATABASE_ENGINEER', 'SUPER_ADMIN']);

export default function TechnicalPortal() {
  const [token, setToken] = useState(() => localStorage.getItem('pikvaidya_tech_token') || '');
  const [user, setUser] = useState(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [tab, setTab] = useState('infra');

  const [overview, setOverview] = useState(null);
  const [models, setModels] = useState({});
  const [selectedCropMetrics, setSelectedCropMetrics] = useState(null);
  const [datasets, setDatasets] = useState({});
  const [dbStatus, setDbStatus] = useState(null);
  const [logs, setLogs] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [monitoring, setMonitoring] = useState(null);
  const [fieldSummary, setFieldSummary] = useState(null);

  const loadTechData = async (tok) => {
    const h = { Authorization: `Bearer ${tok}` };
    const meRes = await fetch('/api/v1/auth/me', { headers: h });
    if (!meRes.ok) {
      handleLogout();
      return;
    }
    const me = await meRes.json();
    if (!TECH_ROLES.has(me.role)) {
      setAuthError(`Access denied: role '${me.role}' is not authorized for the Technical Portal.`);
      handleLogout();
      return;
    }
    setUser(me);

    const [ovRes, modRes, dsRes, dbRes, logRes, jobRes, monRes, fvRes] = await Promise.all([
      fetch('/api/v1/technical/overview', { headers: h }),
      fetch('/api/v1/technical/models', { headers: h }),
      fetch('/api/v1/technical/datasets', { headers: h }),
      fetch('/api/v1/technical/database/status', { headers: h }),
      fetch('/api/v1/technical/logs?limit=50', { headers: h }),
      fetch('/api/v1/technical/jobs', { headers: h }),
      fetch('/api/v1/technical/monitoring/predictions', { headers: h }),
      fetch('/api/v1/technical/field-validation/summary', { headers: h }),
    ]);

    if (ovRes.ok) setOverview(await ovRes.json());
    if (modRes.ok) setModels((await modRes.json()).models || {});
    if (dsRes.ok) setDatasets((await dsRes.json()).datasets || {});
    if (dbRes.ok) setDbStatus(await dbRes.json());
    if (logRes.ok) setLogs((await logRes.json()).events || []);
    if (jobRes.ok) setJobs((await jobRes.json()).jobs || []);
    if (monRes.ok) setMonitoring(await monRes.json());
    if (fvRes.ok) setFieldSummary(await fvRes.json());
  };

  useEffect(() => {
    if (token) loadTechData(token);
  }, [token]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setAuthError('');
    try {
      const res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Authentication failed');
      if (!TECH_ROLES.has(data.role)) {
        throw new Error(`Unauthorized: role '${data.role}' cannot access /technical.`);
      }
      localStorage.setItem('pikvaidya_tech_token', data.access_token);
      setToken(data.access_token);
    } catch (err) {
      setAuthError(err.message);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('pikvaidya_tech_token');
    setToken('');
    setUser(null);
  };

  const inspectCropMetrics = async (crop) => {
    const res = await fetch(`/api/v1/technical/models/${crop}/metrics`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) setSelectedCropMetrics(await res.json());
  };

  const runAssetValidation = async () => {
    const res = await fetch('/api/v1/technical/jobs/validate-assets', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) loadTechData(token);
  };

  if (!user) {
    return (
      <div className="pv-portal-auth-screen">
        <div className="pv-portal-auth-card">
          <div className="pv-error-icon"><Cpu size={26} /></div>
          <h1>PikVaidya Technical Portal</h1>
          <p>Restricted to AI Engineers, Developers, DevOps &amp; Database Engineers.</p>
          {authError && <div className="composer-alert-banner" style={{ marginBottom: '0.75rem' }}>{authError}</div>}
          <form onSubmit={handleLogin} className="memory-form">
            <div className="memory-field">
              <label>Engineering Email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="memory-field">
              <label>Password</label>
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button type="submit" className="memory-save-btn" style={{ width: '100%' }}>Sign In to Technical Portal</button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="pv-portal-shell">
      <header className="pv-portal-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <Cpu size={20} color="var(--accent-green)" />
          <strong>PikVaidya AI — Technical &amp; MLOps Portal</strong>
          <span className="topbar-context-pill">{user.role}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>{user.email}</span>
          <button type="button" className="topbar-btn" onClick={handleLogout}><LogOut size={14} /> Logout</button>
        </div>
      </header>

      <nav className="pv-portal-tabs">
        <button type="button" className={tab === 'infra' ? 'active' : ''} onClick={() => setTab('infra')}><Server size={14} /> Infrastructure</button>
        <button type="button" className={tab === 'models' ? 'active' : ''} onClick={() => setTab('models')}><Cpu size={14} /> AI Models &amp; Metrics</button>
        <button type="button" className={tab === 'datasets' ? 'active' : ''} onClick={() => setTab('datasets')}>Datasets &amp; Jobs</button>
        <button type="button" className={tab === 'db' ? 'active' : ''} onClick={() => setTab('db')}><Database size={14} /> Database &amp; Logs</button>
      </nav>

      <main className="pv-portal-body">
        {tab === 'infra' && overview && (
          <div className="pv-portal-grid">
            <div className="pv-stat-card"><span>Status</span><strong>{overview.status}</strong></div>
            <div className="pv-stat-card"><span>Environment</span><strong>{overview.environment}</strong></div>
            <div className="pv-stat-card"><span>RSS Memory</span><strong>{overview.memory_rss_mb} MB</strong></div>
            <div className="pv-stat-card"><span>RAG Chunks</span><strong>{overview.rag_engine?.indexed_chunks}</strong></div>
            <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
              <h3>Runtime &amp; Service Telemetry</h3>
              <pre>{JSON.stringify(overview, null, 2)}</pre>
            </div>
          </div>
        )}

        {tab === 'models' && (
          <div className="pv-portal-grid">
            <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
              <h3>Registered Models &amp; ONNX Artifacts</h3>
              <div className="pv-table-wrap">
                <table className="pv-table">
                  <thead>
                    <tr><th>Crop</th><th>Architecture</th><th>Accuracy</th><th>Macro F1</th><th>Checkpoint</th><th>ONNX / INT8</th><th>Inspect</th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(models).map(([k, m]) => (
                      <tr key={k}>
                        <td><strong>{k}</strong></td>
                        <td>{m.architecture}</td>
                        <td>{m.test_accuracy ? `${(m.test_accuracy * 100).toFixed(2)}%` : 'N/A'}</td>
                        <td>{m.macro_f1 ?? 'N/A'}</td>
                        <td>{m.checkpoint_exists ? '✅' : '❌'}</td>
                        <td>{m.onnx_exists ? '✅' : '❌'} / {m.int8_exists ? '✅' : '❌'}</td>
                        <td style={{ display: 'flex', gap: '0.35rem' }}>
                          <button type="button" className="topbar-btn" onClick={() => inspectCropMetrics(k)}>Metrics</button>
                          <button
                            type="button"
                            className="topbar-btn"
                            onClick={async () => {
                              await fetch(`/api/v1/technical/models/${k}/rollback`, {
                                method: 'POST',
                                headers: { Authorization: `Bearer ${token}` },
                              });
                              loadTechData(token);
                            }}
                          >
                            Rollback
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            {monitoring && (
              <div className="pv-panel-box">
                <h3>Live Prediction &amp; Drift Monitoring</h3>
                <pre>{JSON.stringify(monitoring, null, 2)}</pre>
              </div>
            )}
            {fieldSummary && (
              <div className="pv-panel-box">
                <h3>Field Validation &amp; Expert Agreement</h3>
                <pre>{JSON.stringify(fieldSummary, null, 2)}</pre>
              </div>
            )}
            {selectedCropMetrics && (
              <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
                <h3>Detailed Evaluation &amp; Calibration: {selectedCropMetrics.crop}</h3>
                <pre>{JSON.stringify(selectedCropMetrics, null, 2)}</pre>
              </div>
            )}
          </div>
        )}

        {tab === 'datasets' && (
          <div className="pv-portal-grid">
            <div className="pv-panel-box">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h3>Controlled Background Jobs</h3>
                <button type="button" className="memory-save-btn" onClick={runAssetValidation}><Play size={14} /> Validate Assets</button>
              </div>
              <pre>{JSON.stringify(jobs, null, 2)}</pre>
            </div>
            <div className="pv-panel-box">
              <h3>Dataset Provenance &amp; Manifests</h3>
              <pre>{JSON.stringify(datasets, null, 2)}</pre>
            </div>
          </div>
        )}

        {tab === 'db' && (
          <div className="pv-portal-grid">
            <div className="pv-panel-box">
              <h3>PostgreSQL / SQLAlchemy Schema &amp; Alembic</h3>
              <pre>{JSON.stringify(dbStatus, null, 2)}</pre>
            </div>
            <div className="pv-panel-box">
              <h3><Terminal size={14} /> PII-Redacted Technical Events</h3>
              <pre>{JSON.stringify(logs, null, 2)}</pre>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
