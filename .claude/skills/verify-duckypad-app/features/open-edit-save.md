# Open a folder, edit a key, Save

A user opens a folder of `profile_*` directories, picks a profile and a key, changes the key's script, and saves. Save checks every script, writes a backup of the model, then writes the folder in place: the key's `.txt` source and its compiled `.dsb`.

## Sub-features

- `folder-open` opens a folder after the two model questions and shows its first profile.
- `key-select` selects a key on the pad and shows its script.
- `script-edit` changes a script; the live check reports its result; the Unsaved mark shows.
- `script-error` a script error stops Save and names the key and line.
- `folder-save` writes the backup, the `.txt` and the `.dsb`, and clears the Unsaved mark.
- `save-preview` lists the changed profiles before the write (F21), while "Show Save preview" is on.

## How to get to it (user POV)

- **Open folder** in the status bar, or in the empty state; Ctrl+O; the command palette's Open folder.
- A key: click it on the pad, or its row in the profile list; arrow keys and Enter on the pad.
- Save: **Save** in the status bar, Ctrl+S, the command palette's Save.

## Driving it with dpv

Preconditions:

- Baseline state; the seed `dp20_typical` is unchanged (a fresh run).
- `scripts/drives/open-edit-save.mjs` runs every step below; copy it for variants.

- **Open.** Queue the folder and choose Open folder. `ctx.pick(join(ctx.run.seed, 'dp20_typical'))`, then `page.getByRole('button', { name: 'Open folder', exact: true }).click()`. The alertdialog says "made from": choose `Open as 2020`; then "use this backup on": choose `Use on 2020`. The status bar reads "Local folder (duckyPad 2020)" and the heading `Default` shows.
- **Select a key.** `page.getByRole('button', { name: /^Key 1,/ }).click()`. The key opens in the editor (F24): the `On Press script` textbox reads `STRING key 1` and has the focus, the cursor at the end.
- **Edit.** Type `\nSTRING verified <time>`. The Problems panel's status reads "Code seems OK..." and the Unsaved mark shows.
- **Error path.** Type a line `NOPE` instead. The status reads "Unknown command: NOPE"; Save stops with an error that names the key and the line, and nothing is written (the key's `.txt` is unchanged on disk).
- **Save.** Press `Control+s`. The alertdialog with the changed profiles appears: `ctx.aria` it, then choose `Save`. The status bar reads "Done!" and the Unsaved mark is gone.
- **Proof.** Read `profile_Default/key1.txt` from disk: it ends with the typed line. `profile_Default/key1.dsb` exists. `ctx.run.appData/profile_backups/` has a new `duckyPad_backup_<time>` folder and its `_device_before_save` copy. `ctx.keep` the profile folder; screenshots before and after Save.

## Gotchas

- The seed's Photoshop profile also changes on the first Save: the status reads "Changed Default and Photoshop." because Save rewrites the whole tree in today's format. Assert the key's file, not the profile count.
- The fixture's `Errors` count in the sidebar is 1 before any edit (a seed script fails the check). It is not caused by the drive.
- The script editor sends typed text after a pause or before the next command. Press Save only after the check status updated, or the Save carries the text anyway (the core flushes first); either way assert the file.
- Save's first run in a fresh run may wait for the stdlib fetch ("Fetching standard library..."). Give "Done!" up to 60 s.
