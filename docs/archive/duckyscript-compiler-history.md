# Archive: history from docs/duckyscript-compiler.md

Moved out of [docs/duckyscript-compiler.md](../duckyscript-compiler.md) on 2026-12-03. History of finished work, not current guidance.

## 12. Known compiler defects

See [tech-debt.md](../tech-debt.md) for full detail. Summary:

| Defect | Where |
|---|---|
| `LBREAK`/`CONTINUE` after a nested `WHILE` jump to the inner loop's labels (labels are not saved/restored), producing wrong control flow or an infinite loop. Verified: an outer-loop `LBREAK` after an inner `WHILE` compiled to `JMP While_end@<inner>`, which re-enters the outer body forever. **Fixed in step 2 (B1):** the labels are saved and restored around the loop body | `dsvm_myast.postorder_walk` |
| Constant `%` crashed (`math` not imported). **Fixed in step 2 (B7):** `import math` added; `% 0` is left to the runtime (no `math` since B24) | `dsvm_optimizer.c_style_mod` |
| Inserted `pass` lines got the parent's `py_lnum_sf1` but shifted Python line numbers, so later AST `lineno` values mapped to the wrong DS line (labels could collide or become `@None`; error lines and assembly comments were attributed to the wrong line). **Fixed in step 3 (B8):** Python lines are numbered after the `pass` insertion, and labels use a counter | `dsvm_ds2py.ensure_valid_python_blocks`, `dsvm_ds2py.run_all`, `dsvm_myast.make_label` |
| Import line objects are mutated in place (sign flip, `VAR` stripping, `_DSVM_DUMMY` prefix, operator and DEFINE rewriting). Reusing one import dict for two compiles breaks the second. Verified: a header with `VAR g = 1` compiles once, then fails with `Unknown symbol "g"` (reported at a *positive* line, because the sign flipped back). `compile_all_scripts` did this for every key that has an on-release script. **Save path fixed in step 2 (B2):** `compile_service.compile_save_listing` gives each compile its own deep copy; since step 3 `dsvm_make_bytecode._make_dsb` also deep-copies the import dict, so both entry points (`make_dsb_with_exception` and `make_dsb_no_exception`) leave the caller's dict unchanged, and a Save compile copies it twice | `dsvm_make_bytecode._make_dsb`, `flip_import_line_number`, `dsvm_ds2py.run_all`, `compile_service.compile_save_listing`; was `duckypad_config.py:895-903` at `e8d5d58` |
| `REPEAT` appended the same `ds_line` object n times; ds2py mutated it in place and overwrote `py_lnum_sf1`, so only the last copy mapped back to a DS line. **Fixed in step 3 (B29):** REPEAT appends deep copies | `dsvm_preprocessor.run_all` (REPEAT), `dsvm_ds2py.run_all` |
| Preprocessor exceptions reported a stale line number from the previous compile (`global_context_dict` not yet reassigned). **Fixed in step 3 (B28):** no module global; such an exception reports line 0 (a recursive DEFINE its own line since compiler 2.0.2) | `dsvm_make_bytecode._make_dsb` (`ctx_holder`), `make_dsb_no_exception` |
| An empty import listing leaves the `USE_UH`/`USE_STDLIB` line in place, which fails as an unknown symbol | `dsvm_preprocessor.run_all`, `get_import_lineobjs` |
| Labels keyed by line number could collide. **Fixed in step 3:** per-compile counter | `dsvm_myast.make_label` |
| Unconditional debug `print`s on every compile. **Fixed in step 3 (B46, compiler part):** `logging` at DEBUG, listings only with `should_print` | `dsvm_myast` (`_logger`), `dsvm_make_bytecode.compile_to_bin`, `_make_dsb`, `dsvm_preprocessor.run_all` |
| `% 0xff` where `& 0xff` meant. Fixed in compiler 2.0.2 (B27); a character above U+00FF is mapped (`€`) or rejected (B130) | `dsvm_make_bytecode.get_key_combined_value`, `get_char_key_code` |
| Constant folding did not match the 32-bit VM. Fixed in compiler 2.0.2 (B24, §9) | `dsvm_optimizer` |
| Command arguments with inner spaces failed. Fixed in compiler 2.0.2 (B31, §4.3) | `dsvm_ds2py.make_arg_func` |
| A printf specifier with a non-ASCII digit lost the digit. Fixed in compiler 2.0.2 (B62): it is text now | `dsvm_make_bytecode.extract_printf_specifier` |
| Module-global state (`global_context_dict`, `print_asm`, `already_imported_header_set`); not re-entrant. **Fixed in step 3:** all per compile ([architecture.md §4.2](../architecture.md)) | [architecture.md §4.2](../architecture.md), `dsvm_make_bytecode._make_dsb`, `dsvm_preprocessor.run_all` |
| `DEFINE X a//b//c` failed as "already defined": `new_define` cut the comment at the last `//`, the comment pass at the first. **Fixed in the bug sweep (B59):** both cut at the first `//` (`strip_define_comment`). The `//` of `://` starts no comment since compiler 2.0.2 (B30) | `dsvm_preprocessor.strip_define_comment` |
| An identity `DEFINE` (`DEFINE LONGNAME LONGNAME`) stopped other DEFINEs on the same line from being replaced. Fixed in compiler 2.0.1 (B58); golden `087_define_identity_order` changed | `dsvm_preprocessor.replace_DEFINE_once`, `replace_defines` |
| `CTRL !` rejected as "Invalid combo character" (`!` rewritten to ` not `). **Fixed in the bug sweep (B60):** `replace_line_operators` keeps `!` on combo lines | `dsvm_preprocessor.replace_line_operators` |
| Errors only Python's parser catches said "invalid syntax", with a trailing newline in `error_line_str`. **Fixed in the bug sweep (B64):** "Unknown command or invalid syntax", no newline (error text only). `error_line_str` is the user's line since compiler 2.0.3, for preprocessor errors since 2.0.4 (B163) | `dsvm_make_bytecode.parser_error_comment`, `_make_dsb`, `dsvm_common.ds_line.orig_content` |

