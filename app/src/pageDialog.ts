// The page's own modal dialogs (rename, move, colour pickers, export picker, header editor, the core's questions).

/** A dialog of the page is open: it holds an edit (a name, a colour, a choice) that is not in the model yet. */
export function dialogOpen(): boolean {
  return document.querySelector('[role="dialog"], [role="alertdialog"]') !== null;
}
