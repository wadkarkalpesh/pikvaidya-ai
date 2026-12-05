import React, { useEffect, useState } from 'react';
import { Bell, Check, RefreshCw, X } from 'lucide-react';
import { authHeaders } from '../utils/chatStorage';

export default function RemindersPopover({ isOpen, onClose, authUser, t, onUnreadChange }) {
  const [items, setItems] = useState([]);
  const [prefs, setPrefs] = useState({
    weather_alerts_enabled: true,
    crop_reminders_enabled: true,
    follow_up_reminders_enabled: true,
    advisory_updates_enabled: true
  });
  const [loading, setLoading] = useState(false);

  const loadAll = async () => {
    if (!authUser) return;
    setLoading(true);
    try {
      const [nRes, pRes] = await Promise.all([
        fetch('/api/v1/notifications?limit=12', { headers: authHeaders() }),
        fetch('/api/v1/notifications/preferences', { headers: authHeaders() })
      ]);
      if (nRes.ok) {
        const list = await nRes.json();
        setItems(Array.isArray(list) ? list : []);
        if (onUnreadChange) {
          onUnreadChange(list.filter((n) => !n.is_read).length);
        }
      }
      if (pRes.ok) {
        setPrefs(await pRes.json());
      }
    } catch (_e) {
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen && authUser) {
      loadAll();
    }
  }, [isOpen, authUser]);

  if (!isOpen || !authUser) return null;

  const handleRunCheck = async () => {
    setLoading(true);
    try {
      await fetch('/api/v1/notifications/proactive-check', {
        method: 'POST',
        headers: authHeaders()
      });
      await loadAll();
    } catch (_e) {
      setLoading(false);
    }
  };

  const handleMarkRead = async (id) => {
    try {
      const res = await fetch(`/api/v1/notifications/${id}/read`, {
        method: 'POST',
        headers: authHeaders()
      });
      if (res.ok) {
        setItems((prev) => {
          const next = prev.map((it) => (it.id === id ? { ...it, is_read: true } : it));
          if (onUnreadChange) onUnreadChange(next.filter((n) => !n.is_read).length);
          return next;
        });
      }
    } catch (_e) {}
  };

  const togglePref = async (key) => {
    const nextVal = !prefs[key];
    setPrefs((p) => ({ ...p, [key]: nextVal }));
    try {
      await fetch('/api/v1/notifications/preferences', {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ [key]: nextVal })
      });
    } catch (_e) {}
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '460px' }}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Bell size={18} color="var(--accent-green)" />
            <h3 style={{ margin: 0 }}>{t.remindersTitle}</h3>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button type="button" className="topbar-btn" onClick={handleRunCheck} disabled={loading}>
              <RefreshCw size={13} />
              <span>{t.checkReminders}</span>
            </button>
            <div style={{ display: 'flex', gap: '0.5rem', fontSize: '0.75rem', flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', cursor: 'pointer' }}>
                <input type="checkbox" checked={prefs.weather_alerts_enabled} onChange={() => togglePref('weather_alerts_enabled')} />
                Weather
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', cursor: 'pointer' }}>
                <input type="checkbox" checked={prefs.crop_reminders_enabled} onChange={() => togglePref('crop_reminders_enabled')} />
                Crops
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', cursor: 'pointer' }}>
                <input type="checkbox" checked={prefs.follow_up_reminders_enabled} onChange={() => togglePref('follow_up_reminders_enabled')} />
                Follow-up
              </label>
            </div>
          </div>

          {items.length === 0 ? (
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)', padding: '1rem 0', textAlign: 'center' }}>
              {t.noReminders}
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', maxHeight: '300px', overflowY: 'auto' }}>
              {items.map((n) => (
                <div
                  key={n.id}
                  style={{
                    padding: '0.65rem 0.75rem',
                    borderRadius: '10px',
                    border: '1px solid var(--border-subtle)',
                    background: n.is_read ? 'var(--bg-card)' : 'var(--bg-secondary)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    gap: '0.5rem'
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600, fontSize: '0.84rem' }}>{n.title}</div>
                    <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: '0.2rem' }}>{n.message}</div>
                  </div>
                  {!n.is_read && (
                    <button
                      type="button"
                      className="topbar-btn"
                      onClick={() => handleMarkRead(n.id)}
                      title="Mark read"
                      style={{ alignSelf: 'flex-start' }}
                    >
                      <Check size={13} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
