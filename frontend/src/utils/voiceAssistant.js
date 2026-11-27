/**
 * PikVaidya AI — Indic Voice Assistant Utility
 * ============================================
 * Provides Speech-to-Text (STT) and Text-to-Speech (TTS)
 * tailored for Marathi (mr-IN), Hindi (hi-IN), and Indian English (en-IN).
 */

// 1. Language code mapping
export const INDIC_LOCALE_CONFIG = {
  mr: 'mr-IN',
  hi: 'hi-IN',
  en: 'en-IN'
};

export const getLangLocale = (lang) => INDIC_LOCALE_CONFIG[lang] || INDIC_LOCALE_CONFIG.en;

// 2. Check browser Speech Recognition support
export const isSpeechRecognitionSupported = () => {
  if (typeof window === 'undefined') return false;
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
};

// 3. Speech Recognizer Factory (Deduplicated continuous + interim tracking)
export class IndicSpeechRecognizer {
  constructor({ onResult, onStart, onEnd, onError, lang = 'mr' }) {
    this.onResult = onResult;
    this.onStart = onStart;
    this.onEnd = onEnd;
    this.onError = onError;
    this.lang = lang;
    this.recognition = null;
    this.isListening = false;
    this.manualStop = false;
    this.resultsByIndex = new Map();
  }

