import {
  browseFolderApi,
  cancelSearchApi,
  clearCacheApi,
  fetchConfig,
  fetchSearchStatusApi,
  openFileApi,
  openFolderApi,
  refineSearchApi,
  startSearchApi,
  validateDirApi,
} from './api.js';
import { ICON_PATHS, svgIcon } from './icons.js';
import { buildCard, sortResults } from './ui/cards.js';
import { initDropdown } from './ui/dropdown.js';
import { createLightboxController } from './ui/lightbox.js';
import { createToastManager } from './ui/toast.js';
import { initTooltips } from './ui/tooltip.js';
import { exportResultsCsv, formatBytes, formatClockHMS, formatDurationHMS, stripQuotes, syncRangeVisual, uuidv4 } from './utils.js';

const LS_SEARCH_KEY = 'iss_search_id';
const LS_RECENT_DIRS = 'iss_recent_dirs';
const MAX_DOM_LOGS = 400;

const MODE_DESCRIPTIONS = {
  balanced: '65% structure, 35% color for general similarity',
  strict: '85% structure, 15% color for exact and resized duplicates',
  color: '35% structure, 65% color for matching palettes and tone',
  semantic: 'CLIP embeddings on the fly: matches objects, scenes, and poses',
  hybrid: '45% pHash, 15% color, 40% AI Semantic for balanced visual and semantic matches',
  text: 'Text-to-image search using CLIP embeddings',
};

// ── State ──
let allResults = [];
let visibleResults = [];
let truncatedTotal = null;
let queryType = 'image';
let queryFile = null;
let localQueryPath = '';
let queryPreviewUrl = '';
let queryMeta = { filename: '', width: 0, height: 0, file_size: 0, format: '' };
let searchMode = 'balanced';
let lastVisualMode = 'balanced';
let userPickedMode = false;
let fitMode = 'cover';
let autoScroll = true;
let activeSource = null;
let activeSearchId = null;
let isScanning = false;
let dirValidateTimer = null;
let elapsedTimer = null;
let scanStartMs = 0;
let confirmReturnFocus = null;

// ── DOM Refs ──
const $ = id => document.getElementById(id);
const sidebar = $('sidebar');
const sidebarToggleBtn = $('sidebar-toggle-btn');
const computeChip = $('compute-chip');
const computeText = $('compute-text');
const imageQueryWrap = $('image-query-wrap');
const textQueryWrap = $('text-query-wrap');
const textQueryInput = $('text-query-input');
const dropZone = $('drop-zone');
const previewWrap = $('preview-wrap');
const previewImg = $('preview-img');
const previewFilename = $('preview-filename');
const previewDims = $('preview-dims');
const clearBtn = $('clear-btn');
const fileInput = $('file-input');
const dirInput = $('dir-input');
const browseBtn = $('browse-btn');
const dirStatus = $('dir-status');
const recentWrap = $('recent-wrap');
const recentList = $('recent-list');
const modeDesc = $('mode-desc');
const thresholdSlider = $('threshold-slider');
const thresholdDisplay = $('threshold-display');
const threadsSlider = $('threads-slider');
const threadsDisplay = $('threads-display');
const orientToggle = $('orient-toggle');
const cacheToggle = $('cache-toggle');
const cacheBtn = $('cache-btn');
const cacheLabel = $('cache-label');
const searchBtn = $('search-btn');
const searchBtnIco = $('search-btn-ico');
const cancelBtn = $('cancel-btn');
const cancelLabel = $('cancel-label');
const spinner = $('spinner');
const btnLabel = $('btn-label');
const filterPanel = $('filter-panel');
const filterSlider = $('filter-slider');
const filterDisplay = $('filter-display');
const statsBar = $('stats-bar');
const statScanned = $('stat-scanned');
const statMatched = $('stat-matched');
const statElapsed = $('stat-elapsed');
const statCached = $('stat-cached');
const emptyState = $('empty-state');
const scanningEmpty = $('scanning-empty');
const resultsHeader = $('results-header');
const resultsGrid = $('results-grid');
const noResults = $('no-results');
const filteredEmpty = $('filtered-empty');
const filteredEmptyText = $('filtered-empty-text');
const resetFilterBtn = $('reset-filter-btn');
const resultsCount = $('results-count');
const copyPathsBtn = $('copy-paths-btn');
const exportCsvBtn = $('export-csv-btn');
const refineBar = $('refine-bar');
const refineInput = $('refine-input');
const refineSessionBtn = $('refine-session-btn');
const refineFolderBtn = $('refine-folder-btn');
const refineResetBtn = $('refine-reset-btn');
const logSection = $('log-section');
const logToggleBtn = $('log-toggle-btn');
const closeLogBtn = $('close-log-btn');
const logBox = $('log-box');
const logDot = $('log-dot');
const autoScrollBtn = $('auto-scroll-btn');
const autoScrollLabel = $('auto-scroll-label');
const clearLogBtn = $('clear-log-btn');
const progressWrap = $('progress-bar-wrap');
const progressFill = $('progress-bar-fill');
const progressText = $('progress-text');
const progressSpeed = $('progress-speed');
const reconnectBanner = $('reconnect-banner');
const reconnectTitle = $('reconnect-title');
const reconnectSubtitle = $('reconnect-subtitle');
const reconnectInfo = $('reconnect-info');
const reconnectYesBtn = $('reconnect-yes-btn');
const reconnectNoBtn = $('reconnect-no-btn');
const confirmModal = $('confirm-modal');
const confirmCancelBtn = $('confirm-cancel-btn');
const confirmOkBtn = $('confirm-ok-btn');

