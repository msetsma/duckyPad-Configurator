// F21: what Save will change on the target, as the core's `save_preview` question sends it. Three lists of
// profile names (removed, added, changed; an empty one is left out) and a line when files outside the profile
// folders change too. The removed list comes first and reads as a warning: Save deletes those profiles from the
// target. The lists scroll inside the dialog and take the focus, so a keyboard can scroll a long list too.
// F8: at Deploy, the profiles changed on the duckyPad since the last Deploy come first; Deploy replaces them.
// Connect's `connect_diff` question shows its four lists the same way (`ConnectDiffLists`).
import type { ConnectDiff, SavePreview } from './generated/core-protocol';

const LISTS = [
  ['pad_changed', 'Changed on the duckyPad since your last Deploy'],
  ['removed', 'Removed'],
  ['added', 'Added'],
  ['changed', 'Changed'],
] as const;

export function SavePreviewLists({ preview }: { preview: SavePreview }) {
  const shown = LISTS.filter(([field]) => preview[field].length > 0);
  return (
    <div className="save-preview" tabIndex={0} role="group" aria-label="What Save changes">
      {shown.map(([field, heading]) => (
        <section key={field} className="save-preview-list" data-change={field} aria-label={`${heading} profiles`}>
          <h3>{heading} <span className="save-preview-count">{preview[field].length}</span></h3>
          <ul>{preview[field].map((name) => <li key={name}>{name}</li>)}</ul>
        </section>
      ))}
      {preview.other && <p className="save-preview-other">Files outside profile folders will change.</p>}
      {!shown.length && !preview.other && <p className="save-preview-other">No profile changes.</p>}
    </div>
  );
}

const DIFF_LISTS = [
  ['changed_on_pad', 'Changed on the duckyPad'],
  ['only_on_pad', 'Only on the duckyPad'],
  ['only_in_copy', 'Only in your copy'],
  ['changed_in_copy', 'Changed in your copy'],
] as const;

/** Connect's case D lists (F8 S3, minimal; S4 designs the question). */
export function ConnectDiffLists({ diff }: { diff: ConnectDiff }) {
  const shown = DIFF_LISTS.filter(([field]) => diff[field].length > 0);
  return (
    <div className="save-preview" tabIndex={0} role="group" aria-label="What differs">
      {shown.map(([field, heading]) => (
        <section key={field} className="save-preview-list" data-change={field} aria-label={heading}>
          <h3>{heading} <span className="save-preview-count">{diff[field].length}</span></h3>
          <ul>{diff[field].map((name) => <li key={name}>{name}</li>)}</ul>
        </section>
      ))}
    </div>
  );
}
