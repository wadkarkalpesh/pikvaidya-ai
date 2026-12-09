import React, { useState, useEffect } from 'react';
import { X, UserCheck, Send, CheckCircle2, Info } from 'lucide-react';
import { authHeaders, getAuthToken } from '../utils/chatStorage';

export default function KvkModal({
  isOpen,
  onClose,
  diagResult,
  district,
  memory,
  lang,
  t
}) {
  const [farmerName, setFarmerName] = useState(memory?.farmer_name || '');
  const [mobileNumber, setMobileNumber] = useState(memory?.mobile || '');
  const [remarks, setRemarks] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (isOpen) {
      setFarmerName(memory?.farmer_name || '');
      setMobileNumber(memory?.mobile || '');
      setRemarks('');
      setSubmitted(false);
      setErrorMsg('');
    }
  }, [isOpen, memory]);

  if (!isOpen || !diagResult) return null;

  const cropKey = (diagResult.crop || 'sugarcane').toLowerCase();
  const cropName = t[cropKey] || cropKey;
  const diseaseName =
    (lang === 'mr' && diagResult.disease_name_mr) ||
    (lang === 'hi' && diagResult.disease_name_hi) ||
    diagResult.disease_name_en ||
    diagResult.predicted_class ||
    '';
  const hasAuthAndDiagId = Boolean(getAuthToken() && diagResult.diagnosis_id);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!hasAuthAndDiagId) {
      setErrorMsg(t.signInToSubmitReview || t.kvkGuestNotice);
      return;
    }
    setSubmitting(true);
    setErrorMsg('');

    try {
      const res = await fetch('/api/v1/experts/request-review', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          diagnosis_id: Number(diagResult.diagnosis_id),
          farmer_notes: [
            farmerName ? `Farmer: ${farmerName}` : '',
            mobileNumber ? `Mobile: ${mobileNumber}` : '',
            district ? `District: ${district}` : '',
            remarks.trim()
          ]
            .filter(Boolean)
            .join(' | ')
        })
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || t.errorGeneric);
      }
      setSubmitted(true);
      setTimeout(() => {
        setSubmitted(false);
        onClose();
      }, 2000);
    } catch (err) {
      setErrorMsg(err.message || t.errorGeneric);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <UserCheck size={20} color="var(--accent-terracotta)" />
            <h3>{t.kvkTitle}</h3>
          </div>
          <button type="button" className="modal-close-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body">
          {submitted ? (
            <div style={{ textAlign: 'center', padding: '2rem 1rem' }}>
              <CheckCircle2 size={46} color="var(--accent-green)" style={{ margin: '0 auto 0.75rem auto' }} />
              <h4 style={{ fontSize: '1.05rem', color: 'var(--text-primary)', marginBottom: '0.35rem' }}>
                {t.kvkSuccessTitle}
              </h4>
              <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                {t.kvkSuccessBody}
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="memory-form">
              <div className="kvk-summary-pill">
                <div>
                  <strong>{t.cropLabel}:</strong> {cropName}
                </div>
                <div>
                  <strong>{t.conditionLabel}:</strong> {diseaseName}
                </div>
                <div>
                  <strong>{t.districtLabel}:</strong> {(district || 'pune').toUpperCase()}
                </div>
              </div>

              {!hasAuthAndDiagId && (
                <div className="kvk-guest-notice">
                  <Info size={15} />
                  <span>{t.kvkGuestNotice}</span>
                </div>
              )}

              <div className="memory-grid-2">
                <div className="memory-field">
                  <label>{t.farmerNameLabel}</label>
                  <input
                    type="text"
                    required
                    value={farmerName}
                    onChange={(e) => setFarmerName(e.target.value)}
                    placeholder="Ramesh Patil"
                  />
                </div>

                <div className="memory-field">
                  <label>{t.mobileLabel}</label>
                  <input
                    type="tel"
                    required
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="98220XXXXX"
                  />
                </div>
              </div>

              <div className="memory-field">
                <label>{t.kvkSymptomsLabel}</label>
                <textarea
                  rows={3}
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder={t.kvkSymptomsPlaceholder}
                />
              </div>

              {errorMsg && <div className="kvk-error-text">{errorMsg}</div>}

              <button type="submit" className="memory-save-btn" disabled={submitting}>
                <Send size={15} />
                <span>{t.kvkSubmitBtn}</span>
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