// ── Components ──
initTooltips($('custom-tooltip'));
const showToast = createToastManager($('toast-container'));
const sortDropdown = initDropdown({
  root: $('sort-dropdown'),
  trigger: $('sort-trigger'),
  menu: $('sort-menu'),
  labelEl: $('sort-label'),
  initialValue: 'score-desc',
  onChange: () => renderCards(),
});

async function copyText(text, msg = 'Copied file path.') {
  try {
    await navigator.clipboard.writeText(text);
    showToast(msg, 'success');
  } catch (_) {
    showToast('Clipboard copy failed.', 'error');
  }
}

async function handleOpenFolder(folder) {
  const resp = await openFolderApi(folder);
  if (!resp.ok) showToast('Could not open folder.', 'error');
}

async function handleOpenFile(path) {
  const resp = await openFileApi(path);
  if (!resp.ok) showToast('Could not locate file in Explorer.', 'error');
}

const lightbox = createLightboxController(
  {
    modal: $('lightbox'),
    closeBtn: $('lb-close-btn'),
    prevBtn: $('lb-prev-btn'),
    nextBtn: $('lb-next-btn'),
    badge: $('lb-badge'),
    titleName: $('lb-title-name'),
    counter: $('lb-counter'),
    qLabel: $('lb-q-label'),
    qBox: $('lb-q-box'),
    qImg: $('lb-q-img'),
    qText: $('lb-q-text'),
    qDims: $('lb-q-dims'),
    qName: $('lb-q-name'),
    qDetails: $('lb-q-details'),
    mImg: $('lb-m-img'),
    mDims: $('lb-m-dims'),
    mName: $('lb-m-name'),
    mDetails: $('lb-m-details'),
    mPath: $('lb-m-path'),
    sOverall: $('lb-s-overall'),
    sHash: $('lb-s-hash'),
    sColor: $('lb-s-color'),
    sSem: $('lb-s-sem'),
    pivotBtn: $('lb-pivot-btn'),
    copyBtn: $('lb-copy-btn'),
    folderBtn: $('lb-folder-btn'),
    explorerBtn: $('lb-explorer-btn'),
  },
  {
    getVisibleResults: () => visibleResults,
    getQueryContext: () => ({ queryType, previewUrl: queryPreviewUrl, text: textQueryInput.value.trim(), meta: queryMeta }),
    getSearchId: () => activeSearchId,
    onPivot: pivotSearchToResult,
    onCopy: p => copyText(p, 'Copied file path.'),
    onOpenFolder: handleOpenFolder,
    onOpenFile: handleOpenFile,
  }
);

function setLogOpen(open) {
  logSection.classList.toggle('open', open);
  logToggleBtn.classList.toggle('active', open);
  logToggleBtn.setAttribute('aria-expanded', String(open));
}

function startElapsedTimer(initialElapsedSec = 0) {
  stopElapsedTimer();
  scanStartMs = Date.now() - Math.max(0, initialElapsedSec) * 1000;
  statElapsed.textContent = formatDurationHMS((Date.now() - scanStartMs) / 1000);
  elapsedTimer = setInterval(() => {
    if (!isScanning) {
      stopElapsedTimer();
      return;
    }
    statElapsed.textContent = formatDurationHMS((Date.now() - scanStartMs) / 1000);
  }, 1000);
}

function stopElapsedTimer() {
  if (elapsedTimer) {
    clearInterval(elapsedTimer);
    elapsedTimer = null;
  }
}

sidebarToggleBtn.addEventListener('click', () => {
  const collapsed = sidebar.classList.toggle('collapsed');
  sidebarToggleBtn.setAttribute('aria-expanded', String(!collapsed));
});
logToggleBtn.addEventListener('click', () => setLogOpen(!logSection.classList.contains('open')));
closeLogBtn.addEventListener('click', () => setLogOpen(false));

// ── Query Type & Mode ──
function setVisualMode(mode) {
  searchMode = mode;
  lastVisualMode = mode;
  document.querySelectorAll('.mode-btn').forEach(b => {
    const isMatch = b.dataset.mode === mode;
    b.classList.toggle('active', isMatch);
    b.setAttribute('aria-checked', String(isMatch));
  });
  modeDesc.textContent = MODE_DESCRIPTIONS[mode] || '';
}

function setQueryType(nextType) {
  queryType = nextType;
  document.querySelectorAll('.query-tab').forEach(tab => {
    const active = tab.dataset.qtype === nextType;
    tab.classList.toggle('active', active);
    tab.setAttribute('aria-selected', String(active));
  });
  const isText = nextType === 'text';
  imageQueryWrap.style.display = isText ? 'none' : 'block';
  textQueryWrap.style.display = isText ? 'flex' : 'none';
  document.querySelectorAll('.mode-btn').forEach(btn => {
    const isSemantic = btn.dataset.mode === 'semantic';
    btn.disabled = isText && !isSemantic;
    if (isText) {
      btn.classList.toggle('active', isSemantic);
      btn.setAttribute('aria-checked', String(isSemantic));
    }
  });

  if (isText) {
    searchMode = 'text';
    modeDesc.textContent = MODE_DESCRIPTIONS.text;
    if (parseInt(thresholdSlider.value, 10) === 60) {
      thresholdSlider.value = 40;
      thresholdDisplay.textContent = '40%';
      syncRangeVisual(thresholdSlider);
    }
  } else {
    setVisualMode(lastVisualMode);
    if (parseInt(thresholdSlider.value, 10) === 40) {
      thresholdSlider.value = 60;
      thresholdDisplay.textContent = '60%';
      syncRangeVisual(thresholdSlider);
    }
  }
}

document.querySelectorAll('.query-tab').forEach(tab => {
  tab.addEventListener('click', () => setQueryType(tab.dataset.qtype));
});

