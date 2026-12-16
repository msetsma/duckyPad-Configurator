# Connect and Deploy to a real pad

A user plugs in a duckyPad and chooses Connect. The app reads the pad and opens its copy on the computer (the pad copy, F8; a new one the first time). Save writes the copy only. Deploy writes the copy to the pad: the Save guards, the Deploy preview, a device backup, the write, and on a Pro the eject and reboot.

## Sub-features

- `connect-new-copy` the first Connect of a pad makes its copy and opens it; the status reads "duckyPad Pro connected" or "duckyPad 2020 connected" and the firmware label shows.
- `connect-pick` with two pads, a picker asks which one.
- `copy-save` Save writes the copy under the library folder, not the pad; the Deploy line reads "Not deployed (n profiles)".
- `deploy` the preview "Deploy these changes?" lists the changed profiles; Deploy writes the pad; the line reads "On the pad".
- `connect-diff` a pad changed since the last Deploy asks which side to keep.

## How to get to it (user POV)

- **Connect** in the status bar or the empty state; Ctrl+Shift+K; the command palette. While the open copy's pad is connected the status bar's button reads `Connected` and is off (`aria-disabled`); the Device room's `Connect again`, Ctrl+Shift+K and the palette's "Connect again" read the pad anew.
- **Deploy** in the status bar, shown while a linked copy is open and its pad is connected. It runs in a modal `getByRole('dialog', { name: 'Deploying to <pad name>' })` with the Save steps; it ends as `Deployed to <pad name>` or `Deploy did not finish`, with a `Close` button. The core's questions (the preview) open over it as `alertdialog`s.
- The CLI `push` (outside the app) is another path to the pad; it is not this feature.

## Driving it with dpv

Preconditions:

- The owner's pad is plugged in (agents may use it without asking, owner decision 2026-12-16). No other app holds it. Note the profile it shows, to put it back after.
- Baseline state. The run's library (`ctx.run.home/.duckypad_config`) is empty, so Connect takes the new-copy path.

- **Connect.** `page.getByRole('button', { name: 'Connect', exact: true }).click()`. A Pro reboots into USB storage first (about 20 s; the status counts down). Answer any firmware alertdialog as a user would, saying which button. The status reads "duckyPad Pro connected"; the profile tabs show the pad's profiles. Proof: `ctx.run.home/.duckypad_config/pads/<model>-<serial>/` exists with `pad.json`; `ctx.keep` `pad.json`.
- **Edit and Save.** Change a key's script, `Control+s`. "Done!"; the line reads "Not deployed (1 profile)". The pad is unchanged (Save never writes it).
- **Deploy.** `page.getByRole('button', { name: 'Deploy', exact: true }).click()`. The alertdialog `Deploy these changes?` lists the profile in `getByRole('region', { name: 'Changed profiles' })`: `ctx.aria` it, choose `Deploy`. A Pro shows `getByRole('list', { name: 'Save steps' })` with Compile, Backup, Write, Eject, Reboot. The status reads "Done!" and names the changed profile; the dialog `Deployed to <pad name>` says the same: `Close` it before the next step.
- **Proof on the pad.** After the reboot, read the pad back with `uv run python tools/hw/dp_ctl.py` or a second Connect, and show the changed key's script. `pad.json` now has `last_deploy`.
- **Put it back.** Undo the edit, Save, Deploy again, so the pad holds what it held before. Then put the pad on the profile it showed (`tools/hw/dp_ctl.py`). Report both.

## Gotchas

- The run's pad copy is not the owner's (`%USERPROFILE%\.duckypad_config`). After a Deploy from the run, the owner's copy still records the old pad, so the owner's next Connect asks "Use the duckyPad's profiles" or "Keep my copy". Deploying the original content back (Put it back) avoids that only if the pad then equals the owner's last Deploy; say so in the report either way.
- A Pro firmware install, or a Deploy the stock firmware stops at a "press a key" prompt, needs a person at the pad. Report that step as not verified.
- Each Deploy also writes a device backup into the run's app data, not the owner's.
- Unplugging during Connect or Deploy is a real failure path (B170); do not test it on the owner's pad without the owner.
- Without a pad, Connect shows "Not found" tips and nothing loads. That proves `connect-none`, not this feature.
