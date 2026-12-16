# Manage profiles

A user adds, duplicates, renames, reorders and removes profiles. The name rules (15 bytes, printable ASCII, no reserved characters) show in the dialog before the change. Every change is in memory until Save, which writes the `profile_<name>` folders and `profile_info.txt`.

## Sub-features

- `profile-new` adds an empty profile from a valid name; an invalid name keeps the button disabled.
- `profile-duplicate` copies the selected profile with its keys under a new name.
- `profile-rename` renames the selected profile.
- `profile-move` moves it up or down, or to a position.
- `profile-remove` asks first ("Remove profile ... and all its keys?", Cancel focused) and removes it.
- `profile-save` writes the new folders and order to disk.

## How to get to it (user POV)

- **New profile** above the list.
- **Profile actions** menu: Duplicate, Rename, Move up, Move down, Remove.
- Right-click a profile row: the same menu.
- Command palette (`Ctrl+K`): Rename, Move to position.
- Alt+Up and Alt+Down on the selected profile; drag a row.
- **Profile settings** (the gear beside New profile, and the gear in the key pane's crumbs) opens the profile's colours and dim settings (owner 48).
- The count under the list reads `N profiles (max 63)` on a Pro (owner 51).

## Driving it with dpv

Preconditions:

- Baseline state. Open `pro_typical` (`Open as Pro`, `Use on Pro`): tabs Coding, Media, Gaming.

- **Duplicate.** `page.getByRole('button', { name: 'Profile actions', exact: true }).click()`, then `page.getByRole('menuitem', { name: 'Duplicate', exact: true }).click()`. A dialog with the name `Coding` says it is "taken by profile 1" and `Duplicate profile` is disabled. Fill `dialog.getByRole('textbox')` with `Coding2` and press Enter. The tab `Coding2` is selected and has Coding's keys.
- **Rename.** Profile actions, `Rename`; fill `CODE TWO`; Enter. The tab `CODE TWO` is selected.
- **Move.** Profile actions, `Move up`. `page.getByRole('tablist', { name: 'Profiles' }).getByRole('tab').nth(0)` reads `CODE TWO`.
- **Palette.** `page.keyboard.press('ControlOrMeta+k')`, type `rename`, Enter. The dialog `Rename profile` opens for the selected profile.
- **Remove.** Profile actions, `Remove`. The alertdialog asks "Remove profile "CODE TWO" and all its keys?" with `Cancel` focused. Choose `Remove profile`. The tab is gone.
- **New.** `New profile`; fill `Verify`; Enter. The tab `Verify` is selected, its keys empty; the Unsaved mark shows.
- **Save and proof.** `Control+s`, answer the Save preview with `Save`. "Done!". On disk: `profile_Verify/` exists, `profile_info.txt` lists it; `ctx.keep` `profile_info.txt`.

## Gotchas

- A removed profile on disk goes only at Save, after the "Delete profiles?" question; the Save preview lists it under removed.
- Names are cleaned as typed: `  Café/  Mode. ` becomes `Caf Mode`. Assert the dialog's "Will be saved as" text and the tab, not the typed value.
- A Pro holds 63 profiles, a 2020 31; Save refuses more.
- Wait for the tab's `aria-selected="true"` after each change before the next menu action.
- While a row is dragged, the list has `data-reordering="dragging"`, the dragged tab follows the pointer and the rows it passes slide aside (owner 21, 50). Drag with `page.mouse` in steps, not `dragTo`, to see it.
