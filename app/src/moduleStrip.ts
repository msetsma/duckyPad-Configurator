// Whether the pad shows the expansion module strip under it (owner issue 5): a Pro without a module has no use for
// it. A view choice of this computer only, kept as the theme is; the profiles and their module keys stay as they are,
// and a profile with keys on a module still offers a button that shows the strip.
import { useState } from 'react';

const KEY = 'duckypad.moduleStrip';

function loadShown(): boolean {
  try {
    return localStorage.getItem(KEY) !== 'hidden';
  } catch {
    return true; // storage blocked: shown, as before the setting
  }
}

function storeShown(shown: boolean): void {
  try {
    if (shown) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, 'hidden');
  } catch {
    // Not stored; the choice holds until the app ends.
  }
}

export interface ModuleStrip {
  shown: boolean;
  choose: (shown: boolean) => void;
}

/** Settings "Show expansion module strip", the palette's toggle and the strip's Hide button. */
export function useModuleStrip(): ModuleStrip {
  const [shown, setShown] = useState(loadShown);
  return {
    shown,
    choose: (next) => {
      storeShown(next);
      setShown(next);
    },
  };
}
