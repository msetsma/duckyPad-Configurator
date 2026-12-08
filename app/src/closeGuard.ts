// The page's side of the close guard (checklist D2 to D5, D17). The shell sends `close_request` for the
// window's close button and the macOS Quit; the core refuses it during an operation and asks about
// unsaved changes (core-protocol.md, the shell's side of closing). The page answers the flush and the
// question like any other and shows why a close was refused.

/** The error card of a refused close; the client keeps one at a time and drops it when the operation ends. */
export const CLOSE_REFUSED = 'Close refused';

/** What the user waits for, by `State.operation`. */
const OPERATION_NAMES: Readonly<Record<string, string>> = {
  connect: 'Connect',
  save: 'Save',
  open_folder: 'Open folder',
  import_profile: 'Import',
  export_profiles: 'Export',
};

/**
 * Why the window stays open (D2; D3, since the core's worker jobs run only inside an operation).
 * Tk beeps; the page says what to wait for. `message` is the core's ("save is running") for an
 * operation the page has no name for.
 */
export function closeRefusedText(operation: string | null, message: string): string {
  const name = operation === null ? undefined : OPERATION_NAMES[operation];
  return `${name ? `${name} is running` : message}. Wait for it to finish, then close the window.`;
}
