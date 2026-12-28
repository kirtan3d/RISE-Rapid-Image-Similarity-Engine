export function initTooltips(tooltipEl) {
  let tooltipTarget = null;
  let tooltipTimer = null;

  function hide() {
    clearTimeout(tooltipTimer);
    tooltipTarget = null;
    tooltipEl.classList.remove('visible');
    tooltipEl.setAttribute('aria-hidden', 'true');
  }

  function show(target) {
    const text = target.getAttribute('data-tooltip');
    if (!text) return;
    tooltipEl.textContent = text;
    tooltipEl.classList.add('visible');
    tooltipEl.setAttribute('aria-hidden', 'false');

    const rect = target.getBoundingClientRect();
    const tipRect = tooltipEl.getBoundingClientRect();
    const pad = 8;

    let left = rect.left + (rect.width - tipRect.width) / 2;
    left = Math.max(pad, Math.min(window.innerWidth - tipRect.width - pad, left));

    let top = rect.top - tipRect.height - 8;
    if (top < pad) top = rect.bottom + 8;
    if (top + tipRect.height > window.innerHeight - pad) top = window.innerHeight - tipRect.height - pad;

    tooltipEl.style.left = `${Math.round(left)}px`;
    tooltipEl.style.top = `${Math.round(top)}px`;
  }

  document.addEventListener('mouseover', e => {
    const target = e.target.closest('[data-tooltip]');
    if (!target) {
      if (tooltipTarget) hide();
      return;
    }
    if (target === tooltipTarget) return;
    tooltipTarget = target;
    clearTimeout(tooltipTimer);
    tooltipTimer = setTimeout(() => show(target), 220);
  });

  document.addEventListener('mouseout', e => {
    if (tooltipTarget && (!e.relatedTarget || !tooltipTarget.contains(e.relatedTarget))) {
      hide();
    }
  });

  document.addEventListener('focusin', e => {
    const target = e.target.closest('[data-tooltip]');
    if (target && target.matches(':focus-visible')) {
      tooltipTarget = target;
      show(target);
    }
  });

  document.addEventListener('focusout', hide);
  document.addEventListener('mousedown', hide);
  window.addEventListener('scroll', hide, true);
}
