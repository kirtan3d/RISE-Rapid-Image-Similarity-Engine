import { formatBytes } from '../utils.js';
import { makeBadge } from './cards.js';

export function createLightboxController(els, callbacks) {
  let currentIdx = -1;
  let returnFocusEl = null;

  function getFocusable() {
    return Array.from(
      els.modal.querySelectorAll('button:not(:disabled), [href], input:not(:disabled), [tabindex]:not([tabindex="-1"])')
    );
  }

  function open(idx) {
    const items = callbacks.getVisibleResults();
    if (idx < 0 || idx >= items.length) return;
    const wasOpen = els.modal.classList.contains('open');
    if (!wasOpen) {
      returnFocusEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    }
    currentIdx = idx;
    const r = items[idx];
    const query = callbacks.getQueryContext();
    const searchId = callbacks.getSearchId();

    els.badge.innerHTML = '';
    els.badge.appendChild(makeBadge(r.score));
    els.titleName.textContent = r.filename;
    els.counter.textContent = `${idx + 1} / ${items.length}`;

    if (query.queryType === 'text' && !query.previewUrl) {
      els.qLabel.textContent = 'Text Query';
      els.qImg.hidden = true;
      els.qImg.removeAttribute('src');
      els.qText.hidden = false;
      els.qText.textContent = `"${query.text || query.meta.filename}"`;
    } else {
      els.qLabel.textContent = 'Query Image';
      els.qText.hidden = true;
      els.qText.textContent = '';
      els.qImg.hidden = false;
      els.qImg.src = query.previewUrl || '';
    }
    els.qName.textContent = query.meta.filename || 'Query';
    els.qDims.textContent = query.meta.width ? `${query.meta.width}×${query.meta.height}` : '';
    els.qDetails.textContent =
      [query.meta.format, query.meta.file_size ? formatBytes(query.meta.file_size) : ''].filter(Boolean).join(' · ') || '–';

    els.mImg.src = `/api/image?search_id=${encodeURIComponent(searchId)}&path=${encodeURIComponent(r.path)}`;
    els.mImg.onerror = () => {
      if (r.thumbnail) els.mImg.src = `data:image/jpeg;base64,${r.thumbnail}`;
    };
    els.mName.textContent = r.filename;
    els.mDims.textContent = r.width ? `${r.width}×${r.height}` : '';
    els.mDetails.textContent = [r.format, formatBytes(r.file_size)].filter(Boolean).join(' · ');
    els.mPath.textContent = r.path;

    els.sOverall.textContent = `${r.score}%`;
    els.sHash.textContent = r.hash_score !== null && r.hash_score !== undefined ? `${r.hash_score}%` : '–';
    els.sColor.textContent = r.color_score !== null && r.color_score !== undefined ? `${r.color_score}%` : '–';
    els.sSem.textContent = r.semantic_score !== null && r.semantic_score !== undefined ? `${r.semantic_score}%` : '–';

    els.prevBtn.disabled = idx === 0;
    els.nextBtn.disabled = idx === items.length - 1;
    els.modal.classList.add('open');
    if (!wasOpen) els.closeBtn.focus();
  }

  function close() {
    els.modal.classList.remove('open');
    currentIdx = -1;
    if (returnFocusEl && typeof returnFocusEl.focus === 'function') {
      returnFocusEl.focus();
    }
    returnFocusEl = null;
  }

  els.closeBtn.addEventListener('click', close);
  els.modal.addEventListener('click', e => { if (e.target === els.modal) close(); });
  els.prevBtn.addEventListener('click', () => open(currentIdx - 1));
  els.nextBtn.addEventListener('click', () => open(currentIdx + 1));

  els.pivotBtn.addEventListener('click', () => {
    const items = callbacks.getVisibleResults();
    if (currentIdx >= 0 && items[currentIdx]) {
      const r = items[currentIdx];
      close();
      callbacks.onPivot(r);
    }
  });
  els.copyBtn.addEventListener('click', () => {
    const items = callbacks.getVisibleResults();
    if (currentIdx >= 0 && items[currentIdx]) callbacks.onCopy(items[currentIdx].path);
  });
  els.folderBtn.addEventListener('click', () => {
    const items = callbacks.getVisibleResults();
    if (currentIdx >= 0 && items[currentIdx]) callbacks.onOpenFolder(items[currentIdx].directory);
  });
  els.explorerBtn.addEventListener('click', () => {
    const items = callbacks.getVisibleResults();
    if (currentIdx >= 0 && items[currentIdx]) callbacks.onOpenFile(items[currentIdx].path);
  });

  window.addEventListener('keydown', e => {
    if (!els.modal.classList.contains('open')) return;
    const items = callbacks.getVisibleResults();
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === 'Tab') {
      const focusables = getFocusable();
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
      return;
    }
    if (e.key === 'ArrowLeft' && currentIdx > 0) open(currentIdx - 1);
    if (e.key === 'ArrowRight' && currentIdx < items.length - 1) open(currentIdx + 1);
  });

  return {
    openByPath(path) {
      const idx = callbacks.getVisibleResults().findIndex(r => r.path === path);
      if (idx !== -1) open(idx);
    },
    isOpen: () => els.modal.classList.contains('open'),
  };
}
