// UI scale (checklist A4, edge case WN-8): the webview zoom. Tk scales its widgets and fonts by
// DUCKYPAD_UI_SCALE (B52); the core reads it (`State.settings.ui_scale`) and the page takes it as
// the default zoom. Ctrl or Cmd with =, - and 0 zoom in, out and back to that default, as in a
// browser; the choice is stored like the theme (`theme.ts`).
import { useEffect, useRef, useState } from 'react';
import type { Transport } from './transport';

const KEY = 'duckypad.zoom';

/** The zoom steps, as a browser's. */
export const ZOOM_STEPS: readonly number[] = [0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
const MIN = ZOOM_STEPS[0];
const MAX = ZOOM_STEPS[ZOOM_STEPS.length - 1];
/** A zoom this close to a step counts as that step. */
const NEAR = 0.005;

/** `value` inside the steps' range, or null when it is no usable zoom (not a number, zero, negative). */
export function clampZoom(value: number): number | null {
  return Number.isFinite(value) && value > 0 ? Math.min(MAX, Math.max(MIN, value)) : null;
}

/** The next step above (`1`) or below (`-1`) `current`; a zoom between steps goes to the nearest one that way. */
export function stepZoom(current: number, direction: 1 | -1): number {
  if (direction === 1) return ZOOM_STEPS.find((step) => step > current + NEAR) ?? MAX;
  return [...ZOOM_STEPS].reverse().find((step) => step < current - NEAR) ?? MIN;
}

/** The zoom a key press asks for: 1 in, -1 out, 0 the default, null for another key. */
export function zoomKey(event: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey'>): 1 | -1 | 0 | null {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return null;
  if (event.key === '=' || event.key === '+') return 1;
  if (event.key === '-' || event.key === '_') return -1;
  return event.key === '0' ? 0 : null;
}

function loadZoom(): number | null {
  try {
    const text = localStorage.getItem(KEY);
    return text === null ? null : clampZoom(Number(text));
  } catch {
    return null; // storage blocked: the default zoom
  }
}

function saveZoom(value: number | null): void {
  try {
    if (value === null) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, String(value));
  } catch {
    // Not stored; the zoom still holds for this session.
  }
}

export interface Zoom {
  /** The zoom in use, 1 for 100 %. */
  factor: number;
  /** Whether the user chose it, so "Default" has something to undo. */
  chosen: boolean;
  zoomIn: () => void;
  zoomOut: () => void;
  /** Back to the default: DUCKYPAD_UI_SCALE, else 100 %. */
  reset: () => void;
}

/**
 * The page's zoom: the stored choice, else `defaultScale` (the core's `ui_scale`, null until the first
 * state), else 100 %. Sets the webview zoom through the shell and handles the zoom keys everywhere,
 * also in a text box and over a dialog, since they change no data.
 */
export function useZoom(transport: Transport, defaultScale: number | null): Zoom {
  const [chosen, setChosen] = useState<number | null>(loadZoom);
  const choose = useRef((next: number | null) => {
    saveZoom(next);
    setChosen(next);
  }).current;
  const factor = chosen ?? clampZoom(defaultScale ?? 1) ?? 1;
  const current = useRef(factor);
  current.current = factor;

  useEffect(() => {
    transport.setZoom(factor).catch(() => {});
  }, [transport, factor]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const step = zoomKey(event);
      if (step === null) return;
      event.preventDefault();
      choose(step === 0 ? null : stepZoom(current.current, step));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [choose]);

  return {
    factor,
    chosen: chosen !== null,
    zoomIn: () => choose(stepZoom(factor, 1)),
    zoomOut: () => choose(stepZoom(factor, -1)),
    reset: () => choose(null),
  };
}