const modeButtons = Array.from(document.querySelectorAll('.mode-btn'));
modeButtons.forEach((btn, idx) => {
  btn.addEventListener('click', () => {
    userPickedMode = true;
    if (queryType === 'text') setQueryType('image');
    setVisualMode(btn.dataset.mode);
  });
  btn.addEventListener('keydown', e => {
    if (!['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key)) return;
    const enabled = modeButtons.filter(b => !b.disabled);
    const cur = enabled.indexOf(btn);
    if (cur === -1 || enabled.length < 2) return;
    e.preventDefault();
    const delta = (e.key === 'ArrowRight' || e.key === 'ArrowDown') ? 1 : -1;
    const next = enabled[(cur + delta + enabled.length) % enabled.length];
    next.focus();
    userPickedMode = true;
    if (queryType === 'text') setQueryType('image');
    setVisualMode(next.dataset.mode);
  });
});

textQueryInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && (e.ctrlKey || !e.shiftKey)) {
    e.preventDefault();
    if (!searchBtn.disabled) searchBtn.click();
  }
});

// ── Image Upload & Paste ──
function revokePreviewBlob() {
  if (queryPreviewUrl && queryPreviewUrl.startsWith('blob:')) URL.revokeObjectURL(queryPreviewUrl);
  queryPreviewUrl = '';
}

function setFile(f) {
  if (queryType === 'text') setQueryType('image');
  revokePreviewBlob();
  queryFile = f;
  localQueryPath = '';
  queryPreviewUrl = URL.createObjectURL(f);
  previewImg.src = queryPreviewUrl;
  dropZone.style.display = 'none';
  previewWrap.style.display = 'block';
  previewFilename.textContent = f.name || 'clipboard-image.png';
  previewFilename.setAttribute('data-tooltip', f.name || 'clipboard-image.png');
  previewDims.textContent = formatBytes(f.size);
  queryMeta = {
    filename: f.name || 'clipboard-image.png',
    width: 0,
    height: 0,
    file_size: f.size || 0,
    format: (f.type || '').replace('image/', '').toUpperCase(),
  };
  previewImg.onload = () => {
    if (previewImg.naturalWidth) {
      queryMeta.width = previewImg.naturalWidth;
      queryMeta.height = previewImg.naturalHeight;
      previewDims.textContent = `${queryMeta.width}×${queryMeta.height} · ${formatBytes(queryMeta.file_size)}`;
    }
  };
}

function setRestoredQuery(thumbB64, meta, qText) {
  revokePreviewBlob();
  queryFile = null;
  localQueryPath = '';
  if (qText) {
    setQueryType('text');
    textQueryInput.value = qText;
    queryMeta = meta || queryMeta;
    return;
  }
  if (!thumbB64) return;
  queryPreviewUrl = `data:image/jpeg;base64,${thumbB64}`;
  previewImg.src = queryPreviewUrl;
  dropZone.style.display = 'none';
  previewWrap.style.display = 'block';
  queryMeta = meta || queryMeta;
  previewFilename.textContent = queryMeta.filename || 'Restored query';
  previewFilename.setAttribute('data-tooltip', queryMeta.filename || 'Restored query');
  previewDims.textContent = queryMeta.width ? `${queryMeta.width}×${queryMeta.height} · ${formatBytes(queryMeta.file_size)}` : '';
}

function clearQueryImage() {
  revokePreviewBlob();
  queryFile = null;
  localQueryPath = '';
  fileInput.value = '';
  previewImg.src = '';
  previewWrap.style.display = 'none';
  dropZone.style.display = 'flex';
  queryMeta = { filename: '', width: 0, height: 0, file_size: 0, format: '' };
}

function pivotSearchToResult(r) {
  setQueryType('image');
  revokePreviewBlob();
  queryFile = null;
  localQueryPath = r.path;
  queryPreviewUrl = `/api/image?search_id=${encodeURIComponent(activeSearchId)}&path=${encodeURIComponent(r.path)}`;
  previewImg.src = queryPreviewUrl;
  dropZone.style.display = 'none';
  previewWrap.style.display = 'block';
  queryMeta = {
    filename: r.filename,
    width: r.width || 0,
    height: r.height || 0,
    file_size: r.file_size || 0,
    format: r.format || '',
  };
  previewFilename.textContent = r.filename;
  previewFilename.setAttribute('data-tooltip', r.filename);
  previewDims.textContent = r.width ? `${r.width}×${r.height} · ${formatBytes(r.file_size)}` : '';
  showToast(`Loaded "${r.filename}" as query image. Click Search Images to pivot.`, 'info');
}

dropZone.addEventListener('click', () => fileInput.click());
dropZone.addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInput.click(); }
});
dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag-over'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  const f = e.dataTransfer.files[0];
  if (f && f.type.startsWith('image/')) setFile(f);
  else if (f) showToast('Drop an image file (JPG, PNG, WEBP, HEIC, GIF, or TIFF).', 'warn');
});
fileInput.addEventListener('change', () => { if (fileInput.files[0]) setFile(fileInput.files[0]); });
clearBtn.addEventListener('click', clearQueryImage);

window.addEventListener('paste', e => {
  const items = e.clipboardData && e.clipboardData.items;
  if (!items) return;
  for (const item of items) {
    if (item.type && item.type.startsWith('image/')) {
      const blob = item.getAsFile();
      if (blob) {
        const ext = (item.type.split('/')[1] || 'png').replace('jpeg', 'jpg');
        setFile(new File([blob], `pasted-image.${ext}`, { type: item.type }));
        showToast('Pasted image from clipboard.', 'success');
        e.preventDefault();
        return;
      }
    }
  }
});

