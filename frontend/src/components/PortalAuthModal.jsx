import React, { useState } from 'react';
import { X, LogIn, UserPlus, KeyRound, CheckCircle2, Sprout } from 'lucide-react';

export default function PortalAuthModal({ isOpen, onClose, onAuthSuccess, lang = 'en' }) {
  const [mode, setMode] = useState('login'); // 'login' | 'register' | 'forgot' | 'reset'
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [mobile, setMobile] = useState('');
  const [password, setPassword] = useState('');
  const [prefLang, setPrefLang] = useState(lang);
  const [resetToken, setResetToken] = useState('');
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [loading, setLoading] = useState(false);

  if (!isOpen) return null;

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

            <button type="submit" className="memory-save-btn" style={{ width: '100%', justifyContent: 'center' }} disabled={loading}>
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
        </div>
      </div>
    </div>
  );
}
