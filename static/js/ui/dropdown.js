export function initDropdown({ root, trigger, menu, labelEl, initialValue, onChange }) {
  let currentValue = initialValue;
  const options = Array.from(menu.querySelectorAll('.custom-option'));
  let focusIdx = 0;

  function close() {
    root.classList.remove('open');
    trigger.setAttribute('aria-expanded', 'false');
  }

  function updateFocus() {
    options.forEach((opt, i) => opt.classList.toggle('focused', i === focusIdx));
  }

  function open() {
    root.classList.add('open');
    trigger.setAttribute('aria-expanded', 'true');
    focusIdx = Math.max(0, options.findIndex(o => o.dataset.value === currentValue));
    updateFocus();
  }

  function select(val) {
    currentValue = val;
    options.forEach(opt => {
      const active = opt.dataset.value === val;
      opt.classList.toggle('selected', active);
      opt.setAttribute('aria-selected', String(active));
      if (active) labelEl.textContent = opt.querySelector('span').textContent;
    });
    close();
    onChange(val);
  }

  trigger.addEventListener('click', e => {
    e.stopPropagation();
    root.classList.contains('open') ? close() : open();
  });

  options.forEach(opt => opt.addEventListener('click', () => select(opt.dataset.value)));

  root.addEventListener('keydown', e => {
    if (!root.classList.contains('open')) {
      if (['ArrowDown', 'Enter', ' '].includes(e.key)) {
        e.preventDefault();
        open();
      }
      return;
    }
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
      trigger.focus();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      focusIdx = (focusIdx + 1) % options.length;
      updateFocus();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      focusIdx = (focusIdx - 1 + options.length) % options.length;
      updateFocus();
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      select(options[focusIdx].dataset.value);
      trigger.focus();
    }
  });

  document.addEventListener('click', e => {
    if (!root.contains(e.target)) close();
  });

  return { getValue: () => currentValue };
}