// ── Directory & Recents ──
function loadRecentDirs() {
  try { return JSON.parse(localStorage.getItem(LS_RECENT_DIRS) || '[]'); } catch (_) { return []; }
}
function saveRecentDir(dir) {
  if (!dir) return;
  const list = [dir, ...loadRecentDirs().filter(d => d.toLowerCase() !== dir.toLowerCase())].slice(0, 6);
  localStorage.setItem(LS_RECENT_DIRS, JSON.stringify(list));
  renderRecentDirs();
}
function renderRecentDirs() {
  const list = loadRecentDirs();
  recentList.innerHTML = '';
  if (!list.length) { recentWrap.style.display = 'none'; return; }
  recentWrap.style.display = 'flex';
  list.forEach(dir => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'recent-chip';
    chip.setAttribute('data-tooltip', dir);
    chip.textContent = dir;
    chip.addEventListener('click', () => { dirInput.value = dir; validateDirectory(dir); });
    recentList.appendChild(chip);
  });
}

async function validateDirectory(raw) {
  const cleaned = stripQuotes(raw);
  if (cleaned !== dirInput.value) dirInput.value = cleaned;
  if (!cleaned) {
    dirStatus.className = '';
    dirStatus.textContent = 'Includes all subfolders recursively';
    return false;
  }
  try {
    const data = await validateDirApi(cleaned);
    dirStatus.innerHTML = '';
    if (data.valid) {
      dirStatus.className = 'ok';
      dirStatus.appendChild(svgIcon(ICON_PATHS.check, 'ico ico-sm'));
      dirStatus.appendChild(document.createTextNode('Folder ready to scan'));
      return true;
    }
    dirStatus.className = 'bad';
    dirStatus.appendChild(svgIcon(ICON_PATHS.error, 'ico ico-sm'));
    dirStatus.appendChild(document.createTextNode(data.error || 'Folder not found'));
    return false;
  } catch (_) {
    return true;
  }
}

dirInput.addEventListener('input', () => {
  clearTimeout(dirValidateTimer);
  dirValidateTimer = setTimeout(() => validateDirectory(dirInput.value), 320);
});
dirInput.addEventListener('blur', () => { dirInput.value = stripQuotes(dirInput.value); });
dirInput.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); if (!searchBtn.disabled) searchBtn.click(); }
});

browseBtn.addEventListener('click', async () => {
  browseBtn.disabled = true;
  const span = browseBtn.querySelector('span');
  if (span) span.textContent = 'Opening…';
  try {
    const data = await browseFolderApi(dirInput.value);
    if (data.path) { dirInput.value = data.path; validateDirectory(data.path); }
    else if (data.error) showToast(data.error, 'warn');
  } catch (_) {
    showToast('Could not open folder picker.', 'error');
  } finally {
    browseBtn.disabled = false;
    if (span) span.textContent = 'Browse';
  }
});

// ── Sliders & View Toggles ──
document.querySelectorAll('.preset-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    thresholdSlider.value = chip.dataset.thresh;
    thresholdDisplay.textContent = chip.dataset.thresh + '%';
    syncRangeVisual(thresholdSlider);
  });
});
thresholdSlider.addEventListener('input', () => { thresholdDisplay.textContent = thresholdSlider.value + '%'; syncRangeVisual(thresholdSlider); });
threadsSlider.addEventListener('input', () => { threadsDisplay.textContent = threadsSlider.value; syncRangeVisual(threadsSlider); });
filterSlider.addEventListener('input', () => {
  filterDisplay.textContent = filterSlider.value + '%';
  syncRangeVisual(filterSlider);
  renderCards();
});
[thresholdSlider, threadsSlider, filterSlider].forEach(syncRangeVisual);

resetFilterBtn.addEventListener('click', () => {
  filterSlider.value = 0;
  filterDisplay.textContent = '0%';
  syncRangeVisual(filterSlider);
  renderCards();
});

document.querySelectorAll('[data-fit]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('[data-fit]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    fitMode = btn.dataset.fit;
    document.querySelectorAll('.card-img-wrap').forEach(w => w.classList.toggle('fit-contain', fitMode === 'contain'));
  });
});
document.querySelectorAll('[data-size]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('[data-size]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    document.documentElement.style.setProperty('--card-min', btn.dataset.size + 'px');
  });
});

// ── Logs & Results Rendering ──
function appendLog(text, cls = '', ts = '') {
  const line = document.createElement('div');
  line.className = 'log-line' + (cls ? ' ' + cls : '');
  const timeEl = document.createElement('span');
  timeEl.className = 'log-ts';
  timeEl.textContent = `[${ts || formatClockHMS()}]`;
  const msgEl = document.createElement('span');
  msgEl.className = 'log-msg';
  msgEl.textContent = text;
  line.append(timeEl, msgEl);
  logBox.appendChild(line);
  while (logBox.childElementCount > MAX_DOM_LOGS) logBox.firstElementChild.remove();
  if (autoScroll) logBox.scrollTop = logBox.scrollHeight;
}
autoScrollBtn.addEventListener('click', () => {
  autoScroll = !autoScroll;
  autoScrollLabel.textContent = `Auto-scroll: ${autoScroll ? 'ON' : 'OFF'}`;
});
clearLogBtn.addEventListener('click', () => { logBox.innerHTML = ''; });

