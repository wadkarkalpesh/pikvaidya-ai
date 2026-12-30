import React, { useState, useEffect, useRef } from 'react';
import { translations } from './i18n/translations';
import Sidebar from './components/Sidebar';
import InputBar from './components/InputBar';
import FarmMemoryModal from './components/FarmMemoryModal';
import OnboardingModal from './components/OnboardingModal';
import KvkModal from './components/KvkModal';
import PortalAuthModal from './components/PortalAuthModal';
import ProfileSettingsModal from './components/ProfileSettingsModal';
import RemindersPopover from './components/RemindersPopover';
import {
  InlineDiagnosisCard,
  InlineCitations,
  InlineSoilCard,
  InlineYieldCard,
  InlineEconomicsCard,
  InlineWeatherCard,
  InlineSurveillanceCard,
  InlineIrrigationCard,
  InlineEcosystemCard
} from './components/InlineAssistantCards';
import { MarkdownLite } from './utils/markdownLite';
import {
  IndicSpeechRecognizer,
  speakAgronomicText,
  stopAgronomicSpeech
} from './utils/voiceAssistant';
import {
  DEFAULT_MEMORY,
  authHeaders,
  getAuthToken,
  fileToBase64,
  compressImageFile,
  listThreads,
  loadThreadMessages,
  saveThreadLocally,
  renameThread,
  removeThread,
  fetchFarmMemory,
  saveFarmMemory
} from './utils/chatStorage';
import {
  findNearestDistrict,
  startLiveGpsWatch,
  stopLiveGpsWatch
} from './utils/gpsTracker';
import { syncManager } from './offline/syncManager';
import {
  saveDiagnosis,
  queueOfflineDiagnosis,
  searchOfflineKnowledge
} from './offline/db';
import { runLocalEdgeInference } from './offline/edgeInference';
import {
  PanelLeft,
  Sprout,
  SquarePen,
  Volume2,
  VolumeX,
  Copy,
  Check,
  RotateCcw,
  Pencil,
  Loader2,
  FileText,
  Bell,
  ThumbsUp,
  ThumbsDown
} from 'lucide-react';

function createLocalId(prefix = 'msg') {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
}

