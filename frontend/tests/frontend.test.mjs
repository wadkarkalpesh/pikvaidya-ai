import { describe, it, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_ROOT = path.resolve(__dirname, '..');
const SRC_ROOT = path.join(FRONTEND_ROOT, 'src');

// Lightweight localStorage mock for Node test environment
function createLocalStorageMock() {
  const store = new Map();
  return {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(String(key), String(value));
    },
    removeItem(key) {
      store.delete(String(key));
    },
    clear() {
      store.clear();
    },
    get length() {
      return store.size;
    },
    key(idx) {
      return Array.from(store.keys())[idx] ?? null;
    }
  };
}

globalThis.localStorage = createLocalStorageMock();

const { translations } = await import('../src/i18n/translations.js');
const {
  INDIC_LOCALE_CONFIG,
  getLangLocale,
  cleanTextForSpeech
} = await import('../src/utils/voiceAssistant.js');
const {
  DEFAULT_MEMORY,
  authHeaders,
  getClientKey,
  listThreads,
  loadThreadMessages,
  saveThreadLocally,
  removeThread,
  fetchFarmMemory,
  saveFarmMemory,
  clearFarmerMemory
} = await import('../src/utils/chatStorage.js');
const { findNearestDistrict } = await import('../src/utils/gpsTracker.js');

function collectLeafEntries(obj, prefix = '') {
  const entries = [];
  if (Array.isArray(obj)) {
    obj.forEach((item, idx) => {
      entries.push(...collectLeafEntries(item, `${prefix}[${idx}]`));
    });
    return entries;
  }
  if (obj && typeof obj === 'object') {
    for (const [key, val] of Object.entries(obj)) {
      const nextPrefix = prefix ? `${prefix}.${key}` : key;
      entries.push(...collectLeafEntries(val, nextPrefix));
    }
    return entries;
  }
  entries.push([prefix, obj]);
  return entries;
}

describe('1. i18n translations parity (en, mr, hi)', () => {
  it('contains en, mr, and hi locales with zero missing keys and non-empty strings', () => {
    for (const lang of ['en', 'mr', 'hi']) {
      assert.ok(translations[lang], `Missing translations.${lang}`);
    }

    const enEntries = new Map(collectLeafEntries(translations.en));
    const mrEntries = new Map(collectLeafEntries(translations.mr));
    const hiEntries = new Map(collectLeafEntries(translations.hi));

    for (const key of enEntries.keys()) {
      assert.ok(mrEntries.has(key), `Missing Marathi translation key: ${key}`);
      assert.ok(hiEntries.has(key), `Missing Hindi translation key: ${key}`);
    }
    for (const key of mrEntries.keys()) {
      assert.ok(enEntries.has(key), `Extra Marathi key missing in English: ${key}`);
    }
    for (const key of hiEntries.keys()) {
      assert.ok(enEntries.has(key), `Extra Hindi key missing in English: ${key}`);
    }

    for (const [lang, entries] of [
      ['en', enEntries],
      ['mr', mrEntries],
      ['hi', hiEntries]
    ]) {
      for (const [key, value] of entries.entries()) {
        assert.equal(typeof value, 'string', `Expected string at ${lang}.${key}`);
        assert.ok(value.trim().length > 0, `Empty translation string at ${lang}.${key}`);
      }
    }

    assert.equal(translations.en.clearMemoryBtn, 'Clear Memory');
    assert.equal(translations.mr.clearMemoryBtn, 'माहिती पुसा');
    assert.equal(translations.hi.clearMemoryBtn, 'याददाश्त मिटाएं');
  });
});

