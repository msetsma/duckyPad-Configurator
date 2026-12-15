// F24 D3: the style, theme and light or dark pickers, in the prototype bar and in Settings. Loads in <head>, so
// the page paints in the saved look. A style is the shape (soft.css, studio.css); a theme is the colours
// (themes.css); every theme works with every style.
'use strict';

const LOOK = {
  style: { key: 'f24style', fallback: 'soft', options: [['soft', 'Soft'], ['studio', 'Studio']] },
  theme: { key: 'f24theme', fallback: 'graphite', options: [['graphite', 'Graphite'], ['amber', 'Amber'], ['sage', 'Sage'], ['iris', 'Iris']] },
  scheme: { key: 'f24scheme', fallback: 'auto', options: [['auto', 'Auto'], ['light', 'Light'], ['dark', 'Dark']] },
};

function lookOf(kind) {
  const saved = localStorage.getItem(LOOK[kind].key);
  return LOOK[kind].options.some(([v]) => v === saved) ? saved : LOOK[kind].fallback;
}

function applyLook() {
  for (const kind of Object.keys(LOOK)) document.documentElement.dataset[kind] = lookOf(kind);
  for (const b of document.querySelectorAll('[data-look]')) {
    const [kind, value] = b.dataset.look.split(':');
    b.setAttribute('aria-pressed', String(lookOf(kind) === value));
  }
}

/** A segmented picker; themes show their accent as a dot. */
function lookPickerHtml(kind) {
  const buttons = LOOK[kind].options.map(([value, label]) => {
    const dot = kind === 'theme' ? `<span class="theme-dot" style="background:var(--swatch-${value})"></span>` : '';
    return `<button type="button" data-look="${kind}:${value}" aria-pressed="${lookOf(kind) === value}">${dot}${label}</button>`;
  }).join('');
  return `<span class="seg look" role="group" aria-label="${kind[0].toUpperCase()}${kind.slice(1)}">${buttons}</span>`;
}

document.addEventListener('click', (e) => {
  const b = e.target.closest?.('[data-look]');
  if (!b) return;
  const [kind, value] = b.dataset.look.split(':');
  localStorage.setItem(LOOK[kind].key, value);
  applyLook();
});

applyLook();