export default function App() {
  const [lang, setLang] = useState('mr');
  const t = translations[lang] || translations.en;

  // Farm Memory & Location Context
  const [memory, setMemory] = useState(DEFAULT_MEMORY);
  const [crop, setCrop] = useState('auto');
  const [district, setDistrict] = useState('pune');
  const [districtsList, setDistrictsList] = useState([]);
  const [gpsLocation, setGpsLocation] = useState(null);
  const [gpsStatus, setGpsStatus] = useState('idle'); // 'idle' | 'acquiring' | 'live' | 'error'
  const gpsWatchIdRef = useRef(null);
  const districtsListRef = useRef([]);

  // Composer State (Text + up to 3 Images + 1 PDF)
  const [inputText, setInputText] = useState('');
  const [attachedImages, setAttachedImages] = useState([]); // [{ id, name, preview, base64 }]
  const [attachedPdf, setAttachedPdf] = useState(null); // { name, base64 }
  const [composerNotice, setComposerNotice] = useState('');

  // Chat & Streaming State
  const [threads, setThreads] = useState([]);
  const [pinnedIds, setPinnedIds] = useState(() => {
    try {
      const raw = localStorage.getItem('pikvaidya_pinned_threads_v1');
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch (_e) {
      return [];
    }
  });
  const [sessionId, setSessionId] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploadingAttachments, setIsUploadingAttachments] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState(null);

  // Inline Message Edit State
  const [editingMsgId, setEditingMsgId] = useState(null);
  const [editingText, setEditingText] = useState('');

  // Layout & Modals
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  );
  const [showMemoryModal, setShowMemoryModal] = useState(false);
  const [showOnboardingModal, setShowOnboardingModal] = useState(false);
  const [pendingSyncCount, setPendingSyncCount] = useState(0);
  const [showReminders, setShowReminders] = useState(false);
  const [unreadReminders, setUnreadReminders] = useState(0);
  const [activeFarmId, setActiveFarmId] = useState(null);
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [showProfileModal, setShowProfileModal] = useState(false);
  const [profileModalTab, setProfileModalTab] = useState('account');
  const [loadingThread, setLoadingThread] = useState(false);
  const [msgFeedback, setMsgFeedback] = useState({});
  const [toastMsg, setToastMsg] = useState('');
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('pikvaidya_theme') || 'light';
    } catch (_e) {
      return 'light';
    }
  });
  const [largeText, setLargeText] = useState(() => {
    try {
      return localStorage.getItem('pikvaidya_large_text') === 'true';
    } catch (_e) {
      return false;
    }
  });

  const showToast = (msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? '' : prev)), 2600);
  };

  useEffect(() => {
    if (typeof document === 'undefined') return;
    document.documentElement.setAttribute('data-theme', theme);
    try {
      localStorage.setItem('pikvaidya_theme', theme);
    } catch (_e) {}
  }, [theme]);

  useEffect(() => {
    if (typeof document === 'undefined') return;
    document.documentElement.lang = lang || 'en';
  }, [lang]);

  useEffect(() => {
    if (typeof document === 'undefined') return;
    if (largeText) {
      document.documentElement.setAttribute('data-accessibility', 'large-text');
    } else {
      document.documentElement.removeAttribute('data-accessibility');
    }
    try {
      localStorage.setItem('pikvaidya_large_text', String(largeText));
    } catch (_e) {}
  }, [largeText]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setShowAuthModal(false);
        setShowProfileModal(false);
        setShowMemoryModal(false);
        setShowOnboardingModal(false);
        setShowReminders(false);
        setKvkModalDiag(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);
  const [authUser, setAuthUser] = useState(() => {
    try {
      const raw = localStorage.getItem('pikvaidya_user');
      return raw ? JSON.parse(raw) : null;
    } catch (_e) {
      return null;
    }
  });
  const [kvkModalDiag, setKvkModalDiag] = useState(null);

  // Network State
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );

  // Voice STT / TTS State
  const [isListening, setIsListening] = useState(false);
  const [voiceError, setVoiceError] = useState('');
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const recognizerRef = useRef(null);
  const voiceBaseTextRef = useRef('');

  const abortControllerRef = useRef(null);
  const feedEndRef = useRef(null);

  const closeSidebarOnMobile = () => {
    if (typeof window !== 'undefined' && window.innerWidth < 768) {
      setSidebarOpen(false);
    }
  };

  // Load Farm Memory, Thread History, and Maharashtra Districts on mount
  useEffect(() => {
    let mounted = true;
    async function initAppData() {
      const [mem, threadList] = await Promise.all([fetchFarmMemory(), listThreads()]);
      if (!mounted) return;
      setMemory(mem);
      if (mem.district) setDistrict(mem.district);
      if (mem.primary_crop) setCrop(mem.primary_crop);
      setThreads(threadList);

      if (typeof navigator === 'undefined' || navigator.onLine) {
        syncManager.refreshOfflineCaches(lang, mem.district || district).catch(() => {});
        if (getAuthToken()) {
          fetch('/api/v1/notifications/unread-count', { headers: authHeaders() })
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => {
              if (mounted && d && typeof d.unread_count === 'number') {
                setUnreadReminders(d.unread_count);
              }
            })
            .catch(() => {});
        }
      }

      try {
        const res = await fetch('/api/v1/weather/locations');
        if (res.ok) {
          const data = await res.json();
          const list = data.districts || data.locations || [];
          if (mounted) {
            districtsListRef.current = list;
            setDistrictsList(list);
          }
        }
      } catch (_e) {
        // Offline or unreachable; InputBar falls back to default district options
      }

      // Auto-connect live GPS if location consent is enabled and browser permission is already granted
      if (mounted && mem.location_consent && navigator.permissions?.query) {
        try {
          const perm = await navigator.permissions.query({ name: 'geolocation' });
          if (perm.state === 'granted' && mounted) {
            setGpsStatus('acquiring');
            gpsWatchIdRef.current = startLiveGpsWatch({
              onPosition: (coords) => {
                if (!mounted) return;
                setGpsLocation(coords);
                setGpsStatus('live');
                const nearest = findNearestDistrict(coords.lat, coords.lon, districtsListRef.current);
                if (nearest?.id) setDistrict(nearest.id);
              },
              onError: () => {
                if (mounted) setGpsStatus('error');
              }
            });
          }
        } catch (_e) {}
      }
    }
    initAppData();
    return () => {
      mounted = false;
      stopLiveGpsWatch(gpsWatchIdRef.current);
      gpsWatchIdRef.current = null;
    };
  }, []);

  // Network & Offline Sync Listener
  useEffect(() => {
    const unsubNet = syncManager.addNetworkListener((online) => {
      setIsOnline(online);
    });
    const unsubSync = syncManager.addSyncListener((stats) => {
      if (stats && typeof stats.pendingCount === 'number') {
        setPendingSyncCount(stats.pendingCount);
      }
    });
    return () => {
      unsubNet();
      unsubSync();
    };
  }, []);

  // Stop speech when language changes or component unmounts
  useEffect(() => {
    return () => {
      stopAgronomicSpeech();
      setSpeakingMsgId(null);
      if (recognizerRef.current) {
        recognizerRef.current.stop();
      }
    };
  }, [lang]);

  // Auto-scroll to latest message
  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages, isLoading]);

  // Clear temporary composer notice after 3.5s
  useEffect(() => {
    if (!composerNotice) return;
    const timer = setTimeout(() => setComposerNotice(''), 3500);
    return () => clearTimeout(timer);
  }, [composerNotice]);

  // Voice STT Toggle (Deduplicated continuous + interim tracking)
  const handleToggleVoice = () => {
    setVoiceError('');
    if (isListening) {
      recognizerRef.current?.stop();
      setIsListening(false);
      return;
    }

    voiceBaseTextRef.current = inputText.trim();

    const recognizer = new IndicSpeechRecognizer({
      lang,
      onStart: () => setIsListening(true),
      onEnd: () => setIsListening(false),
      onError: (evt) => {
        setIsListening(false);
        const code = evt?.error || '';
        if (code === 'not-supported') {
          setVoiceError(t.voiceUnsupported);
        } else if (code === 'not-allowed' || code === 'service-not-allowed') {
          setVoiceError(t.voicePermissionDenied);
        } else if (code === 'no-speech') {
          setVoiceError(t.voiceNoSpeech);
        } else if (code !== 'aborted') {
          setVoiceError(t.voiceGenericError);
        }
      },
      onResult: ({ finalTranscript, interimTranscript }) => {
        const combinedSpoken = [finalTranscript, interimTranscript].filter(Boolean).join(' ').trim();
        const base = voiceBaseTextRef.current;
        if (base && combinedSpoken) {
          setInputText(`${base} ${combinedSpoken}`);
        } else if (base) {
          setInputText(base);
        } else {
          setInputText(combinedSpoken);
        }
      }
    });

    recognizerRef.current = recognizer;
    const started = recognizer.start();
    if (!started) {
      setIsListening(false);
    }
  };

  // Voice TTS Toggle
  const handleToggleSpeak = (msgId, msg) => {
    if (speakingMsgId === msgId) {
      stopAgronomicSpeech();
      setSpeakingMsgId(null);
      return;
    }

    const parts = [
      msg.text,
      ...(Array.isArray(msg.recommendations) ? msg.recommendations : []),
      msg.disclaimer
    ].filter(Boolean);

    if (parts.length === 0) return;

    setSpeakingMsgId(msgId);
    speakAgronomicText(parts.join('. '), {
      lang,
      onEnd: () => setSpeakingMsgId(null),
      onError: () => setSpeakingMsgId(null)
    });
  };

  // Live GPS Connectivity Handler (continuous watchPosition + nearest district sync)
  const handleClearGps = () => {
    stopLiveGpsWatch(gpsWatchIdRef.current);
    gpsWatchIdRef.current = null;
    setGpsLocation(null);
    setGpsStatus('idle');
  };

  const handleUseGps = () => {
    if (!('geolocation' in navigator)) {
      setGpsStatus('error');
      setComposerNotice(t.gpsError);
      return;
    }

    stopLiveGpsWatch(gpsWatchIdRef.current);
    setGpsStatus('acquiring');
    setComposerNotice('');

    gpsWatchIdRef.current = startLiveGpsWatch({
      onPosition: (coords) => {
        setGpsLocation(coords);
        setGpsStatus('live');
        const nearest = findNearestDistrict(coords.lat, coords.lon, districtsListRef.current);
        if (nearest?.id) {
          setDistrict(nearest.id);
        }
      },
      onError: (err) => {
        setGpsStatus('error');
        if (err && err.code === 1) {
          setComposerNotice(t.gpsPermissionDenied);
        } else {
          setComposerNotice(t.gpsError);
        }
      }
    });
  };

  // Image Attachment Handler (up to 3 images)
  const handleImagesAdd = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = '';
    if (files.length === 0) return;

    const slotsLeft = 3 - attachedImages.length;
    if (slotsLeft <= 0) {
      setComposerNotice(t.maxImagesNotice);
      return;
    }

    const accepted = files.slice(0, slotsLeft);
    if (files.length > slotsLeft) {
      setComposerNotice(t.maxImagesNotice);
    }

    const encoded = await Promise.all(
      accepted.map(async (file) => {
        const compressed = await compressImageFile(file);
        const base64 = await fileToBase64(compressed);
        return {
          id: createLocalId('img'),
          name: compressed.name || 'leaf_photo.jpg',
          preview: base64,
          base64
        };
      })
    );

    setAttachedImages((prev) => [...prev, ...encoded]);
  };

  const handleRemoveImage = (index) => {
    setAttachedImages((prev) => prev.filter((_, i) => i !== index));
  };

  // PDF Attachment Handler
  const handlePdfAdd = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const base64 = await fileToBase64(file);
    setAttachedPdf({
      name: file.name || 'soil_report.pdf',
      base64
    });
  };

  const handleRemovePdf = () => {
    setAttachedPdf(null);
  };

  // Save / Clear Farm Memory
  const handleSaveMemory = async (updated) => {
    const saved = await saveFarmMemory(updated);
    setMemory(saved);
    if (saved.district) setDistrict(saved.district);
    if (saved.primary_crop) setCrop(saved.primary_crop);
  };

  const handleClearMemory = (resetMem) => {
    const nextMem = resetMem || { ...DEFAULT_MEMORY };
    setMemory(nextMem);
    setDistrict(nextMem.district || DEFAULT_MEMORY.district);
    setCrop(nextMem.primary_crop || DEFAULT_MEMORY.primary_crop);
  };

  // Thread Management
  const handleNewChat = () => {
    if (isLoading && abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    stopAgronomicSpeech();
    setSpeakingMsgId(null);
    setSessionId(null);
    setChatMessages([]);
    setInputText('');
    setAttachedImages([]);
    setAttachedPdf(null);
    setEditingMsgId(null);
    setIsLoading(false);
    closeSidebarOnMobile();
  };

  const handleSelectThread = async (targetSessionId) => {
    if (isLoading && abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsLoading(false);
    }
    stopAgronomicSpeech();
    setSpeakingMsgId(null);
    setEditingMsgId(null);
    setLoadingThread(true);

    try {
      const threadData = await loadThreadMessages(targetSessionId);
      if (threadData) {
        setSessionId(threadData.session_id || targetSessionId);
        setChatMessages(threadData.messages || []);
        if (threadData.crop) setCrop(threadData.crop);
      }
    } finally {
      setLoadingThread(false);
    }
    closeSidebarOnMobile();
  };

  const handleDeleteThread = async (targetSessionId) => {
    const updated = await removeThread(targetSessionId);
    setThreads(updated);
    if (sessionId === targetSessionId) {
      setSessionId(null);
      setChatMessages([]);
    }
  };

  const persistConversationSnapshot = (activeSid, messagesList, activeCropVal) => {
    const sid = activeSid || createLocalId('local_session');
    const updatedList = saveThreadLocally(sid, messagesList, {
      crop: activeCropVal || crop,
      district
    });
    setThreads(updatedList);
    if (!activeSid) setSessionId(sid);
    return sid;
  };

  // Stop Generating Handler
  const handleStopGenerating = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsLoading(false);
    setChatMessages((prev) =>
      prev.map((m) => (m.isStreaming ? { ...m, isStreaming: false, activeTool: null } : m))
    );
  };

  // Copy Message Handler
  const handleCopyMessage = async (msg) => {
    const content = [
      msg.text,
      ...(Array.isArray(msg.recommendations) ? msg.recommendations : []),
      msg.disclaimer
    ]
      .filter(Boolean)
      .join('\n\n');
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMsgId(msg.id);
      setTimeout(() => setCopiedMsgId(null), 1800);
    } catch (_e) {
      // Clipboard blocked
    }
  };

  // Invisible Offline Fallback inside the same chat stream
  const handleOfflineTurn = async ({ userMsg, assistantId, baseMessages }) => {
    const targetCrop = crop === 'auto' ? 'sugarcane' : crop;
    let replyText = '';
    let diagResult = null;
    let sources = [];

    if (userMsg.images && userMsg.images.length > 0) {
      try {
        const firstImg = userMsg.images[0];
        const edgeRes = await runLocalEdgeInference(targetCrop, firstImg.preview);
        await queueOfflineDiagnosis({
          image_data: firstImg.base64 || firstImg.preview,
          image_name: firstImg.name,
          crop: targetCrop,
          district,
          latitude: memory.location_consent ? gpsLocation?.lat || null : null,
          longitude: memory.location_consent ? gpsLocation?.lon || null : null,
          captured_at: new Date().toISOString(),
          client_preview: edgeRes,
          is_local_inference: true
        });
        diagResult = {
          crop: targetCrop,
          disease_name_en: edgeRes.predicted_disease,
          confidence: edgeRes.confidence,
          is_healthy: edgeRes.predicted_disease.toLowerCase().includes('healthy')
        };
        replyText = `${t.offlineImageFallback}\n\n${(edgeRes.recommendations || []).join('\n')}`;
      } catch (_err) {
        replyText = t.offlineImageError;
      }
    } else {
      try {
        const localChunks = await searchOfflineKnowledge(
          crop !== 'auto' ? crop : null,
          userMsg.text || '',
          lang
        );
        if (localChunks.length > 0) {
          replyText = `${t.offlineNotice}\n\n${localChunks[0].text || localChunks[0].snippet}`;
          sources = [{ organization: localChunks[0].source || 'ICAR Offline Cache' }];
        } else {
          replyText = t.offlineNoMatch;
        }
      } catch (_err) {
        replyText = t.offlineNoMatch;
      }
    }

    const finalMessages = baseMessages.map((m) =>
      m.id === assistantId
        ? {
            ...m,
            text: replyText,
            diagnostic_result: diagResult,
            sources,
            isStreaming: false,
            activeTool: null
          }
        : m
    );
    setChatMessages(finalMessages);
    persistConversationSnapshot(sessionId, finalMessages, crop);
    setIsLoading(false);
  };

  // Core SSE Streaming Execution for any User Turn
  const executeStreamingTurn = async (userMsg, baseMessagesBeforeAssistant) => {
    const assistantId = createLocalId('asst');
    const initialAssistantMsg = {
      id: assistantId,
      sender: 'assistant',
      text: '',
      activeTool: t.thinking,
      isStreaming: true,
      originalImagePreview: userMsg.images?.[0]?.preview || null,
      diagnostic_result: null,
      diagnostic_results: [],
      weather_result: null,
      soil_result: null,
      yield_result: null,
      economics_result: null,
      sources: [],
      recommendations: [],
      disclaimer: ''
    };

    const messagesWithPlaceholder = [...baseMessagesBeforeAssistant, initialAssistantMsg];
    setChatMessages(messagesWithPlaceholder);
    setIsLoading(true);

    if (!navigator.onLine) {
      await handleOfflineTurn({
        userMsg,
        assistantId,
        baseMessages: messagesWithPlaceholder
      });
      return;
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    const imagesB64 = (userMsg.images || []).map((img) => img.base64).filter(Boolean);
    if (imagesB64.length > 0 || userMsg.pdf?.base64) {
      setIsUploadingAttachments(true);
    }
    const activeDistrict = memory.location_consent ? district : undefined;
    const activeLat = memory.location_consent && gpsLocation ? gpsLocation.lat : undefined;
    const activeLon = memory.location_consent && gpsLocation ? gpsLocation.lon : undefined;

    const payload = {
      message: userMsg.text || undefined,
      image_base64: imagesB64[0] || undefined,
      images_base64: imagesB64,
      image_filename: userMsg.images?.[0]?.name || undefined,
      pdf_base64: userMsg.pdf?.base64 || undefined,
      pdf_filename: userMsg.pdf?.name || undefined,
      session_id: sessionId || undefined,
      crop: userMsg.crop || crop || 'auto',
      language: lang,
      district: activeDistrict,
      latitude: activeLat,
      longitude: activeLon,
      ...(activeFarmId ? { farm_id: activeFarmId } : {})
    };

    let currentSessionId = sessionId;
    let accumulatedText = '';
    let latestMessages = messagesWithPlaceholder;

    const updateAssistantBubble = (patchFn) => {
      setChatMessages((prev) => {
        const next = prev.map((m) => (m.id === assistantId ? patchFn(m) : m));
        latestMessages = next;
        return next;
      });
    };

    try {
      const response = await fetch('/api/v1/assistant/chat-stream', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
        signal: controller.signal
      });

      if (!response.ok || !response.body) {
        const errJson = await response.json().catch(() => ({}));
        throw new Error(errJson.detail || errJson.error || t.errorGeneric);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let sseBuffer = '';

      const processSseFrame = (rawFrame) => {
        const frame = rawFrame.replace(/\r\n/g, '\n').trim();
        if (!frame) return;

        let eventType = 'message';
        const dataLines = [];

        for (const line of frame.split('\n')) {
          if (line.startsWith('event:')) {
            eventType = line.slice(6).trim();
          } else if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).trim());
          }
        }

        if (dataLines.length === 0) return;
        const rawData = dataLines.join('\n');
        let parsed = null;
        try {
          parsed = JSON.parse(rawData);
        } catch (_e) {
          parsed = { token: rawData };
        }

        if (eventType === 'tool') {
          const toolKey = parsed?.tool_name || 'default';
          const friendlyLabel = t.tools[toolKey] || t.tools.default;
          updateAssistantBubble((m) => ({
            ...m,
            activeTool: friendlyLabel
          }));
        } else if (eventType === 'token') {
          const tok = parsed?.token ?? '';
          if (tok) {
            accumulatedText += tok;
            updateAssistantBubble((m) => ({
              ...m,
              text: accumulatedText,
              activeTool: null
            }));
          }
        } else if (eventType === 'done') {
          if (parsed?.session_id) {
            currentSessionId = parsed.session_id;
            setSessionId(parsed.session_id);
          }
          if (parsed?.active_crop) {
            setCrop(parsed.active_crop);
          }

          const diag = parsed?.diagnostic_result || null;
          if (diag && !diag.error) {
            saveDiagnosis({
              crop_type: diag.crop || crop,
              predicted_disease: diag.disease_name_en || diag.predicted_class || 'Analyzed',
              confidence: diag.confidence || 0,
              image_reference: userMsg.images?.[0]?.preview || null,
              gradcam_reference: diag.heatmap_url || diag.heatmap_path || null,
              diagnosis_timestamp: new Date().toISOString(),
              sync_status: 'synced',
              is_local_inference: false
            }).catch(() => {});
          }

          updateAssistantBubble((m) => ({
            ...m,
            text: accumulatedText || parsed?.reply || m.text,
            isStreaming: false,
            activeTool: null,
            diagnostic_result: diag,
            diagnostic_results: parsed?.diagnostic_results || [],
            weather_result: parsed?.weather_result || null,
            surveillance_result: parsed?.surveillance_result || null,
            irrigation_result: parsed?.irrigation_result || null,
            ecosystem_result: parsed?.ecosystem_result || null,
            soil_result: parsed?.soil_result || null,
            yield_result: parsed?.yield_result || null,
            economics_result: parsed?.economics_result || null,
            sources: parsed?.sources || [],
            recommendations: parsed?.key_recommendations || [],
            disclaimer: parsed?.statutory_disclaimer || ''
          }));
        } else if (eventType === 'error') {
          throw new Error(parsed?.error || t.errorGeneric);
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (value) {
          sseBuffer += decoder.decode(value, { stream: !done });
          const normalized = sseBuffer.replace(/\r\n/g, '\n');
          const parts = normalized.split('\n\n');
          sseBuffer = parts.pop() || '';
          for (const frame of parts) {
            processSseFrame(frame);
          }
        }
        if (done) {
          if (sseBuffer.trim()) {
            processSseFrame(sseBuffer);
          }
          break;
        }
      }

      // Finalize streaming flag & persist thread
      updateAssistantBubble((m) => ({
        ...m,
        isStreaming: false,
        activeTool: null
      }));
      persistConversationSnapshot(currentSessionId, latestMessages, crop);
    } catch (err) {
      if (err.name === 'AbortError') {
        updateAssistantBubble((m) => ({
          ...m,
          isStreaming: false,
          activeTool: null
        }));
        persistConversationSnapshot(currentSessionId, latestMessages, crop);
      } else {
        updateAssistantBubble((m) => ({
          ...m,
          text: accumulatedText || err.message || t.errorGeneric,
          isStreaming: false,
          isError: true,
          activeTool: null
        }));
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      setIsLoading(false);
      setIsUploadingAttachments(false);
    }
  };

  // Send Handler from InputBar
  const handleSend = async (overrideText = null, overrideCrop = null) => {
    if (isLoading) return;
    if (isListening) {
      recognizerRef.current?.stop();
      setIsListening(false);
    }

    const textToSend = (overrideText !== null ? overrideText : inputText).trim();
    const imagesToSend = overrideText !== null ? [] : attachedImages;
    const pdfToSend = overrideText !== null ? null : attachedPdf;
    const cropToUse = overrideCrop || crop;

    if (!textToSend && imagesToSend.length === 0 && !pdfToSend) return;

    const userMsg = {
      id: createLocalId('usr'),
      sender: 'user',
      text: textToSend,
      images: imagesToSend,
      pdf: pdfToSend,
      crop: cropToUse
    };

    if (overrideText === null) {
      setInputText('');
      setAttachedImages([]);
      setAttachedPdf(null);
    }
    if (overrideCrop) {
      setCrop(overrideCrop);
    }

    const nextHistory = [...chatMessages, userMsg];
    await executeStreamingTurn(userMsg, nextHistory);
  };

  // Regenerate Response Handler
  const handleRegenerate = async (assistantIdx) => {
    if (isLoading) return;
    let userIdx = -1;
    for (let i = assistantIdx - 1; i >= 0; i--) {
      if (chatMessages[i].sender === 'user') {
        userIdx = i;
        break;
      }
    }
    if (userIdx === -1) return;

    const userMsg = chatMessages[userIdx];
    const truncated = chatMessages.slice(0, userIdx + 1);
    await executeStreamingTurn(userMsg, truncated);
  };

  // Edit User Message Handlers
  const handleStartEdit = (msg) => {
    if (isLoading) return;
    setEditingMsgId(msg.id);
    setEditingText(msg.text || '');
  };

  const handleSaveEdit = async (msgIndex) => {
    const trimmed = editingText.trim();
    const original = chatMessages[msgIndex];
    if (!original) return;
    if (!trimmed && !(original.images?.length > 0) && !original.pdf) return;

    const updatedUserMsg = {
      ...original,
      text: trimmed
    };

    setEditingMsgId(null);
    setEditingText('');

    const truncated = [...chatMessages.slice(0, msgIndex), updatedUserMsg];
    await executeStreamingTurn(updatedUserMsg, truncated);
  };

  // Hero Greeting
  const firstName = memory?.farmer_name?.trim()?.split(' ')[0];
  const heroHeading = t.heroGreetingGuest;

  const activeThreadTitle = threads.find((th) => th.session_id === sessionId)?.title;
  const activeCropLabel = crop === 'auto' ? t.autoDetect : t[crop] || crop;

  return (
    <div className="app-root">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="sidebar-mobile-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close sidebar"
        />
      )}

      {/* PikVaidya AI Conversational Sidebar */}
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(!sidebarOpen)}
        lang={lang}
        onLangChange={setLang}
        t={t}
        threads={threads}
        activeSessionId={sessionId}
        pinnedIds={pinnedIds}
        onTogglePinThread={(sid) => {
          setPinnedIds((prev) => {
            const next = prev.includes(sid) ? prev.filter((id) => id !== sid) : [sid, ...prev];
            try {
              localStorage.setItem('pikvaidya_pinned_threads_v1', JSON.stringify(next));
            } catch (_e) {}
            return next;
          });
        }}
        onSelectThread={handleSelectThread}
        onRenameThread={async (sid, newTitle) => {
          await renameThread(sid, newTitle);
          setThreads((prev) => prev.map((th) => (th.session_id === sid ? { ...th, title: newTitle } : th)));
        }}
        onDeleteThread={handleDeleteThread}
        onNewChat={handleNewChat}
        authUser={authUser}
        onOpenAuthModal={() => setShowAuthModal(true)}
        onOpenProfileModal={(tab = 'account') => {
          setProfileModalTab(tab);
          setShowProfileModal(true);
        }}
        onOpenHelpModal={() => {
          setProfileModalTab('help');
          setShowProfileModal(true);
        }}
        onLogout={async () => {
          try {
            const refresh = localStorage.getItem('pikvaidya_refresh_token');
            await fetch('/api/v1/auth/logout', {
              method: 'POST',
              headers: authHeaders({ 'Content-Type': 'application/json' }),
              credentials: 'include',
              body: JSON.stringify(refresh ? { refresh_token: refresh } : {})
            });
          } catch (_e) {}
          localStorage.removeItem('pikvaidya_token');
          localStorage.removeItem('pikvaidya_refresh_token');
          localStorage.removeItem('pikvaidya_user');
          setAuthUser(null);
        }}
        onCloseMobile={closeSidebarOnMobile}
      />

      {/* Main Conversational Workspace */}
      <main className="claude-main-wrapper">
        {/* Clean Minimal Topbar */}
        <header className="claude-topbar">
          <div className="topbar-left">
            {!sidebarOpen && (
              <button
                type="button"
                className="sidebar-toggle-btn"
                onClick={() => setSidebarOpen(true)}
                title="Open Sidebar"
                aria-label="Open Sidebar"
              >
                <PanelLeft size={18} />
              </button>
            )}

            <div className="topbar-breadcrumb">
              <span className="topbar-farm-name">
                {activeThreadTitle || t.appTitle}
              </span>
            </div>
          </div>

          <div className="topbar-right">
            {(!isOnline || pendingSyncCount > 0) && (
              <span className={`topbar-net-pill ${!isOnline ? 'offline' : ''}`}>
                {!isOnline
                  ? (lang === 'mr' ? 'ऑफलाइन' : lang === 'hi' ? 'ऑफ़लाइन' : 'Offline')
                  : `${pendingSyncCount} ${lang === 'mr' ? 'प्रलंबित' : lang === 'hi' ? 'लंबित' : 'pending'}`}
              </span>
            )}
            {authUser && (
              <button
                type="button"
                className="topbar-btn"
                onClick={() => setShowReminders(true)}
                title={t.remindersTitle}
                aria-label={t.remindersTitle}
              >
                <Bell size={15} />
                {unreadReminders > 0 && <span className="pv-badge-ok" style={{ padding: '0.05rem 0.38rem' }}>{unreadReminders}</span>}
              </button>
            )}
            {chatMessages.length > 0 && (
              <button
                type="button"
                className="topbar-btn"
                onClick={handleNewChat}
                title={t.newChat}
              >
                <SquarePen size={15} />
                <span className="desktop-only">{t.newChat}</span>
              </button>
            )}
          </div>
        </header>

        {/* Single Centered Conversational Stream */}
        <div className="claude-feed-column">
          <div className="claude-feed-scroll">
            <div className="feed-max-width">
              {/* Skeleton Loader when switching conversations */}
              {loadingThread && (
                <div className="pv-skeleton-wrap" aria-busy="true">
                  <div className="pv-skeleton-line" style={{ width: '45%' }} />
                  <div className="pv-skeleton-line" style={{ width: '88%' }} />
                  <div className="pv-skeleton-line" style={{ width: '72%' }} />
                </div>
              )}

              {/* Empty State / Hero */}
              {!loadingThread && chatMessages.length === 0 && (
                <div className="claude-hero-container">
                  <div className="claude-hero-leaf-badge">
                    <Sprout size={26} />
                  </div>
                  <h2 className="claude-hero-heading">{heroHeading}</h2>
                  <p className="claude-hero-sub">{t.heroSubtitle}</p>

                  <div className="hero-suggestions-grid">
                    {t.suggestions.map((sug, idx) => (
                      <button
                        key={idx}
                        type="button"
                        className="suggestion-card"
                        onClick={() => {
                          if (sug.action === 'farm_profile') {
                            setShowMemoryModal(true);
                          } else {
                            handleSend(sug.prompt, sug.crop);
                          }
                        }}
                      >
                        <span className="suggestion-icon">{sug.icon}</span>
                        <div className="suggestion-title">{sug.title}</div>
                        <div className="suggestion-desc">{sug.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Chat Turns */}
              {chatMessages.map((msg, idx) => (
                <div key={msg.id || idx} className={`chat-turn ${msg.sender}`}>
                  {msg.sender === 'user' ? (
                    <div className="user-turn-wrapper">
                      <div className="user-bubble">
                        {/* Uploaded Images */}
                        {Array.isArray(msg.images) && msg.images.length > 0 && (
                          <div className="user-turn-images">
                            {msg.images.map((img, i) =>
                              img.preview ? (
                                <img
                                  key={img.id || i}
                                  src={img.preview}
                                  alt={img.name || t.imageAttachedLabel}
                                  className="user-turn-thumb"
                                />
                              ) : (
                                <span key={i} className="user-turn-file-chip">
                                  📷 {img.name}
                                </span>
                              )
                            )}
                          </div>
                        )}

                        {/* Uploaded PDF */}
                        {msg.pdf && (
                          <div className="user-turn-pdf-chip">
                            <FileText size={14} />
                            <span>{msg.pdf.name}</span>
                          </div>
                        )}

                        {/* Inline Edit Mode vs Display Text */}
                        {editingMsgId === msg.id ? (
                          <div className="inline-edit-box">
                            <textarea
                              rows={2}
                              value={editingText}
                              onChange={(e) => setEditingText(e.target.value)}
                              className="inline-edit-textarea"
                            />
                            <div className="inline-edit-actions">
                              <button
                                type="button"
                                className="inline-edit-cancel"
                                onClick={() => setEditingMsgId(null)}
                              >
                                {t.cancel}
                              </button>
                              <button
                                type="button"
                                className="inline-edit-save"
                                onClick={() => handleSaveEdit(idx)}
                              >
                                {t.saveAndSend}
                              </button>
                            </div>
                          </div>
                        ) : (
                          msg.text && <p className="user-msg-text">{msg.text}</p>
                        )}
                      </div>

                      {!isLoading && editingMsgId !== msg.id && (
                        <button
                          type="button"
                          className="user-edit-btn"
                          onClick={() => handleStartEdit(msg)}
                          title={t.editMessage}
                        >
                          <Pencil size={13} />
                          <span>{t.editMessage}</span>
                        </button>
                      )}
                    </div>
                  ) : (
                    <div className="assistant-message-wrap">
                      <div className="assistant-avatar">
                        <Sprout size={16} />
                      </div>
                      <div className="assistant-content">
                        {/* Live Tool Execution Progress Pill */}
                        {msg.isStreaming && msg.activeTool && (
                          <div className="streaming-tool-pill">
                            <Loader2 size={14} className="spinning" />
                            <span>{msg.activeTool}</span>
                          </div>
                        )}

                        {/* Streamed / Final Response Text */}
                        {msg.text && (
                          <div className={msg.isError ? 'assistant-error-banner' : (msg.isStreaming ? 'streaming-text-block' : '')}>
                            <MarkdownLite text={msg.text} />
                          </div>
                        )}

                        {/* Inline Leaf Visual Explanation Card */}
                        {!msg.isStreaming && msg.diagnostic_result && (
                          <InlineDiagnosisCard
                            diag={msg.diagnostic_result}
                            originalImagePreview={msg.originalImagePreview}
                            sessionId={sessionId}
                            lang={lang}
                            t={t}
                            onAskKvk={(diag) => setKvkModalDiag(diag)}
                          />
                        )}

                        {/* Inline Structured Summary Cards (Weather / Surveillance / Soil / Yield / Economics) */}
                        {!msg.isStreaming && msg.weather_result && (
                          <InlineWeatherCard weather={msg.weather_result} t={t} lang={lang} />
                        )}
                        {!msg.isStreaming && msg.surveillance_result && (
                          <InlineSurveillanceCard surveillance={msg.surveillance_result} t={t} />
                        )}
                        {!msg.isStreaming && msg.irrigation_result && (
                          <InlineIrrigationCard irrigation={msg.irrigation_result} t={t} lang={lang} />
                        )}
                        {!msg.isStreaming && msg.ecosystem_result && (
                          <InlineEcosystemCard ecosystem={msg.ecosystem_result} t={t} />
                        )}
                        {!msg.isStreaming && msg.soil_result && (
                          <InlineSoilCard soil={msg.soil_result} t={t} />
                        )}
                        {!msg.isStreaming && msg.yield_result && (
                          <InlineYieldCard yieldData={msg.yield_result} t={t} />
                        )}
                        {!msg.isStreaming && msg.economics_result && (
                          <InlineEconomicsCard economics={msg.economics_result} t={t} />
                        )}

                        {/* Key Recommendations */}
                        {!msg.isStreaming && msg.recommendations?.length > 0 && (
                          <div className="recommendations-block">
                            <div className="recommendations-heading">{t.recommendationsTitle}</div>
                            {msg.recommendations.map((rec, ri) => (
                              <div key={ri} className="recommendation-item-card">
                                <MarkdownLite text={rec} />
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Inline Expandable Source Citations */}
                        {!msg.isStreaming && msg.sources?.length > 0 && (
                          <InlineCitations sources={msg.sources} t={t} />
                        )}

                        {/* Statutory Disclaimer */}
                        {!msg.isStreaming && msg.disclaimer && (
                          <div className="statutory-callout">⚖️ {msg.disclaimer}</div>
                        )}

                        {/* Message Action Bar: Listen, Copy, Regenerate */}
                        {!msg.isStreaming && (
                          <div className="message-actions-strip">
                            <button
                              type="button"
                              className={`message-audio-btn ${speakingMsgId === msg.id ? 'speaking' : ''}`}
                              onClick={() => handleToggleSpeak(msg.id, msg)}
                            >
                              {speakingMsgId === msg.id ? <VolumeX size={14} /> : <Volume2 size={14} />}
                              <span>{speakingMsgId === msg.id ? t.stopReading : t.readAloud}</span>
                            </button>

                            <button
                              type="button"
                              className="message-audio-btn"
                              onClick={() => handleCopyMessage(msg)}
                            >
                              {copiedMsgId === msg.id ? <Check size={14} /> : <Copy size={14} />}
                              <span>{copiedMsgId === msg.id ? t.copied : t.copy}</span>
                            </button>

                            <button
                              type="button"
                              className="message-audio-btn"
                              onClick={() => handleRegenerate(idx)}
                              disabled={isLoading}
                            >
                              <RotateCcw size={14} />
                              <span>{msg.isError ? (lang === 'mr' ? 'पुन्हा प्रयत्न करा' : lang === 'hi' ? 'पुनः प्रयास करें' : 'Retry') : t.regenerate}</span>
                            </button>

                            <button
                              type="button"
                              className={`message-audio-btn ${msgFeedback[msg.id] === 'up' ? 'feedback-btn-active' : ''}`}
                              onClick={async () => {
                                setMsgFeedback((prev) => ({ ...prev, [msg.id]: 'up' }));
                                showToast(t.feedbackThanks || 'Thanks for your feedback!');
                                if (getAuthToken()) {
                                  fetch('/api/v1/experts/feedback', {
                                    method: 'POST',
                                    headers: authHeaders({ 'Content-Type': 'application/json' }),
                                    body: JSON.stringify({
                                      session_id: sessionId,
                                      crop_name: crop === 'auto' ? 'sugarcane' : crop,
                                      rating: 5,
                                      treatment_outcome: 'IMPROVED',
                                      feedback_text: 'Helpful response'
                                    })
                                  }).catch(() => {});
                                }
                              }}
                              title={t.helpful || 'Helpful'}
                              aria-label={t.helpful || 'Helpful'}
                            >
                              <ThumbsUp size={13} />
                            </button>

                            <button
                              type="button"
                              className={`message-audio-btn ${msgFeedback[msg.id] === 'down' ? 'feedback-btn-active' : ''}`}
                              onClick={async () => {
                                setMsgFeedback((prev) => ({ ...prev, [msg.id]: 'down' }));
                                showToast(t.feedbackThanks || 'Thanks for your feedback!');
                                if (getAuthToken()) {
                                  fetch('/api/v1/experts/feedback', {
                                    method: 'POST',
                                    headers: authHeaders({ 'Content-Type': 'application/json' }),
                                    body: JSON.stringify({
                                      session_id: sessionId,
                                      crop_name: crop === 'auto' ? 'sugarcane' : crop,
                                      rating: 2,
                                      treatment_outcome: 'NO_CHANGE',
                                      feedback_text: 'Needs clearer guidance'
                                    })
                                  }).catch(() => {});
                                }
                              }}
                              title={t.notHelpful || 'Not helpful'}
                              aria-label={t.notHelpful || 'Not helpful'}
                            >
                              <ThumbsDown size={13} />
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              ))}

              <div ref={feedEndRef} />
            </div>
          </div>

          {/* Unified Multimodal Bottom Composer */}
          <InputBar
            text={inputText}
            onTextChange={setInputText}
            onSend={() => handleSend()}
            onStopGenerating={handleStopGenerating}
            isLoading={isLoading}
            isUploading={isUploadingAttachments}
            attachedImages={attachedImages}
            onImagesAdd={handleImagesAdd}
            onRemoveImage={handleRemoveImage}
            attachedPdf={attachedPdf}
            onPdfAdd={handlePdfAdd}
            onRemovePdf={handleRemovePdf}
            crop={crop}
            onCropChange={setCrop}
            district={district}
            onDistrictChange={setDistrict}
            districtsList={districtsList}
            gpsLocation={gpsLocation}
            gpsStatus={gpsStatus}
            onUseGps={handleUseGps}
            onClearGps={handleClearGps}
            lang={lang}
            t={t}
            isListening={isListening}
            onToggleVoice={handleToggleVoice}
            voiceError={voiceError}
            onDismissVoiceError={() => setVoiceError('')}
            noticeMsg={composerNotice}
            onDismissNotice={() => setComposerNotice('')}
          />
        </div>
      </main>

      {/* My Farm & Memory Modal */}
      <FarmMemoryModal
        isOpen={showMemoryModal}
        onClose={() => setShowMemoryModal(false)}
        memory={memory}
        onSaveMemory={handleSaveMemory}
        onClearMemory={handleClearMemory}
        authUser={authUser}
        activeFarmId={activeFarmId}
        onSelectActiveFarm={setActiveFarmId}
        lang={lang}
        t={t}
        districtsList={districtsList}
      />

      <OnboardingModal
        isOpen={showOnboardingModal}
        onClose={() => setShowOnboardingModal(false)}
        t={t}
        lang={lang}
        onLangChange={setLang}
        memory={memory}
        onSaveMemory={handleSaveMemory}
        districtsList={districtsList}
      />

      <RemindersPopover
        isOpen={showReminders}
        onClose={() => setShowReminders(false)}
        authUser={authUser}
        t={t}
        onUnreadChange={setUnreadReminders}
      />

      {/* KVK Expert Consultation Modal */}
      <KvkModal
        isOpen={Boolean(kvkModalDiag)}
        onClose={() => setKvkModalDiag(null)}
        diagResult={kvkModalDiag}
        district={district}
        memory={memory}
        lang={lang}
        t={t}
      />

      <PortalAuthModal
        isOpen={showAuthModal}
        onClose={() => setShowAuthModal(false)}
        authUser={authUser}
        lang={lang}
        onAuthSuccess={(u) => {
          setAuthUser(u);
          if (u?.preferred_language) setLang(u.preferred_language);
        }}
      />

      <ProfileSettingsModal
        isOpen={showProfileModal}
        initialTab={profileModalTab}
        onClose={() => setShowProfileModal(false)}
        authUser={authUser}
        lang={lang}
        onLangChange={setLang}
        theme={theme}
        onThemeChange={setTheme}
        largeText={largeText}
        onLargeTextChange={setLargeText}
        onShowToast={showToast}
        onProfileUpdated={(updatedUser) => {
          setAuthUser(updatedUser);
          try {
            localStorage.setItem('pikvaidya_user', JSON.stringify(updatedUser));
          } catch (_e) {}
          if (updatedUser?.preferred_language) setLang(updatedUser.preferred_language);
        }}
        onOpenFarmMemory={() => setShowMemoryModal(true)}
        onLogout={async () => {
          try {
            const refresh = localStorage.getItem('pikvaidya_refresh_token');
            await fetch('/api/v1/auth/logout', {
              method: 'POST',
              headers: authHeaders({ 'Content-Type': 'application/json' }),
              credentials: 'include',
              body: JSON.stringify(refresh ? { refresh_token: refresh } : {})
            });
          } catch (_e) {}
          localStorage.removeItem('pikvaidya_token');
          localStorage.removeItem('pikvaidya_refresh_token');
          localStorage.removeItem('pikvaidya_user');
          setAuthUser(null);
        }}
        onAccountDeleted={() => {
          localStorage.removeItem('pikvaidya_token');
          localStorage.removeItem('pikvaidya_refresh_token');
          localStorage.removeItem('pikvaidya_user');
          setAuthUser(null);
          setThreads([]);
          handleNewChat();
        }}
      />

      {toastMsg && (
        <div className="pv-toast" role="status" aria-live="polite">
          {toastMsg}
        </div>
      )}
    </div>
  );
}
