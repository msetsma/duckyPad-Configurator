// F24 B2 (J16): the user header in an editor tab, with the logic of "Edit Headers" (slice 4.6, H1 to H9): stored and
// checked when its tab turns live, after each pause in typing, and re-checking the shown script when it stops being
// live. Its top row is tinted, so shared code never looks like one key's script. Fetch Latest (H9) and the StdLib Docs
// link (H8) sit in its strip.
import { useEffect } from 'react';
import { Button } from '../Button';
import { CodeEditor } from '../editor/CodeEditor';
import { HEADER_HINT, STDLIB_INFO } from '../editor/headerText';
import type { EditorEnv } from './editorEnv';

/** The focused group's header tab. */
export function LiveHeader({ env }: { env: EditorEnv }) {
  const { state, busy, text, run, commands } = env;

  // The tab mounts a new text box with the core's text each time it turns live.
  // H3: stored and checked as it shows; H5: the script is checked again once it no longer shows. An operation makes
  // the box read-only; its flush request takes the text.
  useEffect(() => {
    void run([{ name: 'store_header', text: state.user_header }]);
    env.scriptBox.current?.focus(); // J16: one click on the card, and the cursor is in the header
    return () => {
      void run([{ name: 'check_script', force: true }]);
    };
  }, []);

  const fetch = commands.find((command) => command.id === 'fetch_stdlib');
  const docs = commands.find((command) => command.id === 'stdlib_docs');
  return <>
    <div className="crumbs">
      <span className="crumb crumb-key">User header</span>
      <span className="crumb faint">shared by every key with USE_UH</span>
    </div>
    <div className="strip uh-strip" role="group" aria-label="User header">
      <span className="uh-note">{HEADER_HINT}</span>
      <span className="grow" />
      {fetch && <Button className="small" disabled={fetch.disabled} title={STDLIB_INFO} onClick={fetch.run}>{fetch.label}</Button>}
      {docs && <Button tier="quiet" className="small link-btn" disabled={docs.disabled} onClick={docs.run}>StdLib Docs</Button>}
    </div>
    <div className="script-panel">
      <CodeEditor label="User header" initialText={state.user_header} readOnly={busy || !state.editable}
        check={state.header_check} onChange={(next) => text.put({ name: 'store_header', text: next })}
        onView={(view) => { env.scriptBox.current = view; }} />
    </div>
  </>;
}

/** A header tab that is not live (owner issue 3): it looks as the live one, with the header as the core has it, read-only. */
export function StaleHeader({ env }: { env: EditorEnv }) {
  return (
    <section className="script-editor mirror" aria-label="User header, not focused">
      <div className="crumbs">
        <span className="crumb crumb-key">User header</span>
        <span className="crumb faint">shared by every key with USE_UH</span>
      </div>
      <div className="strip uh-strip"><span className="uh-note">{HEADER_HINT}</span></div>
      <div className="script-panel">
        <CodeEditor key={env.state.user_header} label="User header, not focused" initialText={env.state.user_header} readOnly
          check={null} onChange={() => {}} />
      </div>
    </section>
  );
}
