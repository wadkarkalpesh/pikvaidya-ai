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
  lang,
  t,
  districtsList
}) {
  const [form, setForm] = useState(memory || DEFAULT_MEMORY);
  const [savedBanner, setSavedBanner] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [clearedNotice, setClearedNotice] = useState(false);

  useEffect(() => {
    if (isOpen && memory) {
      setForm(memory);
      setSavedBanner(false);
      setClearedNotice(false);
    }
  }, [isOpen, memory]);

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
          {savedBanner ? (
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
