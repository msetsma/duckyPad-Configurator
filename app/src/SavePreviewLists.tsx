// F21: what Save will change on the target, as the core's `save_preview` question sends it. Three lists of
// profile names (removed, added, changed; an empty one is left out) and a line when files outside the profile
// folders change too. The removed list comes first and reads as a warning: Save deletes those profiles from the
// target. The lists scroll inside the dialog and take the focus, so a keyboard can scroll a long list too.
import type { SavePreview } from './generated/core-protocol';

const LISTS = [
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
      {preview.other && <p className="save-preview-other">The profile list or the user header changes too.</p>}
      {!shown.length && !preview.other && <p className="save-preview-other">No profile changes.</p>}
    </div>
  );
}
