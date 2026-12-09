import React, { useState, useEffect } from 'react';
import { Shield, Users, BookOpen, Activity, LogOut, Search, CheckCircle2, Ban } from 'lucide-react';

const ADMIN_ROLES = new Set(['ADMIN', 'SUPER_ADMIN', 'SUPPORT_OPERATOR']);

export default function AdminPortal() {
  const [token, setToken] = useState(() => localStorage.getItem('pikvaidya_admin_token') || '');
  const [user, setUser] = useState(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [tab, setTab] = useState('overview');

  const [summary, setSummary] = useState(null);
  const [telemetry, setTelemetry] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [pilotAnalytics, setPilotAnalytics] = useState(null);
  const [surveillanceData, setSurveillanceData] = useState(null);
  const [usersList, setUsersList] = useState([]);
  const [userSearch, setUserSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [knowledge, setKnowledge] = useState([]);
  const [feedback, setFeedback] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  const headers = token ? { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } : {};

  const loadAdminData = async (tok) => {
    const h = { Authorization: `Bearer ${tok}` };
    const meRes = await fetch('/api/v1/auth/me', { headers: h });
    if (!meRes.ok) {
      handleLogout();
      return;
    }
    const me = await meRes.json();
    if (!ADMIN_ROLES.has(me.role)) {
      setAuthError(`Access denied: role '${me.role}' is not authorized for the Admin Portal.`);
      handleLogout();
      return;
    }
    setUser(me);

    const [sumRes, telRes, anaRes, pilotRes, survRes, usrRes, knRes, fbRes, logRes] = await Promise.all([
      fetch('/api/v1/admin/summary', { headers: h }),
      fetch('/api/v1/admin/telemetry', { headers: h }),
      fetch('/api/v1/admin/analytics', { headers: h }),
      fetch('/api/v1/admin/pilot-analytics', { headers: h }),
      fetch('/api/v1/admin/surveillance', { headers: h }),
      fetch('/api/v1/admin/users?limit=50', { headers: h }),
      fetch('/api/v1/admin/knowledge', { headers: h }),
      fetch('/api/v1/admin/feedback?limit=50', { headers: h }),
      fetch('/api/v1/admin/audit-logs?limit=50', { headers: h }),
    ]);

    if (sumRes.ok) setSummary(await sumRes.json());
    if (telRes.ok) setTelemetry(await telRes.json());
    if (anaRes.ok) setAnalytics(await anaRes.json());
    if (pilotRes.ok) setPilotAnalytics(await pilotRes.json());
    if (survRes.ok) setSurveillanceData(await survRes.json());
    if (usrRes.ok) setUsersList(await usrRes.json());
    if (knRes.ok) setKnowledge((await knRes.json()).documents || []);
    if (fbRes.ok) setFeedback((await fbRes.json()).items || []);
    if (logRes.ok) setAuditLogs(await logRes.json());
  };

  useEffect(() => {
    if (token) {
      loadAdminData(token);
    }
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
      if (!ADMIN_ROLES.has(data.role)) {
        throw new Error(`Unauthorized: role '${data.role}' cannot access /admin.`);
      }
      localStorage.setItem('pikvaidya_admin_token', data.access_token);
      setToken(data.access_token);
    } catch (err) {
      setAuthError(err.message);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('pikvaidya_admin_token');
    setToken('');
    setUser(null);
  };

  const refreshUsers = async (search = userSearch, role = roleFilter) => {
    const params = new URLSearchParams({ limit: '50' });
    if (search.trim()) params.set('search', search.trim());
    if (role) params.set('role', role);
    const res = await fetch(`/api/v1/admin/users?${params.toString()}`, { headers: { Authorization: `Bearer ${token}` } });
    if (res.ok) setUsersList(await res.json());
  };

  const toggleUserActive = async (u) => {
    const res = await fetch(`/api/v1/admin/users/${u.id}/status`, {
      method: 'PATCH',
      headers,
      body: JSON.stringify({ is_active: !u.is_active, reason: 'Admin portal toggle' }),
    });
    if (res.ok) refreshUsers();
  };

  const changeUserRole = async (u, newRole) => {
    const res = await fetch(`/api/v1/admin/users/${u.id}/role`, {
      method: 'PATCH',
      headers,
      body: JSON.stringify({ role: newRole, reason: 'Admin portal update' }),
    });
    if (res.ok) refreshUsers();
  };

  if (!user) {
    return (
      <div className="pv-portal-auth-screen">
        <div className="pv-portal-auth-card">
          <div className="pv-error-icon"><Shield size={26} /></div>
          <h1>PikVaidya Admin Portal</h1>
          <p>Restricted to authorized Administrators and Support Operators.</p>
          {authError && <div className="composer-alert-banner" style={{ marginBottom: '0.75rem' }}>{authError}</div>}
          <form onSubmit={handleLogin} className="memory-form">
            <div className="memory-field">
              <label>Administrator Email</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div className="memory-field">
              <label>Password</label>
              <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <button type="submit" className="memory-save-btn" style={{ width: '100%' }}>Sign In to Admin Portal</button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="pv-portal-shell">
      <header className="pv-portal-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <Shield size={20} color="var(--accent-green)" />
          <strong>PikVaidya AI — Admin Governance Portal</strong>
          <span className="topbar-context-pill">{user.role}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>{user.email}</span>
          <button type="button" className="topbar-btn" onClick={handleLogout}><LogOut size={14} /> Logout</button>
        </div>
      </header>

      <nav className="pv-portal-tabs">
        <button type="button" className={tab === 'overview' ? 'active' : ''} onClick={() => setTab('overview')}><Activity size={14} /> Overview</button>
        <button type="button" className={tab === 'surveillance' ? 'active' : ''} onClick={() => setTab('surveillance')}><Shield size={14} /> Surveillance &amp; Alerts</button>
        <button type="button" className={tab === 'users' ? 'active' : ''} onClick={() => setTab('users')}><Users size={14} /> Users ({usersList.length})</button>
        <button type="button" className={tab === 'knowledge' ? 'active' : ''} onClick={() => setTab('knowledge')}><BookOpen size={14} /> Knowledge &amp; Feedback</button>
        <button type="button" className={tab === 'logs' ? 'active' : ''} onClick={() => setTab('logs')}>Audit Logs ({auditLogs.length})</button>
      </nav>

      <main className="pv-portal-body">
        {tab === 'surveillance' && surveillanceData && (
          <div className="pv-portal-grid">
            <div className="pv-stat-card"><span>Suspected</span><strong>{surveillanceData.verification_totals?.suspected ?? 0}</strong></div>
            <div className="pv-stat-card"><span>AI Predicted</span><strong>{surveillanceData.verification_totals?.ai_predicted ?? 0}</strong></div>
            <div className="pv-stat-card"><span>Expert Reviewed</span><strong>{surveillanceData.verification_totals?.expert_reviewed ?? 0}</strong></div>
            <div className="pv-stat-card"><span>Lab Confirmed</span><strong>{surveillanceData.verification_totals?.laboratory_confirmed ?? 0}</strong></div>
            <div className="pv-stat-card"><span>False Alert Rate</span><strong>{((surveillanceData.alert_summary?.false_alert_rate ?? 0) * 100).toFixed(1)}%</strong></div>
            <div className="pv-stat-card"><span>Privacy Suppressed</span><strong>{surveillanceData.privacy_suppressed_buckets ?? 0}</strong></div>

            <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h3 style={{ margin: 0 }}>Early Warning Alerts (Freshness: {surveillanceData.data_freshness?.slice(0, 19) || '—'})</h3>
                <button
                  type="button"
                  className="topbar-btn"
                  onClick={async () => {
                    await fetch('/api/v1/admin/alerts/evaluate', { method: 'POST', headers });
                    loadAdminData(token);
                  }}
                >
                  Evaluate Alerts
                </button>
              </div>
              <div className="pv-table-wrap">
                <table className="pv-table">
                  <thead>
                    <tr><th>District</th><th>Crop / Disease</th><th>Type</th><th>Confirmed</th><th>Status</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {(surveillanceData.alert_summary?.alerts || []).length === 0 ? (
                      <tr><td colSpan={6}>No surveillance alerts generated yet.</td></tr>
                    ) : (
                      surveillanceData.alert_summary.alerts.map((al) => (
                        <tr key={al.id}>
                          <td>{al.district}</td>
                          <td>{al.crop} — {al.disease_name}</td>
                          <td>{al.alert_type} ({al.severity})</td>
                          <td>{al.confirmed_cases_count}</td>
                          <td>{al.status}</td>
                          <td style={{ display: 'flex', gap: '0.35rem' }}>
                            {al.status === 'PENDING_APPROVAL' && (
                              <button
                                type="button"
                                className="topbar-btn"
                                onClick={async () => {
                                  await fetch(`/api/v1/admin/alerts/${al.id}/approve`, { method: 'POST', headers });
                                  loadAdminData(token);
                                }}
                              >
                                Approve
                              </button>
                            )}
                            {al.status !== 'DISMISSED_FALSE_ALERT' && (
                              <button
                                type="button"
                                className="topbar-btn"
                                onClick={async () => {
                                  await fetch(`/api/v1/admin/alerts/${al.id}/dismiss`, {
                                    method: 'POST',
                                    headers,
                                    body: JSON.stringify({ reason: 'Dismissed by admin review' })
                                  });
                                  loadAdminData(token);
                                }}
                              >
                                False Alert
                              </button>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
              <h3>Disease Surveillance Trends (30d Window)</h3>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginTop: 0 }}>
                {surveillanceData.coverage_notice}
              </p>
              <div className="pv-table-wrap">
                <table className="pv-table">
                  <thead>
                    <tr><th>District</th><th>Crop</th><th>Stage</th><th>Disease</th><th>Suspected/AI</th><th>Confirmed</th><th>Trend</th></tr>
                  </thead>
                  <tbody>
                    {(surveillanceData.records || []).length === 0 ? (
                      <tr><td colSpan={7}>No surveillance records in the active window.</td></tr>
                    ) : (
                      surveillanceData.records.map((r, idx) => (
                        <tr key={idx}>
                          <td>{r.district}</td>
                          <td>{r.crop}</td>
                          <td>{r.growth_stage}</td>
                          <td>{r.disease}</td>
                          <td>{r.suspected_cases + r.ai_predicted_cases}</td>
                          <td>{r.confirmed_cases}</td>
                          <td>{r.trend_direction} ({r.spike_ratio}x)</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
        {tab === 'overview' && summary && (
          <div className="pv-portal-grid">
            <div className="pv-stat-card"><span>Farmers</span><strong>{summary.farmers}</strong></div>
            <div className="pv-stat-card"><span>Active Farms</span><strong>{summary.farms ?? pilotAnalytics?.active_farms ?? 0}</strong></div>
            <div className="pv-stat-card"><span>Diagnoses</span><strong>{summary.diagnoses_total}</strong></div>
            <div className="pv-stat-card"><span>Uncertainty Rate</span><strong>{pilotAnalytics ? `${(pilotAnalytics.model_uncertainty_rate * 100).toFixed(1)}%` : '0.0%'}</strong></div>
            <div className="pv-stat-card"><span>Pending Reviews</span><strong>{summary.expert_reviews_pending}</strong></div>
            <div className="pv-stat-card"><span>Uploads Storage</span><strong>{telemetry?.runtime?.uploads_storage_mb ?? 0} MB</strong></div>
            {pilotAnalytics && (
              <>
                <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
                  <h3>District-Level Pilot Trends (Anonymized — Suspected vs. Confirmed)</h3>
                  <div className="pv-table-wrap">
                    <table className="pv-table">
                      <thead>
                        <tr><th>District</th><th>Farmers</th><th>Farms</th><th>Suspected Cases</th><th>Confirmed Cases</th><th>Crops</th></tr>
                      </thead>
                      <tbody>
                        {(pilotAnalytics.district_trends || []).length === 0 ? (
                          <tr><td colSpan={6}>No district pilot activity recorded yet (PRE_PILOT_READY).</td></tr>
                        ) : (
                          pilotAnalytics.district_trends.map((d) => (
                            <tr key={d.district}>
                              <td>{d.district}</td>
                              <td>{d.farmers_count}</td>
                              <td>{d.farms_count}</td>
                              <td>{d.suspected_cases}</td>
                              <td>{d.confirmed_cases}</td>
                              <td>{Object.entries(d.crops || {}).map(([c, n]) => `${c}:${n}`).join(', ') || '—'}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
                  <h3>Supported Crops &amp; Verification Status</h3>
                  <div className="pv-table-wrap">
                    <table className="pv-table">
                      <thead>
                        <tr><th>Crop</th><th>Auto-Detect</th><th>Classes</th><th>Field Validation Status</th></tr>
                      </thead>
                      <tbody>
                        {(pilotAnalytics.supported_crops || []).map((c) => (
                          <tr key={c.crop}>
                            <td style={{ textTransform: 'capitalize' }}>{c.crop}</td>
                            <td>{c.auto_detect_supported ? 'Yes' : 'Manual selection'}</td>
                            <td>{c.classes_count}</td>
                            <td>{c.field_validation_status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </>
            )}
            {analytics && (
              <div className="pv-panel-box" style={{ gridColumn: '1 / -1' }}>
                <h3>Language &amp; Crop Usage</h3>
                <p style={{ fontSize: '0.85rem', margin: 0 }}>
                  <strong>Languages:</strong> {Object.entries(analytics.users_by_language || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || '—'} |{' '}
                  <strong>Diagnoses by Crop:</strong> {Object.entries(analytics.crop_wise_diagnoses || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || '—'}
                </p>
              </div>
            )}
          </div>
        )}

        {tab === 'users' && (
          <div className="pv-panel-box">
            <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
              <div className="sidebar-search-wrap" style={{ margin: 0, flex: 1, minWidth: '220px' }}>
                <Search size={14} className="sidebar-search-icon" />
                <input className="sidebar-search-input" placeholder="Search name, email, mobile..." value={userSearch} onChange={(e) => { setUserSearch(e.target.value); refreshUsers(e.target.value, roleFilter); }} />
              </div>
              <select className="pill-dropdown" value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); refreshUsers(userSearch, e.target.value); }}>
                <option value="">All Roles</option>
                <option value="FARMER">FARMER</option>
                <option value="EXPERT">EXPERT</option>
                <option value="ADMIN">ADMIN</option>
                <option value="AI_ENGINEER">AI_ENGINEER</option>
                <option value="DEVELOPER">DEVELOPER</option>
                <option value="DEVOPS_ENGINEER">DEVOPS_ENGINEER</option>
                <option value="DATABASE_ENGINEER">DATABASE_ENGINEER</option>
              </select>
            </div>

            <div className="pv-table-wrap">
              <table className="pv-table">
                <thead>
                  <tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {usersList.map((u) => (
                    <tr key={u.id}>
                      <td>{u.id}</td>
                      <td>{u.name}</td>
                      <td>{u.email}</td>
                      <td>
                        <select value={u.role} disabled={u.id === user.id} onChange={(e) => changeUserRole(u, e.target.value)}>
                          {['FARMER', 'EXPERT', 'ADMIN', 'SUPPORT_OPERATOR', 'AI_ENGINEER', 'DEVELOPER', 'DEVOPS_ENGINEER', 'DATABASE_ENGINEER'].map((r) => (
                            <option key={r} value={r}>{r}</option>
                          ))}
                        </select>
                      </td>
                      <td>{u.is_active ? <span className="pv-badge-ok">Active</span> : <span className="pv-badge-err">Inactive</span>}</td>
                      <td>
                        <button type="button" className="topbar-btn" disabled={u.id === user.id} onClick={() => toggleUserActive(u)}>
                          {u.is_active ? <><Ban size={13} /> Deactivate</> : <><CheckCircle2 size={13} /> Activate</>}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'knowledge' && (
          <div className="pv-portal-grid">
            <div className="pv-panel-box">
              <h3>Approved Agricultural Knowledge Sources ({knowledge.length})</h3>
              <pre>{JSON.stringify(knowledge, null, 2)}</pre>
            </div>
            <div className="pv-panel-box">
              <h3>Farmer Treatment Feedback ({feedback.length})</h3>
              <pre>{JSON.stringify(feedback, null, 2)}</pre>
            </div>
          </div>
        )}

        {tab === 'logs' && (
          <div className="pv-panel-box">
            <h3>Immutable Security &amp; Admin Audit Trail</h3>
            <div className="pv-table-wrap">
              <table className="pv-table">
                <thead>
                  <tr><th>Time</th><th>Action</th><th>Target</th><th>Details</th></tr>
                </thead>
                <tbody>
                  {auditLogs.map((l) => (
                    <tr key={l.id}>
                      <td>{new Date(l.created_at).toLocaleString()}</td>
                      <td><code>{l.action}</code></td>
                      <td>{l.target_type} #{l.target_id}</td>
                      <td>{l.details}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
