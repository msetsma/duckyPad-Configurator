// F24 B2: the Problems panel under the editor (J8). Collapsed it is a bar with the error count and the shown script's
// check; open (Ctrl+Shift+M) it lists what the core reports: each profile with problems and its count (a click shows
// the profile), the shown profile's keys with problems (a click opens the key), the open script's check with its line
// (a click puts the cursor on that line) and the user header's. The core checks the shown profile only, so the other
// profiles' keys show as counts.
import type { ReactNode } from 'react';
import type { Command, State } from '../generated/core-protocol';
import { slotName } from '../keyGrid';
import type { CursorRequest } from './editorEnv';

interface ProblemsPanelProps {
  state: State;
  open: boolean;
  onToggle: () => void;
  /** The focused tab is the user header: its check shows in the bar. */
  header: boolean;
  disabled: boolean;
  /** Sends the commands; `cursor` is where the cursor goes once the key shows. */
  go: (commands: readonly Command[], cursor: CursorRequest | null) => void;
  /** Puts the cursor on `line` of the shown script. */
  toLine: (line: number) => void;
  openHeader: () => void;
  /** The splitter above the open panel. */
  splitter: ReactNode;
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`;

export function problemCount(state: State): number {
  const profiles = state.profile_summaries.reduce((sum, summary) => sum + (summary.problems ?? 0), 0);
  return profiles + (state.header_check && !state.header_check.ok ? 1 : 0);
}

/** The bar's check text (owner 45): "Valid", or "Not valid (line N)" and the compiler's message. */
export function checkLabel(check: State['header_check']): string {
  if (!check) return '';
  if (check.ok) return 'Valid';
  return `Not valid${check.line ? ` (line ${check.line})` : ''}: ${check.text}`;
}

export function ProblemsPanel({ state, open, onToggle, header, disabled, go, toLine, openHeader, splitter }: ProblemsPanelProps) {
  const count = problemCount(state);
  const check = header ? state.header_check : state.key_editor?.check ?? null;
  const shown = state.selected_profile;
  const keyCheck = state.key_editor?.check;
  const rows: ReactNode[] = [];
  if (state.header_check && !state.header_check.ok) {
    rows.push(
      <li key="header"><button type="button" className="row problem" disabled={disabled} onClick={openHeader}>
        <span className="err" aria-hidden="true">!</span>
        <span className="name">{state.header_check.text}</span>
        <span className="where">User header{state.header_check.line ? ` · line ${state.header_check.line}` : ''}</span>
      </button></li>,
    );
  }
  if (!header && keyCheck && !keyCheck.ok) {
    const line = keyCheck.line;
    rows.push(
      <li key="check"><button type="button" className="row problem" disabled={disabled} onClick={() => toLine(line ?? 1)}>
        <span className="err" aria-hidden="true">!</span>
        <span className="name">{keyCheck.text}</span>
        <span className="where">Open script{line === null ? '' : ` · line ${line}`}</span>
      </button></li>,
    );
  }
  for (const key of state.profile?.keys ?? []) {
    if (!key.problems || key.slot === state.selected_key) continue;
    const where = slotName(key.slot, state.device_model, key);
    rows.push(
      <li key={`key:${key.slot}`}><button type="button" className="row problem" disabled={disabled}
        onClick={() => go([{ name: 'select_key', slot: key.slot }], { at: 'end' })}>
        <span className="err" aria-hidden="true">{key.problems}</span>
        <span className="name">{[key.name, key.name_line2].filter(Boolean).join(' ') || where}</span>
        <span className="where">{state.profile?.name} · {where}</span>
      </button></li>,
    );
  }
  state.profile_summaries.forEach((summary, index) => {
    if (!summary.problems || index === shown) return;
    rows.push(
      <li key={`profile:${index}`}><button type="button" className="row problem" disabled={disabled}
        onClick={() => go([{ name: 'select_profile', index }], null)}>
        <span className="err" aria-hidden="true">{summary.problems}</span>
        <span className="name">{state.profile_names[index]}</span>
        <span className="where">{plural(summary.problems, 'problem')}: show the profile</span>
      </button></li>,
    );
  });

  return (
    <section className={open ? 'problems open' : 'problems'} aria-label="Problems">
      {open && splitter}
      <div className="problems-head">
        <button type="button" className="problems-toggle" aria-expanded={open} aria-keyshortcuts="Control+Shift+M"
          title="Problems (Ctrl+Shift+M)" onClick={onToggle}>
          <span className="chev" aria-hidden="true">{open ? '▾' : '▸'}</span>Problems
          <span className={count ? 'badge bad' : 'badge'}>{count}</span>
        </button>
        <span className={check && !check.ok ? 'check bad' : 'check'} role="status" aria-live="polite"
          data-ok={check?.ok ? '' : undefined} data-error={check && !check.ok ? '' : undefined}>{checkLabel(check)}</span>
      </div>
      {open && (rows.length
        ? <ul className="problems-list scroll" aria-label="Problem list">{rows}</ul>
        : <p className="none">No problems found in the checked scripts.</p>)}
    </section>
  );
}