describe('2. voiceAssistant utilities', () => {
  it('cleanTextForSpeech strips markdown, code blocks, links, URLs, and emojis', () => {
    const raw = [
      '### 🌾 **Sugarcane Red Rot**',
      'Use [ICAR Guide](https://example.org/icar) or visit https://kvk.gov.in',
      '```js\nconsole.log("ignore");\n```',
      '> Spray *Carbendazim* in `morning` 🌱🌦️!'
    ].join('\n');

    const cleaned = cleanTextForSpeech(raw);
    assert.ok(cleaned.includes('Sugarcane Red Rot'));
    assert.ok(cleaned.includes('Use ICAR Guide'));
    assert.ok(cleaned.includes('Spray Carbendazim in morning'));
    assert.equal(cleaned.includes('https://'), false);
    assert.equal(cleaned.includes('console.log'), false);
    assert.equal(cleaned.includes('🌾'), false);
    assert.equal(cleaned.includes('🌱'), false);
    assert.equal(cleaned.includes('**'), false);
    assert.equal(cleaned.includes('###'), false);
  });

  it('cleanTextForSpeech preserves Devanagari speech text cleanly', () => {
    const marathi = '**ऊस तांबेरा**: प्रति लिटर पाण्यात *मॅन्कोझेब* मिसळा 🌱.';
    assert.equal(cleanTextForSpeech(marathi), 'ऊस तांबेरा : प्रति लिटर पाण्यात मॅन्कोझेब मिसळा .');
  });

  it('INDIC_LOCALE_CONFIG covers mr, hi, and en', () => {
    assert.deepEqual(Object.keys(INDIC_LOCALE_CONFIG).sort(), ['en', 'hi', 'mr']);
    assert.equal(INDIC_LOCALE_CONFIG.mr, 'mr-IN');
    assert.equal(INDIC_LOCALE_CONFIG.hi, 'hi-IN');
    assert.equal(INDIC_LOCALE_CONFIG.en, 'en-IN');
    assert.equal(getLangLocale('mr'), 'mr-IN');
    assert.equal(getLangLocale('hi'), 'hi-IN');
    assert.equal(getLangLocale('en'), 'en-IN');
  });
});

describe('3. chatStorage thread and farmer memory persistence', () => {
  beforeEach(() => {
    globalThis.localStorage.clear();
  });

  it('saves, lists, loads, and deletes conversation threads accurately', async () => {
    const sid = 'sess_test_1';
    const messages = [
      { id: 'u1', sender: 'user', text: 'Tomato leaf spots check' },
      { id: 'a1', sender: 'assistant', text: 'Apply Copper Oxychloride as advised.' }
    ];

    saveThreadLocally(sid, messages, { crop: 'tomato', district: 'nashik' });

    const threads = await listThreads();
    assert.equal(threads.length, 1);
    assert.equal(threads[0].session_id, sid);
    assert.equal(threads[0].crop, 'tomato');
    assert.equal(threads[0].title, 'Tomato leaf spots check');

    const loaded = await loadThreadMessages(sid);
    assert.ok(loaded);
    assert.equal(loaded.session_id, sid);
    assert.equal(loaded.messages.length, 2);
    assert.equal(loaded.messages[1].text, 'Apply Copper Oxychloride as advised.');

    const remaining = await removeThread(sid);
    assert.equal(remaining.length, 0);
    const loadedAfterDelete = await loadThreadMessages(sid);
    assert.equal(loadedAfterDelete, null);
  });

  it('saves, loads, and clears farmer memory cleanly', async () => {
    const customMemory = {
      farmer_name: 'Ramesh Patil',
      mobile: '9822012345',
      district: 'kolhapur',
      primary_crop: 'sugarcane',
      crop_variety: 'Co 86032',
      farm_size_acres: '3.5',
      soil_type: 'Black Cotton',
      irrigation: 'Drip',
      memory_consent: true,
      location_consent: true
    };

    const saved = await saveFarmMemory(customMemory);
    assert.equal(saved.farmer_name, 'Ramesh Patil');
    assert.ok(globalThis.localStorage.getItem('pikvaidya_farm_memory_v1'));

    const loaded = await fetchFarmMemory();
    assert.equal(loaded.farmer_name, 'Ramesh Patil');
    assert.equal(loaded.district, 'kolhapur');
    assert.equal(loaded.primary_crop, 'sugarcane');

    const cleared = clearFarmerMemory();
    assert.deepEqual(cleared, DEFAULT_MEMORY);
    assert.equal(globalThis.localStorage.getItem('pikvaidya_farm_memory_v1'), null);

    const loadedAfterClear = await fetchFarmMemory();
    assert.deepEqual(loadedAfterClear, DEFAULT_MEMORY);
  });

  it('generates stable client key and bearer auth headers when token exists', () => {
    const key1 = getClientKey();
    const key2 = getClientKey();
    assert.ok(key1 && key1.startsWith('client_'));
    assert.equal(key1, key2);

    globalThis.localStorage.setItem('pikvaidya_token', 'jwt_abc_123');
    assert.deepEqual(authHeaders({ 'X-Test': '1' }), {
      'X-Test': '1',
      Authorization: 'Bearer jwt_abc_123'
    });
  });
});

