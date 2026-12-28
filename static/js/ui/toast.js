import { ICON_PATHS, svgIcon } from '../icons.js';

export function createToastManager(container) {
  return function showToast(message, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;

    const icoWrap = document.createElement('span');
    icoWrap.className = 'toast-ico';
    icoWrap.appendChild(svgIcon(ICON_PATHS[type] || ICON_PATHS.info, 'ico'));

    const msgEl = document.createElement('div');
    msgEl.className = 'toast-msg';
    msgEl.textContent = message;

    const closeEl = document.createElement('button');
    closeEl.type = 'button';
    closeEl.className = 'toast-close';
    closeEl.setAttribute('aria-label', 'Dismiss notification');
    closeEl.appendChild(svgIcon(ICON_PATHS.close, 'ico ico-sm'));

    const dismiss = () => {
      el.style.opacity = '0';
      el.style.transition = 'opacity .2s';
      setTimeout(() => el.remove(), 220);
    };
    closeEl.addEventListener('click', dismiss);

    el.append(icoWrap, msgEl, closeEl);
    container.appendChild(el);
    setTimeout(dismiss, 4000);
  };
}
