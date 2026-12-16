// F24 B2: the user header's card at the top of the navigator (J16: one click opens it). It counts the defines and
// functions in `State.user_header` and shows the core's check of it (`State.header_check`). How many keys use the
// header needs every profile's scripts, which the core does not send, so the card does not say.
import type { State } from '../generated/core-protocol';

const DEFINE = /^\s*DEFINE\s+\S+/;
const FUNCTION = /^\s*(?:FUN|FUNCTION)\s+[A-Za-z_][A-Za-z0-9_]*\s*\(/;

export interface HeaderSummary {
  readonly defines: number;
  readonly functions: number;
  readonly empty: boolean;
}

export function summarizeHeader(header: string): HeaderSummary {
  const lines = header.split('\n');
  return {
    defines: lines.filter((line) => DEFINE.test(line)).length,
    functions: lines.filter((line) => FUNCTION.test(line)).length,
    empty: lines.every((line) => line.trim() === ''),
  };
}

const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`;

export function headerSummaryText({ defines, functions, empty }: HeaderSummary): string {
  if (empty) return 'Empty: shared code for every key';
  return `${plural(functions, 'function')}, ${plural(defines, 'define')}`;
}

interface HeaderCardProps {
  state: State;
  /** Its tab is the focused one. */
  open: boolean;
  disabled: boolean;
  onOpen: () => void;
}

export function HeaderCard({ state, open, disabled, onOpen }: HeaderCardProps) {
  const summary = summarizeHeader(state.user_header);
  const check = state.header_check;
  const tone = check === null || summary.empty ? null : check.ok ? 'ok' : 'bad';
  return (
    <div className="uh-card-wrap">
      <button type="button" className={open ? 'uh-card open' : 'uh-card'} disabled={disabled} aria-pressed={open}
        aria-label={`User header: ${headerSummaryText(summary)}${tone === 'bad' ? ', has an error' : ''}${state.marks.header ? ', unsaved changes' : ''}`}
        onClick={onOpen}>
        <span className="uh-icon" aria-hidden="true">UH</span>
        <span className="uh-text">
          <span className="uh-title">User header
            {state.marks.header && <span className="unsaved-mark" aria-hidden="true" title="Unsaved changes" />}
          </span>
          <span className="uh-sum">{headerSummaryText(summary)}</span>
        </span>
        {tone && <span className={`uh-state ${tone}`} aria-hidden="true" title={check?.text} />}
      </button>
    </div>
  );
}