function showMain(state) {
  emptyState.style.display = state === 'empty' ? 'flex' : 'none';
  scanningEmpty.style.display = state === 'scanning-empty' ? 'flex' : 'none';
  noResults.style.display = state === 'no-results' ? 'flex' : 'none';
  filteredEmpty.style.display = state === 'filtered-empty' ? 'flex' : 'none';
  resultsHeader.style.display = (state === 'results' || state === 'scanning' || state === 'filtered-empty') ? 'flex' : 'none';
  resultsGrid.style.display = (state === 'results' || state === 'scanning') ? 'grid' : 'none';
  const showRefine = !isScanning && activeSearchId && (state === 'results' || state === 'filtered-empty' || state === 'no-results');
  refineBar.style.display = showRefine ? 'flex' : 'none';
}

function updateResultsCountLabel(shownCount) {
  const total = allResults.length;
  if (isScanning) {
    resultsCount.textContent = `${shownCount.toLocaleString()} match${shownCount !== 1 ? 'es' : ''} shown (${total.toLocaleString()} found so far…)`;
  } else if (truncatedTotal && truncatedTotal > total) {
    resultsCount.textContent = `Showing ${shownCount.toLocaleString()} of top ${total.toLocaleString()} matches (${truncatedTotal.toLocaleString()} total found)`;
  } else if (shownCount < total) {
    resultsCount.textContent = `Showing ${shownCount.toLocaleString()} of ${total.toLocaleString()} matches`;
  } else {
    resultsCount.textContent = `${total.toLocaleString()} match${total !== 1 ? 'es' : ''} found`;
  }
}

function renderCards() {
  const min = parseInt(filterSlider.value, 10) || 0;
  const items = sortResults(allResults, min, sortDropdown.getValue());
  visibleResults = items;
  resultsGrid.innerHTML = '';
  updateResultsCountLabel(items.length);

  if (allResults.length === 0) {
    showMain(isScanning ? 'scanning-empty' : 'no-results');
    return;
  }
  if (items.length === 0) {
    filteredEmptyText.textContent = `${allResults.length.toLocaleString()} match${allResults.length !== 1 ? 'es' : ''} found, all below the ≥ ${filterSlider.value}% live filter.`;
    showMain('filtered-empty');
    return;
  }
  showMain(isScanning ? 'scanning' : 'results');
  const frag = document.createDocumentFragment();
  items.forEach(r =>
    frag.appendChild(
      buildCard(r, fitMode, {
        onInspect: lightbox.openByPath,
        onPivot: pivotSearchToResult,
        onCopy: p => copyText(p, 'Copied file path.'),
        onOpenFolder: handleOpenFolder,
        onOpenFile: handleOpenFile,
      })
    )
  );
  resultsGrid.appendChild(frag);
}

function appendLiveMatch(r) {
  if (allResults.some(x => x.path === r.path)) return;
  allResults.push(r);
  const min = parseInt(filterSlider.value, 10) || 0;
  if (r.score >= min) renderCards();
  else updateResultsCountLabel(visibleResults.length);
}

copyPathsBtn.addEventListener('click', () => {
  if (!visibleResults.length) { showToast('No visible results to copy.', 'warn'); return; }
  copyText(visibleResults.map(r => r.path).join('\n'), `Copied ${visibleResults.length} path(s).`);
});

exportCsvBtn.addEventListener('click', () => {
  if (!visibleResults.length) { showToast('No visible results to export.', 'warn'); return; }
  exportResultsCsv(visibleResults);
  showToast(`Exported ${visibleResults.length} results to CSV.`, 'success');
});

// ── Post-Session AI Refinement ──
refineSessionBtn.addEventListener('click', async () => {
  if (!activeSearchId || isScanning) return;
  const promptText = refineInput.value.trim();
  const refineMode = promptText ? 'text' : 'semantic';
  if (!promptText && !queryFile && !localQueryPath && !queryPreviewUrl) {
    showToast('Enter a text prompt or load a query image to refine results.', 'warn');
    return;
  }

  refineSessionBtn.disabled = true;
  const span = refineSessionBtn.querySelector('span');
  if (span) span.textContent = 'Running AI…';

  const fd = new FormData();
  fd.append('search_id', activeSearchId);
  fd.append('refine_mode', refineMode);
  if (promptText) fd.append('query_text', promptText);
  else if (queryFile) fd.append('image', queryFile);
  else if (localQueryPath) fd.append('local_image_path', localQueryPath);

  try {
    const data = await refineSearchApi(fd);
    allResults = data.results || [];
    filterSlider.value = 0;
    filterDisplay.textContent = '0%';
    syncRangeVisual(filterSlider);
    refineResetBtn.style.display = 'inline-flex';
    renderCards();
    showToast(`AI refined ${allResults.length} result(s) in ${formatDurationHMS(data.elapsed)} (${data.device}).`, 'success');
    refreshConfig();
  } catch (err) {
    showToast(err.message || 'AI refinement failed.', 'error');
  } finally {
    refineSessionBtn.disabled = false;
    if (span) span.textContent = 'Refine Results';
  }
});

refineFolderBtn.addEventListener('click', () => {
  if (isScanning) return;
  const promptText = refineInput.value.trim();
  if (promptText) {
    setQueryType('text');
    textQueryInput.value = promptText;
  } else {
    setQueryType('image');
    setVisualMode('semantic');
  }
  searchBtn.click();
});

refineResetBtn.addEventListener('click', async () => {
  if (!activeSearchId) return;
  const fd = new FormData();
  fd.append('search_id', activeSearchId);
  fd.append('reset', 'true');
  try {
    const data = await refineSearchApi(fd);
    allResults = data.results || [];
    refineResetBtn.style.display = 'none';
    refineInput.value = '';
    renderCards();
    showToast('Restored original session results.', 'info');
  } catch (_) { }
});

refineInput.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); refineSessionBtn.click(); }
});

