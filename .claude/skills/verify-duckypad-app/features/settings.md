# Settings

A user changes the theme (System, Light, Dark), the zoom, how many backups Save keeps and whether Save shows its preview. The page keeps these in its storage (the run's `webview/` folder) and sends the backups count and the preview setting to the core, which shows them in its state.

## Sub-features

- `settings-theme` switches light and dark; the choice survives a reload.
- `settings-zoom` Zoom in, Zoom out and Default; Ctrl+=, Ctrl+-, Ctrl+0.
- `settings-backup-keep` accepts 1 to 9999, refuses other text, and reaches the core.
- `settings-save-preview` turns the Save preview off: Save then asks nothing.
- `settings-rooms` the rail's Settings button shows a gear; its tooltip and the Device room's say what each room holds. The profile library folder is in the Device room only.
- `settings-module-strip` "Show expansion module strip" off hides the Pro's module strip under the pad (owner issue 5); the strip's Hide button and the palette's "Hide expansion module strip" do the same; a hidden strip always leaves "Show expansion modules" (with "(N keys)" when the modules have keys) in its place.
- `settings-layout` the rail's **Customize layout** button shows or hides the navigator and the Problems panel and resets pane sizes (owner 54); the palette has "Show or hide the navigator".
- `settings-workspace` the navigator's workspace menu (and its icon in the status bar in short windows) opens a folder, connects, lists pads and copies, and shows the backups folder (owner 52).
- `settings-knobs` knob sensitivity is on each knob's card under the pad (`getByRole('region', { name: 'Knob 1' })`, switch "Increase upper encoder sensitivity"), not in the profile settings (owner 30-34).

## How to get to it (user POV)

- The rail's **Settings** button (a room, F24), or "Settings" in the command palette (Ctrl+K).
- Zoom shortcuts anywhere.

## Driving it with dpv

Preconditions:

- Baseline state (fresh `webview/`, so every setting is the default; backups to keep reads 9999 from the run's `DUCKYPAD_BACKUP_KEEP`).

- **Open.** `page.getByRole('button', { name: 'Settings', exact: true }).click()`. The room `getByRole('main', { name: 'Settings' })` opens; call it `settings`. `Edit profiles` goes back.
- **Theme.** `settings.getByRole('radio', { name: 'GitHub' }).click()`, then `settings.getByRole('radio', { name: 'Light' }).click()` in the radiogroup "Light or dark". Screenshot: the window is GitHub in light; `html` has `data-palette="github"` and `data-theme="light"`. `page.reload()`, reopen Settings: both are still checked. The default is Catppuccin in dark.
- **Zoom.** `settings.getByRole('button', { name: 'Zoom in' })`. `settings.getByRole('status', { name: 'Zoom' })` reads `110 %`; the screenshot shows larger text. `Default` returns `100 %`.
- **Backups to keep.** Fill `settings.getByRole('textbox', { name: 'Backups to keep' })` with `abc`: the room says "Enter a whole number from 1 to 9999.". Fill `50`, Enter. Proof: `ctx.protocol()` has a `[core <]` line with `"name":"set_backup_keep","keep":50` and a later state with `"backup_keep":50`.
- **Module strip.** `settings.getByRole('checkbox', { name: 'Show expansion module strip' }).click()`, open a Pro folder: no `getByRole('list', { name: 'Expansion channels' })`. Turn it on again.
- **Save preview off.** Turn off "Show Save preview" in Settings, open `dp20_typical`, edit a key, Save: no preview alertdialog, "Done!".

## Gotchas

- The page's settings live in WebView2 storage, so they are per run. Do not expect the owner's settings, and do not expect them to persist into the next run.
- `DUCKYPAD_BACKUP_KEEP=9999` is the run's default; Settings overrides it for the session.
- `page.reload()` keeps the core running and its state; the page asks `get_state` again. It is not an app restart.
