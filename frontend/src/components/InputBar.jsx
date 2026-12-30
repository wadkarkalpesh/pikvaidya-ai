import React, { useRef, useEffect, useState } from 'react';
import {
  Camera,
  FileText,
  ArrowUp,
  Square,
  MapPin,
  X,
  Mic,
  MicOff,
  AlertCircle
} from 'lucide-react';

export default function InputBar({
  text,
  onTextChange,
  onSend,
  onStopGenerating,
  isLoading,
  isUploading = false,
  attachedImages,
  onImagesAdd,
  onRemoveImage,
  attachedPdf,
  onPdfAdd,
  onRemovePdf,
  crop,
  onCropChange,
  district,
  onDistrictChange,
  districtsList,
  gpsLocation,
  gpsStatus = 'idle',
  onUseGps,
  onClearGps,
  lang,
  t,
  isListening,
  onToggleVoice,
  voiceError,
  onDismissVoiceError,
  noticeMsg,
  onDismissNotice
}) {
  const imageInputRef = useRef(null);
  const cameraInputRef = useRef(null);
  const pdfInputRef = useRef(null);
  const textareaRef = useRef(null);
  const [isDragActive, setIsDragActive] = useState(false);

  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isLoading) setIsDragActive(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragActive(false);
    if (isLoading) return;
    const files = Array.from(e.dataTransfer?.files || []);
    if (!files.length) return;
    const imgs = files.filter((f) => f.type.startsWith('image/'));
    const pdfs = files.filter((f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf'));
    if (imgs.length > 0 && onImagesAdd) {
      onImagesAdd({ target: { files: imgs, value: '' } });
    }
    if (pdfs.length > 0 && onPdfAdd) {
      onPdfAdd({ target: { files: [pdfs[0]], value: '' } });
    }
  };

  // Auto-resize textarea smoothly up to 140px
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }, [text]);

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!isLoading) {
        onSend();
      }
    }
  };

  const hasAttachments = (attachedImages && attachedImages.length > 0) || Boolean(attachedPdf);
  const canSend = Boolean(text.trim() || hasAttachments);

  const cropOptions = [
    { value: 'auto', label: t.autoDetect },
    { value: 'sugarcane', label: t.sugarcane },
    { value: 'tomato', label: t.tomato },
    { value: 'onion', label: t.onion },
    { value: 'soybean', label: t.soybean }
  ];

  const getDistrictDisplay = (d) => {
    if (lang === 'mr') return d.name_mr || d.name;
    if (lang === 'hi') return d.name_hi || d.name_mr || d.name;
    return d.name;
  };

  return (
    <div className="claude-input-fixed-container">
      <div className="composer-wrapper">
        {/* Voice / Upload Feedback Banner */}
        {(voiceError || noticeMsg) && (
          <div className="composer-alert-banner" role="alert">
            <AlertCircle size={14} />
            <span>{voiceError || noticeMsg}</span>
            {((voiceError && onDismissVoiceError) || (noticeMsg && onDismissNotice)) && (
              <button
                type="button"
                className="composer-alert-close"
                onClick={() => {
                  if (voiceError && onDismissVoiceError) onDismissVoiceError();
                  if (noticeMsg && onDismissNotice) onDismissNotice();
                }}
                aria-label="Dismiss"
              >
                <X size={13} />
              </button>
            )}
          </div>
        )}

        <div
          className={`claude-input-box ${isDragActive ? 'drag-active' : ''}`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          {(isUploading || (isLoading && hasAttachments)) && (
            <div className="upload-progress-wrap">
              <div className="upload-progress-label">⏳ {t.uploadPreparing}</div>
              <div className="upload-progress-bar">
                <div className="upload-progress-fill" />
              </div>
            </div>
          )}
          {/* Unified Multimodal Attachment Chips Strip */}
          {hasAttachments && (
            <div className="attachment-chips-strip">
              {attachedImages.map((img, idx) => (
                <div key={img.id || idx} className="attachment-chip-image">
                  <img src={img.preview} alt={img.name || t.imageAttachedLabel} />
                  <span className="chip-filename" title={img.name}>
                    {img.name}
                  </span>
                  <button
                    type="button"
                    className="chip-remove-btn"
                    onClick={() => onRemoveImage(idx)}
                    title={t.removeAttachment}
                    aria-label={t.removeAttachment}
                  >
                    <X size={12} />
                  </button>
                </div>
              ))}

              {attachedPdf && (
                <div className="attachment-chip-pdf">
                  <FileText size={15} className="pdf-chip-icon" />
                  <div className="pdf-chip-meta">
                    <strong title={attachedPdf.name}>{attachedPdf.name}</strong>
                    <span>{t.pdfAttachedLabel}</span>
                  </div>
                  <button
                    type="button"
                    className="chip-remove-btn"
                    onClick={onRemovePdf}
                    title={t.removeAttachment}
                    aria-label={t.removeAttachment}
                  >
                    <X size={12} />
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Textarea */}
          <textarea
            ref={textareaRef}
            rows={1}
            className={`claude-textarea ${isListening ? 'listening-pulse' : ''}`}
            placeholder={
              isListening
                ? t.voiceListening
                : hasAttachments
                  ? t.chatPlaceholderWithFiles
                  : t.chatPlaceholder
            }
            value={text}
            onChange={(e) => onTextChange(e.target.value)}
            onKeyDown={handleKeyDown}
          />

          {/* Bottom Toolbar */}
          <div className="input-controls-row">
            <div className="input-left-pills">
              {/* Hidden Image File Input (up to 3 images) */}
              <input
                type="file"
                ref={imageInputRef}
                accept="image/jpeg,image/png,image/webp"
                multiple
                onChange={onImagesAdd}
                style={{ display: 'none' }}
              />

              {/* Hidden Mobile Camera Capture Input */}
              <input
                type="file"
                ref={cameraInputRef}
                accept="image/*"
                capture="environment"
                onChange={onImagesAdd}
                style={{ display: 'none' }}
              />

              {/* Hidden PDF File Input */}
              <input
                type="file"
                ref={pdfInputRef}
                accept=".pdf,application/pdf"
                onChange={onPdfAdd}
                style={{ display: 'none' }}
              />

              {/* Mobile Camera Button */}
              <button
                type="button"
                className="pill-select-btn mobile-camera-btn"
                onClick={() => cameraInputRef.current?.click()}
                disabled={attachedImages.length >= 3 || isLoading}
                title={t.uploadImages}
                aria-label="Camera"
              >
                <Camera size={14} />
              </button>

              {/* Photo Attach Button */}
              <button
                type="button"
                className={`pill-select-btn ${attachedImages.length > 0 ? 'active' : ''}`}
                onClick={() => imageInputRef.current?.click()}
                disabled={attachedImages.length >= 3 || isLoading}
                title={t.uploadImages}
              >
                <Camera size={14} />
                <span>
                  {attachedImages.length > 0
                    ? `${t.imageAttachedLabel} (${attachedImages.length}/3)`
                    : t.uploadImages}
                </span>
              </button>

              {/* PDF Document / Soil Report Attach Button */}
              <button
                type="button"
                className={`pill-select-btn ${attachedPdf ? 'active' : ''}`}
                onClick={() => pdfInputRef.current?.click()}
                disabled={isLoading}
                title={t.uploadPdf}
              >
                <FileText size={14} />
                <span>{attachedPdf ? t.pdfAttachedLabel : t.uploadPdf}</span>
              </button>

              {/* Crop Context Pill */}
              <div className="pill-select-btn">
                <span>🌾</span>
                <select
                  className="pill-dropdown"
                  value={crop}
                  onChange={(e) => onCropChange(e.target.value)}
                  aria-label={t.activeCrop}
                >
                  {cropOptions.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* District / Live GPS Context Pill */}
              <div className="pill-select-btn">
                <MapPin size={13} />
                {gpsLocation ? (
                  <span className="gps-pill-wrap">
                    <span className="gps-live-dot" aria-hidden="true" />
                    <span
                      onClick={onUseGps}
                      style={{ cursor: 'pointer', fontWeight: 600 }}
                      title={`${gpsLocation.lat}, ${gpsLocation.lon}${gpsLocation.accuracy ? ` (±${gpsLocation.accuracy}m)` : ''}`}
                    >
                      {t.gpsActive}
                      {gpsLocation.accuracy ? ` · ±${gpsLocation.accuracy}m` : ''}
                    </span>
                    <button
                      type="button"
                      className="gps-clear-btn"
                      onClick={onClearGps}
                      title="Stop Live GPS"
                      aria-label="Stop Live GPS"
                    >
                      <X size={11} />
                    </button>
                  </span>
                ) : gpsStatus === 'acquiring' ? (
                  <span className="gps-pill-wrap">
                    <span style={{ fontWeight: 500 }}>{t.gpsAcquiring}</span>
                    <button
                      type="button"
                      className="gps-clear-btn"
                      onClick={onClearGps}
                      title="Cancel GPS"
                      aria-label="Cancel GPS"
                    >
                      <X size={11} />
                    </button>
                  </span>
                ) : (
                  <>
                    <select
                      className="pill-dropdown"
                      value={district}
                      onChange={(e) => onDistrictChange(e.target.value)}
                      aria-label={t.districtLabel}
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
                    <button
                      type="button"
                      className="gps-trigger-btn"
                      onClick={onUseGps}
                      title={t.useGps}
                      aria-label={t.useGps}
                    >
                      GPS
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Right Actions: Voice Mic + Send / Stop */}
            <div className="input-right-actions">
              <button
                type="button"
                className={`claude-mic-btn ${isListening ? 'listening' : ''}`}
                onClick={onToggleVoice}
                title={isListening ? t.stopReading : t.voiceInput}
                aria-label={isListening ? t.stopReading : t.voiceInput}
              >
                {isListening ? <MicOff size={16} /> : <Mic size={16} />}
              </button>

              {isLoading ? (
                <button
                  type="button"
                  className="claude-stop-btn"
                  onClick={onStopGenerating}
                  title={t.stopGenerating}
                  aria-label={t.stopGenerating}
                >
                  <Square size={14} fill="currentColor" />
                </button>
              ) : (
                <button
                  type="button"
                  className="claude-send-btn"
                  onClick={onSend}
                  disabled={!canSend}
                  title={t.sendMessage}
                  aria-label={t.sendMessage}
                >
                  <ArrowUp size={18} strokeWidth={2.4} />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