// ── SSE Connection & Search ──
function setBusyUI(busy, label = 'Searching…') {
  isScanning = busy;
  searchBtn.disabled = busy;
  spinner.style.display = busy ? 'block' : 'none';
  searchBtnIco.style.display = busy ? 'none' : 'inline-block';
  btnLabel.textContent = busy ? label : 'Search Images';
  cancelBtn.style.display = busy ? 'flex' : 'none';
}

function applySnapshot(snap) {
  activeSearchId = snap.search_id;
  reconnectBanner.style.display = 'none';
  if ((snap.query_thumb || snap.query_text) && !queryFile && !localQueryPath) {
    setRestoredQuery(snap.query_thumb, snap.query_meta, snap.query_text);
  }
  if (snap.mode && snap.mode !== 'text') {
    setVisualMode(snap.mode);
  }
  if (snap.directory && !dirInput.value.trim()) dirInput.value = snap.directory;
  if (typeof snap.threshold === 'number') {
    thresholdSlider.value = snap.threshold;
    thresholdDisplay.textContent = snap.threshold + '%';
    syncRangeVisual(thresholdSlider);
    filterSlider.value = snap.threshold;
    filterDisplay.textContent = snap.threshold + '%';
    syncRangeVisual(filterSlider);
  }

  logBox.innerHTML = '';
  (snap.logs || []).forEach(entry => appendLog(entry.text, entry.cls, entry.ts));
  allResults = snap.results || [];
  truncatedTotal = snap.truncated ? snap.matched_count : null;

  statsBar.style.display = 'grid';
  statScanned.textContent = (snap.total_scanned || 0).toLocaleString();
  statMatched.textContent = (snap.matched_count || 0).toLocaleString();
  statElapsed.textContent = formatDurationHMS(snap.elapsed || 0);
  statCached.textContent = (snap.cache_hits || 0).toLocaleString();

  filterPanel.style.display = 'block';
  progressWrap.style.display = 'flex';
  const pct = snap.total_files ? Math.round((snap.total_scanned / snap.total_files) * 100) : 0;
  progressFill.style.width = pct + '%';
  progressText.textContent = `${(snap.total_scanned || 0).toLocaleString()} / ${(snap.total_files || 0).toLocaleString()}`;

  if (snap.status === 'running') {
    setBusyUI(true, 'Searching…');
    setLogOpen(true);
    startElapsedTimer(snap.elapsed || 0);
    logDot.className = 'log-dot live';
  } else {
    stopElapsedTimer();
    setBusyUI(false);
    setLogOpen(false);
    logDot.className = snap.status === 'cancelled' ? 'log-dot cancelled' : 'log-dot done';
    progressSpeed.textContent = snap.status === 'cancelled' ? 'Cancelled' : `Done in ${formatDurationHMS(snap.elapsed || 0)}`;
    localStorage.removeItem(LS_SEARCH_KEY);
  }
  renderCards();
}

