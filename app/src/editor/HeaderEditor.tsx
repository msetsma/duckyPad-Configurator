// "Edit Headers" (slice 4.6, H1 to H7, H12): the user header in a modal text box, stored and
// checked on open, after each pause in typing and on close; closing re-checks the shown script.
// The standard library panel has the StdLib Docs link (H8); Fetch Latest (H9) is in the More menu,
// which shows its result question.
import { Dialog, DialogBackdrop, DialogClose, DialogContent, DialogTitle, DialogTrigger } from '@ui-sdk/react/dialog';
import { useEffect, useRef, useState } from 'react';
import type { Command, State, StoreHeader } from '../generated/core-protocol';
import { CodeEditor } from './CodeEditor';
import { Button } from '../Button';

export const HEADER_HINT = 'To include this header, add "USE_UH" to your script.';
export const STDLIB_INFO = 'duckyPad STDLIB contains many handy helper functions.\nTo include, add "USE_STDLIB" to your script.\nClick "StdLib Docs" to learn more. Updates checked daily.';

/** H2: the header is in use when one of its lines is not blank. */
export function headerInUse(header: string): boolean {
  return header.split('\n').some((line) => line.trim() !== '');
}

export interface HeaderEditorProps {
  state: State;
  /** An operation runs: the editor closes, and the core's flush request takes its text. */
  busy: boolean;
  /** A command waits for its reply. */
  pending: boolean;
  /** The text shown is newer than the check shown. */
  stale: boolean;
  onText: (edit: StoreHeader) => void;
  /** Sends after the pending text; never dropped, unlike a click while a reply is due. */
  run: (commands: readonly Command[]) => void;
}

export function HeaderEditor({ state, busy, pending, stale, onText, run }: HeaderEditorProps) {
  const [opened, setOpened] = useState(0); // a new text box, with the core's text, each time it opens
  const [open, setOpen] = useState(false);
  const check = state.header_check;
  const failed = check !== null && !check.ok;

  // An operation closes the editor; its flush request takes the text. The forced re-check of the
  // script (H5) follows once the operation has ended, since an edit is refused while one runs.
  const closedByBusy = useRef(false);
  useEffect(() => {
    if (busy) {
      if (open) closedByBusy.current = true;
      setOpen(false);
    } else if (closedByBusy.current) {
      closedByBusy.current = false;
      run([{ name: 'check_script', force: true }]);
    }
    // Only a change of `busy` matters here.
  }, [busy]);

  function change(next: boolean): void {
    if (next === open) return;
    setOpen(next);
    if (next) {
      setOpened((n) => n + 1);
      run([{ name: 'store_header', text: state.user_header }]); // H3: stored and checked on open
    } else if (!busy) {
      // H5: Save & Close, Escape (and a click beside the window) store the text, then re-check the script.
      run([{ name: 'check_script', force: true }]);
    }
  }

  return (
    <Dialog open={open && !busy} onOpenChange={change}>
      <DialogTrigger render={<Button />} className="header-btn" data-in-use={headerInUse(state.user_header) ? '' : undefined}
        focusableWhenDisabled={pending} disabled={!state.editable || busy || pending}>
        Edit headers
        {state.marks.header && <span className="unsaved-mark" aria-hidden="true" title="Unsaved changes" />}
      </DialogTrigger>
      <DialogBackdrop className="question-backdrop" />
      <DialogContent className="question header-editor" initialFocus=".header-editor .cm-content">
        <DialogTitle>Edit Headers</DialogTitle>
        <p className="hint">{HEADER_HINT}</p>
        <CodeEditor key={opened} label="User header" initialText={state.user_header} readOnly={busy}
          check={check} onChange={(text) => onText({ name: 'store_header', text })} />
        <p className="editor-check" role="status" aria-live="polite" data-ok={check?.ok ? '' : undefined}
          data-error={failed ? '' : undefined} data-stale={stale ? '' : undefined}>
          {check?.text ?? ' '}
        </p>
        <section className="stdlib-info" aria-label="Standard library">
          <p>{STDLIB_INFO}</p>
          <Button tier="quiet" className="link-btn" onClick={() => run([{ name: 'open_link', link: 'stdlib_docs' }])}>
            StdLib Docs
          </Button>
        </section>
        <div className="question-actions">
          <DialogClose render={<Button tier="primary" />}>Save &amp; Close</DialogClose>
        </div>
      </DialogContent>
    </Dialog>
  );
}
