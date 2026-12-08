# F2 edge cases for layout B

The owner picked layout B ([mockups/b-device-centric.html](mockups/b-device-centric.html)) in phase 0. This file lists the edge cases B must cover before phase 4 ([04-new-ui-slices.md](04-new-ui-slices.md)). It comes from four sweeps: profiles, keys and slots, device and operation states, and window and display. Duplicates are merged. Feature IDs (C1, P7, G18 and so on) point to [feature-checklist.md](feature-checklist.md). Bug IDs (B<N>) point to [tech-debt.md](../tech-debt.md) or [archive/tech-debt-fixed.md](../archive/tech-debt-fixed.md). Decisions D1 to D10 are in [README.md](README.md) §1.

"B" means the mockup. "FAB" is B's floating status-and-action card in the lower right. "Core" is the Python core process.

Each case has one mark:

- **must handle in F2**: parity or safety. Phase 4 cannot finish without it.
- **later**: a new feature or a convenience. It can wait until after F2.
- **in F2**: a new feature the owner chose to build in F2 ([section 6](#6-owner-decisions-2026-12-04), item 16).
- A mark that ends in "(owner, 6.N)" records an owner decision; [section 6](#6-owner-decisions-2026-12-04) has the full list.

Rules that apply to every case:

- The UI never moves a core check (limits, names, Save refusals) into its own code. It may disable a control early, but the core still decides.
- Behaviour changes are allowed only as listed bug fixes with tests (project goals). A row that needs a new core query or port says so.

## 1. Profile switcher in B

### How the top bar looks with many profiles

B shows every profile as a tab in the top bar (`#profiles`). The bar is `display:flex; overflow-x:auto`. Each tab (`.ptab`) is `white-space:nowrap` and has no width limit. The counter "N of 63" (or "of 31") sits inside the scrolling bar.

One tab is about 90 px with a short name and 140 to 150 px with a 15-character name. In a 1280 px window the bar has about 900 px left after "+ New", "Profile ▾" and the counter.

| Profiles | What the user sees | Problem |
|---|---|---|
| 1 | One tab | Fine. Move left and right do nothing. |
| 10 | 6 to 9 tabs, then a thin scrollbar | The active tab can be off screen after PgDn. The counter scrolls away with the tabs. |
| 30 | 20 to 30 % of the tabs | Finding a profile takes a lot of horizontal scrolling. There is no search, and Ctrl+1..9 reaches only 9. |
| 64 | A bar of about 6,000 to 9,000 px | Not usable. Tabs past the limit (PR-4) are lost far to the right. |
| Long names | A loaded 60-character name is about 450 px | Names loaded from disk are not cut (PR-11), so one tab can fill the bar. |

So B works up to about 8 profiles. Above that it needs a second way to reach profiles.

### Alternatives

| Option | How | Gains | Costs |
|---|---|---|---|
| A1. Strip + overflow chip | Show the tabs that fit, always with the active one, then a "+23 ▾" chip. The chip opens a list with a filter box. Tabs get a `max-width` and an ellipsis. | Keeps B's top bar. A common pattern (browser tab overflow). Small change. | Tabs in the overflow are hidden, so their badges need a summary on the chip ("2 ⚠"). Reordering across the overflow is awkward. |
| A2. Left rail | A collapsible vertical list: number, swatch, name and badges per row. Drag to reorder, Up/Down to move, a filter above 10 profiles. | Scales to 64. Matches Tk (P1, P16). Room for badges and an unsaved mark. Easy drag reorder. | Takes 180 to 220 px from B's device view, so B moves toward layout A. Needs a collapse for narrow windows. |
| A3. Dropdown with search | One "4 · Zoom ▾" button. Typing filters by name or number. | Compact. Scales. Keyboard-friendly. | The set is not visible at a glance. Switching takes two steps. Reorder needs a separate UI. |
| A4. Ctrl+P quick switcher | An overlay list that filters as you type. Enter switches. | Best for D10. Cheap. Works next to any other option. | Keyboard only, so not a primary UI. Ctrl+P may open Print in the webview (PR-24). |
| A5. Adaptive | The strip up to about 8 profiles, the rail or the overflow above that. | Best of both. | Two layouts to build and test. The UI changes shape as profiles are added. |

### Recommendation (the owner decides)

Use **A1 + A4**:

- Keep B's strip. Give each tab a `max-width` (about 16ch) with an ellipsis and the full name in a tooltip.
- Pin the counter outside the scrolling area.
- Always scroll the active tab into view.
- Add the overflow chip with a filter box. Summarise the badges of hidden tabs on the chip (name too long, trailing dot or space, clash, past the limit, compile error).
- Add a Ctrl+P switcher (with a fallback key, PR-24).
- Add drag reorder in the strip and `Alt+Left/Right` on the focused tab (PR-17).

Keep A2 as the fallback if a test with 30 or more profiles feels cramped. None of this changes core behaviour.

## 2. Profiles

### 2.1 Count limits

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| PR-1 | The limit is 63 on a Pro and 31 on a 2020, not 64 and 32. `profile_limit.max_profile_count`, `dp_constants.MAX_PROFILE_COUNT_PRO`, `MAX_PROFILE_COUNT_DP20` (B103, B106). | The counter says "of 63" or "of 31". | Read the limit from the core. Never hard-code it in the UI. | must handle in F2 |
| PR-2 | List full: New and Duplicate return silently. `profile_list_flow._is_full` in `add_profile` and `duplicate_selected` (P7). | "+ New" stays enabled. | Disable "+ New" and "Duplicate" at the limit, with a tooltip "Pro holds 63 profiles". Turn the counter amber. UI only, the model is unchanged. | must handle in F2 |
| PR-3 | List full: Import shows an error before the file dialog. `save_flow.import_profile`, `import_full_text` (I1). | Import always enabled. | Keep the core dialog. Optionally disable Import as in PR-2. | must handle in F2 |
| PR-4 | More profiles loaded than the limit. With `profile_info.txt` the load has no cap (`profile_reader._build_profile_with_pfinfo_txt`). Without it, legacy folders are cut at `dp_constants.MAX_PROFILE_COUNT` = 64 (`profile_reader._build_profile_without_pfinfo_txt`). So a Pro can load 64 or more, and a local folder read as a 2020 more than 31. Save refuses with `save_flow.has_too_many_profiles` (B103). | "64 of 63" with no warning. | Counter in red, "N too many". Banner: "Save is blocked. Remove or Export N profiles." Badge the tabs past the limit "not loaded by the device". Test with 100 profiles. | must handle in F2 |
| PR-5 | Zero profiles: an empty card or folder, or the last profile removed. `profile_list_flow.remove_selected` calls `ports.clear_keys()`. `connect_flow._show_first_profile` handles a missing first profile. | "No profiles loaded" only when nothing is loaded. With an empty list, `selectProfile` clamps to -1 and the crumb, the grid and the strip break. | An empty state for "loaded, 0 profiles": "No profiles. **+ New** or **Import**." Hide the grid. Hide Duplicate, Rename, Move and Remove. Save stays allowed: an empty model is valid, and D12 asks before deleting profile folders. | must handle in F2 |
| PR-6 | One profile, or the selected tab is at an end. | Move left and right are enabled and do nothing. | Disable Move left on the first tab and Move right on the last. | must handle in F2 |
| PR-7 | After Remove, the row that took its place is selected. Removing the last row selects nothing. `profile_list_flow.remove_selected`, `_reselect`. | Not modelled. | Mirror the core: show "No profile selected" and a prompt to pick one. Selecting the previous profile instead is a behaviour change. | must handle in F2: select the previous profile (owner, 6.3) |

### 2.2 Names

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| PR-8 | New, Rename and Duplicate keep only printable ASCII, remove filename-unsafe characters, collapse spaces and cut to 15 bytes. `profile_store.clean_input`, `dp_constants.MAX_PROFILE_NAME_LEN` (B105). The cleaning is silent. | A toast mentions "cut to 15 bytes". | The name dialog shows a live preview ("Will be saved as: `Cafe`") and a counter "11/15". | must handle in F2 |
| PR-9 | A name of only emoji, non-ASCII or symbols cleans to "" and is refused silently (P6). | Silent no-op. | Disable OK and say "Name needs at least one letter or digit (A-Z, 0-9)". The core stays silent. | must handle in F2 |
| PR-10 | Non-ASCII names loaded from disk, for example a hand-made `profile_Café`. `profile_reader.load_profile` does not filter. Rename pre-fills "Café", and OK unchanged saves "Caf". | Shown as text. | Render the name, and check emoji width and font fallback in the tab. In Rename, warn when the cleaned name differs ("é will be removed"). Put `dir="auto"` and `unicode-bidi: isolate` on names. | must handle in F2 |
| PR-11 | Name over 15 UTF-8 bytes, loaded or imported. The load does not cut names, and Import accepts them (I4). Save refuses: `profile_names.find_long_names`, `save_flow.has_long_names` (B5, B105). A multi-byte name can pass 15 bytes with fewer characters. | The tab grows without limit. | Tab `max-width` with an ellipsis (section 1). Badge "name too long, Save blocked" with a Rename shortcut. Count bytes, not characters. | must handle in F2 |
| PR-12 | Name ends in a dot or a space (loaded). `profile_names.find_untrimmed_names`. Save and Export refuse (`has_untrimmed_names`, B6, B120). New and Rename trim it (`trim_name`). | A trailing space is invisible. | Badge "name ends in '.' or space, Save and Export blocked". Show the character, for example `foo␠`. | must handle in F2 |
| PR-13 | Names that differ only in case or in trailing dots or spaces (`Work`, `work`, `work.`). They load from a Linux folder. `profile_names.name_key` treats them as one. Save refuses with `find_name_clashes`, `clash_text` (B12). | Two tabs that look alike. | Badge every tab of a clash group ("same name as #4, case ignored"). Use the `clash_text` lines in the banner. | must handle in F2 |
| PR-14 | New, Duplicate or Rename to a taken name is refused silently. `is_name_taken`. Rename passes `skip_index`, so a profile may change the case of its own name (P5, P6). | A toast. | Validate in the dialog: "'work' is taken by profile 3 (Work)". Disable OK. Let `Work` to `WORK` through. The core stays silent. | must handle in F2 |
| PR-15 | The same name twice in `profile_info.txt`: the last number wins (data-model §3.1). | Not visible. | No UI work. | must handle in F2 (nothing to build) |
| PR-16 | Import of a clashing name, or a name of only dots and spaces: `IMPORT_CLASH_TEXT`, `IMPORT_NO_NAME_TEXT` (I4). | A toast. | Keep the core dialogs. "Import as..." with the name dialog is a new feature. | must handle in F2 (dialogs); in F2 ("Import as"), owner 6.16 |

Names with `_` and the legacy `profile3_name` form need nothing special.

### 2.3 Order and numbers

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| PR-17 | Order is device order. Tab N is profile N on the OLED. `profile_store._write_profile_info` writes `index+1`. Reorder is one step at a time: `shift_up`, `shift_down` (P9). Moving profile 1 to 40 takes 39 steps. A reorder alone counts as unsaved. | The number badge shows i+1. Move is in the menu only. | Keep the number visible. After a Move, flash the tabs whose number changed. Add `Alt+Left/Right` and drag reorder (a series of swaps in the core). "Move to position..." or a `move_to` port is new and needs a test. | must handle in F2 (keyboard Move); in F2 (drag, move to), owner 6.16 |
| PR-18 | Gaps or numbers ≤ 0 in `profile_info.txt`. They sort first and gaps collapse. | — | Tabs show 1..n. The first Save rewrites the file. | must handle in F2 (nothing to build) |
| PR-19 | New inserts at `insert_point`, Duplicate after the source, Import at the end. Import does not select the new profile (`save_flow.import_profile`). | — | Scroll the new tab into view and flash it. Selecting the imported tab is a behaviour change. | must handle in F2: scroll to and select the imported profile (owner, 6.4) |
| PR-20 | The Profile Autoswitcher (A10) may name profiles by number. **UNCERTAIN**: its rule format was not checked. | — | Show "Profile numbers changed" in the Save summary after a Move or Remove. | in F2, owner 6.16 |

### 2.4 Switching profiles

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| PR-21 | Switching never loses edits. The model holds every profile, and unsaved state is one flag for the session: `session.Session.has_unsaved_changes` compares one `ModelSnapshot` (D4, D5). There is no count. | A dot on one tab (hard-coded) and "3 unsaved". | One "Unsaved" badge with no count, as the core has now. A per-profile dot needs a new core query keyed by profile identity, which rename and reorder make hard. | must handle in F2 (global badge); per-profile and per-key marks come with F8 (owner, 6.2) |
| PR-22 | Editor text not yet in the model when the user switches profile, connects, saves or closes. Tk needs `ui_pending_edits.store_box_edit` because `<<Modified>>` is queued (B40, B142). Covers the script box, the key name box and the open header modal. | Switching just re-renders. | Flush every pending edit to the core before a profile switch, Connect, Save and close. Wait for the flush. Add a test. The key name box, the script box and the header modal do this through one text sender (`app/src/editor/textSender.ts`, `pendingText.ts`): held text goes before the page's next command and into the core's flush. | must handle in F2 |
| PR-23 | Selecting a profile clears the key selection, closes the editor and resets the expansion page (`key_grid_flow.select_profile`, P2, P15, B67). | `selectProfile` does the same. | Keep it. Remembering the last key per profile is a UI-only convenience. | must handle in F2; in F2 (remember key), owner 6.16 |

### 2.5 Profile keys (D10)

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| PR-24 | `Ctrl+1..9` reaches only profiles 1 to 9. `Ctrl+P` may open Print in WebView2 or WebKit. `Ctrl+K` is already Connect. | Profiles 10 to 63 have no direct key. | `Ctrl+9` = last profile. `Ctrl+P` opens the switcher (A4), with `preventDefault`; check it in the spike. Fallback: `Ctrl+Shift+P` or `Ctrl+O`. | must handle in F2: `Ctrl+P`, fallback `Ctrl+Shift+P` (owner, 6.5) |
| PR-25 | PgUp/PgDn and Left/Right stop at the ends. | Clamp. The active tab is not scrolled into view. | Always scroll the active tab into view. Clamp or wrap. | must handle in F2: clamp (owner, 6.6) |
| PR-26 | Tk moves with Up/Down in the focused list (P16). | Left/Right on tabs. | Fine for the strip. Use Up/Down in a rail (A2). | must handle in F2 |

## 3. Keys and slots

The biggest gap: B treats a key as empty when its label is empty (`keyButton`: `const empty = !label`). A key with no name (B68), or with only an `x<N>` line, looks like an empty slot. Its script is hidden and Remove is off. The key data needs an `exists` flag that does not depend on the name (KY-1).

### 3.1 Key existence and names

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| KY-1 | Nameless key (B68): the key exists but `name` is None. Created by `x`, `ab`, `dr`, `SWCOLOR_` or a bare `z<N>` line (`profile_codec._apply_line`). `ui_text.key_button_text` returns `''`. The firmware dims it when Dim Unused is on. Error text says `Key [None]` (`compile_service._compile_or_raise`). | Drawn as an empty slot: "+", no drag, "Empty slot", editor hidden, Remove off. | Base "empty" on `keylist[slot] is not None`. Draw the key in its colour with a muted "(no name)". Open the full panel. Enable Remove. Hint: "No name: the device shows a dimmed key". Show "(no name)" in place of "None" in errors. | must handle in F2 |
| KY-2 | `x<N>` (line 2) with no `z<N>`. `key_button_text(None, line2)` hides line 2, which is still saved. | As KY-1. | Show line 2 muted. The name box shows line 2 with line 1 empty, with a note that line 1 makes the device label. | must handle in F2 |
| KY-3 | Name box cleared. `key_config_flow.rename_key` ignores an empty line 1, so a cleared name never deletes a key. | No logic. | Keep the rule. Hint: "Use Remove key to empty the slot". Done in slice 4.5: the fit line under the name box says so. | must handle in F2 |
| KY-4 | Name length: 7 characters per line, 2 lines (`dp_constants.KEY_NAME_MAX_CHAR_PER_LINE`, `ui_text.clean_key_name_2lines`). The hint says 5 (portrait), 4 (landscape), or 7 and 1 line on a 2020 (`ui_key_config.KEY_NAME_LIMIT_*`). | The hint is fixed at "5 letters / 2 lines". | Take the hint from the core by model and layout, as `key_grid_flow._place_keys` does. Add a counter per line ("5/7"). Mark characters past the hint as "may not fit on the OLED". Done in slice 4.5: the hint comes from `State.key_name_limit`; the fit line counts each line and warns past the hint. | must handle in F2 |
| KY-5 | Non-ASCII, emoji or over-long names loaded from disk. `profile_codec._apply_key_fields` takes the name raw. Display re-cleans (`key_button_text`), so `Café☕Long` shows as `CafLong`, but the raw name is saved. `model_snapshot._label_line` compares cleaned names. | Shows the raw label, which can overflow the key. | Show the cleaned text, as Tk does, with a marker "Name has characters the device cannot show". `clean_input` applies on the first edit. Clip with `overflow: hidden`. | must handle in F2 |
| KY-6 | Empty slot selected, then a name typed: the key is created (`rename_key`, `renumber_keys`, K1). | "Type a name to create a key". | Keep it. Reveal the editor after the first character without moving the focus out of the name box. Done in slice 4.5: the name box keeps the focus while the key appears. | must handle in F2 |
| KY-7 | Remove key on any key, without a question (`key_config_flow.remove_key`, K4). | Off when the name is empty. | Enable whenever the slot holds a key (KY-1). Undo is KY-17. | must handle in F2 |

### 3.2 Scripts

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| KY-8 | Release-only key: press script blank, release script set. `compile_service.compile_key`, `script_text.is_blank_script` (B48). S5 marks the release tab. | The release tab gets no mark. | Dot on the On Release tab when it is not blank. A small "↑" on the key face. With a blank press script, note "Empty: this key acts on release only". | must handle in F2 |
| KY-9 | Script near the size limit. Save refuses at 60911 bytes or more on a Pro (`MAX_BIN_SIZE` from the compiler, `compile_service._is_too_large`, B38) and above 57343 on a 2020 (`compile_service.MAX_DSB_SIZE_DP20` = 0xDFFF, `_is_too_large_for_dp20`, B121). `syntax_check` never checks size, so the live check says "Code seems OK..." until Save. | No size shown. The editor rebuilds one gutter line per input. | Show the compiled size against the model's limit, warning at 90 %. This needs the size from the core. Debounce the live check. CodeMirror draws only visible lines. | in F2 (size meter), owner 6.16; must handle in F2 (debounce) |
| KY-26 | Paste of a huge text into the script box (for example 1 MB, or a `STRING` line thousands of characters long). Tk takes it; `script_editor_flow.store_edit` stores it, `check_syntax` compiles the whole listing, and only Save refuses the size (KY-9). | A textarea re-renders the gutter on every input. | Send the text to the core once per debounce, not per keystroke. Run the live check off the input path, with the old result greyed while it runs. CodeMirror keeps long lines usable. No paste limit in the UI: the core decides. | must handle in F2 |
| KY-27 | Undo across a key or tab switch. The Tk script box has `undo=True` (`ui_script_editor._build_textbox`), and `TkScriptEditorView.show_text` replaces the text with no `edit_reset`. So Ctrl+Z after a switch can bring back the previous key's script, and `store_edit` writes it into the new key. From the code; not reproduced. | One textarea; browser undo spans re-renders the same way. | Never undo into another key's text: one CodeMirror history per key and tab, or clear the history on every switch. File the Tk behaviour as a bug in `tech-debt.md` first. | must handle in F2 |
| KY-28 | Paste of many lines or a long text into the key name box. `ui_text.clean_key_name_2lines` keeps the first two lines and cuts each to 7 characters. | One input per line. | Show the cleaned result live (KY-4). A multi-line paste into line 1 fills line 2, as in Tk. Done in slice 4.5: one two-line box; the fit line shows the cleaned name. | must handle in F2 |

Compile errors are in DV-25.

### 3.3 Colours

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| KY-10 | Label colour on the key. `ui_text.adapt_color`, `DARK_TEXT_LUMA_THRESHOLD = 145`. | `textOn` uses 140 and another formula, so mid-tones can differ from Tk. | Use one core rule: the core sends `foreground` per slot, as `redraw_keys` does. WCAG contrast is a documented change that alters UI snapshots. | must handle in F2: WCAG contrast, one core rule (owner, 6.9) |
| KY-11 | Key colour near black or near the empty-slot colour. `key.color`, else `profile.bg_color`. | A black key vanishes on the dark device body. A key near #3a3a3d looks empty. | A 1 px border in a lighter or darker shade of the key colour. Draw empty slots by shape (dashed outline, "+"), not by fill alone. | must handle in F2 |
| KY-12 | White profile colour on the light theme. | `.ptab .sw` has no border. | A 1 px border on every swatch. | must handle in F2 |
| KY-13 | Dim unused keys (G3, `key_grid_flow.redraw_keys`). An empty slot uses the profile colour when Dim is off. The firmware also dims keys with an empty first name line. | The checkbox changes nothing. | Empty slots in the profile colour when Dim is off. When Dim is on, also dim nameless keys. Keep the "+" either way. | must handle in F2 |
| KY-14 | Key-down colour. `profile.kd_color`. Turning it on uses `state.last_rgb` (P11). The firmware default when off is **UNCERTAIN** (data-model §3). | A static white swatch, always on. | Show `kd_color`, greyed when off ("firmware default"). A "preview pressed" state is new. | must handle in F2; in F2 (preview), owner 6.16 |
| KY-15 | Colour on encoder or expansion slots. `key_config_flow.pick_key_color` takes any slot, and Save writes `SWCOLOR_N`. Whether encoders or modules have LEDs is **UNCERTAIN**. | Encoders show the profile colour, modules show the key colour. | Show the real value for every slot type. Add "(no LED on this part)" once LED presence is confirmed. | must handle in F2 |

### 3.4 Layout, drag and pages

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| KY-16 | Rotated Pro. `IS_LANDSCAPE` changes only the placement (`ui_layout.landscape_placements`), never slot numbers. The hint becomes 4 letters. Old 2020 firmware (3.0.0 to 3.0.4) ignores it. | The Rotate box does not rotate the grid. | Draw a 5 x 4 grid from `landscape_placements`. Keep the slot numbers. Arrow keys follow the screen, not slot order. Rotate is a button with a rotate icon, not a checkbox (owner request 2026-12-04). It toggles between the only two states the profile can store: upright and a quarter turn to the left. A button that turns 90° each press would show 180° and 270° states that `config.txt` cannot store, so it is not used unless new firmware adds them. See [device-drawing.md](device-drawing.md). | must handle in F2 |
| KY-17 | Drag onto an occupied slot always swaps (`key_grid_flow.release_drag`, `renumber_keys`, G8). The target is selected after the drop (G19). Swaps rename `key<N>` files, which leads to the `stale_key_files` question at Save. | Swaps and opens the target. | Keep it. Say "swap with Undo" in the drop hint. Undo (Ctrl+Z) for the last swap or remove is new. | must handle in F2, with undo (owner, 6.8) |
| KY-18 | Carry a key across views or expansion pages with M. Tk allows only visible targets (`_visible`, B82) and cannot drag between pages. | `setPage` and `setView` keep the carry, so B allows a pad-to-module move. | This is new behaviour (G18). If kept, show a chip "Carrying Undo: Enter to drop, Esc to cancel". Cancel the carry when a dialog or menu opens. | must handle in F2: keep the cross-view carry (owner, 6.7) |
| KY-19 | A 2-line key on an encoder slot: encoder labels show line 1 only. | Line 2 hidden. | A small "+1 line" marker. The panel still edits both lines. | must handle in F2 |
| KY-20 | Encoder slots 20 to 25. Captions `ui_layout.ROTARY_CAPTIONS`, wording `dropped_keys.slot_label`. Half-step setting P14. Which encoder is "Upper" in `profile_list_flow.set_halfstep` is **UNCERTAIN**. | Two knobs with three slots each. | Use the `slot_label` wording. Show the half-step state in the panel once the mapping is confirmed. | must handle in F2 |
| KY-21 | Expansion modules: 4 x 8 slots (36 to 67), pages wrap (G20). The app cannot detect attached modules. A page change clears the selection. | "Module N of 4". Keys on other pages are invisible. | Page dots with a key count per page. Note "Keys on a module that is not plugged in do nothing". No "attached" state. | must handle in F2 |
| KY-22 | Spare slots 26 to 35 holding keys from a hand-edited `z27`. `visible_slots` never shows them. A Pro Save writes them; a 2020 Save drops them (B69). | Not shown. | A "Hidden keys" note per profile with `slot_label` ("spare slot N") and Remove. Tk does not show them either. | in F2, owner 6.16 |

### 3.5 2020 specifics

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| KY-23 | Keys a 2020 cannot hold (column 4, encoders, expansion, spares) still in the model. Hidden by `key_slots.visible_slots` (B13). Save asks with `save_flow.confirm_dropped_keys`, No by default (B69, D10). | Hidden with no hint until Save. | A banner per profile: "3 keys this duckyPad 2020 cannot hold", listed with `slot_label`, with Export or Remove. Count from `dropped_keys`. The Save question stays. | must handle in F2 |
| KY-24 | 2020 key numbers. The model is always in Pro layout. The 2020 file number comes from `key_layout.get_appropriate_key_index` (Pro key 5 is 2020 key 4). | The crumb shows the 2020 array index. | The core sends the slot and the target key number. The crumb shows the target number. Drag uses the slot. | must handle in F2 |
| KY-25 | A Pro tree opened as a 2020 folder. `load_tree(is_dir_for_dp24=False)` keeps key files 1 to 15 (`load_report._is_key_loaded`, the rest reported and protected, B4) and remaps them with `dp20_keylist_to_dp24`, so the grid shifts. | Not modelled. | Show the B4 load notice (DV-27). A warning before load when the folder has `key16` or higher ("This looks like a Pro backup") is new. | must handle in F2 (notice); in F2 (warning), owner 6.16 |

## 4. Device and operation states

B has four mock states: `disc`, `idle`, `saving` and `error`. It needs five more FAB states:

- **Connecting**: waiting for the drive or the 2020 dump (DV-12, DV-13).
- **Loaded, no target**: profiles visible, Save off (DV-15).
- **Folder mode**: a path instead of a device (DV-19).
- **Saved, but not ejected**: two variants, edits saved or unsaved (DV-32, DV-33).
- **Device state unknown**: after a Save failed part way (B144, DV-29).

The FAB also shows phase texts from the core: "Fetching standard library...", "Waiting for drive...", "Backing up current profiles...", "Ejecting...". Every operation-end event must leave the busy state, whatever the outcome.

### 4.1 Finding a device

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-1 | No device found. `hid_common.scan_duckypads` returns `[]`. `connect_flow._not_found_fallback` shows tips; OK opens a folder (C3). | Connect goes straight to `idle`. | A core dialog with the tips. Cancel leaves the empty card and returns the focus to Connect. | must handle in F2 |
| DV-2 | A device found but not opened (B17). Text and buttons per OS: `connect_prompts.scan_failed_text`, `scan_failed_asks_yes_no`, `connect_flow._scan_failed_fallback` (C4). | Not shown. | One dialog component that takes the text and buttons from the core. The UI never branches on the OS. | must handle in F2 |
| DV-3 | The device replies BUSY or ERROR. `hid_common.get_all_dp_info` drops it, so the user sees "not found" (C2). | Not shown. | As DV-1. An extra tip "If the duckyPad is busy, wait and press Connect again" is wording only. | must handle in F2 |
| DV-4 | Two or more devices. `connect_flow._pick_duckypad`, columns from `ui_text.dp_info_str`. Closing the picker stops Connect. Select with no row does nothing (C5). | No picker. | A modal picker: arrows move, Enter picks, Esc cancels. The FAB and the drawing follow the picked model from the core snapshot, not a toggle. | must handle in F2 |
| DV-5 | Two Pros with the same low 16 bits of serial. The drive label `DP24_XXYY` holds only those bits (B45, `drive_wait.msc_disk_label`). `DUCKYPAD_MS_MOUNTPOINT` overrides it. | "drive DP24_4F21". | Show the full serial and the drive label, so a mismatch is visible. Keep the logic (known bug B45). | must handle in F2 |
| DV-6 | Unplugged while idle. Nothing watches the device; the app finds out at the next Save. | A green "connected" dot forever. | Say "Loaded from duckyPad Pro 4F21" with a neutral dot. Live device polling is new. | must handle in F2 (wording); in F2 (polling), owner 6.16 |

### 4.2 Firmware and update labels

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-7 | Firmware too old or too new. `fw_gate.is_dp_fw_valid`, `fw_window.FW_WINDOWS` (3.0.0 to 3.10.0). OK opens the firmware guide (D6) or the app release page (D7). Connect stops. | The sub-line always says "up to date". | A core dialog, then the previous state. FAB sub-line "Firmware 2.x is too old for this app". | must handle in F2 |
| DV-8 | Pre-release firmware such as `3.10.0-beta` sorts below its release (`version_order.version_key`, B44). | — | Show the version as the core reports it. | must handle in F2 (nothing to build) |
| DV-9 | Unknown model byte: `fw_window.check` returns `FwStatus.UNKNOWN`, `fw_gate.is_dp_fw_valid` shows no dialog, `fw_gate.dpp_is_fw_compatible` returns False, and Connect stops silently (D7). | — | Return to the previous state, never a stuck "Connecting". A message is a behaviour change. | must handle in F2, with a message (owner, 6.10): done in slice 4.9 ("Unknown duckyPad", checklist row C22) |
| DV-10 | Firmware check offline or slow. `fw_gate.print_fw_update_label`, 2 s timeout (`check_update.UPDATE_CHECK_TIMEOUT_S`). The label is set before the version gate, so a rejected device can get one (D8). | Always "up to date". | Use the core's states: Unknown, Up to date, Update available (a link). Clear the label when the gate rejects the device. | must handle in F2 |
| DV-11 | App update label. `update_label.app_update_label`: Checking..., Up to date, "Update available! Click me!", Unknown (D9). | Always "up to date". | The four core states. For "Update available", an amber dot on the More button and a menu item that opens the release page. | must handle in F2 |

### 4.3 Connect

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-12 | A Pro's drive is slow. `drive_wait.msc_drive_path` polls every 0.5 s (`drive_wait.MSC_POLL_S`) up to `DUCKYPAD_MS_TIMEOUT` (default `app_config.DEFAULT_MSC_TIMEOUT_S` = 20 s), then "duckyPad didn't show up in time!" (C9, C10). | No connecting state. | A `connecting` FAB state with the core's text and the lock overlay. No Cancel, because the core flow is synchronous. The timeout dialog returns the previous state. | must handle in F2 |
| DV-13 | A 2020 still starting or a slow SD dump. `connect_flow._connect_and_load` waits up to 5 s (`hid_find.wait_for_start`, B158). `dp20_dumpsd.dump_sd` reports progress. "Empty HID response!" on failure (C11, C12). | No connecting state. | The same state with the dump progress from the core. Throttle the text (WN-17). | must handle in F2 |
| DV-14 | Unplugged during Connect. `OSError` or `DeviceError` gives "Connect failed" (B11, B170). `connect_flow.connect_button_click` restores the previous device and status (B6, `connect_state.capture_connection`). | Not shown. | The error dialog, then the exact previous snapshot. Never show a half-loaded device. | must handle in F2 |
| DV-15 | Connect fails after the UI reset: the old profiles come back but Save stays disabled until the next load (user-flows §2). | Save is on whenever profiles exist. | A `loaded, no target` state: profiles read-only, Save off with "Press Connect or open a folder". The core snapshot says whether editing is enabled. | must handle in F2 |
| DV-16 | A tree that cannot load: `ProfileLoadError`, "Cannot load profiles" (B65, B171, B172). On a 2020 the text adds the mirror hint (B173, `connect_flow._MIRROR_HINT`). | Not shown. | A core dialog, then the previous state. | must handle in F2 |
| DV-17 | Connect with unsaved changes. `connect_flow._may_replace_model` asks, No by default (B142, D1). | A toast, asked even without changes. | Ask only when the core says unsaved. Flush pending edits first (PR-22). Done in phase 3 PR 5, except Quit from the Dock (`core-protocol.md`, the shell's side of closing). | must handle in F2 |

### 4.4 Local-folder mode

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-18 | Opening a folder asks two questions: the source model (C17), then the target model when no device is known (`connect_flow._ask_target_model`, C18). | A toast names the first only. | Both as core dialogs, in that order. The drawing follows the target model. | must handle in F2 |
| DV-19 | A folder is loaded (`local_dir`). "Selected: <path>" (C19). Save writes into that folder (B14). Firmware Unknown. | The FAB always shows a device and serial. | A FAB variant "Folder: <path>" (middle ellipsis, full path on hover, Copy), no serial, no firmware, Save tooltip "Writes into this folder". | must handle in F2 |
| DV-20 | Restoring from a backup: Save writes into the backup folder itself (B22, user-flows §7). | Not shown. | Note "Save changes this backup" when the path is under `profile_backups/`. Display only. | must handle in F2 |

Pro keys hidden in a 2020 target are KY-23.

### 4.5 Save: refusals and questions

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-21 | Refusals before any write, in this order: linked folders or files (B108, B110), too many profiles (B103, B106), a name over 15 bytes (B105), a name ending in a dot or a space (B120). `save_flow.save_click`: `has_linked_profiles`, `has_too_many_profiles`, `has_long_names`, `has_untrimmed_names`. | Only the compile error is mocked. | The core dialog, then FAB idle with "Save cancelled". Select the named profile tab. Never move these checks into the UI. | must handle in F2 |
| DV-22 | Dropped keys on a 2020 target: `save_flow.confirm_dropped_keys`, No by default (D10). | Not shown. | A core yes/no dialog. No answer counts as No. | must handle in F2 |
| DV-23 | "Delete profiles?" (`confirm_profile_deletes`, D12) and "Delete old key files?" (`ask_stale_key_files`, D13). No by default. After No, a Pro stays in mass-storage mode. | Not shown. | Warning dialogs with the focus on No, so Enter does not delete. After No, "Save cancelled" and the edits stay unsaved. | must handle in F2 |
| DV-24 | The device backup fails: `save_flow.back_up_device`, `device_backup.backup_failed_text` (D14). The PC backup tree fails: `profile_store.write_profile_tree` raises `SaveError` (B10, B12). | Not shown. | A core dialog. FAB "Save cancelled" or `error` with no key flag. | must handle in F2 |
| DV-25 | Compile error. `compile_service.compile_all_scripts` compiles every non-None key, stops at the first error and names profile, key and line (B8). The key can be in another profile, on another expansion page, an encoder slot, a spare slot or a 2020-hidden slot. Variants: a release-script error; an error in a `USE_UH` line; a whole-program error (`compile_service.WHOLE_PROGRAM_ERRORS`) with no line; "Script size too large!" (B9, B121) with no line. | Opens a pad key in the current profile, always on the press tab. | The core error carries profile, slot, tab and line, or says there is none. The UI selects the profile tab (scrolled into view), the view and the page, opens the key on the right tab and marks the line (D9). A `USE_UH` error opens Edit Headers. A slot the grid cannot show is named with `dropped_keys.slot_label`, with Remove. The tab gets an error badge until the next compile. The FAB shows one summary line and Details (WN-18). | must handle in F2 |
| DV-26 | Save waits for the stdlib fetch: `startup_checks.finish_stdlib_fetch`, "Fetching standard library..." (B2). Export waits too (I7). | Jumps to "Saving...". | A FAB phase under the lock overlay. Closing then asks the worker-job question (DV-40). | must handle in F2 |
| DV-27 | "Some files were not loaded": `save_flow.show_skipped_notice_once`, once per load (B4, D11). Lists cut at 12 by `load_notice.skipped_notice_text`. What is skipped and kept is DV-45. | Not shown. | A dialog above the lock overlay. | must handle in F2 |
| DV-28 | Save target gone: `save_flow._ready_target`. A Pro remount takes up to 20 s (`DRIVE_TIMEOUT_TEXT`). A gone folder: `TARGET_GONE_TEXT`. A gone 2020 mirror: `MIRROR_GONE_TEXT` (B18). | Not shown. | "Waiting for drive..." during the remount. "Save cancelled" after each error. Do not point at Connect after `TARGET_GONE_TEXT`. | must handle in F2 |

### 4.6 Save failing part way, eject, card problems

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-29 | 2020 unplugged during Save: `sync_exec.apply_ops_hid` raises `DeviceUnreachableError`, `DeviceTimeoutError` or `DeviceBusyError` (B9). `Session.mark_sync_started` makes the model unsaved (B144, `session.TargetUnknown`). | Not shown. | FAB `error` with the `save_errors.save_failed_text` dialog. Under `TargetUnknown`, show "Device state unknown: save again". The unsaved badge stays even if edits are undone. | must handle in F2 |
| DV-30 | 2020 changed since Connect: `hid_find.find_connected_path` raises `DeviceChangedError` (B154). | Not shown. | The same error state, with the core text. | must handle in F2 |
| DV-31 | Pro unplugged during the copy, card full (ENOSPC) or card read-only. A delete raises `SyncDeleteError` (B56). A copy raises a plain `OSError`, shown in an info box titled "save_click" with the status unchanged (B25). | Not shown. | The operation-end event always ends `saving`. Show B25 as an error state with the core text. The unchanged Tk status is not copied. | must handle in F2 |
| DV-32 | Eject still running after 30 s (macOS, Linux): `hid_op.eject_drive` raises `domain_errors.EjectTimeoutError` (`hid_op.EJECT_TIMEOUT_S` = 30). "Saved, but not ejected", "Do not unplug yet", no reboot, no "Done!". Edits count as saved (B19). | Every Save ends with "Done!". | A FAB warning state that stays (amber dot, not a toast). Clear the unsaved badge. Draw the drive as still mounted. | must handle in F2 |
| DV-33 | Eject not confirmed (Windows B76; macOS and Linux B174, including a read-only remount): `EjectUnconfirmedError`. Same title, text ends "press Save again", edits stay unsaved. | Not shown. | The same warning state, but the unsaved badge stays. Tell DV-32 and DV-33 apart by the core's `saved` flag, never by text. | must handle in F2 |
| DV-34 | Windows drive flushed but held by another program: only logged, then "Done!" (user-flows §10). | "Done!". | Keep "Done!". Showing the log line needs a new core event. | in F2, owner 6.16 |
| DV-35 | Save worked: "Done!" (B17), then `mark_saved`. | A toast, then `idle`. | Keep it. The FAB sub-line also says "Done!". | must handle in F2 |

### 4.7 Startup checks

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-36 | Startup stdlib fetch offline: `ds_stdlib.fetch_update` returns `NETWORK_ERROR` and the cache stays (H10). | Not shown. | Show nothing. "Stdlib: cached (date)" in Edit Headers is new. | must handle in F2; in F2 (date), owner 6.16 |
| DV-37 | A startup result arrives during an operation. `tk_gui.repeat_func` applies it only when no operation runs. | Not shown. | The core sends it after the operation; the UI only renders it. | must handle in F2 |
| DV-38 | "Fetch Latest" finishes after the header modal closed: nothing is shown (H9). | A toast at once. | Disable the button until the result arrives. Drop a late result (keeps H9) or show a toast. | must handle in F2: toast for a late result (owner, 6.11) |

### 4.8 Closing and locking

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-39 | Close during Connect, Save, Import or Export: `close_flow.close_handler` refuses with a beep (D2). | Not handled. | The Tauri close event goes to the core. On refusal, a toast "Wait for Save to finish". Done in slice 4.10: a card "Save is running. Wait for it to finish", gone when the operation ends (`app/src/closeGuard.ts`). | must handle in F2 |
| DV-40 | Close during a worker job: "Still working... Close anyway?", No by default (D3). | Not handled. | A core dialog. The UI never kills a Save on its own. | must handle in F2 |
| DV-41 | Close with unsaved changes: "Close without saving?", No by default (B40, D4). macOS Quit is guarded too. | Not handled. | Route Cmd+Q and the window X to the core. Flush pending edits first (PR-22). Done in phase 3 PR 5, except Quit from the Dock (`core-protocol.md`, the shell's side of closing). | must handle in F2 |
| DV-42 | The UI crashes or reloads during a question: the answer is No or Cancel. A Save already writing finishes (D17). | — | After a reload, rebuild from the core snapshot, including the running operation and its FAB phase. | must handle in F2 |
| DV-43 | Input during an operation: `operation.run_exclusive`, `ui_input_lock` (A7). | Only `saving` has the lock overlay. Profile tabs, the hint and toast links still take input. | Make the stage and the top bar `inert` for every operation, except the FAB status (a live region). Disable profile tabs and their keys too. Core dialogs sit above the lock and take the focus. Esc never answers Yes. | must handle in F2 |

### 4.9 Card contents and the environment

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| DV-44 | Folders and files on the card that are not profiles: `System Volume Information`, macOS `._*` and `.Trashes`, user files, `keymaps`. The sync touches only names that pass `sync_plan.is_duckypad_file` (`DUCKYPAD_FILE_WHITELIST`, `DUCKYPAD_FILE_BLACKLIST`). Other names are never read, never reported and never deleted. | Not shown. | Show nothing. Never list the card's root in the UI as if it were the profile set. | must handle in F2 (nothing to build) |
| DV-45 | Paths the load skipped (B4): a `profile_*` folder not in `profile_info.txt` (`load_report.SkipReason.UNLISTED_PROFILE`), key files with no key in `config.txt`, unreadable files, other `is_duckypad_file` names. `LoadReport.protected_paths` keeps them; `sync_scan.get_file_sync_ops(protected=...)` never deletes them. When the user removes a profile whose folder holds one, Save empties the folder around it (`sync_plan.must_empty_around`), so the folder stays. Lost `config.txt` and `profile_info.txt` lines are not written back (B4 rest). | Not shown. | The DV-27 notice. Remove says "removed from the duckyPad's list", not "deleted from the card". No tab for an unlisted folder: listing it needs a new core query. | must handle in F2 (wording); in F2 (list unlisted folders), owner 6.16 |
| DV-46 | Two app instances. The Tk app has no single-instance lock: two Tk windows, or Tk beside the new app, may load and save the same device or folder, and the last Save wins. The new app's core holds a one-core lock on the app-data folder (phase 6.1, [core-protocol.md](core-protocol.md#one-core-per-app-data-folder)): a second window's core waits behind the `other_session` gate, every edit and operation refused, until the first core ends. Backup folders are named to the second (`profile_store.BACKUP_TIME_FORMAT`), so two Saves in one second may share one name. The stdlib cache allows another instance (`ds_stdlib._remove_stale_temps`). | — | Tauri's single-instance plugin would focus the open window. That is a behaviour change (it narrows nothing, but it is new). Without it, nothing to build. | must handle in F2: single instance (owner, 6.14) |
| DV-47 | The Pro's drive letter changes (Windows), for example after the reboot that follows Save, or when another USB drive takes the old letter. Fixed as B175: `save_flow._ready_target` looks a Pro's drive up again by label (`msc_drive`, `drive_wait.msc_drive_path`) before every sync and syncs to the path it finds, so another drive at the old letter is never the target. | "drive DP24_4F21". | The core handles it (B175). The FAB shows the drive path and label (DV-5). | B175, fixed in the core on 2026-12-04 (owner, 6.15) |
| DV-48 | The PC sleeps or resumes during Connect or Save. On resume the USB device is reset: the Pro drive vanishes mid-copy (DV-31, B25 or `SyncDeleteError`), a 2020 handle fails (DV-29), the drive wait times out (DV-12), or an eject times out (DV-32). There is no handling of its own. The webview may also reload. | Not shown. | Every operation-end event ends the busy state. After a reload, rebuild from the core snapshot (DV-42). Keeping the PC awake during Save is new. | must handle in F2; in F2 (keep awake), owner 6.16 |

## 5. Window and display

Sizes are from the mockup CSS in logical px: a Pro pad is about 520 x 560, the editor panel 580 wide, the FAB 330 wide (`right: 600px` when the panel is open), the top bar 52 high.

### 5.1 Window size

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-1 | Smallest window. Tk is fixed at 1070 x 605 (`ui_app.build_app`). The new window is resizable (A5). | No minimum. Panel, FAB and hint collide. | Tauri `minWidth`/`minHeight` about 900 x 600. Below about 1150 wide the panel overlays the canvas. Below about 700 high the pad shrinks (WN-7). Test both models at the minimum. | must handle in F2 |
| WN-2 | The FAB covers keys. Below about 930 px it leaves the window. At 1366 px it covers key 20, the key the error state opens. | Floats over the canvas. | The FAB never covers a key slot: a bottom bar under the canvas, docked to the top bar, or a one-line collapsed card when space is short. | must handle in F2: bottom bar under the pad (owner, 6.12) |
| WN-3 | The hint box overlaps the FAB and the pad (`.hint`, 290 px). | Overlaps in small windows. | Collapsible behind `?`. Hide it below a set height. Remember the choice (localStorage). | must handle in F2 |
| WN-4 | Restored window size on a monitor that is gone, or at another DPI (A5, slice 4.10). | — | Store size, position and maximised state in logical px. Clamp to an existing monitor, else centre. Check the Tauri window-state plugin. Test with a monitor unplugged. | must handle in F2 |
| WN-5 | Huge monitors (4K at 100 %, ultrawide). | The pad stays small; the FAB and toast are far away. | Key size grows with the canvas, capped at about 120 px. Keep the FAB near the pad. The panel may grow to about 40 % for a wider editor. | in F2, owner 6.16 |

### 5.2 DPI, scaling and fonts

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-6 | HiDPI 125 to 200 % and moving between monitors. Tk is not DPI-aware; WebView2 is. 1920 x 1080 at 150 % leaves about 1280 x 680; B needs about 820 px of height. A 1366 x 768 laptop at 125 % cannot fit pad and panel side by side. | Sharp, but the canvas scrolls and the FAB covers it. | Test 100 to 200 % on Windows (todo test T4 of phase 1) and in phase 5. Re-fit on `ScaleFactorChanged`. Fit the pad (WN-7). | must handle in F2 |
| WN-7 | The pad cannot shrink: `.key` 76 px, `.knob` 58 px, `.screen` 190 x 70. | Scrolls only. | Draw the pad from one size variable (`--key`) set by a ResizeObserver or container query, minimum about 56 px. See [device-drawing.md](device-drawing.md). | must handle in F2 |
| WN-8 | `DUCKYPAD_UI_SCALE` (A4, `app_config.AppConfig.from_env`, `ui_theme.scale_font_size`, B52). | Missing. | Map it to the webview zoom at start (`setZoom`). Ctrl/Cmd with `=`, `-` and `0` to zoom. Store the zoom with the window state. Done in slice 4.10, with the zoom stored like the theme, not in the shell's window state (`app/src/zoom.ts`). | must handle in F2 |
| WN-9 | OS text scaling. Key names are up to 7 monospace characters on 2 lines in a 76 px key. Fixed-height bars clip. | At 200 % text the names overflow. | Size key faces from `--key`, not the OS text size: they picture the device. The rest uses rem with no fixed text heights. Check whether WebView2 follows the Windows text size (todo test T5 of phase 1) and GNOME (phase 5). | must handle in F2 |
| WN-10 | Linux fractional scaling and `GDK_SCALE` on WebKitGTK 4.1 (Q6). Some GPUs give blank windows (research §2). | — | Check X11 and Wayland on the owner's desktop in phase 5. Accept blurry text if WebKitGTK forces it. | must handle in F2 (phase 5) |

### 5.3 Theme

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-11 | The OS theme changes while the app runs. Tk detects it once (`ui_theme.Theme.detect`, B41). A3 adds System, Light, Dark. | `matchMedia` is read only on render. | Listen to `matchMedia(...).addEventListener('change')` and Tauri `onThemeChanged`. Call `window.setTheme` so the title bar matches ("System" passes `null`). Native dialogs keep the OS theme; app-built dialogs follow the app. | must handle in F2 |
| WN-12 | Windows high contrast (forced colours). D10 drops contrast checks, but forced colours remove backgrounds and shadows. | Key colours, swatches and the error band vanish. Selection, focus and carry look the same. | `forced-color-adjust: none` on key faces and swatches. A non-colour error-line marker (a gutter glyph). Selection, focus and carry differ by shape: solid, double, dashed. Check once on Windows (todo test T6 of phase 1). | must handle in F2 |
| WN-13 | Focus ring on a key of a similar colour (`--focus` amber on a yellow key). | Hard to see. | A two-tone ring (dark inner, light outer) with an offset. | must handle in F2 |
| WN-14 | Error line contrast (B136): the band and the text colour are set together per theme. | The gutter red on `--surface-2` is not checked. | Keep the B136 rule in both themes. | must handle in F2 |
| WN-15 | CSS features on the oldest webview (WebKitGTK 4.1, for example Ubuntu 22.04). | Uses `color-mix()`, `:focus-visible`, container queries. | Check each against the phase 5 minimum. Add fallbacks, for example a plain rgba lock colour. | must handle in F2 (phase 5) |

### 5.4 Long text and toasts

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-16 | Long or non-ASCII paths: "Selected: <path>" (C19), backups under `shared.app_save_path`, OneDrive folders, `/Volumes/DP24_XXYY`. | No wrap rule in the 330 px FAB. | Middle ellipsis in the FAB, full path in a tooltip, a Copy button. `overflow-wrap: anywhere` in dialogs. Test a non-ASCII user name and a path over 200 characters. | must handle in F2 |
| WN-17 | Fast progress: `sync_exec.apply_ops_msc` and `apply_ops_hid` report once per file; the 2020 dump too (C11). | The FAB height jumps. | One fixed line with an ellipsis, throttled to about 10 updates per second. The full log goes to the console (A16). | must handle in F2 |
| WN-18 | Long error and question texts: `save_errors.save_failed_text`, `save_flow.linked_profiles_text`, `long_names_text` (lists cut at `profile_delete_confirm.MAX_LISTED` = 12), `load_notice.skipped_notice_text`, raw `OSError` text (B25), and a compile error on a `STRING` line thousands of characters long. | The FAB shows the full text. The modal has no max height. The check bar grows with the text. | The FAB shows one summary line and Details. Dialogs scroll, keep `\n\n` paragraphs (`white-space: pre-line`), pin the buttons, add Copy, cap at about 80 vh. The check bar uses an ellipsis; the editor scrolls the error line into view. | must handle in F2 |
| WN-19 | Right-to-left layout. All strings are English in the code; there is no translation layer. | `lang="en"`. | Out of scope for F2. The bidi isolation in PR-10 is enough. | later |
| WN-20 | Several toasts at once: "Done!" (B17), notices S4 and P14, the app update result, the H9 fetch result, Export's "See the Files?" (I8). | One element; the earlier message is lost. | A queue of at most 3, duplicates merged, the timer paused on hover. `role="status"`, no focus move. Anchor the toasts where they cover no control (not over the view tabs or the panel header). | must handle in F2 |
| WN-21 | A safety text shown as a toast. B19, D6, D7, D10 to D14, I1 to I4. | Many questions are placeholder toasts. | Rule: a question, a warning or "Do not unplug" is a modal with No or Cancel focused, never a toast. Check the phase 4 slice list against it. | must handle in F2 |

### 5.5 Editor panel

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-22 | Short window: rows `auto auto 1fr`, textarea `min-height: 260px`. | Below about 550 px the check bar with the error leaves the view; the panel does not scroll. | Let the editor fill the `1fr` row and scroll. Pin the check bar. Fold the key settings in short windows. Scroll the marked line into view on error. | must handle in F2 |
| WN-23 | Line wrap vs line numbers ([00-mockups.md](00-mockups.md)). Tk wraps and shows no numbers (S12). CodeMirror 6 keeps numbers correct with wrapping. | `wrap="off"` with a gutter. | Decide before slice 4.6. | must handle in F2: line numbers, no wrap (owner, 6.13) |

### 5.6 Keyboard focus (D10)

| # | Case and source | B today | Handling | Mark |
|---|---|---|---|---|
| WN-24 | Header modal (H12): no focus trap. | Tab reaches buttons behind the backdrop; Enter clicks them. The focus does not return. | Background `inert` while any modal is open. Tab cycles inside. Focus returns to the opener. Esc does Save & Close (H5). | must handle in F2 |
| WN-25 | Core questions and app pickers (C5 device picker, I5 and I10 export picker). No by default for D1, D3, D4, D10, D12, D13 (B40, B142). | Placeholder toasts. | One dialog component with a trap and `inert`. The default button (No) gets the focus. Enter answers the focused button, Esc answers No or Cancel. | must handle in F2 |
| WN-26 | Menus (`#profBtn`, `#moreBtn`). | Tab leaves but the menu stays open. Esc does not return focus. The More menu (about 16 rows) runs off a short window. | Tab closes. Esc closes and returns the focus. Home and End. `max-height` with scrolling, flip upwards when there is no room. | must handle in F2 |
| WN-27 | The panel (drawer). Enter opens a key (G17). | Enter does not move the focus into the panel. Esc in the name box or the script closes the panel. | Enter focuses the name box; a click does not. The first Esc in the editor blurs, the second closes. Ignore Esc while `e.isComposing`. Leave room for F1 tooling popups. Focus returns to the key slot on close. | must handle in F2 |

Notes for other work:

- WebKitGTK has no HTML5 drag and drop for the pad (README §2). Drag highlights must also work with pointer events.
- Keep the default macOS title bar. The top bar reserves no space for window buttons unless an overlay title bar is chosen later.

## 6. Owner decisions (2026-12-04)

1. **Profile switcher:** A1 + A4. B's strip stays, tabs get a `max-width` with an ellipsis, an overflow chip with a filter holds the rest, and a quick switcher opens from the keyboard. A2 (left rail) stays the fallback if 30 or more profiles feel cramped. (Section 1.)
2. **Unsaved marks:** F2 keeps one global "Unsaved" badge. The owner wants a mark per profile and per key, shown while the item differs from its saved copy (editing back to the saved text clears it). That comes with F8 ([roadmap.md](../roadmap.md)), which gives each profile a saved local copy to compare with. (PR-21.)
3. **Selection after removing the last profile:** select the previous profile. Behaviour change: needs a `tech-debt.md` row and tests. (PR-7.)
4. **Import:** select the imported profile. Behaviour change: needs a row and tests. (PR-19.)
5. **Switcher key:** `Ctrl+P` if the spike shows it can be taken from Print, else `Ctrl+Shift+P`. (PR-24.)
6. **PgUp/PgDn at the ends:** clamp. (PR-25.)
7. **Carry across views and pages:** keep B's cross-view move (G18), with the "Carrying" chip; a dialog or menu cancels the carry. (KY-18.)
8. **Undo** (Ctrl+Z) for the last key swap and Remove key: in F2. (KY-17.)
9. **Key label contrast:** WCAG contrast, as one core rule. A documented change; it alters the UI snapshots. (KY-10.)
10. **Unknown model byte:** show a message. Behaviour change: needs a row and tests. (DV-9.)
11. **Late "Fetch Latest" result:** show a toast. (DV-38.)
12. **Connect and Save placement:** a bottom bar under the pad. It never covers a key. (WN-2.)
13. **Script editor:** line numbers, wrapping off. (WN-23.)
14. **Instances:** single instance; a second start focuses the open window (Tauri single-instance plugin). (DV-46.)
15. **Drive letter:** filed as B175 and fixed in the core on 2026-12-04: a Pro Save looks its drive up again by label. (DV-47.)
16. **Features once marked later:** all are in F2: drag reorder and "Move to position" (PR-17), "Import as..." (PR-16), Autoswitcher note (PR-20), remembering the last key per profile (PR-23), script size meter (KY-9), key-down preview (KY-14), hidden spare-slot list (KY-22), Pro-backup warning for 2020 folders (KY-25), live device polling (DV-6), Windows "drive held" note (DV-34), stdlib cache date (DV-36), a list of unlisted profile folders (DV-45), keeping the PC awake during Save (DV-48), large-monitor scaling (WN-5). Those that change core behaviour need their own `tech-debt.md` row and tests when their slice starts.

Facts to confirm before the matching slice (not decisions): the Autoswitcher rule format (PR-20), the firmware key-down default (KY-14), LEDs on encoders and modules (KY-15), the encoder half-step mapping (KY-20), and the Tk undo leak across keys (KY-27).
