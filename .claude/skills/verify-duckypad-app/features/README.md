# duckyPad Configurator verification map

This folder is the maintained source for verifying what a user does in the desktop app. Read this index first, then use the feature file as the recipe. Each recipe runs inside a drive module (`export default async function (ctx)`) started with `dpv.mjs drive`, as [../SKILL.md](../SKILL.md) describes.

## Baseline preconditions

- `dpv.mjs launch` ended with "ready", and `dpv.mjs doctor` prints only `ok` lines.
- The status bar reads "Not connected": nothing is open, the run's pad copy library is empty, and the page's settings are the defaults (theme System, zoom 100 %, backups to keep 9999 from `DUCKYPAD_BACKUP_KEEP`, Save preview on).
- The seed trees are in `ctx.run.seed`: `dp20_typical` (2020; profiles Default and Photoshop; Default's keys K1 to K15, key 1's script `STRING key 1`) and `pro_typical` (Pro; profiles Coding, Media, Gaming; a `user_header.txt`).
- No pad is plugged in, unless the recipe says so.

## Driving conventions

- Get a tree in with `ctx.pick(path)` and the **Open folder** button, then answer both model questions ("Open as 2020" or "Open as Pro", then "Use on 2020" or "Use on Pro").
- Use roles and accessible names (the handle list in [../SKILL.md](../SKILL.md#drive)). Never use coordinates, CSS classes or tab order.
- After each action, wait for what the user sees change. The page sends nothing while a reply is due.
- One drive per feature. A drive changes the seed trees; launch a new run for a clean seed.

## Proof and skip reporting

- Each proof has a screenshot or ARIA tree of the action and of its result, and the side effect read from disk (`ctx.keep`), not from the page.
- Name the feature ID and the entry point (button, shortcut, palette, menu) with each step (`ctx.step`).
- An entry point that cannot run here (no pad, a key press on the pad) is reported as not verified, with the command tried and the missing precondition. It is never reported as verified through another entry point.

## Feature entry contract

Each feature file starts with an H1 and one paragraph on what the user sees. Then four H2 sections, in this order: `Sub-features` (IDs, one line each), `How to get to it (user POV)` (every entry point), `Driving it with dpv` (starts with `Preconditions:`, then labelled steps with the action, the handle and the result), `Gotchas`.

## Features

- [Open a folder, edit a key, Save](./open-edit-save.md): the core loop on a local folder; the folder on disk and the backup prove it. Complete drive: `scripts/drives/open-edit-save.mjs`.
- [Manage profiles](./profiles.md): new, duplicate, rename, move, remove, from the Profile actions menu, the New profile button and the command palette.
- [Copy and paste a key](./key-clipboard.md): Copy key and Paste key across profiles, undo, and the files Save writes.
- [Settings](./settings.md): theme, zoom, backups to keep, Save preview; what persists and what reaches the core.
- [Connect and Deploy to a real pad](./connect-deploy.md): the pad copy, Save into it, Deploy to the pad. Needs the owner's pad.
