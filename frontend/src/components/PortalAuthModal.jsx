import React, { useEffect, useState } from 'react';
import { X, LogIn, UserPlus, KeyRound, CheckCircle2, Sprout, Link2, Unlink } from 'lucide-react';

function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path fill="#4285F4" d="M23.745 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-8.97z" />
      <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24z" />
      <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14z" />
      <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96z" />
    </svg>
  );
}

export default function PortalAuthModal({ isOpen, onClose, onAuthSuccess, authUser = null, lang = 'en' }) {
  const [mode, setMode] = useState(authUser ? 'account' : 'login'); // 'login' | 'register' | 'forgot' | 'reset' | 'account'
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [mobile, setMobile] = useState('');
  const [password, setPassword] = useState('');
  const [prefLang, setPrefLang] = useState(lang);
  const [resetToken, setResetToken] = useState('');
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(true);

  useEffect(() => {
    if (!isOpen) return;
    setError('');
    setInfo('');
    setMode(authUser ? 'account' : 'login');
    fetch('/api/v1/auth/google/status')
      .then(async (r) => {
        if (!r.ok) {
          if (r.status >= 500) {
            setError('Unable to connect to the server. Please try again.');
          }
          return null;
        }
        return r.json();
      })
      .then((data) => {
        if (data && typeof data.enabled === 'boolean') {
          setGoogleEnabled(data.enabled);
        }
      })
      .catch(() => {
        setError('Unable to connect to the server. Please try again.');
      });
  }, [isOpen, authUser]);

  if (!isOpen) return null;

  const safeFetchJson = async (url, options = {}, fallbackError = 'Unable to connect to the server. Please try again.') => {
    let res;
    try {
      res = await fetch(url, options);
    } catch (_networkErr) {
      throw new Error('Unable to connect to the server. Please try again.');
    }

    let data = null;
    try {
      data = await res.json();
    } catch (_parseErr) {
      if (res.status >= 502) {
        throw new Error('Unable to connect to the server. Please try again.');
      }
      throw new Error(fallbackError);
    }

    if (!res.ok) {
      if (res.status === 401 && data?.detail && /expired|credentials|token/i.test(data.detail)) {
        throw new Error('Your login session has expired. Please sign in again.');
      }
      const msg = Array.isArray(data?.detail) ? data.detail[0]?.msg : data?.detail;
      throw new Error(msg || fallbackError);
    }
    return data;
  };

  const startGoogleOAuth = async (isLinking = false) => {
    setError('');
    setInfo('');
    setGoogleLoading(true);
    try {
      const redirectUri = encodeURIComponent(`${window.location.origin}/auth/google/callback`);
      const endpoint = isLinking
        ? `/api/v1/auth/google/link/start?redirect_uri=${redirectUri}`
        : `/api/v1/auth/google/login?redirect_uri=${redirectUri}`;
      const token = localStorage.getItem('pikvaidya_token');
      const data = await safeFetchJson(
        endpoint,
        {
          method: isLinking ? 'POST' : 'GET',
          headers: isLinking && token ? { Authorization: `Bearer ${token}` } : {}
        },
        'Google sign-in could not be completed.'
      );
      if (!data?.authorization_url) {
        throw new Error('Google sign-in could not be completed.');
      }
      window.location.assign(data.authorization_url);
    } catch (err) {
      setError(err.message || 'Google sign-in could not be completed.');
      setGoogleLoading(false);
    }
  };

  const handleUnlinkGoogle = async () => {
    setError('');
    setInfo('');
    setGoogleLoading(true);
    try {
      const token = localStorage.getItem('pikvaidya_token');
      const res = await fetch('/api/v1/auth/google/unlink', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to disconnect Google.');
      localStorage.setItem('pikvaidya_user', JSON.stringify(data));
      if (onAuthSuccess) onAuthSuccess(data, token);
      setInfo('Google Sign-In disconnected from your account.');
    } catch (err) {
      setError(err.message || 'Unable to disconnect Google.');
    } finally {
      setGoogleLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfo('');
    setLoading(true);
    try {
      if (mode === 'login') {
        const res = await fetch('/api/v1/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Login failed');
        localStorage.setItem('pikvaidya_token', data.access_token);
        if (data.refresh_token) localStorage.setItem('pikvaidya_refresh_token', data.refresh_token);

        const meRes = await fetch('/api/v1/auth/me', {
          headers: { Authorization: `Bearer ${data.access_token}` }
        });
        const me = meRes.ok ? await meRes.json() : { email, role: data.role || 'FARMER' };
        localStorage.setItem('pikvaidya_user', JSON.stringify(me));
        if (onAuthSuccess) onAuthSuccess(me, data.access_token);
        if (data.portal_redirect && data.portal_redirect !== '/' && window.location.pathname === '/') {
          window.location.assign(data.portal_redirect);
          return;
        }
        onClose();
      } else if (mode === 'register') {
        const res = await fetch('/api/v1/auth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name,
            email,
            mobile_number: mobile || null,
            password,
            preferred_language: prefLang
          })
        });
        const data = await res.json();
        if (!res.ok) {
          const msg = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
          throw new Error(msg || 'Registration failed');
        }
        setInfo('Account created! Please sign in with your email and password.');
        setMode('login');
      } else if (mode === 'forgot') {
        const res = await fetch('/api/v1/auth/forgot-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Request failed');
        if (data.dev_reset_token) {
          setResetToken(data.dev_reset_token);
          setInfo('Reset token generated. Enter your new password below.');
          setMode('reset');
        } else {
          setInfo(data.message || 'Check your email for reset instructions.');
        }
      } else if (mode === 'reset') {
        const res = await fetch('/api/v1/auth/reset-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: resetToken, new_password: password })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Password reset failed');
        setInfo('Password updated! You can now sign in.');
        setMode('login');
      }
    } catch (err) {
      setError(err.message || 'Authentication error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '430px' }}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Sprout size={20} color="var(--accent-green)" />
            <h3>
              {mode === 'login' && 'Farmer Sign In'}
              {mode === 'register' && 'Create Farmer Account'}
              {mode === 'forgot' && 'Recover Account'}
              {mode === 'reset' && 'Reset Password'}
              {mode === 'account' && 'Account & Connected Sign-In'}
            </h3>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          {error && <div className="composer-alert-banner" style={{ marginBottom: '0.75rem' }}>{error}</div>}
          {info && (
            <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', padding: '0.6rem', borderRadius: '8px', background: 'var(--status-optimal-bg)', color: 'var(--status-optimal-text)', fontSize: '0.82rem', marginBottom: '0.75rem' }}>
              <CheckCircle2 size={15} />
              <span>{info}</span>
            </div>
          )}

          {mode === 'account' && authUser ? (
            <div className="memory-form" style={{ gap: '0.85rem' }}>
              <div style={{ padding: '0.75rem', borderRadius: '10px', border: '1px solid var(--border-subtle)', background: 'var(--bg-elevated)' }}>
                <div style={{ fontWeight: 600, fontSize: '0.92rem' }}>{authUser.name}</div>
                <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{authUser.email}</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                  Role: {authUser.role} · Provider: {authUser.auth_provider || 'local'}
                </div>
              </div>

              {authUser.google_linked ? (
                <button
                  type="button"
                  className="google-oauth-btn"
                  disabled={googleLoading}
                  onClick={handleUnlinkGoogle}
                >
                  <Unlink size={16} />
                  <span>{googleLoading ? 'Disconnecting...' : 'Disconnect Google Sign-In'}</span>
                </button>
              ) : (
                <button
                  type="button"
                  className="google-oauth-btn"
                  disabled={googleLoading || !googleEnabled}
                  onClick={() => startGoogleOAuth(true)}
                >
                  <GoogleLogo />
                  <span>{googleLoading ? 'Connecting...' : 'Connect Google Account'}</span>
                  <Link2 size={14} style={{ marginLeft: 'auto', opacity: 0.7 }} />
                </button>
              )}
              {!googleEnabled && (
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                  Google OAuth client credentials are not configured on this server yet.
                </div>
              )}
            </div>
          ) : (
            <>
              {(mode === 'login' || mode === 'register') && (
                <>
                  <button
                    type="button"
                    className="google-oauth-btn"
                    disabled={googleLoading || loading || !googleEnabled}
                    onClick={() => startGoogleOAuth(false)}
                    title={googleEnabled ? 'Continue with Google' : 'Google Sign-In requires server OAuth configuration'}
                  >
                    <GoogleLogo />
                    <span>{googleLoading ? 'Connecting to Google...' : 'Continue with Google'}</span>
                  </button>
                  {!googleEnabled && (
                    <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)', textAlign: 'center', marginTop: '0.3rem' }}>
                      Google Sign-In is disabled until `GOOGLE_CLIENT_ID` is configured on the backend.
                    </div>
                  )}
                  <div className="auth-divider"><span>or continue with email</span></div>
                </>
              )}

              <form onSubmit={handleSubmit} className="memory-form">
                {mode === 'register' && (
                  <>
                    <div className="memory-field">
                      <label>Full Name</label>
                      <input type="text" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Ramesh Patil" />
                    </div>
                    <div className="memory-grid-2">
                      <div className="memory-field">
                        <label>Mobile Number (10-digit)</label>
                        <input type="tel" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="9822012345" />
                      </div>
                      <div className="memory-field">
                        <label>Preferred Language</label>
                        <select value={prefLang} onChange={(e) => setPrefLang(e.target.value)}>
                          <option value="mr">मराठी (Marathi)</option>
                          <option value="hi">हिन्दी (Hindi)</option>
                          <option value="en">English</option>
                        </select>
                      </div>
                    </div>
                  </>
                )}

                {mode !== 'reset' && (
                  <div className="memory-field">
                    <label>Email</label>
                    <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="farmer@example.com" />
                  </div>
                )}

                {mode === 'reset' && (
                  <div className="memory-field">
                    <label>Reset Token</label>
                    <input type="text" required value={resetToken} onChange={(e) => setResetToken(e.target.value)} />
                  </div>
                )}

                {mode !== 'forgot' && (
                  <div className="memory-field">
                    <label>{mode === 'reset' ? 'New Password (min 6 chars + digit)' : 'Password'}</label>
                    <input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••" />
                  </div>
                )}

                <button type="submit" className="memory-save-btn" style={{ width: '100%', justifyContent: 'center' }} disabled={loading || googleLoading}>
                  {mode === 'login' && <><LogIn size={15} /> <span>{loading ? 'Signing in...' : 'Sign In'}</span></>}
                  {mode === 'register' && <><UserPlus size={15} /> <span>{loading ? 'Creating...' : 'Register'}</span></>}
                  {(mode === 'forgot' || mode === 'reset') && <><KeyRound size={15} /> <span>{loading ? 'Processing...' : 'Submit'}</span></>}
                </button>
              </form>

              <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '0.85rem', fontSize: '0.8rem' }}>
                {mode === 'login' ? (
                  <>
                    <button type="button" className="topbar-btn" onClick={() => { setMode('register'); setError(''); }}>Create Account</button>
                    <button type="button" className="topbar-btn" onClick={() => { setMode('forgot'); setError(''); }}>Forgot Password?</button>
                  </>
                ) : (
                  <button type="button" className="topbar-btn" onClick={() => { setMode('login'); setError(''); }}>Back to Sign In</button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
