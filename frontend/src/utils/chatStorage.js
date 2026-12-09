/**
 * PikVaidya AI — Conversation Thread & Farm Memory Persistence
 * ============================================================
 * Syncs with backend assistant endpoints when available, with seamless
 * client-side fallback for guest sessions and offline resilience.
 */

const THREADS_KEY = 'pikvaidya_threads_v1';
const MEMORY_KEY = 'pikvaidya_farm_memory_v1';
const CLIENT_KEY_STORAGE = 'pikvaidya_client_key';

export function getClientKey() {
  try {
    let key = localStorage.getItem(CLIENT_KEY_STORAGE);
    if (!key) {
      key = `client_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem(CLIENT_KEY_STORAGE, key);
    }
    return key;
  } catch (_e) {
    return 'anonymous_client';
  }
}

export const DEFAULT_MEMORY = {
  farmer_name: '',
  mobile: '',
  district: 'pune',
  primary_crop: 'auto',
  crop_variety: '',
  sowing_date: '',
  farm_size_acres: '',
  soil_type: 'Black Cotton',
  irrigation: 'Drip',
  memory_consent: true,
  location_consent: true
};

export function getAuthToken() {
  try {
    return localStorage.getItem('pikvaidya_token') || localStorage.getItem('access_token') || null;
  } catch (_e) {
    return null;
  }
}

export function authHeaders(extra = {}) {
  const token = getAuthToken();
  return {
    ...extra,
    ...(token ? { Authorization: `Bearer ${token}` } : {})
  };
}

export function normalizeAssetUrl(path) {
  if (!path) return null;
  if (
    path.startsWith('data:') ||
    path.startsWith('blob:') ||
    path.startsWith('http://') ||
    path.startsWith('https://')
  ) {
    return path;
  }
  const clean = String(path).replace(/\\/g, '/').replace(/^\/+/, '');
  return `/${clean}`;
}

export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('Failed to read file'));
    reader.readAsDataURL(file);
  });
}

export async function compressImageFile(file, maxDimension = 1024, quality = 0.78) {
  if (!file || typeof document === 'undefined' || typeof Image === 'undefined') {
    return file;
  }
  if (!String(file.type || '').startsWith('image/') || file.size <= 180 * 1024) {
    return file;
  }
  try {
    const dataUrl = await fileToBase64(file);
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('Image decode failed'));
      el.src = dataUrl;
    });
    const ratio = Math.min(1, maxDimension / Math.max(img.width || 1, img.height || 1));
    const width = Math.max(1, Math.round((img.width || 1) * ratio));
    const height = Math.max(1, Math.round((img.height || 1) * ratio));
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return file;
    ctx.drawImage(img, 0, 0, width, height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));
    if (!blob || blob.size >= file.size) return file;
    const cleanName = (file.name || 'crop.jpg').replace(/\.[^.]+$/, '') + '.jpg';
    return new File([blob], cleanName, { type: 'image/jpeg', lastModified: Date.now() });
  } catch (_e) {
    return file;
  }
}

function readLocalThreads() {
  try {
    const raw = localStorage.getItem(THREADS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch (_e) {
    return [];
  }
}

function writeLocalThreads(threads) {
  try {
    const trimmed = threads.slice(0, 30);
    localStorage.setItem(THREADS_KEY, JSON.stringify(trimmed));
  } catch (_e) {
    // If quota exceeded due to previews, strip heavy image previews and retry
    try {
      const compact = threads.slice(0, 15).map((th) => ({
        ...th,
        messages: (th.messages || []).map((m) => ({
          ...m,
          images: undefined,
          image: undefined,
          pdf: m.pdf ? { name: m.pdf.name } : undefined
        }))
      }));
      localStorage.setItem(THREADS_KEY, JSON.stringify(compact));
    } catch (_err) {
      // Ignore storage failure
    }
  }
}

export async function listThreads() {
  const local = readLocalThreads();
  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return local;
  }

  try {
    const clientKey = getClientKey();
    const res = await fetch(
      `/api/v1/assistant/threads?client_key=${encodeURIComponent(clientKey)}`,
      { headers: authHeaders() }
    );
    if (res.ok) {
      const data = await res.json();
      const serverThreads = Array.isArray(data) ? data : (data.threads || data.items || []);
      // Merge server threads with local threads by session_id
      const byId = new Map();
      for (const l of local) {
        if (l.session_id) byId.set(l.session_id, l);
      }
      for (const s of serverThreads) {
        const sid = s.session_id || s.id;
        if (!sid) continue;
        const existing = byId.get(sid) || {};
        byId.set(sid, {
          ...existing,
          session_id: sid,
          title: s.title || s.preview || existing.title || 'Conversation',
          crop: s.active_crop || s.crop || existing.crop || 'auto',
          updated_at: s.updated_at || s.created_at || existing.updated_at || new Date().toISOString()
        });
      }
      const merged = Array.from(byId.values()).sort(
        (a, b) => new Date(b.updated_at || 0) - new Date(a.updated_at || 0)
      );
      return merged;
    }
  } catch (_e) {
    // Graceful fallback to local threads
  }
  return local;
}

export async function loadThreadMessages(sessionId) {
  const local = readLocalThreads().find((t) => t.session_id === sessionId);

  if (typeof navigator !== 'undefined' && navigator.onLine) {
    try {
      const res = await fetch(`/api/v1/assistant/threads/${encodeURIComponent(sessionId)}`, {
        headers: authHeaders()
      });
      if (res.ok) {
        const data = await res.json();
        const serverMsgs = data.messages || data.turns || [];
        if (Array.isArray(serverMsgs) && serverMsgs.length > 0) {
          return {
            session_id: sessionId,
            title: data.title || local?.title || 'Conversation',
            crop: data.active_crop || data.crop || local?.crop || 'auto',
            messages: serverMsgs.map((m) => ({
              id: m.id || `msg_${Math.random().toString(36).slice(2, 8)}`,
              sender: m.role === 'user' || m.sender === 'user' ? 'user' : 'assistant',
              text: m.content || m.text || m.reply || '',
              diagnostic_result: m.diagnostic_result || null,
              weather_result: m.weather_result || null,
              soil_result: m.soil_result || null,
              yield_result: m.yield_result || null,
              economics_result: m.economics_result || null,
              sources: m.sources || [],
              recommendations: m.key_recommendations || m.recommendations || [],
              disclaimer: m.statutory_disclaimer || m.disclaimer || ''
            }))
          };
        }
      }
    } catch (_e) {
      // Fallback to local thread
    }
  }

  return local || null;
}

export function saveThreadLocally(sessionId, messages, meta = {}) {
  if (!sessionId || !Array.isArray(messages) || messages.length === 0) return [];
  const existing = readLocalThreads();
  const firstUser = messages.find((m) => m.sender === 'user');
  const rawTitle = meta.title || firstUser?.text || firstUser?.pdf?.name || 'Leaf Consultation';
  const title = rawTitle.length > 48 ? `${rawTitle.slice(0, 48)}…` : rawTitle;

  const sanitizeMsgs = messages.map((m) => ({
    ...m,
    // Keep lightweight image previews (avoid storing multi-MB base64 duplicates)
    images: Array.isArray(m.images)
      ? m.images.map((img) => ({
          name: img.name,
          preview: img.preview && img.preview.startsWith('data:') && img.preview.length < 180000 ? img.preview : null
        }))
      : undefined
  }));

  const record = {
    session_id: sessionId,
    title,
    crop: meta.crop || 'auto',
    district: meta.district || 'pune',
    updated_at: new Date().toISOString(),
    messages: sanitizeMsgs
  };

  const next = [record, ...existing.filter((t) => t.session_id !== sessionId)];
  writeLocalThreads(next);
  return next;
}

export async function removeThread(sessionId) {
  const remaining = readLocalThreads().filter((t) => t.session_id !== sessionId);
  writeLocalThreads(remaining);

  if (typeof navigator !== 'undefined' && navigator.onLine) {
    try {
      const clientKey = getClientKey();
      await fetch(`/api/v1/assistant/threads/${encodeURIComponent(sessionId)}?client_key=${encodeURIComponent(clientKey)}`, {
        method: 'DELETE',
        headers: authHeaders()
      });
    } catch (_e) {
      // Ignore network error on best-effort delete
    }
  }
  return remaining;
}

export async function renameThread(sessionId, title) {
  const cleaned = String(title || '').trim().slice(0, 120);
  if (!cleaned) return readLocalThreads();
  const updated = readLocalThreads().map((t) =>
    t.session_id === sessionId ? { ...t, title: cleaned } : t
  );
  writeLocalThreads(updated);

  if (typeof navigator !== 'undefined' && navigator.onLine) {
    try {
      const clientKey = getClientKey();
      await fetch(
        `/api/v1/assistant/threads/${encodeURIComponent(sessionId)}?client_key=${encodeURIComponent(clientKey)}`,
        {
          method: 'PATCH',
          headers: authHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ title: cleaned, client_key: clientKey })
        }
      );
    } catch (_e) {
      // Ignore network error on best-effort rename
    }
  }
  return updated;
}

export async function fetchFarmMemory() {
  let local = { ...DEFAULT_MEMORY };
  try {
    const saved = localStorage.getItem(MEMORY_KEY);
    if (saved) {
      local = { ...DEFAULT_MEMORY, ...JSON.parse(saved) };
    }
  } catch (_e) {}

  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return local;
  }

  try {
    const clientKey = getClientKey();
    const res = await fetch(
      `/api/v1/assistant/memory?client_key=${encodeURIComponent(clientKey)}`,
      { headers: authHeaders() }
    );
    if (res.ok) {
      const data = await res.json();
      const merged = { ...local, ...data };
      try {
        localStorage.setItem(MEMORY_KEY, JSON.stringify(merged));
      } catch (_e) {}
      return merged;
    }
  } catch (_e) {
    // Graceful fallback
  }

  return local;
}

export async function saveFarmMemory(memoryData) {
  const payload = { ...DEFAULT_MEMORY, ...memoryData };
  try {
    localStorage.setItem(MEMORY_KEY, JSON.stringify(payload));
  } catch (_e) {}

  if (typeof navigator !== 'undefined' && navigator.onLine) {
    try {
      const clientKey = getClientKey();
      // Pass client_key as query param for anonymous sessions (no JWT needed)
      const url = `/api/v1/assistant/memory?client_key=${encodeURIComponent(clientKey)}`;
      await fetch(url, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ ...payload, client_session_key: clientKey })
      });
    } catch (_e) {
      // Graceful fallback: data is already saved locally above
    }
  }
  return payload;
}

export function clearFarmerMemory() {
  try {
    localStorage.removeItem(MEMORY_KEY);
  } catch (_e) {}
  return { ...DEFAULT_MEMORY };
}