  start() {
    if (!isSpeechRecognitionSupported()) {
      if (this.onError) {
        this.onError({ error: 'not-supported' });
      }
      return false;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.recognition = new SpeechRecognition();
    this.recognition.lang = getLangLocale(this.lang);
    this.recognition.continuous = true;
    this.recognition.interimResults = true;
    this.recognition.maxAlternatives = 1;
    this.manualStop = false;
    this.resultsByIndex.clear();

    this.recognition.onstart = () => {
      this.isListening = true;
      if (this.onStart) this.onStart();
    };

    this.recognition.onresult = (event) => {
      const startIndex = typeof event.resultIndex === 'number' ? event.resultIndex : 0;
      for (let i = startIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const text = res?.[0]?.transcript?.trim() || '';
        this.resultsByIndex.set(i, {
          isFinal: Boolean(res.isFinal),
          text
        });
      }

      const finalParts = [];
      const interimParts = [];
      const sortedIndices = Array.from(this.resultsByIndex.keys()).sort((a, b) => a - b);

      for (const idx of sortedIndices) {
        const entry = this.resultsByIndex.get(idx);
        if (!entry?.text) continue;
        if (entry.isFinal) {
          finalParts.push(entry.text);
        } else {
          interimParts.push(entry.text);
        }
      }

      if (this.onResult) {
        this.onResult({
          finalTranscript: finalParts.join(' ').trim(),
          interimTranscript: interimParts.join(' ').trim()
        });
      }
    };

    this.recognition.onerror = (event) => {
      this.isListening = false;
      if (this.onError) this.onError(event);
    };

    this.recognition.onend = () => {
      this.isListening = false;
      if (this.onEnd) this.onEnd();
    };

    try {
      this.recognition.start();
      return true;
    } catch (err) {
      this.isListening = false;
      if (this.onError) this.onError(err);
      return false;
    }
  }

  stop() {
    this.manualStop = true;
    this.isListening = false;
    if (this.recognition) {
      try {
        this.recognition.stop();
      } catch (_e) {
        // Ignore if already stopped
      }
    }
  }

  setLanguage(newLang) {
    this.lang = newLang;
    if (this.recognition) {
      this.recognition.lang = getLangLocale(newLang);
    }
  }
}

// 4. Clean Markdown formatting for natural TTS speech
export const cleanTextForSpeech = (text) => {
  if (!text) return '';
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/[*#_~`>|]/g, ' ')
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
};

// Cache voices across voiceschanged events
let cachedVoices = [];
if (typeof window !== 'undefined' && window.speechSynthesis) {
  const loadVoices = () => {
    try {
      cachedVoices = window.speechSynthesis.getVoices() || [];
    } catch (_e) {
      cachedVoices = [];
    }
  };
  loadVoices();
  if (typeof window.speechSynthesis.addEventListener === 'function') {
    window.speechSynthesis.addEventListener('voiceschanged', loadVoices);
  } else {
    window.speechSynthesis.onvoiceschanged = loadVoices;
  }
}

function selectVoiceForLang(lang) {
  if (typeof window === 'undefined' || !window.speechSynthesis) return null;
  const voices = window.speechSynthesis.getVoices();
  const pool = voices && voices.length > 0 ? voices : cachedVoices;
  if (!pool || pool.length === 0) return null;

  const targetLocale = getLangLocale(lang).toLowerCase();
  const langPrefix = lang.toLowerCase();

  // Exact locale match (e.g. mr-IN, hi-IN, en-IN)
  let match = pool.find((v) => v.lang && v.lang.toLowerCase() === targetLocale);
  if (match) return match;

  // Language prefix match (e.g. mr, hi, en)
  match = pool.find((v) => v.lang && v.lang.toLowerCase().startsWith(langPrefix));
  if (match) return match;

  // Marathi fallback to Hindi Devanagari voice if mr-IN voice is absent on device
  if (langPrefix === 'mr') {
    match = pool.find(
      (v) =>
        (v.lang && v.lang.toLowerCase().startsWith('hi')) ||
        (v.name && v.name.toLowerCase().includes('hindi'))
    );
    if (match) return match;
  }

  // English fallback to en-US / en-GB
  if (langPrefix === 'en') {
    match = pool.find((v) => v.lang && v.lang.toLowerCase().startsWith('en'));
    if (match) return match;
  }

  return null;
}

function splitIntoSpeechChunks(text, maxLen = 180) {
  const sentences = text
    .split(/(?<=[.!?।\n])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);

  const chunks = [];
  let current = '';

  for (const sentence of sentences) {
    if (sentence.length > maxLen) {
      if (current) {
        chunks.push(current);
        current = '';
      }
      const words = sentence.split(/\s+/);
      for (const word of words) {
        if ((current + ' ' + word).trim().length > maxLen) {
          if (current) chunks.push(current);
          current = word;
        } else {
          current = current ? `${current} ${word}` : word;
        }
      }
      if (current) {
        chunks.push(current);
        current = '';
      }
      continue;
    }

    if ((current + ' ' + sentence).trim().length > maxLen) {
      if (current) chunks.push(current);
      current = sentence;
    } else {
      current = current ? `${current} ${sentence}` : sentence;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

// 5. Text-To-Speech (Speech Synthesis) Engine
let activeSpeechSession = 0;

export const speakAgronomicText = (text, { lang = 'mr', onStart, onEnd, onError } = {}) => {
  if (typeof window === 'undefined' || !window.speechSynthesis) {
    if (onError) onError(new Error('Speech synthesis is not supported on this device.'));
    return false;
  }

  stopAgronomicSpeech();

  const cleanText = cleanTextForSpeech(text);
  if (!cleanText) {
    if (onEnd) onEnd();
    return false;
  }

  const sessionId = ++activeSpeechSession;
  const targetLocale = getLangLocale(lang);
  const chunks = splitIntoSpeechChunks(cleanText);
  if (chunks.length === 0) {
    if (onEnd) onEnd();
    return false;
  }

  const speakChunks = () => {
    if (sessionId !== activeSpeechSession) return;
    const selectedVoice = selectVoiceForLang(lang);
    let idx = 0;
    let startedNotified = false;

    const speakNext = () => {
      if (sessionId !== activeSpeechSession) return;
      if (idx >= chunks.length) {
        if (onEnd) onEnd();
        return;
      }

      const utterance = new SpeechSynthesisUtterance(chunks[idx]);
      utterance.lang = targetLocale;
      utterance.rate = 0.94;
      utterance.pitch = 1.0;
      if (selectedVoice) {
        utterance.voice = selectedVoice;
      }

      utterance.onstart = () => {
        if (!startedNotified) {
          startedNotified = true;
          if (onStart) onStart();
        }
      };

      utterance.onend = () => {
        if (sessionId !== activeSpeechSession) return;
        idx += 1;
        speakNext();
      };

      utterance.onerror = (e) => {
        if (sessionId !== activeSpeechSession) return;
        if (e?.error === 'interrupted' || e?.error === 'canceled') return;
        if (onError) onError(e);
      };

      window.speechSynthesis.speak(utterance);
    };

    speakNext();
  };

  // If voices are not yet loaded, wait briefly for voiceschanged before speaking
  const currentVoices = window.speechSynthesis.getVoices();
  if ((!currentVoices || currentVoices.length === 0) && typeof window.speechSynthesis.addEventListener === 'function') {
    let resolved = false;
    const onVoicesReady = () => {
      if (resolved) return;
      resolved = true;
      window.speechSynthesis.removeEventListener('voiceschanged', onVoicesReady);
      cachedVoices = window.speechSynthesis.getVoices() || [];
      speakChunks();
    };
    window.speechSynthesis.addEventListener('voiceschanged', onVoicesReady);
    setTimeout(() => {
      if (!resolved) {
        resolved = true;
        window.speechSynthesis.removeEventListener('voiceschanged', onVoicesReady);
        speakChunks();
      }
    }, 250);
  } else {
    speakChunks();
  }

  return true;
};

export const stopAgronomicSpeech = () => {
  activeSpeechSession += 1;
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    try {
      window.speechSynthesis.cancel();
    } catch (_e) {
      // Ignore cancel errors
    }
  }
};

export const isSpeaking = () => {
  if (typeof window === 'undefined' || !window.speechSynthesis) return false;
  return window.speechSynthesis.speaking;
};
