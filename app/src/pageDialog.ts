// The page's own modal dialogs (rename, move, colour pickers, export picker, header editor, the core's questions).

/**
 * A dialog of the page is open: it holds an edit (a name, a colour, a choice) that is not in the model yet. A modeless
 * one (`data-modeless`, the snippet library, F24) leaves the page's keys working, as it leaves the page usable.
 */
export function dialogOpen(): boolean {
  return document.querySelector('[role="dialog"]:not([data-modeless]), [role="alertdialog"]') !== null;
}

/**
 * The selected profile's tab, where a profile dialog hands the focus back (B209): the palette opens one with no trigger,
 * and the menu's trigger is not the profile it acts on.
 */
export function selectedProfileTab(): HTMLElement | null {
  return document.querySelector('.profile-tabs [role=tab][aria-selected=true]');
}