function attachSSE(searchId) {
  if (activeSource) { activeSource.close(); activeSource = null; }
  activeSearchId = searchId;
  localStorage.setItem(LS_SEARCH_KEY, searchId);

  const es = new EventSource(`/api/search/stream/${encodeURIComponent(searchId)}`);
  activeSource = es;

  es.addEventListener('snapshot', e => {
    const snap = JSON.parse(e.data);
    applySnapshot(snap);
    if (snap.status !== 'running') { es.close(); activeSource = null; }
  });

  es.addEventListener('start', e => {
    const d = JSON.parse(e.data);
    if ((d.query_thumb || d.query_text) && !queryFile && !localQueryPath) {
      setRestoredQuery(d.query_thumb, d.query_meta, d.query_text);
    }
    appendLog(`[START] Scanning ${dirInput.value}`, '', d.ts);
  });

  es.addEventListener('phase', e => {
    const d = JSON.parse(e.data);
    const msgMap = {
      discover: '[PHASE] Discovering image files...',
      ai_load: '[PHASE] Loading AI vision model...',
      compare: '[PHASE] Comparing images...',
    };
    appendLog(msgMap[d.phase] || `[PHASE] ${d.phase}`, 'phase', d.ts);
  });

  es.addEventListener('dir', e => {
    const d = JSON.parse(e.data);
    appendLog(`[DIR] ${d.directory} (${d.found_so_far} found)`, 'dir', d.ts);
  });

  es.addEventListener('discover_done', e => {
    const d = JSON.parse(e.data);
    appendLog(`[FOUND] ${d.total.toLocaleString()} image(s) across ${d.dirs.toLocaleString()} folder(s)`, d.total === 0 ? 'warn' : '', d.ts);
    progressText.textContent = `0 / ${d.total.toLocaleString()}`;
  });

  es.addEventListener('warn', e => {
    const d = JSON.parse(e.data);
    appendLog(`[WARN] Skipped ${d.path}: ${d.error}`, 'warn', d.ts);
  });

  es.addEventListener('progress', e => {
    const d = JSON.parse(e.data);
    progressFill.style.width = d.percent + '%';
    progressText.textContent = `${d.scanned.toLocaleString()} / ${d.total.toLocaleString()} (${d.percent}%)`;
    progressSpeed.textContent = `${d.speed} img/s · ${formatDurationHMS(d.eta)} left`;
    statsBar.style.display = 'grid';
    statScanned.textContent = d.scanned.toLocaleString();
    statMatched.textContent = d.matched.toLocaleString();
    if (typeof d.elapsed === 'number') statElapsed.textContent = formatDurationHMS(d.elapsed);
    statCached.textContent = (d.cache_hits || 0).toLocaleString();
  });

  es.addEventListener('match', e => {
    const r = JSON.parse(e.data);
    appendLog(`[MATCH] ${r.score}%  ${r.path}`, 'match', r.ts);
    appendLiveMatch(r);
  });

  es.addEventListener('done', e => {
    const d = JSON.parse(e.data);
    truncatedTotal = d.truncated ? d.total_matched : null;
    allResults = d.results || [];
    isScanning = false;
    stopElapsedTimer();

    logDot.className = 'log-dot done';
    progressFill.style.width = '100%';
    progressText.textContent = `${d.total_scanned.toLocaleString()} / ${d.total_scanned.toLocaleString()}`;
    progressSpeed.textContent = `Done in ${formatDurationHMS(d.elapsed)}`;

    statScanned.textContent = d.total_scanned.toLocaleString();
    statMatched.textContent = d.total_matched.toLocaleString();
    statElapsed.textContent = formatDurationHMS(d.elapsed);
    statCached.textContent = (d.cache_hits || 0).toLocaleString();
    statsBar.style.display = 'grid';
    filterPanel.style.display = 'block';
    refineResetBtn.style.display = 'none';

    const hms = formatDurationHMS(d.elapsed);
    appendLog(`[DONE] ${d.total_matched.toLocaleString()} match(es) in ${hms}`, 'done', d.ts);
    if (d.error_count > 0) {
      showToast(`Finished with ${d.error_count} skipped file(s).`, 'warn', {
        actionLabel: 'Open log',
        onAction: () => setLogOpen(true),
      });
    } else {
      showToast(`Found ${d.total_matched.toLocaleString()} match(es) in ${hms}.`, 'success');
    }

    setBusyUI(false);
    setLogOpen(false);
    renderCards();
    localStorage.removeItem(LS_SEARCH_KEY);
    refreshConfig();
    es.close();
    activeSource = null;
  });

  es.addEventListener('cancelled', e => {
    const d = JSON.parse(e.data);
    isScanning = false;
    stopElapsedTimer();
    logDot.className = 'log-dot cancelled';
    progressSpeed.textContent = 'Cancelled';
    statElapsed.textContent = formatDurationHMS(d.elapsed || 0);
    filterPanel.style.display = 'block';
    appendLog('[CANCEL] Search cancelled by user.', 'cancel', d.ts);
    showToast(`Search cancelled. Keeping ${allResults.length} partial match(es).`, 'warn');
    setBusyUI(false);
    setLogOpen(false);
    renderCards();
    localStorage.removeItem(LS_SEARCH_KEY);
    es.close();
    activeSource = null;
  });

  es.addEventListener('error', e => {
    let msg = 'Search stream error.';
    let ts = '';
    try {
      const parsed = JSON.parse(e.data);
      msg = parsed.message || msg;
      ts = parsed.ts || '';
    } catch (_) { }
    isScanning = false;
    stopElapsedTimer();
    logDot.className = 'log-dot cancelled';
    appendLog('[ERROR] ' + msg, 'error', ts);
    showToast(msg, 'error');
    setBusyUI(false);
    localStorage.removeItem(LS_SEARCH_KEY);
    es.close();
    activeSource = null;
  });

  es.onerror = () => {
    if (es.readyState === EventSource.CLOSED) return;
    isScanning = false;
    stopElapsedTimer();
    logDot.className = 'log-dot cancelled';
    appendLog('[ERROR] Connection lost.', 'error');
    setBusyUI(false);
    activeSource = null;
  };
}

searchBtn.addEventListener('click', async () => {
  const textPrompt = textQueryInput.value.trim();
  if (queryType === 'text') {
    if (!textPrompt) { showToast('Enter a text description to search for.', 'warn'); textQueryInput.focus(); return; }
  } else if (!queryFile && !localQueryPath) {
    showToast('Add a query image first (click, drop, or press Ctrl+V).', 'warn');
    return;
  }

  const dir = stripQuotes(dirInput.value);
  dirInput.value = dir;
  if (!dir) { showToast('Enter or browse to a folder to scan.', 'warn'); dirInput.focus(); return; }

  allResults = [];
  visibleResults = [];
  truncatedTotal = null;
  refineBar.style.display = 'none';
  refineResetBtn.style.display = 'none';
  isScanning = true;
  setBusyUI(true, 'Starting…');
  cancelBtn.disabled = false;
  cancelLabel.textContent = 'Cancel Search';

  filterSlider.value = thresholdSlider.value;
  filterDisplay.textContent = thresholdSlider.value + '%';
  syncRangeVisual(filterSlider);
  filterPanel.style.display = 'block';
  statsBar.style.display = 'grid';
  statScanned.textContent = '0';
  statMatched.textContent = '0';
  statElapsed.textContent = '00:00:00';
  statCached.textContent = '0';

  showMain('scanning-empty');
  logBox.innerHTML = '';
  setLogOpen(true);
  startElapsedTimer(0);
  logDot.className = 'log-dot live';
  progressWrap.style.display = 'flex';
  progressFill.style.width = '0%';
  progressText.textContent = 'Discovering…';
  progressSpeed.textContent = '';
  reconnectBanner.style.display = 'none';

  const sid = uuidv4();
  const fd = new FormData();
  if (queryType === 'text') {
    fd.append('query_text', textPrompt);
    fd.append('mode', 'text');
    queryMeta = { filename: `Prompt: "${textPrompt}"`, width: 0, height: 0, file_size: 0, format: 'TEXT' };
  } else {
    if (queryFile) fd.append('image', queryFile);
    else fd.append('local_image_path', localQueryPath);
    fd.append('mode', searchMode);
  }
  fd.append('directory', dir);
  fd.append('threshold', thresholdSlider.value);
  fd.append('threads', threadsSlider.value);
  fd.append('check_orientations', String(orientToggle.checked));
  fd.append('use_cache', String(cacheToggle.checked));
  fd.append('search_id', sid);

  try {
    const data = await startSearchApi(fd);
    saveRecentDir(dir);
    validateDirectory(dir);
    btnLabel.textContent = 'Searching…';
    attachSSE(data.search_id || sid);
  } catch (err) {
    isScanning = false;
    stopElapsedTimer();
    setLogOpen(false);
    logDot.className = 'log-dot cancelled';
    progressWrap.style.display = 'none';
    localStorage.removeItem(LS_SEARCH_KEY);
    showMain('empty');
    setBusyUI(false);
    showToast(err.message || 'Failed to start search.', 'error');
  }
});

