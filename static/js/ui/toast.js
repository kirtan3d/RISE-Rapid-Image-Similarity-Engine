import { ICON_PATHS, svgIcon } from '../icons.js';

const MAX_TOASTS = 4;
const DURATION_BY_TYPE = {
  info: 4200,
  success: 4200,
  warn: 5800,
  error: 6800,
};

export function createToastManager(container) {
  function dismissToast(el) {
    if (el.dataset.closing === '1') return;
    el.dataset.closing = '1';
    if (el._cleanup) el._cleanup();
    el.classList.remove('is-visible');
    el.classList.add('is-leaving');
    setTimeout(() => el.remove(), 170);
  }

  return function showToast(message, type = 'info', options = {}) {
    const existing = Array.from(container.children).find(
      node => node.dataset.closing !== '1' && node.dataset.msg === message && node.dataset.type === type
    );
    if (existing) {
      if (existing._resetTimer) existing._resetTimer();
      return;
    }

    while (container.childElementCount >= MAX_TOASTS) {
      const oldest = container.firstElementChild;
      if (!oldest) break;
      oldest.remove();
    }

    const duration = options.duration ?? (options.actionLabel ? Math.max(DURATION_BY_TYPE[type] || 4200, 6500) : (DURATION_BY_TYPE[type] || 4200));
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.dataset.msg = message;
    el.dataset.type = type;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');

    const icoWrap = document.createElement('span');
    icoWrap.className = 'toast-ico';
    icoWrap.setAttribute('aria-hidden', 'true');
    icoWrap.appendChild(svgIcon(ICON_PATHS[type] || ICON_PATHS.info, 'ico ico-sm'));

    const contentEl = document.createElement('div');
    contentEl.className = 'toast-body';

    const msgEl = document.createElement('div');
    msgEl.className = 'toast-msg';
    msgEl.textContent = message;
    contentEl.appendChild(msgEl);

    if (options.actionLabel && typeof options.onAction === 'function') {
      const actionBtn = document.createElement('button');
      actionBtn.type = 'button';
      actionBtn.className = 'toast-action';
      actionBtn.textContent = options.actionLabel;
      actionBtn.addEventListener('click', () => {
        options.onAction();
        dismissToast(el);
      });
      contentEl.appendChild(actionBtn);
    }

    const closeEl = document.createElement('button');
    closeEl.type = 'button';
    closeEl.className = 'toast-close';
    closeEl.setAttribute('aria-label', 'Dismiss notification');
    closeEl.appendChild(svgIcon(ICON_PATHS.close, 'ico ico-sm'));
    closeEl.addEventListener('click', () => dismissToast(el));

    const progressTrack = document.createElement('div');
    progressTrack.className = 'toast-progress';
    const progressFill = document.createElement('div');
    progressFill.className = 'toast-progress-fill';
    progressTrack.appendChild(progressFill);

    el.append(icoWrap, contentEl, closeEl, progressTrack);
    container.appendChild(el);

    let remaining = duration;
    let startedAt = 0;
    let timerId = null;
    let paused = false;

    const startProgressAnim = ms => {
      progressFill.style.transition = 'none';
      progressFill.style.transform = `scaleX(${Math.max(0, Math.min(1, remaining / duration))})`;
      void progressFill.offsetWidth;
      progressFill.style.transition = `transform ${ms}ms linear`;
      progressFill.style.transform = 'scaleX(0)';
    };

    const startTimer = () => {
      if (paused || document.hidden || remaining <= 0) return;
      clearTimeout(timerId);
      startedAt = Date.now();
      startProgressAnim(remaining);
      timerId = setTimeout(() => dismissToast(el), remaining);
    };

    const pauseTimer = () => {
      if (paused) return;
      paused = true;
      clearTimeout(timerId);
      if (startedAt) {
        remaining = Math.max(0, remaining - (Date.now() - startedAt));
        startedAt = 0;
      }
      progressFill.style.transition = 'none';
      progressFill.style.transform = `scaleX(${Math.max(0, Math.min(1, remaining / duration))})`;
    };

    const resumeTimer = () => {
      if (!paused) return;
      paused = false;
      if (remaining <= 0) {
        dismissToast(el);
        return;
      }
      startTimer();
    };

    const onVisibility = () => {
      if (document.hidden) pauseTimer();
      else resumeTimer();
    };

    el._resetTimer = () => {
      clearTimeout(timerId);
      remaining = duration;
      paused = false;
      startTimer();
    };

    el._cleanup = () => {
      clearTimeout(timerId);
      document.removeEventListener('visibilitychange', onVisibility);
    };

    el.addEventListener('mouseenter', pauseTimer);
    el.addEventListener('mouseleave', resumeTimer);
    el.addEventListener('focusin', pauseTimer);
    el.addEventListener('focusout', e => {
      if (!el.contains(e.relatedTarget)) resumeTimer();
    });
    document.addEventListener('visibilitychange', onVisibility);

    requestAnimationFrame(() => {
      el.classList.add('is-visible');
      startTimer();
    });
  };
}
