# F24 B1 to B3 screenshots

The built app (`app/src`) against the fake core (`pnpm dev`), taken on 2026-12-16 for the owner's review of the F24 PR. The prototype it follows is in history: `git show d9571e3a:docs/ui-redesign/f24/proto/README.md`.

- Sizes: 1920 by 1080 and 960 by 1080 (a 1080p screen, full and half; the jobs' sizes in [../jobs.md](../jobs.md)).
- Looks: Catppuccin (the default) and GitHub, each in dark and light. Nord, the first other pick, has no light version.
- Scenes: `empty` (nothing open), `edit` (the Pro fixture, key 1 picked: the cursor is at the end of its script), `split-problems` (Ctrl+\ splits the editor, Ctrl+Shift+M opens Problems; the left group is read-only because it is not focused), `device` and `settings` (the rooms).

Names are `<scene>-<width>-<theme>-<light or dark>.png`.
