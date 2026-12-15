// F24 D3: the style, theme and light or dark pickers, in the prototype bar and in Settings. Loads in <head>, so
// the page paints in the saved look. A style is the shape (soft.css, studio.css); a theme is the colours
// (themes.css); every theme works with every style.
'use strict';

const LOOK = {
  style: { key: 'f24style', fallback: 'soft', options: [['soft', 'Soft'], ['studio', 'Studio']] },
  // Published themes only (themes.data.mjs). Cobalt2 and Nord have no light version.
  theme: { key: 'f24theme', fallback: 'duckypad', options: [['duckypad', 'duckyPad'], ['one', 'One'], ['catppuccin', 'Catppuccin'],
    ['tokyonight', 'Tokyo Night'], ['gruvbox', 'Gruvbox'], ['dracula', 'Dracula'], ['solarized', 'Solarized'], ['rosepine', 'Rosé Pine'],
    ['github', 'GitHub'], ['everforest', 'Everforest'], ['cobalt2', 'Cobalt2 (dark only)'], ['nord', 'Nord (dark only)']] },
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
  for (const sel of document.querySelectorAll('select[data-look-select]')) sel.value = lookOf(sel.dataset.lookSelect);
  for (const dot of document.querySelectorAll('.theme-dot[data-current]')) dot.style.background = `var(--swatch-${lookOf('theme')})`;
}

/** A segmented picker; the twelve themes get a list instead, with the current theme's accent as a dot. */
function lookPickerHtml(kind) {
  if (kind === 'theme') {
    const options = LOOK.theme.options.map(([value, label]) => `<option value="${value}"${lookOf('theme') === value ? ' selected' : ''}>${label}</option>`).join('');
    return `<span class="look-select"><span class="theme-dot" data-current style="background:var(--swatch-${lookOf('theme')})"></span>`
      + `<select data-look-select="theme" aria-label="Theme">${options}</select></span>`;
  }
  const buttons = LOOK[kind].options.map(([value, label]) =>
    `<button type="button" data-look="${kind}:${value}" aria-pressed="${lookOf(kind) === value}">${label}</button>`).join('');
  return `<span class="seg look" role="group" aria-label="${kind[0].toUpperCase()}${kind.slice(1)}">${buttons}</span>`;
}

document.addEventListener('click', (e) => {
  const b = e.target.closest?.('[data-look]');
  if (!b) return;
  const [kind, value] = b.dataset.look.split(':');
  localStorage.setItem(LOOK[kind].key, value);
  applyLook();
});

document.addEventListener('change', (e) => {
  const kind = e.target.dataset?.lookSelect;
  if (!kind) return;
  localStorage.setItem(LOOK[kind].key, e.target.value);
  applyLook();
});

applyLook();
