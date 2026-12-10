# Drawing the pads: todo list

The owner wants the new UI to draw the duckyPad Pro and the duckyPad 2020 the way they look. This is not part of the first slices. This page lists what we know, what is missing, and the work, so it can be planned later. The chosen layout is B ([mockups/b-device-centric.html](mockups/b-device-centric.html)).

Nothing here changes the data model or the files on the card. The drawing only shows the model.

## 1. What we know

### 1.0 Layout confirmed from upstream photos (2026-12-08)

The upstream key maps settle where the parts are. Both images are in the duckyPad-Pro repo (MIT): [keyid.png](https://github.com/duckyPad/duckyPad-Pro/blob/master/resources/photos/keyid.png) (Pro) and [keyid_dp20.png](https://github.com/duckyPad/duckyPad-Pro/blob/master/resources/photos/keyid_dp20.png) (2020); [og.jpeg](https://github.com/duckyPad/duckyPad-Pro/blob/master/resources/photos/og.jpeg) is a lit 2020 with its screen on.

| Part | duckyPad Pro | duckyPad 2020 |
|---|---|---|
| Keys | 4 columns x 5 rows on the left, keys 1 to 20 row-major | 3 columns x 5 rows on the left, keys 1 to 15 row-major |
| Right column, top to bottom | USB-C on the top edge; upper knob (21 clockwise, 22 counter-clockwise, 23 press); lower knob (24, 25, 26) right under it; the square OLED; two tactile buttons, minus (27) and plus (28), side by side under the OLED | USB-C on the top edge; empty plate; a wide OLED in the lower half; minus (16) and plus (17) under it |
| Expansion | Port on the right side; module 1 channels are 37 to 44, module 2 is 45 to 52, and so on | None |

So RE1 is the upper knob and RE2 the lower one (§2 asked). The key numbers are the upstream image's 1-based IDs; the slots in the code are one less ([data-model.md](../data-model.md) §2). The minus and plus buttons have IDs but the app has no slot for them (slots 26 to 35 are unused padding), so a drawing shows them as plain hardware.

### 1.1 Sources in this repo

- `docs/images/dp20_loaded.png`, `docs/images/pro_loaded.png`, `docs/images/pro_rotated.png` are screenshots of the Tk app (the README shows them). They are not photos of the devices. No device photo, drawing or dimension is in the repo.
- The key layout comes from the code: `key_slots.SLOT_ORDER`, `key_slots.visible_slots`, `key_layout.DP20_TO_DP24_LOOKUP_0IDX`, `ui_layout.portrait_placements`, `ui_layout.landscape_placements`, `ui_layout.rotary_rows`, `key_grid_flow.redraw_keys`. See [data-model.md](../data-model.md) §2 and §5.

### 1.2 What the Tk screenshots show

- `dp20_loaded.png`: a 3 x 5 grid of square keys (K1 to K15) and a fourth column of empty grey squares. The Tk build that made it still showed the Pro's column 4; the current code takes it out (B13). The encoder and expansion frames are stand-ins ("None on this duckyPad :(", "Check out duckyPad Pro"). Key faces use the key colour or the profile colour, with black or white text.
- `pro_rotated.png` (Rotate off, portrait): a 4 x 5 grid of square keys with even gaps. Slot 1 ("Copy Text") is top left, slot 4 ("Col4") top right, slot 20 ("Corner") bottom right. The encoders are a list of 6 labelled slots (RE1 and RE2, each turn right, turn left, push), not knobs. The expansion frame shows one module of 8 channels (CH1 to CH8) with "-" and "+".
- `pro_loaded.png` (Rotate on, landscape): a 5 x 4 grid. Slot 4 ("Col4") is top left, slot 1 ("Copy Text") bottom left, slot 20 ("Corner") top right. The grid has turned a quarter to the left: portrait column `c` becomes landscape row `3 - c` (`ui_layout.landscape_placements`).
- Tk draws no OLED, no case and no USB port. It draws only labelled squares.

### 1.3 duckyPad Pro (model 24)

| Part | Known | Source |
|---|---|---|
| Keys | 20 mechanical switches, 4 columns x 5 rows, row-major slots 0 to 19 | `dp_constants.SW_MATRIX_NUM_COLS`, `SW_MATRIX_NUM_ROWS`; upstream README |
| Switches | Cherry MX compatible, Kailh hot-swap sockets | upstream README |
| Key pitch and gaps | Even pitch in both directions in the Tk grid; real pitch unknown (MX boards usually use 19.05 mm, not confirmed) | screenshots |
| LEDs | One RGB LED per key, 20 in all; the HID "set one LED" command takes index 0 to 19 | upstream README; [device-protocol.md](../device-protocol.md) §4.1 |
| OLED | 1.5 inch, 128 x 128, orientation can be set; square, in the right column under the knobs | upstream README; §1.0 |
| Encoders | 2 (Bourns PEC12R with push switch), knob up to 24 mm across; RE1 and RE2, 3 slots each (slots 20 to 25); in the right column, RE1 upper and RE2 under it | upstream README; §1.0; `dp_constants.BUTTON_RE1_CW` .. `BUTTON_RE2_PUSH` |
| Encoder half-step | `UPPER_HS` and `LOWER_HS` per profile, so RE1 is the "upper" encoder and RE2 the "lower" one (confirmed, §1.0) | `profile_codec`, [data-model.md](../data-model.md) §4 |
| Rotation | `IS_LANDSCAPE 1` per profile; slot numbers do not change, only the drawn grid turns a quarter to the left | `ui_layout.landscape_placements` |
| Expansion | Up to 4 modules daisy-chained, 8 channels each (slots 36 to 67), for wired switches, buttons or foot pedals | upstream README; `key_slots.page_slots` |
| USB port | USB-C on the top edge, above the right column | §1.0 |

### 1.4 duckyPad 2020 (model 20)

| Part | Known | Source |
|---|---|---|
| Keys | 15 mechanical switches, 3 columns x 5 rows; they map onto Pro columns 1 to 3 | `key_layout`, upstream README |
| Keycaps | Blank translucent ABS, R4 profile by default | upstream README |
| LEDs | One RGB LED per key | upstream README |
| OLED | 1.3 inch, 128 x 128; position not confirmed | upstream README |
| USB port | USB-C; side not confirmed | upstream README |
| Encoders, expansion | None | `key_slots.visible_slots` |
| Rotation | `IS_LANDSCAPE` is shown and saved, but firmware 3.0.0 to 3.0.4 ignores it | [data-model.md](../data-model.md) §5 |

### 1.5 Colours per slot

| Slot kind | Colour in the model | What the device does | What Tk draws |
|---|---|---|---|
| Keys (0 to 19) | `dp_key.color` from `SWCOLOR_<N>`, else the profile `bg_color` (`BG_COLOR`); `kd_color` (`KEYDOWN_COLOR`) while pressed | Lights the key's LED | Key colour or profile colour, text black or white by brightness (`ui_text.adapt_color`) |
| Empty key | none | Dimmed when `DIM_UNUSED_KEYS` is on (the default) | Plain button colour when dimmed, else the profile colour |
| Encoder slots (20 to 25) | Yes: `dp_key.color` exists for every slot, Custom Key Color works on an encoder slot, and Save writes `SWCOLOR_21` .. `SWCOLOR_26` | No LED under an encoder; the "set one LED" index stops at 19. Whether the firmware reads these lines is not confirmed | The slot label in the key colour, name line 1 only |
| Expansion channels (36 to 67) | Same as encoders: a colour can be set and is saved as `SWCOLOR_37` .. `SWCOLOR_68` | No LED known on a module | The channel label in the key colour |

Mockup B draws the encoder slots in a fixed dark style and ignores their colour. That differs from Tk and must be decided (todo 9).

## 2. What is missing

- Outer size and corner radius of each case, and the margins around the key grid.
- Real key pitch and gap; keycap size, shape and top colour (the Pro's stock caps are not described).
- Exact sizes of the OLED and the encoders (their positions are in §1.0).
- Case colours and material (plate, frame); knob shape and colour.
- What the OLED shows (profile name, key labels), its font and layout, and how it turns in landscape. The firmware screen code is the reference.
- Look of an expansion module: case, connectors, how channels are wired (a box or only the pedals and switches on it).
- Whether the Pro firmware uses `SWCOLOR_` for encoder or expansion slots at all.
- Which way the device turns for landscape (to check the quarter-left turn of the Tk grid against the case).
- Whether firmware lets a profile assign the minus and plus buttons (IDs 27 and 28 on a Pro, 16 and 17 on a 2020).

## 3. Sources to get them

- Pro README and project site: <https://github.com/duckyPad/duckyPad-Pro>, <https://dekunukem.github.io/duckyPad-Pro/>.
- Pro spec image (may hold the dimensions): <https://github.com/dekuNukem/duckyPad-Pro/blob/master/resources/photos/spec.png>.
- Pro photos: <https://github.com/dekuNukem/duckyPad-Pro/tree/master/resources/photos> (`title.jpeg`, `numpad.jpeg`, `knob.jpeg`, `oled.jpeg`, `oled_sc.png`, `expdpp.jpeg`).
- Pro PCB files (outline, switch, encoder and OLED positions): <https://github.com/dekuNukem/duckyPad-Pro/tree/master/pcb>.
- Pro guides: <https://github.com/dekuNukem/duckyPad-Pro/blob/master/doc/kit_assembly.md>, <https://github.com/dekuNukem/duckyPad-Pro/blob/master/doc/getting_started.md>.
- Pro firmware `profiles.c` (does it read `SWCOLOR_` for slots above 20?): <https://github.com/dekuNukem/duckyPad-Pro>.
- Expansion modules: <https://github.com/dekuNukem/duckyPad-expansion-modules>.
- 2020 README: <https://github.com/duckyPad/duckyPad>.
- 2020 dimensions drawing: <https://github.com/dekuNukem/duckyPad/blob/master/resources/pics/dimensions.png>.
- 2020 plate vector files: <https://github.com/dekuNukem/duckyPad/tree/master/pcb/plates>.
- 2020 photos: <https://github.com/dekuNukem/duckyPad/blob/master/resources/pics/title_jpg.jpg>, `caps.jpg`, `oled_closeup.jpg`, `usbc.jpg` in the same folder.
- The owner's own Pro and 2020: measure and photograph them. Keep the photos out of the repo unless the owner says otherwise.

Link to upstream images; do not copy them into the repo. The duckyPad-Pro repo is MIT, so copying is allowed with its notice, but links keep the repo small.

## 4. Todo

Each item names the phase 4 slice it was planned for ([04-new-ui-slices.md](04-new-ui-slices.md)); those slices shipped with simple shapes, and the hardware-true drawing is now R4 of the [UI redesign epic](../ui-redesign/epic.md). "Later" means after phase 4, as a feature.

1. **Collect the facts.** Read the sources in §3, measure the owner's devices, and fill a table of sizes in mm per model: case, key pitch, keycap, OLED, encoders, USB port. Record the source of each number.
2. **Check the firmware for slot colours.** Read Pro `profiles.c` for `SWCOLOR_` on slots 21 to 68, and record the answer in §1.5 of this page and in [data-model.md](../data-model.md) §4.
3. **One drawing model (4.2).** Describe each device as data, not as fixed markup: the case outline, slot positions in mm, the OLED box, the encoder centres. The UI scales mm to pixels. One description per model; the 2020 one has 15 slots.
4. **SVG components (4.2).** `DeviceCase`, `KeyCap`, `Oled`, `EncoderKnob`, `ExpansionModule`. Each takes props only and holds no state. A key stays a real button for focus and the keyboard (D10); the SVG is its look.
5. **Key face (4.2).** Fill with the key colour or the profile colour (`key_grid_flow.redraw_keys` rules), text black or white by brightness (`ui_text.adapt_color`), two label lines, the empty and dimmed looks (G2, G3).
6. **Pro and 2020 views (4.2).** Draw the 2020 with 3 columns, no encoders and no expansion part (G13). Pick the model from the target model, as `key_slots.visible_slots` does.
7. **OLED (4.2, then later).** Render the screen, not only a box (owner request 2026-12-04). First step (4.2): show the profile name, as mockup B does, turned with the case in landscape. Next step (after the accuracy pass): draw the 128 x 128 screen the way the firmware draws the profile screen (profile name, key labels, layout and font). The source for that is the firmware screen code (Pro `firmware`, 2020 `firmware/evo`) and the `oled.jpeg` / `oled_sc.png` / `oled_closeup.jpg` photos in §3. A screen that scripts draw (`OLED_PRINT`, `OLED_LINE` and the other `OLED_*` commands) is a separate, later feature: F7 in [roadmap.md](../roadmap.md).
8. **Rotation (4.4).** Turn the whole case a quarter to the left when `IS_LANDSCAPE` is on, so that the slot positions match `ui_layout.landscape_placements`. Keep the labels upright. Check the direction on the owner's Pro first (§2). The Rotate control is a button that toggles between the two stored states (upright and a quarter to the left), with the turn animated. It is not a checkbox, and it does not step through 180° and 270°: `IS_LANDSCAPE` is on or off only (owner request 2026-12-04; [edge-cases.md](edge-cases.md) KY-16).
9. **Encoders (4.4).** Draw two knobs (RE1, RE2) at their real places, each with its 3 action slots (turn right, turn left, push) beside it, name line 1 only (G10). Encoder slots carry a colour in the model but have no LED: decide with the owner whether the slot chip shows that colour (as Tk does) or stays neutral (as mockup B does). The knob itself shows no colour either way. Keep the choice editable, since Custom Key Color works on encoder slots (K5).
10. **Expansion modules (4.4).** Draw one module at a time, 8 channels, with the page control and the wrap from module 4 to 1 (G11, G20). Use a plain box until the real module look is known. Channel colours follow the same decision as todo 9.
11. **Key-down colour (4.5).** Show the `KEYDOWN_COLOR` as a preview, for example while a key is pressed with the mouse or keyboard. It must not hide the key's own colour.
12. **Selection, focus and drag (4.4).** Selection ring, keyboard focus ring, the dragged key and the "move here" target (G19) drawn on top of the SVG keys, visible on dark and light keys.
13. **Themes (4.1, then 4.2).** The case colours work in light and dark themes; the key colours are the model's and never change with the theme.
14. **Tests (with each slice).** Component tests: slot positions per model and orientation against `ui_layout` (same order and neighbours), colour rules against the Python rules, a 2020 shows exactly `key_slots.visible_slots`. A screenshot test per model and orientation.
15. **Accuracy pass (later).** After the slices work with simple shapes, replace them with the measured outlines, keycap shading and knob detail. Show the owner side by side with a photo.
16. **Docs (with each slice).** Update this page and [feature-checklist.md](feature-checklist.md) as items are done.