cancelBtn.addEventListener('click', async () => {
  if (!activeSearchId) return;
  cancelBtn.disabled = true;
  cancelLabel.textContent = 'Cancelling…';
  try {
    await cancelSearchApi(activeSearchId);
  } catch (_) {
    showToast('Could not cancel search.', 'error');
  }
});

// ── Config & Cache Confirm ──
async function refreshConfig(isInitial = false) {
  try {
    const cfg = await fetchConfig();
    if (isInitial && cfg.default_threads) {
      threadsSlider.value = cfg.default_threads;
      threadsDisplay.textContent = cfg.default_threads;
      syncRangeVisual(threadsSlider);
    }
    if (cfg.compute) {
      computeText.textContent = cfg.compute.gpu ? `GPU · ${cfg.compute.backend}` : `CPU · ${cfg.cpu_count || 4} cores`;
      computeChip.classList.toggle('gpu', Boolean(cfg.compute.gpu));
      computeChip.setAttribute(
        'data-tooltip',
        cfg.compute.hint || (cfg.compute.gpu ? `GPU acceleration active (${cfg.compute.backend})` : 'Running on CPU threads')
      );
      if (isInitial && !userPickedMode && queryType === 'image' && cfg.compute.gpu) {
        setVisualMode('hybrid');
      }
    }
    const totalItems = (cfg.cache?.count || 0) + (cfg.cache?.ai_count || 0);
    const size = cfg.cache ? formatBytes(cfg.cache.size_bytes) : '0 B';
    cacheLabel.textContent = `Cache: ${totalItems.toLocaleString()} (${size})`;
    if (cfg.cache?.location) {
      cacheBtn.setAttribute('data-tooltip', `External bounded cache at ${cfg.cache.location} (click to clear)`);
    }
  } catch (_) { }
}

function closeConfirmModal() {
  confirmModal.classList.remove('open');
  if (confirmReturnFocus && typeof confirmReturnFocus.focus === 'function') {
    confirmReturnFocus.focus();
  }
  confirmReturnFocus = null;
}

cacheBtn.addEventListener('click', () => {
  if (isScanning) { showToast('Wait for the active scan to finish before clearing cache.', 'warn'); return; }
  confirmReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  confirmModal.classList.add('open');
  confirmCancelBtn.focus();
});
confirmCancelBtn.addEventListener('click', closeConfirmModal);
confirmModal.addEventListener('click', e => { if (e.target === confirmModal) closeConfirmModal(); });
confirmOkBtn.addEventListener('click', async () => {
  closeConfirmModal();
  try {
    const data = await clearCacheApi();
    if (data.ok) {
      cacheLabel.textContent = 'Cache: 0 (0 B)';
      showToast('External cache cleared.', 'success');
    }
  } catch (_) {
    showToast('Failed to clear cache.', 'error');
  }
});

window.addEventListener('keydown', e => {
  if (!confirmModal.classList.contains('open')) return;
  if (e.key === 'Escape') {
    e.preventDefault();
    closeConfirmModal();
    return;
  }
  if (e.key === 'Tab') {
    const btns = [confirmCancelBtn, confirmOkBtn];
    if (e.shiftKey && document.activeElement === btns[0]) {
      e.preventDefault();
      btns[1].focus();
    } else if (!e.shiftKey && document.activeElement === btns[1]) {
      e.preventDefault();
      btns[0].focus();
    }
  }
});

async function checkActiveSearch() {
  const sid = localStorage.getItem(LS_SEARCH_KEY);
  if (!sid) return;
  try {
    const data = await fetchSearchStatusApi(sid);
    if (!data.found || data.status === 'cancelled' || data.status === 'error') {
      localStorage.removeItem(LS_SEARCH_KEY);
      return;
    }
    const isRunning = data.status === 'running';
    reconnectTitle.textContent = isRunning ? 'Search in progress' : 'Previous search finished';
    reconnectSubtitle.textContent = isRunning ? 'A search was running when this page closed.' : 'Your previous search finished while you were away.';
    reconnectInfo.textContent = `${data.directory} · ${(data.total_scanned || 0).toLocaleString()} / ${(data.total_files || 0).toLocaleString()} scanned · ${(data.matched || 0).toLocaleString()} match(es)`;
    reconnectYesBtn.textContent = isRunning ? 'Reconnect' : 'View Results';
    reconnectNoBtn.textContent = isRunning ? 'Cancel & Discard' : 'Dismiss';
    reconnectBanner.style.display = 'block';

    reconnectYesBtn.onclick = () => { reconnectBanner.style.display = 'none'; attachSSE(sid); };
    reconnectNoBtn.onclick = async () => {
      reconnectBanner.style.display = 'none';
      localStorage.removeItem(LS_SEARCH_KEY);
      if (isRunning) {
        await cancelSearchApi(sid);
        showToast('Previous background search cancelled.', 'info');
      }
    };
  } catch (_) {
    localStorage.removeItem(LS_SEARCH_KEY);
  }
}

renderRecentDirs();
refreshConfig(true);
checkActiveSearch();
