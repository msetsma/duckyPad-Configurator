# Copy and paste a key

A user copies a key (its name, colour, options and both scripts) and pastes it into a slot of the same or another profile. The clipboard is the core's, not the OS's. A paste over a key replaces it until Undo paste or Ctrl+Z. Save writes the pasted key's files.

## Sub-features

- `key-copy` copies the selected key; Paste key becomes enabled.
- `key-paste-empty` pastes into an empty slot: name, colour and both scripts.
- `key-paste-over` pastes over a key; Undo paste brings the old key back.
- `key-paste-undo` Ctrl+Z empties the slot again.
- `key-paste-save` Save writes `key<n>.txt` and `key<n>-release.txt` of the new slot.

## How to get to it (user POV)

- Ctrl+C and Ctrl+V on the pad with a key selected (not in the script box: there they copy text).
- **Copy key** and **Paste key** in the key strip's **Key menu** (over the script, F24).
- Undo: Ctrl+Z, or the **Undo paste** button.

## Driving it with dpv

Preconditions:

- Baseline state. Open `pro_typical` as Pro. Coding's key 1 has an On Release script (`key1-release.txt` in the seed).

- **Copy.** Select Coding's key 1: `page.getByRole('button', { name: /^Key 1,/ }).click()` and wait for `aria-pressed="true"`. Press `ControlOrMeta+c` with the pad focused. Open `page.getByRole('button', { name: 'Key menu' })`: `getByRole('menuitem', { name: 'Paste key' })` is enabled; press Escape.
- **Paste into an empty slot.** Choose the `Gaming` tab, select an empty slot (`page.getByRole('button', { name: /^Key \d+, empty$/ }).first()`), press `ControlOrMeta+v`. The slot's name is key 1's; the editor shows both scripts (the On Release tab reads "On Release, has a script").
- **Undo.** Press `ControlOrMeta+z`. The slot reads `empty` again. Paste again for the Save.
- **Save and proof.** `Control+s`, answer the preview with `Save`, "Done!". On disk under `profile_Gaming/`: `key<n>.txt` and `key<n>-release.txt` equal Coding's `key1.txt` and `key1-release.txt`. `ctx.keep` both.

## Gotchas

- Ctrl+C while the script box has focus copies text and sends no `copy_key`. Click the key on the pad first.
- Wait for the slot's `aria-disabled` to go after selecting: a shortcut pressed while a reply is due is dropped.
- Opening the On Release tab shows no notice (owner 26); the script tab opens at once.
- The key strip has `getByRole('group', { name: 'Key tools' })` with Copy key, Paste key, Duplicate key and Remove key buttons (owner 24, 43); each also sits in the Key menu and the palette.
- A paste over a key keeps the replaced key only until the next paste or Save; Undo paste after Save does not bring it back.