## Inline history notes (sentence-level pass, 2026-12-03)

### duckyScript compiler (DSVM) (introduction)

- ; line numbers appear only for history and are at `e8d5d58`.

### 1. Core idea

- Since the bug sweep (B60)
- as before

### 2. Pipeline

- (shared.make_final_script before step L1b)<br/>
- (was `duckypad_config.compile_all_scripts`, lines 886-915 at `e8d5d58`, which called `make_dsb_with_exception` at 896 and 903)
- (B2 fixed)
- (was `duckypad_config.check_syntax`, lines 1863-1890 at `e8d5d58`)
- (was `check_user_header_syntax`, lines 1268-1290 at `e8d5d58`)
- until compiler 2.0.4 the flag lines were counted and `_error_location` subtracted them
- Until the bug sweep a failed save compile raised `domain_errors.CompileError("Compile failed")` (`compile_service._require_success`, since removed; a bare `ValueError` at lines 898 and 905 at `e8d5d58`), so the dialog showed only profile, key and "Compile failed" (B21), and an error the compiler raised showed its text with no line (B63).
- Since the sweep
- line 907 at `e8d5d58`
- B38, fixed
- lines 996-999 at `e8d5d58`

### 3. Data structures

- it was the module global `global_context_dict` before step 3

### 4.1 Structure

- it used to fail as "already defined" because `new_define` cut at the last `//`
- before, they were a plain `ELSE`
- fixed in step 3
- Since compiler 2.0.6

### 4.4 Keys and combos

- since the bug sweep
- Before, the operator rewrite turned it into ` not ` and the line failed with "Invalid combo character".

### 4.6 Errors

- (`replace_DEFINE` before 2.0.2)
- Since the bug sweep
- Since compiler 2.0.3
- It was the transpiled Python line (`MOUSE_MOVE(1, ,, 2)`), and for a codegen error in an import an unrelated line of the script.
- Since compiler 2.0.4
- fixed; before, `check_syntax` showed `Errors in USE_UH` / `Click "Edit Headers" Button.` for any negative line, even if the error was in the stdlib
- Before step 3 it came from the module global `global_context_dict` and reported the previous compile's line (B28).

### 7. Codegen

- it was the DS line number before step 3
- fixed in step 2

### 9. Optimizer (`dsvm_optimizer.py`)

- line 1280 at `e8d5d58`

### 10. Standard library and user header

- (since step L3)
- `ABS` used `_UNSIGNED_MATH`, which is not a reserved variable, so it compiled only if unused, B33; fixed in the bug sweep: `ABS` no longer reads it.
- fixed in step 8.5
- step 6
- step 8.5
- lines 253-255 at `e8d5d58`
- lines 1191-1193 at `e8d5d58`
- line 1214 at `e8d5d58`
- was `duckypad_config.get_import_name_to_strlist_dict`, lines 269-270 at `e8d5d58`
- before the B53 fix in step 2 it read `define_dict` first and raised `KeyError`
- lines 932-939 at `e8d5d58`
- B51, fixed
- Before the fix the error was on the import line and the GUI said "Errors in USE_UH".
- B32, fixed
- line 1876 at `e8d5d58`

### 11. Firmware compatibility constraints

- (lines 208-211 of `duckypad_config.py` at `e8d5d58`)