describe('4. Frontend architecture compliance', () => {
  it('legacy modal/panel files are removed from src/components', () => {
    const legacyFiles = [
      'ArtifactPanel.jsx',
      'OfflineGuideModal.jsx',
      'FarmModal.jsx',
      'ProfileModal.jsx'
    ];
    for (const file of legacyFiles) {
      const fullPath = path.join(SRC_ROOT, 'components', file);
      assert.equal(fs.existsSync(fullPath), false, `Legacy file should not exist: ${file}`);
    }
  });

  it('App.jsx, InputBar.jsx, and FarmMemoryModal.jsx satisfy streaming, multimodal, controls, and memory delete specs', () => {
    const appSrc = fs.readFileSync(path.join(SRC_ROOT, 'App.jsx'), 'utf8');
    const inputSrc = fs.readFileSync(path.join(SRC_ROOT, 'components', 'InputBar.jsx'), 'utf8');
    const memoryModalSrc = fs.readFileSync(
      path.join(SRC_ROOT, 'components', 'FarmMemoryModal.jsx'),
      'utf8'
    );
    const sidebarSrc = fs.readFileSync(path.join(SRC_ROOT, 'components', 'Sidebar.jsx'), 'utf8');

    // Streaming chat endpoint + multimodal payloads
    assert.ok(appSrc.includes('/api/v1/assistant/chat-stream'));
    assert.ok(appSrc.includes('pdf_base64'));
    assert.ok(appSrc.includes('images_base64'));
    assert.ok(inputSrc.includes('.pdf,application/pdf'));
    assert.ok(inputSrc.includes('multiple'));

    // Stop / Edit / Regenerate / Copy controls
    assert.ok(appSrc.includes('handleStopGenerating'));
    assert.ok(appSrc.includes('handleStartEdit'));
    assert.ok(appSrc.includes('handleRegenerate'));
    assert.ok(appSrc.includes('handleCopyMessage'));
    assert.ok(inputSrc.includes('onStopGenerating'));

    // Memory DELETE endpoint & controls
    assert.ok(memoryModalSrc.includes('/api/v1/assistant/memory'));
    assert.ok(memoryModalSrc.includes("method: 'DELETE'"));
    assert.ok(memoryModalSrc.includes('clearFarmerMemory'));
    assert.ok(appSrc.includes('FarmMemoryModal'));
    assert.ok(appSrc.includes('handleClearMemory'));

    // Ensure removed internal UI labels/components are not exposed
    for (const src of [appSrc, inputSrc, memoryModalSrc, sidebarSrc]) {
      assert.equal(src.includes('Edge WASM INT8'), false);
      assert.equal(src.includes('ArtifactPanel'), false);
    }

    // Redesign requirements: ErrorBoundary, sidebar search & saved chats, 6 suggested prompts, live GPS, 3 portals
    assert.ok(fs.existsSync(path.join(SRC_ROOT, 'components', 'ErrorBoundary.jsx')));
    assert.ok(fs.existsSync(path.join(SRC_ROOT, 'components', 'AdminPortal.jsx')));
    assert.ok(fs.existsSync(path.join(SRC_ROOT, 'components', 'TechnicalPortal.jsx')));
    assert.ok(fs.existsSync(path.join(SRC_ROOT, 'components', 'PortalAuthModal.jsx')));
    const mainSrc = fs.readFileSync(path.join(SRC_ROOT, 'main.jsx'), 'utf8');
    assert.ok(mainSrc.includes('/admin'));
    assert.ok(mainSrc.includes('/technical'));
    assert.ok(fs.existsSync(path.join(SRC_ROOT, 'components', 'ProfileSettingsModal.jsx')));
    assert.ok(sidebarSrc.includes('searchQuery'));
    assert.ok(sidebarSrc.includes('filteredThreads'));
    assert.ok(sidebarSrc.includes('confirmDeleteId'));
    assert.equal(translations.en.suggestions.length, 5);
    assert.equal(translations.mr.suggestions.length, 5);
    assert.equal(translations.hi.suggestions.length, 5);
    assert.ok(appSrc.includes('startLiveGpsWatch'));
    assert.ok(appSrc.includes('findNearestDistrict'));

    const sampleDistricts = [
      { id: 'pune', name: 'Pune', latitude: 18.5204, longitude: 73.8567 },
      { id: 'kolhapur', name: 'Kolhapur', latitude: 16.7050, longitude: 74.2433 },
      { id: 'nashik', name: 'Nashik', latitude: 19.9975, longitude: 73.7898 }
    ];
    assert.equal(findNearestDistrict(16.71, 74.25, sampleDistricts).id, 'kolhapur');
    assert.equal(findNearestDistrict(19.98, 73.80, sampleDistricts).id, 'nashik');
  });
});
