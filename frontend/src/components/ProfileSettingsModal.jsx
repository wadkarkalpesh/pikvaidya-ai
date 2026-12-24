import React, { useEffect, useState } from 'react';
import {
  X,
  User,
  CheckCircle2,
  AlertTriangle,
  Trash2,
  Download,
  Sprout,
  LogOut,
  Sun,
  Moon,
  HelpCircle,
  Bell,
  ShieldCheck
} from 'lucide-react';
import { authHeaders } from '../utils/chatStorage';

export default function ProfileSettingsModal({
  isOpen,
  initialTab = 'account',
  onClose,
  authUser,
  lang,
  onLangChange,
  theme = 'light',
  onThemeChange,
  largeText = false,
  onLargeTextChange,
  onProfileUpdated,
  onOpenFarmMemory,
  onLogout,
  onAccountDeleted,
  onShowToast,
}) {
  const [activeTab, setActiveTab] = useState(initialTab);
  const [name, setName] = useState('');
  const [mobile, setMobile] = useState('');
  const [prefLang, setPrefLang] = useState(lang || 'en');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [notifPrefs, setNotifPrefs] = useState({ in_app_enabled: true, weather_alerts_enabled: true, disease_alerts_enabled: true });

  useEffect(() => {
    if (!isOpen) return;
    const defaultTab = !authUser && initialTab === 'account' ? 'preferences' : initialTab;
    setActiveTab(defaultTab);
    setError('');
    setSuccess('');
    setConfirmDelete(false);
    if (authUser) {
      setName(authUser.name || '');
      setMobile(authUser.mobile_number || '');
      setPrefLang(authUser.preferred_language || lang || 'en');
      fetch('/api/v1/notifications/preferences', { headers: authHeaders(), credentials: 'include' })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (d) {
            setNotifPrefs({
              in_app_enabled: d.in_app_enabled !== false,
              weather_alerts_enabled: d.weather_alerts_enabled !== false,
              disease_alerts_enabled: d.disease_alerts_enabled !== false,
            });
          }
        })
        .catch(() => {});
    }
  }, [isOpen, initialTab, authUser, lang]);

  if (!isOpen) return null;

  const tMap = {
    en: {
      title: 'Settings & Account',
      tabAccount: 'Account',
      tabPrefs: 'Appearance',
      tabFarm: 'Farm & Privacy',
      tabHelp: 'Help',
      name: 'Full Name',
      email: 'Email Address',
      mobile: 'Mobile Number (optional)',
      language: 'Preferred Language',
      save: 'Save Changes',
      saving: 'Saving...',
      updated: 'Profile updated successfully.',
      themeLabel: 'Theme',
      light: 'Light',
      dark: 'Dark',
      largeTextLabel: 'Larger Readable Text',
      farmBtn: 'Manage Farm & Saved Memory',
      exportBtn: 'Download My Data',
      signOut: 'Sign Out',
      notifTitle: 'Alerts & Reminders',
      notifWeather: 'Weather & spray alerts',
      notifDisease: 'Crop disease reminders',
      dangerTitle: 'Delete Account & Data',
      dangerDesc: 'Permanently delete your account, farm records, and chat history.',
      deleteBtn: 'Delete Account',
      confirmPrompt: 'Are you sure? This cannot be undone.',
      confirmYes: 'Yes, Delete Permanently',
      cancel: 'Cancel',
      helpTitle: 'How to use PikVaidya AI',
      helpItems: [
        '1. Take a clear photo of the leaf in daylight (not dark or blurry).',
        '2. Ask in Marathi, Hindi, or simple English — by typing or using the microphone.',
        '3. Attach your Soil Health Card PDF for balanced fertilizer advice.',
        '4. Always check bottle labels and consult your local KVK or agricultural officer before spraying chemicals.',
      ],
    },
    mr: {
      title: 'सेटिंग्ज आणि खाते',
      tabAccount: 'खाते',
      tabPrefs: 'दिसणे व भाषा',
      tabFarm: 'शेत व गोपनीयता',
      tabHelp: 'मदत',
      name: 'पूर्ण नाव',
      email: 'ईमेल पत्ता',
      mobile: 'मोबाईल नंबर (ऐच्छिक)',
      language: 'पसंतीची भाषा',
      save: 'बदल जतन करा',
      saving: 'जतन होत आहे...',
      updated: 'प्रोफाइल यशस्वीरित्या अद्ययावत झाले.',
      themeLabel: 'थीम (Theme)',
      light: 'उजेड (Light)',
      dark: 'गडद (Dark)',
      largeTextLabel: 'मोठा व वाचनीय मजकूर',
      farmBtn: 'शेत आणि जतन केलेली माहिती पहा',
      exportBtn: 'माझी माहिती डाउनलोड करा',
      signOut: 'बाहेर पडा',
      notifTitle: 'सूचना आणि स्मरणपत्रे',
      notifWeather: 'हवामान व फवारणी सूचना',
      notifDisease: 'पीक रोग तपासणी स्मरणपत्रे',
      dangerTitle: 'खाते आणि माहिती कायमची हटवा',
      dangerDesc: 'तुमचे खाते, शेताची माहिती आणि चॅट इतिहास कायमचा हटवला जाईल.',
      deleteBtn: 'खाते हटवा',
      confirmPrompt: 'तुम्हाला खात्री आहे का? ही कृती परत बदलता येणार नाही.',
      confirmYes: 'होय, कायमचे हटवा',
      cancel: 'रद्द करा',
      helpTitle: 'पीकवैद्य AI कसे वापरावे',
      helpItems: [
        '१. दिवसाच्या उजेडात पिकाच्या पानाचा स्पष्ट फोटो काढा.',
        '२. मराठी, हिंदी किंवा सोप्या इंग्रजीत टाइप करून किंवा बोलून प्रश्न विचारा.',
        '३. संतुलित खत सल्ल्यासाठी तुमचा माती आरोग्य पत्रिका (PDF) जोडा.',
        '४. रासायनिक फवारणीपूर्वी बाटलीवरील लेबल वाचा आणि जवळच्या KVK किंवा कृषी अधिकाऱ्यांचा सल्ला घ्या.',
      ],
    },
    hi: {
      title: 'सेटिंग्स और खाता',
      tabAccount: 'खाता',
      tabPrefs: 'दिखावट और भाषा',
      tabFarm: 'खेत और गोपनीयता',
      tabHelp: 'मदद',
      name: 'पूरा नाम',
      email: 'ईमेल पता',
      mobile: 'मोबाइल नंबर (वैकल्पिक)',
      language: 'पसंदीदा भाषा',
      save: 'बदलाव सहेजें',
      saving: 'सहेजा जा रहा है...',
      updated: 'प्रोफ़ाइल सफलतापूर्वक अपडेट हो गई।',
      themeLabel: 'थीम (Theme)',
      light: 'लाइट (Light)',
      dark: 'डार्क (Dark)',
      largeTextLabel: 'बड़ा और पढ़ने में आसान टेक्स्ट',
      farmBtn: 'खेत और सहेजी गई जानकारी देखें',
      exportBtn: 'मेरा डेटा डाउनलोड करें',
      signOut: 'साइन आउट',
      notifTitle: 'अलर्ट और रिमाइंडर',
      notifWeather: 'मौसम और छिड़काव अलर्ट',
      notifDisease: 'फसल रोग जांच रिमाइंडर',
      dangerTitle: 'खाता और डेटा स्थायी रूप से हटाएं',
      dangerDesc: 'आपका खाता, खेत की जानकारी और चैट इतिहास स्थायी रूप से हटा दिया जाएगा।',
      deleteBtn: 'खाता हटाएं',
      confirmPrompt: 'क्या आप निश्चित हैं? इसे वापस नहीं लाया जा सकता।',
      confirmYes: 'हाँ, स्थायी रूप से हटाएं',
      cancel: 'रद्द करें',
      helpTitle: 'पीकवैद्य AI का उपयोग कैसे करें',
      helpItems: [
        '1. दिन की रोशनी में पत्ती की साफ और नजदीकी फोटो खींचें।',
        '2. मराठी, हिंदी या सरल अंग्रेजी में लिखकर या बोलकर सवाल पूछें।',
        '3. संतुलित खाद सलाह के लिए अपनी मृदा स्वास्थ्य कार्ड (PDF) अपलोड करें।',
        '4. किसी भी रसायन के छिड़काव से पहले लेबल पढ़ें और स्थानीय KVK या कृषि अधिकारी से सलाह लें।',
      ],
    },
  };
  const labels = tMap[lang] || tMap.en;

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
      if (!res.ok) throw new Error(data.detail || 'Could not update profile.');
      if (onProfileUpdated) onProfileUpdated(data);
      setSuccess(labels.updated);
      if (onShowToast) onShowToast(labels.updated);
    } catch (err) {
      setError(err.message || 'Unable to connect to the server. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const handleNotifToggle = async (key) => {
    const next = { ...notifPrefs, [key]: !notifPrefs[key] };
    setNotifPrefs(next);
    if (!authUser) return;
    try {
      await fetch('/api/v1/notifications/preferences', {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        credentials: 'include',
        body: JSON.stringify(next),
      });
    } catch (_e) {}
  };

  const handleExport = async () => {
    setError('');
    try {
      const res = await fetch('/api/v1/auth/me/export', { headers: authHeaders(), credentials: 'include' });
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
      <div className="modal-box profile-modal" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '500px' }}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <User size={18} color="var(--accent-green)" />
            <h3 style={{ margin: 0 }}>{labels.title}</h3>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="settings-tabs" role="tablist">
          {authUser && (
            <button type="button" className={`settings-tab-btn ${activeTab === 'account' ? 'active' : ''}`} onClick={() => setActiveTab('account')}>
              {labels.tabAccount}
            </button>
          )}
          <button type="button" className={`settings-tab-btn ${activeTab === 'preferences' ? 'active' : ''}`} onClick={() => setActiveTab('preferences')}>
            {labels.tabPrefs}
          </button>
          <button type="button" className={`settings-tab-btn ${activeTab === 'farm' ? 'active' : ''}`} onClick={() => setActiveTab('farm')}>
            {labels.tabFarm}
          </button>
          <button type="button" className={`settings-tab-btn ${activeTab === 'help' ? 'active' : ''}`} onClick={() => setActiveTab('help')}>
            {labels.tabHelp}
          </button>
        </div>

        <div style={{ padding: '1rem 1.25rem', display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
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

          {activeTab === 'account' && authUser && (
            <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: '0.8rem' }}>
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
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                <ShieldCheck size={14} color="var(--accent-green)" />
                <span>
                  {authUser.google_linked ? 'Google Sign-In connected' : 'Email & password sign-in'}
                </span>
              </div>
              <button type="submit" className="memory-save-btn" disabled={saving}>
                {saving ? labels.saving : labels.save}
              </button>
              <button
                type="button"
                className="secondary-btn"
                style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                onClick={() => {
                  onClose();
                  if (onLogout) onLogout();
                }}
              >
                <LogOut size={14} />
                <span>{labels.signOut}</span>
              </button>
            </form>
          )}

          {activeTab === 'preferences' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
              <div>
                <div style={{ fontSize: '0.82rem', fontWeight: 600, marginBottom: '0.45rem' }}>{labels.themeLabel}</div>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <button
                    type="button"
                    className={`secondary-btn ${theme === 'light' ? 'feedback-btn-active' : ''}`}
                    style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                    onClick={() => onThemeChange && onThemeChange('light')}
                  >
                    <Sun size={15} />
                    <span>{labels.light}</span>
                  </button>
                  <button
                    type="button"
                    className={`secondary-btn ${theme === 'dark' ? 'feedback-btn-active' : ''}`}
                    style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                    onClick={() => onThemeChange && onThemeChange('dark')}
                  >
                    <Moon size={15} />
                    <span>{labels.dark}</span>
                  </button>
                </div>
              </div>

              <div className="form-field">
                <label>{labels.language}</label>
                <select value={lang} onChange={(e) => onLangChange && onLangChange(e.target.value)}>
                  <option value="mr">मराठी (Marathi)</option>
                  <option value="hi">हिन्दी (Hindi)</option>
                  <option value="en">English</option>
                </select>
              </div>

              <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.86rem', cursor: 'pointer', padding: '0.45rem 0' }}>
                <span>{labels.largeTextLabel}</span>
                <input
                  type="checkbox"
                  checked={largeText}
                  onChange={(e) => onLargeTextChange && onLargeTextChange(e.target.checked)}
                />
              </label>
            </div>
          )}

          {activeTab === 'farm' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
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

              {authUser && (
                <>
                  <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '0.75rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.82rem', fontWeight: 600, marginBottom: '0.45rem' }}>
                      <Bell size={14} color="var(--accent-green)" />
                      <span>{labels.notifTitle}</span>
                    </div>
                    <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.83rem', padding: '0.25rem 0' }}>
                      <span>{labels.notifWeather}</span>
                      <input type="checkbox" checked={notifPrefs.weather_alerts_enabled} onChange={() => handleNotifToggle('weather_alerts_enabled')} />
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '0.83rem', padding: '0.25rem 0' }}>
                      <span>{labels.notifDisease}</span>
                      <input type="checkbox" checked={notifPrefs.disease_alerts_enabled} onChange={() => handleNotifToggle('disease_alerts_enabled')} />
                    </label>
                  </div>

                  <button
                    type="button"
                    className="secondary-btn"
                    style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                    onClick={handleExport}
                  >
                    <Download size={14} />
                    <span>{labels.exportBtn}</span>
                  </button>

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
                          <button type="button" onClick={() => setConfirmDelete(false)} className="secondary-btn" style={{ fontSize: '0.8rem' }}>
                            {labels.cancel}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {activeTab === 'help' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', fontWeight: 600, fontSize: '0.92rem' }}>
                <HelpCircle size={16} color="var(--accent-green)" />
                <span>{labels.helpTitle}</span>
              </div>
              {labels.helpItems.map((item, i) => (
                <p key={i} style={{ margin: 0, fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                  {item}
                </p>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
