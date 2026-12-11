// F18 R10: the keyboard shortcut list (A18) as its own sheet, opened from the app menu or with `?`.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle } from '@ui-sdk/react/dialog';
import { useEffect, useRef } from 'react';
import { dialogOpen } from './pageDialog';
import { isSheetKey, platformKeys, SHORTCUT_LIST } from './shortcuts';
import { Button } from './Button';

export function ShortcutSheet({ onClose }: { onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(next) => { if (!next) onClose(); }}>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question settings">
        <DialogTitle>Keyboard shortcuts</DialogTitle>
        <dl className="shortcut-list">
          {SHORTCUT_LIST.map(([keys, action]) => (
            <div key={keys}>
              <dt>{platformKeys(keys)}</dt>
              <dd>{action}</dd>
            </div>
          ))}
        </dl>
        <div className="question-actions">
          <DialogClose render={<Button tier="primary" />}>Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Call `open` on `?` while `enabled` and no dialog of the page is open. */
export function useSheetKey(enabled: boolean, open: () => void): void {
  const latest = useRef({ enabled, open });
  latest.current = { enabled, open };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || !isSheetKey(event)) return;
      if (!latest.current.enabled || dialogOpen()) return;
      event.preventDefault();
      latest.current.open();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
}
