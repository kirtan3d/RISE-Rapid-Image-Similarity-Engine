import { ICON_PATHS, svgIcon } from '../icons.js';

export function makeBadge(score) {
  const cls = score >= 80 ? 'badge-green' : score >= 55 ? 'badge-yellow' : 'badge-red';
  const span = document.createElement('span');
  span.className = `badge ${cls}`;
  const dot = document.createElement('span');
  dot.className = 'badge-dot';
  span.append(dot, document.createTextNode(`${score}%`));
  return span;
}

export function sortResults(allResults, minScore, sortBy) {
  const arr = allResults.filter(r => r.score >= minScore);
  if (sortBy === 'score-desc') arr.sort((a, b) => b.score - a.score);
  else if (sortBy === 'score-asc') arr.sort((a, b) => a.score - b.score);
  else if (sortBy === 'semantic-desc') arr.sort((a, b) => (b.semantic_score ?? -1) - (a.semantic_score ?? -1));
  else if (sortBy === 'hash-desc') arr.sort((a, b) => (b.hash_score ?? -1) - (a.hash_score ?? -1));
  else if (sortBy === 'color-desc') arr.sort((a, b) => (b.color_score ?? -1) - (a.color_score ?? -1));
  else if (sortBy === 'name-asc') arr.sort((a, b) => a.filename.localeCompare(b.filename));
  else if (sortBy === 'name-desc') arr.sort((a, b) => b.filename.localeCompare(a.filename));
  else if (sortBy === 'size-desc') arr.sort((a, b) => (b.file_size || 0) - (a.file_size || 0));
  return arr;
}

function makeCardAction(iconKey, tooltipText, onClick) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'card-action-btn';
  btn.setAttribute('data-tooltip', tooltipText);
  btn.setAttribute('aria-label', tooltipText);
  btn.appendChild(svgIcon(ICON_PATHS[iconKey], 'ico ico-sm'));
  btn.addEventListener('click', e => {
    e.stopPropagation();
    onClick();
  });
  return btn;
}

function formatSubScore(r) {
  const parts = [];
  if (r.hash_score !== null && r.hash_score !== undefined) parts.push(`S ${r.hash_score}%`);
  if (r.color_score !== null && r.color_score !== undefined) parts.push(`C ${r.color_score}%`);
  if (r.semantic_score !== null && r.semantic_score !== undefined) parts.push(`AI ${r.semantic_score}%`);
  return parts.join(' · ') || '–';
}

export function buildCard(r, fitMode, handlers) {
  const card = document.createElement('div');
  card.className = 'card';
  card.tabIndex = 0;
  card.setAttribute('role', 'button');
  card.setAttribute('aria-label', `${r.filename}, ${r.score}% similarity`);
  card.dataset.path = r.path;

  const actions = document.createElement('div');
  actions.className = 'card-actions';
  actions.append(
    makeCardAction('target', 'Search using this image', () => handlers.onPivot(r)),
    makeCardAction('copy', 'Copy file path', () => handlers.onCopy(r.path)),
    makeCardAction('folder', 'Open containing folder', () => handlers.onOpenFolder(r.directory)),
    makeCardAction('locate', 'Select in Explorer', () => handlers.onOpenFile(r.path))
  );

  const imgWrap = document.createElement('div');
  imgWrap.className = 'card-img-wrap' + (fitMode === 'contain' ? ' fit-contain' : '');
  if (r.thumbnail) {
    const img = document.createElement('img');
    img.src = `data:image/jpeg;base64,${r.thumbnail}`;
    img.alt = r.filename;
    img.loading = 'lazy';
    imgWrap.appendChild(img);
  } else {
    imgWrap.appendChild(svgIcon(ICON_PATHS.image, 'ico ico-lg'));
  }

  if (r.width && r.height) {
    const dim = document.createElement('span');
    dim.className = 'dim-pill';
    dim.textContent = `${r.width}×${r.height}`;
    imgWrap.appendChild(dim);
  }

  const body = document.createElement('div');
  body.className = 'card-body';

  const nameEl = document.createElement('div');
  nameEl.className = 'card-name';
  nameEl.setAttribute('data-tooltip', r.filename);
  nameEl.textContent = r.filename;

  const pathEl = document.createElement('div');
  pathEl.className = 'card-path';
  pathEl.setAttribute('data-tooltip', r.path);
  pathEl.textContent = r.directory;

  const scoreRow = document.createElement('div');
  scoreRow.className = 'card-score-row';
  scoreRow.appendChild(makeBadge(r.score));

  const sub = document.createElement('span');
  sub.className = 'sub-scores';
  sub.setAttribute('data-tooltip', 'Component breakdown: Structure (S), Color (C), Semantic AI');
  sub.textContent = formatSubScore(r);
  scoreRow.appendChild(sub);

  body.append(nameEl, pathEl, scoreRow);
  card.append(actions, imgWrap, body);

  card.addEventListener('click', () => handlers.onInspect(r.path));
  card.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      handlers.onInspect(r.path);
    }
  });
  return card;
}
