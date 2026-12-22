// F18 R2: the app's one icon set, inline SVG on a 16 px grid, stroked in the current text colour. The shapes come
// from the direction D mockup (docs/ui-redesign/mockups/d-mixed.html); keycap icons belong to the pad render (R4).
import type { ReactNode } from 'react';

const SHAPES = {
  undo: <><path d="M5.5 3.5 2.5 6.5l3 3" /><path d="M2.5 6.5h7a4 4 0 0 1 0 8H7" /></>,
  redo: <><path d="m10.5 3.5 3 3-3 3" /><path d="M13.5 6.5h-7a4 4 0 0 0 0 8H9" /></>,
  error: <><circle cx="8" cy="8" r="6" /><path d="m5.8 5.8 4.4 4.4M10.2 5.8l-4.4 4.4" /></>,
  warning: <><path d="M8 2 14.5 13.5h-13z" /><path d="M8 6.5v3.2" /><circle cx="8" cy="11.6" r=".6" fill="currentColor" /></>,
  external: <><path d="M9.5 2.5h4v4M13.5 2.5 7.5 8.5" /><path d="M12 9.5v3a1 1 0 0 1-1 1H3.5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h3" /></>,
  layout: <><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M6 2.5v11M6 9.5h8" /></>,
  grip: <><circle cx="6" cy="4" r=".8" fill="currentColor" /><circle cx="10" cy="4" r=".8" fill="currentColor" /><circle cx="6" cy="8" r=".8" fill="currentColor" /><circle cx="10" cy="8" r=".8" fill="currentColor" /><circle cx="6" cy="12" r=".8" fill="currentColor" /><circle cx="10" cy="12" r=".8" fill="currentColor" /></>,
  palette: <><path d="M8 1.8a6.2 6.2 0 1 0 0 12.4c1 0 1.4-.6 1.4-1.3 0-.9-.8-1.2-.8-2 0-.8.6-1.3 1.4-1.3h1.6a2.6 2.6 0 0 0 2.6-2.6C14.2 4.4 11.4 1.8 8 1.8z" /><circle cx="5" cy="7" r=".8" fill="currentColor" /><circle cx="7.5" cy="4.6" r=".8" fill="currentColor" /><circle cx="10.6" cy="5.2" r=".8" fill="currentColor" /></>,
  duplicate: <><rect x="5.5" y="5.5" width="8" height="8" rx="1.5" /><path d="M10.5 3.5v-.5A1.5 1.5 0 0 0 9 1.5H4A1.5 1.5 0 0 0 2.5 3v5A1.5 1.5 0 0 0 4 9.5h.5" /><path d="M9.5 7.5v4M7.5 9.5h4" /></>,
  eye: <><path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z" /><circle cx="8" cy="8" r="2" /></>,
  exit: <><path d="M6.5 13.5h-3a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h3" /><path d="M10.5 11 13.5 8l-3-3M13.5 8h-7" /></>,
  alert: <><circle cx="8" cy="8" r="6" /><path d="M8 4.8v3.8" /><circle cx="8" cy="11" r=".6" fill="currentColor" /></>,
  ccw: <><path d="M3.5 8a4.5 4.5 0 1 0 1.3-3.2" /><path d="M4.2 2.2v2.8H7" /></>,
  branch: <><circle cx="4.5" cy="3.5" r="1.6" /><circle cx="4.5" cy="12.5" r="1.6" /><circle cx="11.5" cy="5" r="1.6" /><path d="M4.5 5.1v5.8M11.5 6.6c0 2.6-3 2.4-5 3.2-1.2.5-2 1-2 1.6" /></>,
  up: <path d="M8 13V3M4 7l4-4 4 4" />,
  arrow_down: <path d="M8 3v10M4 9l4 4 4-4" />,
  tick: <path d="m3.5 8.4 3 3 6-6.6" />,
  check: <><circle cx="8" cy="8" r="6" /><path d="m5.4 8.2 1.8 1.8 3.4-3.6" /></>,
  copy: <><rect x="5.5" y="5.5" width="8" height="8" rx="1.5" /><path d="M10.5 3.5v-.5A1.5 1.5 0 0 0 9 1.5H4A1.5 1.5 0 0 0 2.5 3v5A1.5 1.5 0 0 0 4 9.5h.5" /></>,
  code: <path d="M5.5 4.5 2 8l3.5 3.5M10.5 4.5 14 8l-3.5 3.5M9.2 2.5l-2.4 11" />,
  cw: <><path d="M12.5 8a4.5 4.5 0 1 1-1.3-3.2" /><path d="M11.8 2.2v2.8H9" /></>,
  delay: <><circle cx="8" cy="9" r="5.5" /><path d="M8 6v3l2 1.5M6 1.5h4" /></>,
  device: <><rect x="2" y="3.5" width="12" height="9" rx="1.5" /><path d="M4.5 6h1.2M7.2 6h1.2M4.5 9h1.2M7.2 9h1.2" /><circle cx="11.3" cy="7" r="1" /></>,
  dim: <><circle cx="8" cy="8" r="5.5" /><path d="M8 2.5v11" /><path d="M8 2.5a5.5 5.5 0 0 1 0 11z" fill="currentColor" /></>,
  down: <path d="m4.5 6.5 3.5 3.5 3.5-3.5" />,
  drive: <><rect x="2" y="4.5" width="12" height="7" rx="1.8" /><path d="M11 8h.01" strokeWidth="2.2" /></>,
  edit: <><path d="M2.5 13.5h2.7L12.7 6 10 3.3 2.5 10.8z" /><path d="m8.7 4.7 2.6 2.6" /></>,
  folder: <path d="M2 4.5A1.5 1.5 0 0 1 3.5 3h3l1.5 1.5h4.5A1.5 1.5 0 0 1 14 6v5.5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 11.5z" />,
  help: <><circle cx="8" cy="8" r="6" /><path d="M6.3 6.3a1.8 1.8 0 1 1 2.5 1.6c-.5.2-.8.6-.8 1.1v.4" /><circle cx="8" cy="11.4" r=".6" fill="currentColor" /></>,
  keyboard: <><rect x="1.5" y="4" width="13" height="8.5" rx="1.5" /><path d="M4 7h.01M6.7 7h.01M9.3 7h.01M12 7h.01M5 10h6" /></>,
  layers: <><path d="m8 2-6 3.2 6 3.2 6-3.2z" /><path d="m2 8.6 6 3.2 6-3.2" /></>,
  left: <path d="M10 3.5 5.5 8l4.5 4.5" />,
  media: <><path d="M6 12V3.5l7-1.5v8.5" /><circle cx="4.2" cy="12" r="1.8" /><circle cx="11.2" cy="10.5" r="1.8" /></>,
  minus: <path d="M3 8h10" />,
  more: <><circle cx="3.5" cy="8" r=".9" fill="currentColor" /><circle cx="8" cy="8" r=".9" fill="currentColor" /><circle cx="12.5" cy="8" r=".9" fill="currentColor" /></>,
  mouse: <><rect x="4" y="1.5" width="8" height="13" rx="4" /><path d="M8 4v2.5" /></>,
  oled: <><rect x="2" y="2.5" width="12" height="8.5" rx="1.2" /><path d="M4.5 5.5h4M4.5 8h6M6 14h4M8 11v3" /></>,
  paste: <><path d="M5.5 2.5H4A1.5 1.5 0 0 0 2.5 4v8.5A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5V4A1.5 1.5 0 0 0 12 2.5h-1.5" /><rect x="5.5" y="1.5" width="5" height="2.5" rx=".8" /></>,
  plug: <path d="M6 2v3M10 2v3M4.5 5h7v2.5a3.5 3.5 0 0 1-7 0zM8 11v3" />,
  plus: <path d="M8 3v10M3 8h10" />,
  press: <><circle cx="8" cy="9" r="4.5" /><path d="M8 1.5v4M6.3 3.8 8 5.5l1.7-1.7" /></>,
  right: <path d="M6 3.5 10.5 8 6 12.5" />,
  turn_right: <><path d="M12.5 8a4.5 4.5 0 1 1-1.3-3.2" /><path d="M12 2.5v2.6H9.4" /></>,
  turn_left: <><path d="M3.5 8a4.5 4.5 0 1 0 1.3-3.2" /><path d="M4 2.5v2.6h2.6" /></>,
  push: <><path d="M8 2.5v7M5 6.8 8 9.8l3-3" /><path d="M4 13h8" /></>,
  rotate: <><rect x="5.5" y="2.5" width="8" height="11" rx="1.5" /><path d="M2.5 9.5v-3a3 3 0 0 1 3-3" /></>,
  search: <><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5 14 14" /></>,
  settings: <><circle cx="8" cy="8" r="2" /><path d="M6.9 1.5h2.2l.4 1.9 1.2.7 1.8-.6 1.1 1.9-1.4 1.3v1.6l1.4 1.3-1.1 1.9-1.8-.6-1.2.7-.4 1.9H6.9l-.4-1.9-1.2-.7-1.8.6-1.1-1.9 1.4-1.3V7.2L2.4 5.9l1.1-1.9 1.8.6 1.2-.7z" /></>,
  split: <><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M8 2.5v11" /></>,
  splitDown: <><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M2 8h12" /></>,
  text: <path d="M3 4.5V3h10v1.5M8 3v10M6 13h4" />,
  trash: <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.5h5.8l.6-8.5" />,
  usb: <path d="M5 2.5h6v4H5zM4 6.5h8v3a4 4 0 0 1-8 0zM8 13.5V15" />,
  x: <path d="m4 4 8 8M12 4l-8 8" />,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof SHAPES;

/** A decorative icon: the control it sits in carries the name. */
export function Icon({ name }: { name: IconName }) {
  return <svg className="icon" viewBox="0 0 16 16" aria-hidden="true" focusable="false">{SHAPES[name]}</svg>;
}

/** GitHub's logo (its "mark"), filled and never redrawn or recoloured apart from light or dark. */
export function GitHubMark() {
  return (
    <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" focusable="false">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" />
    </svg>
  );
}
