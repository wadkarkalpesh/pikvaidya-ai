import React, { useState } from 'react';
import {
  Eye,
  EyeOff,
  UserCheck,
  ThumbsUp,
  ThumbsDown,
  BookOpen,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  TrendingUp,
  IndianRupee,
  CloudRain
} from 'lucide-react';
import { normalizeAssetUrl, authHeaders, getAuthToken } from '../utils/chatStorage';

export function InlineDiagnosisCard({
  diag,
  originalImagePreview,
  sessionId,
  lang,
  t,
  onAskKvk
}) {
  const [showSpots, setShowSpots] = useState(false);
  const [heatmapError, setHeatmapError] = useState(false);
  const [feedbackState, setFeedbackState] = useState(null); // 'up' | 'down' | null
  const [submittingFeedback, setSubmittingFeedback] = useState(false);

  if (!diag || diag.error) return null;

  const cropKey = (diag.crop || 'sugarcane').toLowerCase();
  const cropName = t[cropKey] || cropKey;
  const diseaseName =
    (lang === 'mr' && diag.disease_name_mr) ||
    (lang === 'hi' && diag.disease_name_hi) ||
    diag.disease_name_en ||
    diag.predicted_class ||
    '';

  const confidence = typeof diag.confidence === 'number' ? diag.confidence : null;
  const isHealthy = Boolean(diag.is_healthy || diseaseName.toLowerCase().includes('healthy'));
  const isLowConfidence = confidence !== null && confidence < 0.75 && !isHealthy;
  const statusPillLabel = isHealthy
    ? (lang === 'mr' ? 'निरोगी' : lang === 'hi' ? 'स्वस्थ' : 'Healthy')
    : isLowConfidence
      ? (lang === 'mr' ? 'अंदाज (खात्री नाही)' : lang === 'hi' ? 'संभावित (पुष्टि नहीं)' : 'Possible match')
      : (lang === 'mr' ? 'लक्षणांशी जुळते' : lang === 'hi' ? 'लक्षण से मिलता है' : 'Likely match');

  const heatmapUrl = normalizeAssetUrl(diag.heatmap_url || diag.heatmap_path);
  const origUrl = normalizeAssetUrl(originalImagePreview || diag.original_image_url);

  const handleFeedback = async (isPositive) => {
    if (submittingFeedback || feedbackState) return;
    const token = getAuthToken();
    if (!token) {
      setFeedbackState('signin_required');
      return;
    }
    setSubmittingFeedback(true);
    const chosen = isPositive ? 'up' : 'down';

    try {
      const res = await fetch('/api/v1/experts/feedback', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          diagnosis_id: diag.diagnosis_id || null,
          session_id: sessionId || null,
          crop_name: cropKey,
          rating: isPositive ? 5 : 2,
          treatment_outcome: isPositive ? 'IMPROVED' : 'NO_CHANGE',
          feedback_text: isPositive ? 'Farmer marked helpful in chat' : 'Farmer requested better clarity'
        })
      });
      if (!res.ok) {
        setFeedbackState(null);
      } else {
        setFeedbackState(chosen);
      }
    } catch (_e) {
      setFeedbackState(null);
    } finally {
      setSubmittingFeedback(false);
    }
  };

  return (
    <div className="inline-card inline-diagnosis-card">
      <div className="inline-card-header">
        <div className="inline-diag-title-group">
          <span className={`inline-status-dot ${isHealthy ? 'healthy' : 'alert'}`}>
            {isHealthy ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
          </span>
          <div>
            <div className="inline-card-eyebrow">
              {t.diagnosisSummaryTitle} · {cropName}
            </div>
            <div className="inline-diag-name">
              {isHealthy ? `${diseaseName} (${t.healthyLeaf})` : diseaseName}
            </div>
          </div>
        </div>
        <span className="inline-match-badge">
          {statusPillLabel}
        </span>
      </div>

      {/* Uncertainty Note for lower confidence */}
      {isLowConfidence && (
        <div className="inline-uncertainty-note">
          <AlertTriangle size={14} />
          <span>{t.lowConfidenceNote}</span>
        </div>
      )}

      {/* Leaf Photo Preview + Visual Confidence Meter */}
      {(origUrl || confidence !== null) && (
        <div className="inline-leaf-preview-strip">
          {origUrl && (
            <img src={origUrl} alt={t.originalPhoto} className="inline-leaf-thumb" />
          )}
          {confidence !== null && (
            <div className="inline-conf-wrap">
              <div className="inline-conf-label-row">
                <span>{t.matchLabel || 'Confidence'}</span>
                <span>{Math.round(confidence * 100)}%</span>
              </div>
              <div className="inline-conf-meter" role="progressbar" aria-valuenow={Math.round(confidence * 100)} aria-valuemin={0} aria-valuemax={100}>
                <div
                  className={`inline-conf-fill ${isLowConfidence ? 'uncertain' : ''}`}
                  style={{ width: `${Math.max(5, Math.min(100, Math.round(confidence * 100)))}%` }}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* Expandable Original vs. Highlighted Spots */}
      {heatmapUrl && !heatmapError && (
        <div className="inline-xai-section">
          <button
            type="button"
            className="inline-action-pill"
            onClick={() => setShowSpots((prev) => !prev)}
          >
            {showSpots ? <EyeOff size={14} /> : <Eye size={14} />}
            <span>{showSpots ? t.hideHighlightedSpots : t.viewHighlightedSpots}</span>
          </button>

          {showSpots && (
            <>
              <div className="inline-xai-grid">
                {origUrl && (
                  <div className="inline-xai-frame">
                    <span>{t.originalPhoto}</span>
                    <img src={origUrl} alt={t.originalPhoto} />
                  </div>
                )}
                <div className="inline-xai-frame">
                  <span>{t.highlightedSpots}</span>
                  <img
                    src={heatmapUrl}
                    alt={t.highlightedSpots}
                    onError={() => setHeatmapError(true)}
                  />
                </div>
              </div>
              <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.35rem' }}>
                {t.gradcamTrustNote}
              </div>
            </>
          )}
        </div>
      )}

      {/* Inline Actions: Ask KVK / Expert + Helpfulness Feedback */}
      <div className="inline-diag-footer">
        <button
          type="button"
          className="inline-kvk-btn"
          onClick={() => onAskKvk(diag)}
        >
          <UserCheck size={14} />
          <span>{t.askKvkExpert}</span>
        </button>

        <div className="inline-feedback-group">
          {feedbackState ? (
            <span className="inline-feedback-thanks">
              {feedbackState === 'signin_required' ? t.signInToSubmitFeedback : t.feedbackThanks}
            </span>
          ) : (
            <>
              <button
                type="button"
                className="inline-feedback-btn"
                onClick={() => handleFeedback(true)}
                disabled={submittingFeedback}
                title={t.helpful}
                aria-label={t.helpful}
              >
                <ThumbsUp size={13} />
                <span>{t.helpful}</span>
              </button>
              <button
                type="button"
                className="inline-feedback-btn"
                onClick={() => handleFeedback(false)}
                disabled={submittingFeedback}
                title={t.notHelpful}
                aria-label={t.notHelpful}
              >
                <ThumbsDown size={13} />
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export function InlineCitations({ sources, t }) {
  const [expandedIdx, setExpandedIdx] = useState(null);

  if (!Array.isArray(sources) || sources.length === 0) return null;

  const activeSource = expandedIdx !== null ? sources[expandedIdx] : null;

  return (
    <div className="inline-citations-wrap">
      <div className="citations-row">
        {sources.map((src, idx) => {
          const label = src.organization || src.source_name || src.title || 'ICAR';
          const isOpen = expandedIdx === idx;
          return (
            <button
              key={idx}
              type="button"
              className={`citation-chip interactive ${isOpen ? 'active' : ''}`}
              onClick={() => setExpandedIdx(isOpen ? null : idx)}
              title={src.title || label}
            >
              <BookOpen size={12} />
              <span>{label}</span>
              {isOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
            </button>
          );
        })}
      </div>

      {activeSource && (
        <div className="citation-excerpt-card">
          <div className="citation-excerpt-title">
            {activeSource.title || activeSource.source_name || activeSource.organization || t.sourcesTitle}
            {activeSource.section ? ` · ${activeSource.section}` : ''}
          </div>
          <p className="citation-excerpt-body">
            {activeSource.excerpt || activeSource.snippet || activeSource.summary || t.sourceExcerptEmpty}
          </p>
          {activeSource.url && (
            <a
              href={activeSource.url}
              target="_blank"
              rel="noopener noreferrer"
              style={{ fontSize: '0.76rem', color: 'var(--accent-green)', fontWeight: 600, display: 'inline-block', marginTop: '0.35rem' }}
            >
              {activeSource.url} ↗
            </a>
          )}
        </div>
      )}
    </div>
  );
}

export function InlineSoilCard({ soil, t }) {
  if (!soil) return null;

  const parameters = Array.isArray(soil.parameters)
    ? soil.parameters
    : Object.entries(soil.nutrients || soil.values || {}).map(([name, info]) => {
        if (info && typeof info === 'object') {
          return { name, value: info.value ?? null, unit: info.unit || '', status: info.status || '' };
        }
        return { name, value: info, unit: '', status: '' };
      });

  const measured = parameters.filter((p) => p.value !== null && p.value !== undefined && p.value !== '');
  const unmeasured = Array.isArray(soil.unmeasured)
    ? soil.unmeasured
    : parameters.filter((p) => p.value === null || p.value === undefined || p.value === '').map((p) => p.name);

  if (measured.length === 0 && unmeasured.length === 0 && !soil.summary) return null;

  return (
    <div className="inline-card inline-structured-card">
      <div className="inline-structured-header">
        <FlaskConical size={15} />
        <span>{t.soilCardTitle}</span>
      </div>

      {measured.length > 0 && (
        <div className="inline-table-wrap">
          <table className="inline-compact-table">
            <thead>
              <tr>
                <th>{t.parameterCol}</th>
                <th>{t.valueCol}</th>
                <th>{t.statusCol}</th>
              </tr>
            </thead>
            <tbody>
              {measured.map((row, idx) => (
                <tr key={idx}>
                  <td>{row.name}</td>
                  <td>
                    {row.value}
                    {row.unit ? ` ${row.unit}` : ''}
                  </td>
                  <td>{row.status || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {unmeasured.length > 0 && (
        <div className="inline-unmeasured-note">
          <strong>{t.unmeasuredNutrients}:</strong> {unmeasured.join(', ')} ({t.notMeasured})
        </div>
      )}

      {soil.summary && <p className="inline-card-footnote">{soil.summary}</p>}
    </div>
  );
}

export function InlineYieldCard({ yieldData, t }) {
  if (!yieldData) return null;

  const rangeText =
    yieldData.range_text ||
    (yieldData.min_yield !== undefined && yieldData.max_yield !== undefined
      ? `${yieldData.min_yield} – ${yieldData.max_yield} ${yieldData.unit || 't/acre'}`
      : yieldData.expected_yield
        ? `${yieldData.expected_yield} ${yieldData.unit || 't/acre'}`
        : null);

  const assumptions = Array.isArray(yieldData.assumptions) ? yieldData.assumptions : [];

  if (!rangeText && assumptions.length === 0) return null;

  return (
    <div className="inline-card inline-structured-card">
      <div className="inline-structured-header">
        <TrendingUp size={15} />
        <span>{t.yieldCardTitle}</span>
      </div>

      {rangeText && (
        <div className="inline-highlight-metric">
          <span>{t.expectedRange}:</span>
          <strong>{rangeText}</strong>
        </div>
      )}

      {assumptions.length > 0 && (
        <div className="inline-assumptions">
          <div className="inline-sublabel">{t.assumptionsTitle}</div>
          <ul>
            {assumptions.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function InlineEconomicsCard({ economics, t }) {
  if (!economics) return null;

  const scenarios = Array.isArray(economics.scenarios) ? economics.scenarios : [];
  const breakEven = economics.break_even_text || economics.break_even;

  if (scenarios.length === 0 && !breakEven && !economics.total_cost) return null;

  return (
    <div className="inline-card inline-structured-card">
      <div className="inline-structured-header">
        <IndianRupee size={15} />
        <span>{t.economicsCardTitle}</span>
      </div>

      {breakEven && (
        <div className="inline-highlight-metric">
          <span>{t.breakEvenLabel}:</span>
          <strong>{breakEven}</strong>
        </div>
      )}

      {scenarios.length > 0 && (
        <div className="inline-table-wrap">
          <table className="inline-compact-table">
            <thead>
              <tr>
                <th>{t.scenarioCol}</th>
                <th>{t.costCol}</th>
                <th>{t.returnCol}</th>
                <th>{t.profitCol}</th>
              </tr>
            </thead>
            <tbody>
              {scenarios.map((sc, idx) => (
                <tr key={idx}>
                  <td>{sc.label || sc.name || `Case ${idx + 1}`}</td>
                  <td>{sc.cost ?? '—'}</td>
                  <td>{sc.revenue ?? sc.return ?? '—'}</td>
                  <td className="profit-cell">{sc.profit ?? sc.net_profit ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function InlineWeatherCard({ weather, t, lang }) {
  if (!weather) return null;
  const riskTier = String(weather.overall_risk_tier || weather.risk_level || 'LOW').toUpperCase();
  const riskLabelMap = {
    en: { LOW: 'Low risk', MODERATE: 'Medium risk', HIGH: 'High risk', CRITICAL: 'Very high risk' },
    mr: { LOW: 'कमी धोका', MODERATE: 'मध्यम धोका', HIGH: 'जास्त धोका', CRITICAL: 'अति धोका' },
    hi: { LOW: 'कम खतरा', MODERATE: 'मध्यम खतरा', HIGH: 'ज्यादा खतरा', CRITICAL: 'बहुत ज्यादा खतरा' },
  };
  const riskLabel = (riskLabelMap[lang] || riskLabelMap.en)[riskTier] || riskTier;
  const sprayTitle = lang === 'mr' ? 'फवारणीसाठी वेळ:' : lang === 'hi' ? 'छिड़काव का समय:' : 'Spray timing:';
  const spraySafeTxt = lang === 'mr' ? 'योग्य' : lang === 'hi' ? 'सुरक्षित' : 'Safe';
  const sprayHoldTxt = lang === 'mr' ? 'थांबा' : lang === 'hi' ? 'अभी रुकें' : 'Wait';
  const topRisks = Array.isArray(weather.disease_conduciveness)
    ? weather.disease_conduciveness.filter((d) => String(d.pathogen_type || '') !== 'none').slice(0, 3)
    : [];
  const spray = weather.spray_window || null;
  const summary =
    (weather.stress_indices?.stress_summary &&
      (weather.stress_indices.stress_summary[lang] || weather.stress_indices.stress_summary.en)) ||
    weather.advisory_summary ||
    '';

  return (
    <div className="inline-card inline-weather-card">
      <div className="inline-card-header">
        <div className="inline-diag-title-group">
          <CloudRain size={16} color="var(--accent-green)" />
          <span className="inline-diag-title">{t.weatherRiskTitle}</span>
        </div>
        <span className={`inline-conf-pill ${riskTier === 'HIGH' || riskTier === 'CRITICAL' ? 'warn' : 'ok'}`}>
          {riskLabel}
        </span>
      </div>
      {summary && <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', margin: '0.35rem 0' }}>{summary}</p>}
      {spray && (
        <div style={{ fontSize: '0.8rem', color: 'var(--text-primary)', marginBottom: '0.35rem' }}>
          <strong>{sprayTitle}</strong> {spray.is_safe ? spraySafeTxt : sprayHoldTxt} {spray.reason ? `— ${spray.reason}` : ''}
        </div>
      )}
      {topRisks.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', marginTop: '0.25rem' }}>
          {topRisks.map((r, i) => (
            <span key={i} className="inline-conf-pill" style={{ fontSize: '0.75rem' }}>
              {(lang === 'mr' && r.disease_name_mr) || (lang === 'hi' && r.disease_name_hi) || r.disease_name_en || r.disease_id}: {(riskLabelMap[lang] || riskLabelMap.en)[String(r.risk_tier || '').toUpperCase()] || r.risk_tier}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function InlineSurveillanceCard({ surveillance, t }) {
  if (!surveillance) return null;
  const alerts = Array.isArray(surveillance.active_alerts) ? surveillance.active_alerts : [];
  return (
    <div className="inline-card inline-surveillance-card">
      <div className="inline-card-header">
        <div className="inline-diag-title-group">
          <AlertTriangle size={16} color={alerts.length > 0 ? 'var(--accent-terracotta)' : 'var(--accent-green)'} />
          <span className="inline-diag-title">{t.surveillanceTitle} ({surveillance.district})</span>
        </div>
        <span className={`inline-conf-pill ${alerts.length > 0 ? 'warn' : 'ok'}`}>
          {t.confirmedLabel}: {surveillance.confirmed_cases ?? 0} | {t.suspectedLabel}: {surveillance.suspected_cases ?? 0}
        </span>
      </div>
      {alerts.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.3rem', marginTop: '0.35rem' }}>
          <strong style={{ fontSize: '0.8rem' }}>{t.activeAlertsLabel}:</strong>
          {alerts.slice(0, 3).map((al) => (
            <div key={al.id} style={{ fontSize: '0.8rem', padding: '0.35rem 0.5rem', borderRadius: '8px', background: 'rgba(217, 119, 6, 0.08)' }}>
              <strong>{al.crop} — {al.disease_name}</strong> ({al.severity}) · {al.confirmed_cases_count} {t.confirmedLabel}
            </div>
          ))}
        </div>
      ) : (
        <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.35rem 0 0 0' }}>
          {t.noActiveAlerts}
        </p>
      )}
      {surveillance.coverage_notice && (
        <p style={{ fontSize: '0.74rem', color: 'var(--text-muted)', margin: '0.35rem 0 0 0' }}>
          {surveillance.coverage_notice}
        </p>
      )}
    </div>
  );
}

export function InlineIrrigationCard({ irrigation, t, lang }) {
  if (!irrigation) return null;
  const nec = String(irrigation.irrigation_necessity || 'SOON_48H').toUpperCase();
  const necLabels = {
    en: { IMMEDIATE: 'Water today', SOON_48H: 'Water in 2 days', ADEQUATE: 'Enough moisture', HOLD: 'Wait before watering' },
    mr: { IMMEDIATE: 'आजच पाणी द्या', SOON_48H: '२ दिवसांत पाणी द्या', ADEQUATE: 'पुरेसा ओलावा', HOLD: 'पाणी थांबवा' },
    hi: { IMMEDIATE: 'आज पानी दें', SOON_48H: '2 दिन में पानी दें', ADEQUATE: 'पर्याप्त नमी', HOLD: 'सिंचाई रोकें' },
  };
  const necLabel = (necLabels[lang] || necLabels.en)[nec] || nec.replace(/_/g, ' ').toLowerCase();
  const est = irrigation.estimated_water_requirement_mm;
  const unc = irrigation.explainability?.uncertainty?.note;
  return (
    <div className="inline-card inline-irrigation-card">
      <div className="inline-card-header">
        <div className="inline-diag-title-group">
          <CloudRain size={16} color="var(--accent-green)" />
          <span className="inline-diag-title">{t.irrigationTitle}</span>
        </div>
        <span className={`inline-conf-pill ${nec === 'IMMEDIATE' ? 'warn' : 'ok'}`}>
          {necLabel}{est != null ? ` · ~${est} mm` : ''}
        </span>
      </div>
      <p style={{ fontSize: '0.84rem', color: 'var(--text-primary)', margin: '0.35rem 0' }}>
        {irrigation.suggested_timing}
      </p>
      {unc && (
        <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', margin: 0 }}>
          {unc}
        </p>
      )}
    </div>
  );
}

export function InlineEcosystemCard({ ecosystem, t }) {
  if (!ecosystem) return null;
  const labs = Array.isArray(ecosystem.laboratories) ? ecosystem.laboratories : [];
  const insts = Array.isArray(ecosystem.institutions) ? ecosystem.institutions : [];
  return (
    <div className="inline-card inline-ecosystem-card">
      <div className="inline-card-header">
        <div className="inline-diag-title-group">
          <BookOpen size={16} color="var(--accent-green)" />
          <span className="inline-diag-title">{t.ecosystemTitle} ({ecosystem.state})</span>
        </div>
      </div>
      <div style={{ fontSize: '0.8rem', marginTop: '0.3rem', display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
        {labs.slice(0, 2).map((l) => (
          <div key={l.id}><strong>Lab:</strong> {l.name} ({l.district})</div>
        ))}
        {insts.slice(0, 2).map((i) => (
          <div key={i.id}><strong>Institution:</strong> {i.name} — {i.contact}</div>
        ))}
      </div>
      {ecosystem.consent_notice && (
        <p style={{ fontSize: '0.73rem', color: 'var(--text-muted)', margin: '0.35rem 0 0 0' }}>
          {ecosystem.consent_notice}
        </p>
      )}
    </div>
  );
}
