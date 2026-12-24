import React, { useEffect, useState } from 'react';
import { X, User, CheckCircle2, AlertTriangle, Trash2, Download, Sprout, LogOut } from 'lucide-react';
import { authHeaders } from '../utils/chatStorage';

export default function ProfileSettingsModal({
  isOpen,
  onClose,
  authUser,
  lang,
  onProfileUpdated,
  onOpenFarmMemory,
  onLogout,
  onAccountDeleted,
}) {
  const [name, setName] = useState('');
  const [mobile, setMobile] = useState('');
  const [prefLang, setPrefLang] = useState(lang || 'en');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (!isOpen || !authUser) return;
    setName(authUser.name || '');
    setMobile(authUser.mobile_number || '');
    setPrefLang(authUser.preferred_language || lang || 'en');
    setError('');
    setSuccess('');
    setConfirmDelete(false);
  }, [isOpen, authUser, lang]);

  if (!isOpen || !authUser) return null;

  const labels = {
    en: {
      title: 'Profile & Account',
      name: 'Full Name',
      email: 'Email Address',
      mobile: 'Mobile Number (optional)',
      language: 'Preferred Language',
      save: 'Save Changes',
      saving: 'Saving...',
      updated: 'Profile updated successfully.',
      farmBtn: 'Manage Farm & Saved Memory',
      exportBtn: 'Download My Data',
      signOut: 'Sign Out',
      dangerTitle: 'Delete Account & Data',
      dangerDesc: 'Permanently delete your account, farm records, and chat history.',
      deleteBtn: 'Delete Account',
      confirmPrompt: 'Are you sure? This cannot be undone.',
      confirmYes: 'Yes, Delete Permanently',
      cancel: 'Cancel',
    },
    mr: {
      title: 'प्रोफाइल आणि खाते',
      name: 'पूर्ण नाव',
      email: 'ईमेल पत्ता',
      mobile: 'मोबाईल नंबर (ऐच्छिक)',
      language: 'पसंतीची भाषा',
      save: 'बदल जतन करा',
      saving: 'जतन होत आहे...',
      updated: 'प्रोफाइल यशस्वीरित्या अद्ययावत झाले.',
      farmBtn: 'शेत आणि जतन केलेली माहिती पहा',
      exportBtn: 'माझी माहिती डाउनलोड करा',
      signOut: 'बाहेर पडा',
      dangerTitle: 'खाते आणि माहिती कायमची हटवा',
      dangerDesc: 'तुमचे खाते, शेताची माहिती आणि चॅट इतिहास कायमचा हटवला जाईल.',
      deleteBtn: 'खाते हटवा',
      confirmPrompt: 'तुम्हाला खात्री आहे का? ही कृती परत बदलता येणार नाही.',
      confirmYes: 'होय, कायमचे हटवा',
      cancel: 'रद्द करा',
    },
    hi: {
      title: 'प्रोफ़ाइल और खाता',
      name: 'पूरा नाम',
      email: 'ईमेल पता',
      mobile: 'मोबाइल नंबर (वैकल्पिक)',
      language: 'पसंदीदा भाषा',
      save: 'बदलाव सहेजें',
      saving: 'सहेजा जा रहा है...',
      updated: 'प्रोफ़ाइल सफलतापूर्वक अपडेट हो गई।',
      farmBtn: 'खेत और सहेजी गई जानकारी देखें',
      exportBtn: 'मेरा डेटा डाउनलोड करें',
      signOut: 'साइन आउट',
      dangerTitle: 'खाता और डेटा स्थायी रूप से हटाएं',
      dangerDesc: 'आपका खाता, खेत की जानकारी और चैट इतिहास स्थायी रूप से हटा दिया जाएगा।',
      deleteBtn: 'खाता हटाएं',
      confirmPrompt: 'क्या आप निश्चित हैं? इसे वापस नहीं लाया जा सकता।',
      confirmYes: 'हाँ, स्थायी रूप से हटाएं',
      cancel: 'रद्द करें',
    },
  }[lang] || {
    title: 'Profile & Account',
    name: 'Full Name',
    email: 'Email Address',
    mobile: 'Mobile Number (optional)',
    language: 'Preferred Language',
    save: 'Save Changes',
    saving: 'Saving...',
    updated: 'Profile updated successfully.',
    farmBtn: 'Manage Farm & Saved Memory',
    exportBtn: 'Download My Data',
    signOut: 'Sign Out',
    dangerTitle: 'Delete Account & Data',
    dangerDesc: 'Permanently delete your account, farm records, and chat history.',
    deleteBtn: 'Delete Account',
    confirmPrompt: 'Are you sure? This cannot be undone.',
    confirmYes: 'Yes, Delete Permanently',
    cancel: 'Cancel',
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const trimmedName = name.trim();
    if (trimmedName.length < 2) {
      setError('Name must be at least 2 characters.');
      return;
    }
    setSaving(true);
    try {
      const res = await fetch('/api/v1/auth/me', {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        credentials: 'include',
        body: JSON.stringify({
          name: trimmedName,
          mobile_number: mobile.trim(),
          preferred_language: prefLang,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Could not update profile.');
      }
      if (onProfileUpdated) onProfileUpdated(data);
      setSuccess(labels.updated);
    } catch (err) {
      setError(err.message || 'Unable to connect to the server. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleExport = async () => {
    setError('');
    try {
      const res = await fetch('/api/v1/auth/me/export', {
        headers: authHeaders(),
        credentials: 'include',
      });
      if (!res.ok) throw new Error('Unable to export data.');
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'pikvaidya-my-data.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message || 'Unable to export data.');
    }
  };

  const handleDeleteAccount = async () => {
    setError('');
    setDeleting(true);
    try {
      const res = await fetch('/api/v1/auth/me', {
        method: 'DELETE',
        headers: authHeaders(),
        credentials: 'include',
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Failed to delete account.');
      }
      if (onAccountDeleted) onAccountDeleted();
      onClose();
    } catch (err) {
      setError(err.message || 'Unable to delete account.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box profile-modal" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '460px' }}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <User size={18} color="var(--accent-green)" />
            <h3 style={{ margin: 0 }}>{labels.title}</h3>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSave} style={{ padding: '1rem 1.25rem', display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          {error && (
            <div className="composer-alert-banner" style={{ margin: 0 }}>
              <AlertTriangle size={14} />
              <span>{error}</span>
            </div>
          )}
          {success && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.6rem 0.75rem', borderRadius: '8px', background: 'var(--accent-sage)', color: 'var(--accent-green)', fontSize: '0.85rem', fontWeight: 500 }}>
              <CheckCircle2 size={15} />
              <span>{success}</span>
            </div>
          )}

          <div className="form-field">
            <label>{labels.name}</label>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} required />
          </div>

          <div className="form-field">
            <label>{labels.email}</label>
            <input type="email" value={authUser.email || ''} disabled style={{ opacity: 0.75, cursor: 'not-allowed' }} />
          </div>

          <div className="form-field">
            <label>{labels.mobile}</label>
            <input type="tel" value={mobile} onChange={(e) => setMobile(e.target.value)} placeholder="10-digit mobile number" />
          </div>

          <div className="form-field">
            <label>{labels.language}</label>
            <select value={prefLang} onChange={(e) => setPrefLang(e.target.value)}>
              <option value="mr">मराठी (Marathi)</option>
              <option value="hi">हिन्दी (Hindi)</option>
              <option value="en">English</option>
            </select>
          </div>

          <button type="submit" className="memory-save-btn" disabled={saving}>
            {saving ? labels.saving : labels.save}
          </button>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <button
              type="button"
              className="secondary-btn"
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.45rem' }}
              onClick={() => {
                onClose();
                if (onOpenFarmMemory) onOpenFarmMemory();
              }}
            >
              <Sprout size={15} />
              <span>{labels.farmBtn}</span>
            </button>

            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                type="button"
                className="secondary-btn"
                style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem', fontSize: '0.82rem' }}
                onClick={handleExport}
              >
                <Download size={14} />
                <span>{labels.exportBtn}</span>
              </button>
              <button
                type="button"
                className="secondary-btn"
                style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem', fontSize: '0.82rem' }}
                onClick={() => {
                  onClose();
                  if (onLogout) onLogout();
                }}
              >
                <LogOut size={14} />
                <span>{labels.signOut}</span>
              </button>
            </div>
          </div>

          <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '0.75rem' }}>
            <div style={{ fontSize: '0.82rem', fontWeight: 600, color: '#b91c1c', marginBottom: '0.25rem' }}>{labels.dangerTitle}</div>
            <p style={{ margin: '0 0 0.5rem', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>{labels.dangerDesc}</p>
            {!confirmDelete ? (
              <button
                type="button"
                className="secondary-btn"
                style={{ color: '#b91c1c', borderColor: 'rgba(185,28,28,0.3)', display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.82rem' }}
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 size={14} />
                <span>{labels.deleteBtn}</span>
              </button>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', padding: '0.65rem', borderRadius: '8px', background: 'rgba(220,38,38,0.06)' }}>
                <span style={{ fontSize: '0.8rem', fontWeight: 500, color: '#b91c1c' }}>{labels.confirmPrompt}</span>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <button
                    type="button"
                    disabled={deleting}
                    onClick={handleDeleteAccount}
                    style={{ flex: 1, padding: '0.45rem', borderRadius: '6px', border: 'none', background: '#dc2626', color: '#fff', fontSize: '0.8rem', fontWeight: 600, cursor: 'pointer' }}
                  >
                    {labels.confirmYes}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(false)}
                    className="secondary-btn"
                    style={{ fontSize: '0.8rem' }}
                  >
                    {labels.cancel}
                  </button>
                </div>
              </div>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
