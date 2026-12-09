import React, { useState } from 'react';
import { X, Sprout, MapPin, CheckCircle2, ArrowRight, ArrowLeft } from 'lucide-react';
import { authHeaders, getAuthToken } from '../utils/chatStorage';

const INDIA_STATES = [
  'Maharashtra', 'Karnataka', 'Madhya Pradesh', 'Punjab', 'Gujarat', 'Uttar Pradesh'
];

const FALLBACK_DISTRICTS = [
  { id: 'pune', name: 'Pune', state: 'Maharashtra' },
  { id: 'kolhapur', name: 'Kolhapur', state: 'Maharashtra' },
  { id: 'nashik', name: 'Nashik', state: 'Maharashtra' },
  { id: 'belagavi', name: 'Belagavi', state: 'Karnataka' },
  { id: 'indore', name: 'Indore', state: 'Madhya Pradesh' },
  { id: 'ludhiana', name: 'Ludhiana', state: 'Punjab' },
  { id: 'anand', name: 'Anand', state: 'Gujarat' },
  { id: 'lucknow', name: 'Lucknow', state: 'Uttar Pradesh' }
];

export default function OnboardingModal({
  isOpen,
  onClose,
  t,
  lang,
  onLangChange,
  memory,
  onSaveMemory,
  districtsList = []
}) {
  const [step, setStep] = useState(1);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    farmer_name: memory?.farmer_name || '',
    mobile: memory?.mobile || '',
    state: memory?.state || 'Maharashtra',
    village: memory?.village || '',
    taluka: memory?.taluka || '',
    district: memory?.district || 'pune',
    location_consent: Boolean(memory?.location_consent),
    farm_size_acres: memory?.farm_size_acres || '',
    soil_type: memory?.soil_type || 'Black Cotton',
    irrigation: memory?.irrigation || 'Drip',
    primary_crop: memory?.primary_crop && memory.primary_crop !== 'auto' ? memory.primary_crop : 'sugarcane',
    growth_stage: memory?.growth_stage || 'vegetative'
  });

  if (!isOpen) return null;

  const handleFinish = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updatedMemory = {
        ...memory,
        ...form,
        memory_consent: true,
        onboarding_completed: true
      };
      await onSaveMemory(updatedMemory);

      // If authenticated, also create a Farm + CropCycle record for the pilot
      if (getAuthToken() && form.district) {
        const farmRes = await fetch('/api/v1/farms', {
          method: 'POST',
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({
            name: form.village ? `${form.village} Farm` : `${form.district} Farm`,
            area: Number(form.farm_size_acres) > 0 ? Number(form.farm_size_acres) : 1.0,
            soil_type: form.soil_type || 'Black Cotton',
            irrigation: form.irrigation || 'Drip',
            village: form.village || null,
            taluka: form.taluka || null,
            district: form.district || null,
            state: form.state || 'Maharashtra',
            location_consent: Boolean(form.location_consent)
          })
        });
        if (farmRes.ok) {
          const farm = await farmRes.json();
          await fetch(`/api/v1/farms/${farm.id}/crops`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({
              crop: form.primary_crop || 'sugarcane',
              growth_stage: form.growth_stage || 'vegetative'
            })
          });
        }
      }
      onClose();
    } catch (err) {
      console.error('Onboarding save failed:', err);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '480px' }}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Sprout size={20} color="var(--accent-green)" />
            <h3>{t.onboardingTitle}</h3>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleFinish} className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
          <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', margin: 0 }}>
            {t.onboardingSubtitle}
          </p>

          {/* Step Indicator */}
          <div style={{ display: 'flex', gap: '0.4rem' }}>
            {[1, 2, 3].map((idx) => (
              <div
                key={idx}
                style={{
                  flex: 1,
                  height: '5px',
                  borderRadius: '999px',
                  background: step >= idx ? 'var(--accent-green)' : 'var(--border-subtle)'
                }}
              />
            ))}
          </div>

          {step === 1 && (
            <>
              <div>
                <label className="form-label">{t.language}</label>
                <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.25rem' }}>
                  {[
                    { code: 'mr', label: 'मराठी' },
                    { code: 'hi', label: 'हिन्दी' },
                    { code: 'en', label: 'English' }
                  ].map((l) => (
                    <button
                      key={l.code}
                      type="button"
                      onClick={() => onLangChange(l.code)}
                      className={`lang-pill ${lang === l.code ? 'active' : ''}`}
                      style={{ flex: 1, padding: '0.5rem' }}
                    >
                      {l.label}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className="form-label">{t.farmerName}</label>
                <input
                  type="text"
                  className="form-input"
                  value={form.farmer_name}
                  onChange={(e) => setForm({ ...form, farmer_name: e.target.value })}
                  placeholder={t.farmerNamePlaceholder}
                />
              </div>
              <div>
                <label className="form-label">{t.mobile}</label>
                <input
                  type="tel"
                  className="form-input"
                  value={form.mobile}
                  onChange={(e) => setForm({ ...form, mobile: e.target.value })}
                  placeholder="98XXXXXXXX"
                />
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
                <div>
                  <label className="form-label">{t.villageLabel}</label>
                  <input
                    type="text"
                    className="form-input"
                    value={form.village}
                    onChange={(e) => setForm({ ...form, village: e.target.value })}
                    placeholder={t.villagePlaceholder}
                  />
                </div>
                <div>
                  <label className="form-label">{t.talukaLabel}</label>
                  <input
                    type="text"
                    className="form-input"
                    value={form.taluka}
                    onChange={(e) => setForm({ ...form, taluka: e.target.value })}
                    placeholder={t.talukaPlaceholder}
                  />
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
                <div>
                  <label className="form-label">{t.stateLabel}</label>
                  <select
                    className="form-input"
                    value={form.state}
                    onChange={(e) => {
                      const nextState = e.target.value;
                      const pool = (districtsList.length > 0 ? districtsList : FALLBACK_DISTRICTS)
                        .filter((d) => (d.state || 'Maharashtra') === nextState);
                      setForm({ ...form, state: nextState, district: pool[0]?.id || form.district });
                    }}
                  >
                    {INDIA_STATES.map((st) => (
                      <option key={st} value={st}>{st}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="form-label">{t.district}</label>
                  <select
                    className="form-input"
                    value={form.district}
                    onChange={(e) => setForm({ ...form, district: e.target.value })}
                  >
                    {(districtsList.length > 0 ? districtsList : FALLBACK_DISTRICTS)
                      .filter((d) => (d.state || 'Maharashtra') === form.state)
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {(lang === 'mr' && d.name_mr) || (lang === 'hi' && d.name_hi) || d.name || d.id}
                        </option>
                      ))}
                  </select>
                </div>
              </div>
              <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', fontSize: '0.82rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={form.location_consent}
                  onChange={(e) => setForm({ ...form, location_consent: e.target.checked })}
                  style={{ marginTop: '0.2rem' }}
                />
                <span>
                  <MapPin size={13} style={{ display: 'inline', marginRight: '0.25rem' }} />
                  {t.locationConsentLabel}
                </span>
              </label>
            </>
          )}

          {step === 3 && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.6rem' }}>
                <div>
                  <label className="form-label">{t.primaryCrop}</label>
                  <select
                    className="form-input"
                    value={form.primary_crop}
                    onChange={(e) => setForm({ ...form, primary_crop: e.target.value })}
                  >
                    <option value="sugarcane">{t.crops.sugarcane}</option>
                    <option value="tomato">{t.crops.tomato}</option>
                    <option value="onion">{t.crops.onion}</option>
                    <option value="soybean">{t.crops.soybean}</option>
                  </select>
                </div>
                <div>
                  <label className="form-label">{t.growthStageLabel}</label>
                  <select
                    className="form-input"
                    value={form.growth_stage}
                    onChange={(e) => setForm({ ...form, growth_stage: e.target.value })}
                  >
                    <option value="germination">{t.stageGermination}</option>
                    <option value="vegetative">{t.stageVegetative}</option>
                    <option value="flowering">{t.stageFlowering}</option>
                    <option value="fruiting">{t.stageFruiting}</option>
                  </select>
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.5rem' }}>
                <div>
                  <label className="form-label">{t.farmSize}</label>
                  <input
                    type="number"
                    step="0.25"
                    min="0.1"
                    className="form-input"
                    value={form.farm_size_acres}
                    onChange={(e) => setForm({ ...form, farm_size_acres: e.target.value })}
                    placeholder="2.5"
                  />
                </div>
                <div>
                  <label className="form-label">{t.soilType}</label>
                  <select
                    className="form-input"
                    value={form.soil_type}
                    onChange={(e) => setForm({ ...form, soil_type: e.target.value })}
                  >
                    {Object.entries(t.soilTypes || {}).map(([k, v]) => (
                      <option key={k} value={k}>{v}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="form-label">{t.irrigationType}</label>
                  <select
                    className="form-input"
                    value={form.irrigation}
                    onChange={(e) => setForm({ ...form, irrigation: e.target.value })}
                  >
                    {Object.entries(t.irrigationTypes || {}).map(([k, v]) => (
                      <option key={k} value={k}>{v}</option>
                    ))}
                  </select>
                </div>
              </div>
            </>
          )}

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.5rem' }}>
            {step > 1 ? (
              <button type="button" className="btn-secondary" onClick={() => setStep(step - 1)}>
                <ArrowLeft size={14} /> {t.backStep}
              </button>
            ) : (
              <button type="button" className="btn-secondary" onClick={onClose}>
                {t.skipForNow}
              </button>
            )}

            {step < 3 ? (
              <button type="button" className="btn-primary" onClick={() => setStep(step + 1)}>
                {t.nextStep} <ArrowRight size={14} />
              </button>
            ) : (
              <button type="submit" className="btn-primary" disabled={saving}>
                <CheckCircle2 size={14} /> {t.finishOnboarding}
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
