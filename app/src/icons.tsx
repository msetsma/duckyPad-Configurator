// F18 R2: the app's one icon set, inline SVG on a 16 px grid, stroked in the current text colour. The shapes come
// from the direction D mockup (docs/ui-redesign/mockups/d-mixed.html); keycap icons belong to the pad render (R4).
import type { ReactNode } from 'react';

const SHAPES = {
  alert: <><circle cx="8" cy="8" r="6" /><path d="M8 4.8v3.8" /><circle cx="8" cy="11" r=".6" fill="currentColor" /></>,
  ccw: <><path d="M3.5 8a4.5 4.5 0 1 0 1.3-3.2" /><path d="M4.2 2.2v2.8H7" /></>,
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
