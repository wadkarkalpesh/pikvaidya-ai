import React, { useEffect, useRef, useState } from 'react';
import { Sprout, AlertTriangle, CheckCircle2, Loader2 } from 'lucide-react';

export default function GoogleCallback() {
  const [status, setStatus] = useState('processing'); // 'processing' | 'success' | 'error'
  const [message, setMessage] = useState('Verifying your Google Sign-In securely...');
  const processedRef = useRef(false);

  useEffect(() => {
    if (processedRef.current) return;
    processedRef.current = true;

    const params = new URLSearchParams(window.location.search);
    const error = params.get('error');
    const errorDescription = params.get('error_description');
    const code = params.get('code');
    const state = params.get('state');

    const finishCallback = async () => {
      if (error) {
        setStatus('error');
        setMessage(
          error === 'access_denied'
            ? 'Google Sign-In was cancelled. You can return and sign in anytime.'
            : errorDescription || 'Google Sign-In failed. Please try again.'
        );
        return;
      }

      if (!code || !state) {
        setStatus('error');
        setMessage('Invalid Google Sign-In callback parameters.');
        return;
      }

      try {
        const redirectUri = `${window.location.origin}/auth/google/callback`;
        let res;
        try {
          res = await fetch('/api/v1/auth/google/callback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({ code, state, redirect_uri: redirectUri })
          });
        } catch (_networkErr) {
          throw new Error('Unable to connect to the server. Please try again.');
        }

        let data = null;
        try {
          data = await res.json();
        } catch (_parseErr) {
          throw new Error('Unable to connect to the server. Please try again.');
        }

        if (!res.ok) {
          if (res.status === 401 && data?.detail && /expired/i.test(data.detail)) {
            throw new Error('Your login session has expired. Please sign in again.');
          }
          throw new Error(data?.detail || 'Google sign-in could not be completed.');
        }

        localStorage.setItem('pikvaidya_token', data.access_token);
        if (data.refresh_token) {
          localStorage.setItem('pikvaidya_refresh_token', data.refresh_token);
        }

        try {
          const meRes = await fetch('/api/v1/auth/me', {
            headers: { Authorization: `Bearer ${data.access_token}` }
          });
          if (meRes.ok) {
            const me = await meRes.json();
            localStorage.setItem('pikvaidya_user', JSON.stringify(me));
          }
        } catch (_meErr) {
          // Non-fatal; portal will load user profile on redirect
        }

        const targetPortal = data.portal_redirect || '/';
        setStatus('success');
        setMessage('Signed in with Google! Redirecting to your PikVaidya AI portal...');
        setTimeout(() => {
          window.location.replace(targetPortal);
        }, 600);
      } catch (err) {
        setStatus('error');
        setMessage(err.message || 'Google sign-in could not be completed.');
      }
    };

    finishCallback();
  }, []);

  return (
    <div className="portal-page-shell" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1rem' }}>
      <div className="modal-box" style={{ maxWidth: '420px', width: '100%', padding: '1.75rem', textAlign: 'center' }}>
        <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '0.85rem' }}>
          <Sprout size={28} color="var(--accent-green)" />
        </div>
        <h2 style={{ margin: '0 0 0.75rem', fontSize: '1.15rem' }}>PikVaidya AI · Google Sign-In</h2>

        {status === 'processing' && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.75rem', color: 'var(--text-secondary)' }}>
            <Loader2 size={26} className="spin" />
            <p style={{ margin: 0, fontSize: '0.9rem' }}>{message}</p>
          </div>
        )}

        {status === 'success' && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.75rem', color: 'var(--status-optimal-text)' }}>
            <CheckCircle2 size={28} />
            <p style={{ margin: 0, fontSize: '0.9rem' }}>{message}</p>
          </div>
        )}

        {status === 'error' && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <AlertTriangle size={28} color="#dc2626" />
            <p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--text-primary)' }}>{message}</p>
            <button
              type="button"
              className="memory-save-btn"
              onClick={() => window.location.replace('/')}
            >
              Return to PikVaidya AI
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
