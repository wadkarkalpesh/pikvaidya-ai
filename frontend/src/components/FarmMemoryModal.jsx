import React, { useState, useEffect } from 'react';
import { X, Sprout, CheckCircle2, Trash2 } from 'lucide-react';
import {
  DEFAULT_MEMORY,
  authHeaders,
  clearFarmerMemory,
  getClientKey
} from '../utils/chatStorage';

export default function FarmMemoryModal({
  isOpen,
  onClose,
  memory,
  onSaveMemory,
  onClearMemory,
  authUser = null,
  activeFarmId = null,
  onSelectActiveFarm = null,
  lang,
  t,
  districtsList
}) {
  const [form, setForm] = useState(memory || DEFAULT_MEMORY);
  const [savedBanner, setSavedBanner] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [clearedNotice, setClearedNotice] = useState(false);
  const [tab, setTab] = useState('profile'); // 'profile' | 'farms'
  const [farms, setFarms] = useState([]);
  const [cropsByFarm, setCropsByFarm] = useState({});
  const [newFarm, setNewFarm] = useState({ name: '', area: '2', soil_type: 'Black Cotton', irrigation: 'Drip' });
  const [newCrop, setNewCrop] = useState({ crop: 'sugarcane', variety: '', sowing_date: '', expected_harvest_date: '', growth_stage: 'vegetative' });

  const loadFarms = async () => {
    if (!authUser) return;
    try {
      const res = await fetch('/api/v1/farms', { headers: authHeaders() });
      if (res.ok) {
        const list = await res.json();
        setFarms(Array.isArray(list) ? list : []);
        for (const f of list) {
          const cRes = await fetch(`/api/v1/farms/${f.id}/crops`, { headers: authHeaders() });
          if (cRes.ok) {
            const cList = await cRes.json();
            setCropsByFarm((prev) => ({ ...prev, [f.id]: Array.isArray(cList) ? cList : [] }));
          }
        }
      }
    } catch (_e) {}
  };

  useEffect(() => {
    if (isOpen && memory) {
      setForm(memory);
      setSavedBanner(false);
      setClearedNotice(false);
      setTab('profile');
      if (authUser) loadFarms();
    }
  }, [isOpen, memory, authUser]);

  const handleAddFarm = async (e) => {
    e.preventDefault();
    if (!newFarm.name.trim()) return;
    const res = await fetch('/api/v1/farms', {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        name: newFarm.name.trim(),
        area: parseFloat(newFarm.area) || 1,
        soil_type: newFarm.soil_type,
        irrigation: newFarm.irrigation
      })
    });
    if (res.ok) {
      const created = await res.json();
      setNewFarm({ name: '', area: '2', soil_type: 'Black Cotton', irrigation: 'Drip' });
      if (onSelectActiveFarm && !activeFarmId) onSelectActiveFarm(created.id);
      loadFarms();
    }
  };

  const handleAddCrop = async (farmId) => {
    const res = await fetch(`/api/v1/farms/${farmId}/crops`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        crop: newCrop.crop,
        variety: newCrop.variety || null,
        sowing_date: newCrop.sowing_date || null,
        expected_harvest_date: newCrop.expected_harvest_date || null,
        growth_stage: newCrop.growth_stage || null
      })
    });
    if (res.ok) {
      setNewCrop({ crop: 'sugarcane', variety: '', sowing_date: '', expected_harvest_date: '', growth_stage: 'vegetative' });
      loadFarms();
    }
  };

  if (!isOpen) return null;

  const getDistrictDisplay = (d) => {
    if (lang === 'mr') return d.name_mr || d.name;
    if (lang === 'hi') return d.name_hi || d.name_mr || d.name;
    return d.name;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setClearedNotice(false);
    await onSaveMemory(form);
    setSavedBanner(true);
    setTimeout(() => {
      setSavedBanner(false);
      onClose();
    }, 900);
  };

  const handleClearMemory = async () => {
    if (isClearing) return;
    setIsClearing(true);
    setClearedNotice(false);
    try {
      if (typeof navigator === 'undefined' || navigator.onLine) {
        const clientKey = getClientKey();
        await fetch(
          `/api/v1/assistant/memory?client_key=${encodeURIComponent(clientKey)}`,
          {
            method: 'DELETE',
            headers: authHeaders()
          }
        );
      }
    } catch (_e) {
      // Graceful fallback: clear local memory even if backend request fails
    } finally {
      const resetMemory = clearFarmerMemory();
      setForm(resetMemory);
      if (onClearMemory) {
        onClearMemory(resetMemory);
      }
      setClearedNotice(true);
      setIsClearing(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Sprout size={20} color="var(--accent-green)" />
            <div>
              <h3>{t.farmMemoryTitle}</h3>
              <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.1rem' }}>
                {t.farmMemorySubtitle}
              </p>
            </div>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          {authUser && (
            <div style={{ display: 'flex', gap: '0.4rem', marginBottom: '0.85rem' }}>
              <button type="button" className={`topbar-btn ${tab === 'profile' ? 'active' : ''}`} onClick={() => setTab('profile')}>
                {t.farmMemoryTitle}
              </button>
              <button type="button" className={`topbar-btn ${tab === 'farms' ? 'active' : ''}`} onClick={() => setTab('farms')}>
                {t.myFarmsTab} ({farms.length})
              </button>
            </div>
          )}
          {tab === 'farms' && authUser ? (
            <div className="memory-form" style={{ gap: '0.8rem' }}>
              <form onSubmit={handleAddFarm} style={{ display: 'grid', gridTemplateColumns: '1fr 70px auto', gap: '0.4rem', alignItems: 'end' }}>
                <div className="memory-field">
                  <label>{t.addFarm}</label>
                  <input type="text" required placeholder="Plot Name (e.g. North Plot)" value={newFarm.name} onChange={(e) => setNewFarm({ ...newFarm, name: e.target.value })} />
                </div>
                <div className="memory-field">
                  <label>Acres</label>
                  <input type="number" step="0.1" min="0.1" value={newFarm.area} onChange={(e) => setNewFarm({ ...newFarm, area: e.target.value })} />
                </div>
                <button type="submit" className="memory-save-btn" style={{ padding: '0.48rem 0.75rem' }}>+</button>
              </form>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem', maxHeight: '290px', overflowY: 'auto' }}>
                {farms.map((f) => (
                  <div key={f.id} style={{ padding: '0.65rem', borderRadius: '10px', border: `1px solid ${activeFarmId === f.id ? 'var(--accent-green)' : 'var(--border-subtle)'}`, background: 'var(--bg-secondary)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong style={{ fontSize: '0.86rem' }}>{f.name} · {f.area} ac</strong>
                      {onSelectActiveFarm && (
                        <button type="button" className="topbar-btn" onClick={() => onSelectActiveFarm(f.id)}>
                          {activeFarmId === f.id ? 'Active' : 'Use in Chat'}
                        </button>
                      )}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>
                      {(cropsByFarm[f.id] || []).map((c) => `${c.crop}${c.variety ? ` (${c.variety})` : ''}${c.expected_harvest_date ? ` · Harvest: ${c.expected_harvest_date}` : ''}`).join(' | ') || 'No crops added yet'}
                    </div>
                    <div style={{ display: 'flex', gap: '0.35rem', marginTop: '0.45rem', flexWrap: 'wrap' }}>
                      <select value={newCrop.crop} onChange={(e) => setNewCrop({ ...newCrop, crop: e.target.value })} style={{ fontSize: '0.75rem', padding: '0.25rem' }}>
                        <option value="sugarcane">{t.sugarcane}</option>
                        <option value="tomato">{t.tomato}</option>
                        <option value="onion">{t.onion}</option>
                        <option value="soybean">{t.soybean}</option>
                      </select>
                      <select value={newCrop.growth_stage} onChange={(e) => setNewCrop({ ...newCrop, growth_stage: e.target.value })} style={{ fontSize: '0.75rem', padding: '0.25rem' }}>
                        <option value="germination">{t.stageGermination}</option>
                        <option value="vegetative">{t.stageVegetative}</option>
                        <option value="flowering">{t.stageFlowering}</option>
                        <option value="fruiting">{t.stageFruiting}</option>
                      </select>
                      <input type="date" title={t.sowingDateLabel} value={newCrop.sowing_date} onChange={(e) => setNewCrop({ ...newCrop, sowing_date: e.target.value })} style={{ fontSize: '0.75rem', padding: '0.2rem' }} />
                      <input type="date" title="Expected Harvest" value={newCrop.expected_harvest_date} onChange={(e) => setNewCrop({ ...newCrop, expected_harvest_date: e.target.value })} style={{ fontSize: '0.75rem', padding: '0.2rem' }} />
                      <button type="button" className="topbar-btn" onClick={() => handleAddCrop(f.id)}>{t.addCrop}</button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : savedBanner ? (
            <div style={{ textAlign: 'center', padding: '1.75rem 1rem', color: 'var(--accent-green)' }}>
              <CheckCircle2 size={40} style={{ margin: '0 auto 0.5rem auto' }} />
              <h4>{t.memorySaved}</h4>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="memory-form">
              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.farmerNameLabel}</label>
                  <input
                    type="text"
                    value={form.farmer_name || ''}
                    onChange={(e) => setForm({ ...form, farmer_name: e.target.value })}
                    placeholder="e.g. Ramesh Patil"
                  />
                </div>
                <div className="memory-field">
                  <label>{t.mobileLabel}</label>
                  <input
                    type="tel"
                    value={form.mobile || ''}
                    onChange={(e) => setForm({ ...form, mobile: e.target.value })}
                    placeholder="98220XXXXX"
                  />
                </div>
              </div>

              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.villageLabel}</label>
                  <input
                    type="text"
                    value={form.village || ''}
                    onChange={(e) => setForm({ ...form, village: e.target.value })}
                    placeholder={t.villagePlaceholder}
                  />
                </div>
                <div className="memory-field">
                  <label>{t.talukaLabel}</label>
                  <input
                    type="text"
                    value={form.taluka || ''}
                    onChange={(e) => setForm({ ...form, taluka: e.target.value })}
                    placeholder={t.talukaPlaceholder}
                  />
                </div>
              </div>

              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.districtLabel}</label>
                  <select
                    value={form.district || 'pune'}
                    onChange={(e) => setForm({ ...form, district: e.target.value })}
                  >
                    {districtsList.map((d) => (
                      <option key={d.id} value={d.id}>
                        {getDistrictDisplay(d)}
                      </option>
                    ))}
                    {districtsList.length === 0 && (
                      <>
                        <option value="pune">Pune</option>
                        <option value="kolhapur">Kolhapur</option>
                        <option value="nashik">Nashik</option>
                        <option value="sangli">Sangli</option>
                      </>
                    )}
                  </select>
                </div>

                <div className="memory-field">
                  <label>{t.primaryCropLabel}</label>
                  <select
                    value={form.primary_crop || 'auto'}
                    onChange={(e) => setForm({ ...form, primary_crop: e.target.value })}
                  >
                    <option value="auto">{t.autoDetect}</option>
                    <option value="sugarcane">{t.sugarcane}</option>
                    <option value="tomato">{t.tomato}</option>
                    <option value="onion">{t.onion}</option>
                    <option value="soybean">{t.soybean}</option>
                  </select>
                </div>
              </div>

              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.varietyLabel}</label>
                  <input
                    type="text"
                    value={form.crop_variety || ''}
                    onChange={(e) => setForm({ ...form, crop_variety: e.target.value })}
                    placeholder="Co 86032 / Bhima Super"
                  />
                </div>
                <div className="memory-field">
                  <label>{t.sowingDateLabel}</label>
                  <input
                    type="date"
                    value={form.sowing_date || ''}
                    onChange={(e) => setForm({ ...form, sowing_date: e.target.value })}
                  />
                </div>
              </div>

              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.farmSizeLabel}</label>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    value={form.farm_size_acres || ''}
                    onChange={(e) => setForm({ ...form, farm_size_acres: e.target.value })}
                    placeholder="2.5"
                  />
                </div>
                <div className="memory-field">
                  <label>{t.soilTypeLabel}</label>
                  <select
                    value={form.soil_type || 'Black Cotton'}
                    onChange={(e) => setForm({ ...form, soil_type: e.target.value })}
                  >
                    {Object.entries(t.soilTypes).map(([val, label]) => (
                      <option key={val} value={val}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="memory-field">
                  <label>{t.irrigationLabel}</label>
                  <select
                    value={form.irrigation || 'Drip'}
                    onChange={(e) => setForm({ ...form, irrigation: e.target.value })}
                  >
                    {Object.entries(t.irrigationTypes).map(([val, label]) => (
                      <option key={val} value={val}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="memory-consent-box">
                <label className="memory-checkbox">
                  <input
                    type="checkbox"
                    checked={Boolean(form.memory_consent)}
                    onChange={(e) => setForm({ ...form, memory_consent: e.target.checked })}
                  />
                  <span>{t.memoryConsentLabel}</span>
                </label>

                <label className="memory-checkbox">
                  <input
                    type="checkbox"
                    checked={Boolean(form.location_consent)}
                    onChange={(e) => setForm({ ...form, location_consent: e.target.checked })}
                  />
                  <span>{t.locationConsentLabel}</span>
                </label>
              </div>

              {clearedNotice && (
                <p className="memory-cleared-notice" role="status">
                  {t.memoryCleared}
                </p>
              )}

              <div className="memory-actions-row">
                <button
                  type="button"
                  className="memory-clear-btn"
                  onClick={handleClearMemory}
                  disabled={isClearing}
                >
                  <Trash2 size={15} />
                  <span>{isClearing ? t.clearingMemory : t.clearMemoryBtn}</span>
                </button>

                <button type="submit" className="memory-save-btn" disabled={isClearing}>
                  {t.saveMemoryBtn}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
