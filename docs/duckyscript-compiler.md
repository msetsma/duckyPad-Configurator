# duckyScript compiler (DSVM)

Current-code references name the module and symbol (for example `dsvm_preprocessor.run_all`); line numbers appear only for history and are at `e8d5d58`.

> **Note.** The pinned commit is on fork branch `release/2.0` (tag `compiler-v2.0.6`): fork `master` with every compiler fix, minus upstream `e3054d2` (the `_DT_*` reserved variables). Those names are new reserved memory-map slots, so move to a commit that has them only as a deliberate change with a firmware-compat check and the compiler goldens.

The six `dsvm_*` modules are the package `duckstack-compiler`: `ds_compiler/` of our fork `msetsma/DuckStack`, pinned to a full commit. The fork carries our compiler fixes on top of upstream `duckyPad/DuckStack`; fix a compiler bug there, then move the pin ([build-and-release.md §7](build-and-release.md)). The files mark each fix with a `# B<N> fix` comment. Firmware semantics are not in this repo; where the meaning of an opcode depends on the VM, it is marked UNCERTAIN.

## 1. Core idea

The compiler has no parser of its own:

1. **Preprocess line by line** (`dsvm_preprocessor.run_all`): validate block structure, expand DEFINE / REPEAT / LOOPn / key combos / STRING blocks / imports, compute an indent level per line.
2. **Rewrite each duckyScript line into a Python statement** (`dsvm_ds2py.run_all`): `IF x == 1 THEN` -> `if x == 1:`, `STRING hi` -> `STRING('hi')`, `FUN f(a)` -> `def f(a):`, a bare call `f()` -> `_DSVM_DUMMY = f()`.
3. **Let CPython parse it**: lines are joined with 4 spaces per indent level (`dsvm_common.dsline_to_source`, via `dsvm_common.get_pretty_ds_line_list`), then `ast.parse` and `symtable.symtable` for scopes (both in `dsvm_make_bytecode._make_dsb`).
4. **Walk the AST post-order** (`dsvm_myast.postorder_walk`) emitting stack-machine instructions via `dsvm_make_bytecode.visit_node`.
5. **Resolve and emit bytes** (`dsvm_make_bytecode.compile_to_bin`).

Consequence: expressions follow **Python grammar and precedence**. The preprocessor only rewrites `$` (removed), `&&` -> `and`, `||` -> `or`, `!` -> `not` (protecting `!=`) (`dsvm_common.replace_operators`; skipped for `DEFINE` lines and for string-argument commands; called from `dsvm_preprocessor.check_var_declare`, the cleanup pass of `dsvm_preprocessor.run_all` and `dsvm_ds2py.run_all`). Since the bug sweep (B60) the cleanup pass calls `dsvm_preprocessor.replace_line_operators`: on a key combo line (first word a key name) it rewrites only the parts between the `!` characters, so `CTRL !` presses `!`; every other line goes through `replace_operators` as before.

## 2. Pipeline

```mermaid
flowchart TD
    A["Key script text"] --> A1["compile_service.save_line_objs / make_final_script<br/>(shared.make_final_script before step L1b)<br/>prepend $_ALLOW_ABORT = 1 / $_DONT_REPEAT = 1<br/>(save path only; the live check skips it)"]
    A1 --> B["dsvm_common.make_list_of_ds_line_obj_from_str_listing"]
    IMP["user_header lines (USE_UH)<br/>stdlib lines (USE_STDLIB)"] --> IMP1["dsvm_preprocessor.preprocess_import_str_dict<br/>(compile_service.build_import_dict)"]
    IMP1 --> IMP2["deep copy, then flip_import_line_number<br/>orig_lnum *= -1 (on the copy)"]
    subgraph PRE["dsvm_preprocessor.run_all"]
        P1["single_pass 1: validate, collect DEFINEs,<br/>REM/STRING/STRINGLN block tables"] --> P2
        P2["block expansion + import splice,<br/>split STRING over 256 chars"] --> P3
        P3["cleanup: drop REM and //, strip INJECT_MOD,<br/>inline // cut, replace_operators,<br/>PREV/NEXT_PROFILE -> SKIP_PROFILE"] --> P4
        P4["single_pass 2: re-validate (now incl. imports),<br/>collect LOOPn numbers"] --> P5
        P5["prepend _EPILOGUE_ACTIONS/_LOOP_SIZE,<br/>DEFINE substitution, REPEAT, LOOPn -> IF"] --> P6
        P6["key combo expansion"] --> P7
        P7["single_pass 3: indent levels,<br/>user_declared_var_dict"]
    end
    B --> P1
    IMP2 --> P2
    P7 --> T["dsvm_ds2py.run_all<br/>DS -> Python lines, _DSVM_DUMMY =, insert pass"]
    T --> S["dsline_to_source"]
    S --> AST["ast.parse"]
    AST --> OPT["dsvm_optimizer.optimize_ast<br/>dead functions + constant folding"]
    S --> SYM["symtable (unoptimized source)"]
    OPT --> W["dsvm_myast.postorder_walk + visit_node"]
    SYM --> W
    W --> G["group_vars, replace_dummy_with_drop,<br/>optimize_pass peephole, append HALT"]
    G --> CB["compile_to_bin: addresses, labels,<br/>vars, strings, bytes"]
    CB --> R["compile_result.bin_array -> keyN.dsb / keyN-release.dsb"]
```

Driver: `dsvm_make_bytecode._make_dsb(program_listing, should_print, remove_unused_func, import_name_to_line_obj_dict, ctx_holder)` holds the body of the compile. Two public entry points wrap it, both with the signature `(program_listing, should_print=False, remove_unused_func=True, import_name_to_line_obj_dict=None)`: `make_dsb_with_exception` calls it and lets any exception escape; `make_dsb_no_exception` calls it and turns any exception into `compile_result(is_success=False)`. Every GUI caller uses `make_dsb_no_exception`. CLI: `uv run python -m dsvm_make_bytecode <script> [out.dsb]` (the `__main__` block) always sets `should_print=True` and writes `pgmlst0_preprocessed.txt`, `pgmlst1_unoptimized.py`, `pgmlst2_optimized.py` into the current directory (only when `ast.parse` succeeds).

GUI call sites (all three call `make_dsb_no_exception`; the GUI never calls `make_dsb_with_exception`):

| Caller | Entry point | Imports | `make_final_script` |
|---|---|---|---|
| Save: `compile_service.compile_all_scripts` -> `compile_key` -> `compile_save_listing` (was `duckypad_config.compile_all_scripts`, lines 886-915 at `e8d5d58`, which called `make_dsb_with_exception` at 896 and 903) | `make_dsb_no_exception` (B63) | one dict per Save, built when the first key compiles (`cache(partial(build_import_dict, setting))`); `compile_save_listing` deep-copies it for every compile, press and release, and `_make_dsb` deep-copies it again, so each compile copies it twice (B2 fixed) | yes (`compile_service.save_listing`) |
| Live check: `script_editor_flow.check_syntax` -> `syntax_check.check_listing` (was `duckypad_config.check_syntax`, lines 1863-1890 at `e8d5d58`) | `make_dsb_no_exception` | a fresh `compile_service.build_import_dict(state.session.settings)` per check that sees changed text | no, raw script |
| Header editor: `header_check.store_and_check`, called by `ui_header_editor.HeaderEditor.check` (was `check_user_header_syntax`, lines 1268-1290 at `e8d5d58`) | `make_dsb_no_exception(..., remove_unused_func=False)` | none | no |

Because the live check does not prepend the `$_ALLOW_ABORT`/`$_DONT_REPEAT` lines, line numbers it reports match the editor. Save numbers the flag lines 0 (`compile_service.save_line_objs`), so its line numbers match too, also inside a message (B161); until compiler 2.0.4 the flag lines were counted and `_error_location` subtracted them. Until the bug sweep a failed save compile raised `domain_errors.CompileError("Compile failed")` (`compile_service._require_success`, since removed; a bare `ValueError` at lines 898 and 905 at `e8d5d58`), so the dialog showed only profile, key and "Compile failed" (B21), and an error the compiler raised showed its text with no line (B63). Since the sweep `compile_service.compile_save_listing` calls `make_dsb_no_exception`, so it never raises, and a failed result raises `CompileError` from `compile_service._compile_or_error`. Its text comes from `compile_service._error_text`: the script line counted without the flag lines, its text and the message, as `Line N: <text>\n<message>`. `compile_service._compile_or_raise` re-raises it as `ERROR on Profile [..] Key [..]:\n-------\nLine N: <text>\n<message>`. An imported line is named `USE_UH line N` (or the stdlib); a release script adds `(release script)` after the location. Errors raised after the whole program is walked (`compile_service.WHOLE_PROGRAM_ERRORS`: too many globals, too many locals in a function, "Bin size too large!") show the message with no line, because the compiler then reports only the last line it walked; with no line, a press script shows `<message>` alone and a release script shows `Release script:\n<message>`. "Compile failed" (`COMPILE_FAILED_MESSAGE`) remains only when the compiler gives no message. Save rejects an image of `>= MAX_BIN_SIZE` bytes (`compile_service._is_too_large`; line 907 at `e8d5d58`), as the Pro firmware does (`load_dsb`), while the compiler rejects only `> MAX_BIN_SIZE` (`dsvm_make_bytecode.compile_to_bin`; B38, fixed: Save keeps the stricter limit). For a 2020 target Save also rejects more than 57343 bytes (`MAX_DSB_SIZE_DP20`, B121); the live check does not. Output files: `key{N}.dsb` and `key{N}-release.dsb` next to `key{N}.txt`, written by `profile_store` (`_write_key_files`; lines 996-999 at `e8d5d58`).

## 3. Data structures

| Name | Where | Fields |
|---|---|---|
| `ds_line` | `dsvm_common.ds_line` | `content`, `orig_content` (the line as the user wrote it, never rewritten; B64), `orig_lnum_sf1` (1-based; negative = imported; 0 = synthetic), `py_lnum_sf1`, `indent_level`, `source_fn` (default `"main"`). Mutable. |
| preprocessor result `rdict` | built by `dsvm_preprocessor.single_pass`, returned by `dsvm_preprocessor.run_all` | `is_success`, `comments`, `error_line_number_starting_from_1`, `error_line_str`, `error_source_fn` (B32), `loop_state_save_needed`, `loop_size`, block tables, `dspp_listing_with_indent_level`, `user_declared_var_dict` (`{func or None: set}`), `define_dict`. Becomes the codegen context of this compile (`_make_dsb` in `dsvm_make_bytecode.py`; it was the module global `global_context_dict` before step 3), which codegen extends with `orig_listing`, `ds2py_listing`, `root_assembly_list`, `func_assembly_dict`, `symtable_root`, `func_args_dict`, `var_info_set`, `func_def_name`, `caller_func_name`, `og_ds_line`, `latest_orig_ds_lnum_sf1`, `latest_source_fn` (B32), `latest_orig_ds_line` (B64), `if_destination_label`, `while_start_label`, `while_end_label`, `func_arg_and_local_var_lookup` (set in `dsvm_make_bytecode._make_dsb` and `dsvm_myast.postorder_walk`). |
| `compile_result` | `dsvm_common.compile_result` | `is_success`, `error_comment`, `error_line_number_starting_from_1`, `error_line_str`, `bin_array`, `error_source_fn` (B32) |
| `reserved_func_info` | `dsvm_common.reserved_func_info` | `opcode`, `arg_len`, `has_return_value` |
| AST pseudo-nodes | `dsvm_myast` classes | `add_alloc`, `add_nop(label)`, `add_jmp(label)`, `add_push0`, `add_default_return(argc)` |

## 4. Language reference (as implemented)

### 4.1 Structure

| Syntax | Handling |
|---|---|
| `REM text`, `// text` | Dropped. Inline `//` cuts the rest of the line except on string commands (cleanup pass of `dsvm_preprocessor.run_all`). Floor division `//` is therefore impossible. |
| `REM_BLOCK` ... `END_REM` | Body and both delimiters are prefixed with `// ` (first pass of `dsvm_preprocessor.run_all`) and then dropped. A `REM_BLOCK` inside an open block is just a comment line, not an error. |
| `STRING_BLOCK` ... `END_STRING` | Each body line -> `STRING <line>` (leading whitespace kept). |
| `STRINGLN_BLOCK` ... `END_STRINGLN` | Each body line -> `STRINGLN <line>`. |
| `DEFINE NAME value` | Global text macro. Name must be a valid identifier and not a keyword or key name. Redefining with a different value is an error. Substitution `\bNAME\b`, longest name first, repeated to a fixpoint; more than `max(512, 2*len)` iterations, or a line that grows by more than `MAX_DEFINE_GROWTH` characters -> "Recursive DEFINE". Applies inside STRING text too, except `TRUE`/`FALSE`. A value is cut at its comment, which starts at the **first** `//` that is not part of `://`, in every pass (`dsvm_preprocessor.find_define_comment`, `strip_define_comment`; B59, B30), so a URL is kept whole; a comment directly after a colon (`a:// note`) is part of the value. `DEFINE X a//b//c` defines `X` as `a`; it used to fail as "already defined" because `new_define` cut at the last `//`. A value that contains its own name (`DEFINE github https://github.com/me`) is a "Recursive DEFINE" where the name is used. |
| `VAR $x = expr` | Declares a global (top level) or a local (inside `FUN`). Duplicate in the same scope, reserved names, invalid names are errors. Assignment without `VAR` to an undeclared name -> "Unknown symbol". |
| `IF expr [THEN]` / `ELSE IF expr [THEN]` / `ELSE` / `END_IF` | `if` / `elif` / `else`. `END_IF` must be exactly that. `dsvm_common.get_else_if_rest` recognises every `ELSE IF` line: a space or a tab between the words, and after `IF` a space, a tab or a sign such as `(`. `ELSE IFa` and an `ELSE IF` without a condition are errors (B169, compiler 2.0.6; before, they were a plain `ELSE`). |
| `WHILE expr` / `END_WHILE` | `while`. |
| `LBREAK`, `CONTINUE` | Only inside `WHILE`. (`BREAK` is the Pause key, not a statement.) |
| `FUN name(a, b)` / `FUNCTION ...` | `def`. No nesting, unique names and args, up to 255 args (`DSVM_FUNC_ARG_MAX_SIZE`). `END_FUN` / `END_FUNCTION`. |
| `RETURN [expr]` | Only in a function; bare `RETURN` returns 0. |
| `HALT` | Stop the script. |
| `PASS` | No-op (DEFINE to `pass`). Empty blocks are allowed (a `pass` is inserted). |
| `REPEAT n` | Repeat the previous emitted line n times, `n <= 256` (`REPEAT_MAX_SIZE`). A negative `n` passes the check and repeats nothing. Each repetition is a deep copy of the line object (B29, fixed in step 3; `dsvm_preprocessor.run_all`), so every copy gets its own `py_lnum_sf1`. |
| `LOOP0:`, `LOOP1:` ... | Each key press runs one branch in rotation. Becomes `IF _KEYPRESS_COUNT % _LOOP_SIZE == n`, with `_EPILOGUE_ACTIONS = 1` and `_LOOP_SIZE = max(n)+1` prepended (`dsvm_preprocessor.run_all`). Each branch is closed by the next `LOOPn` or by an `END_IF` appended at end of script, so everything after the last `LOOPn` belongs to that branch. Any line that merely *starts with* `LOOP` (e.g. `LOOPCOUNT = 1`) is parsed as a loop label and fails with `missing ":"` (`dsvm_preprocessor.check_loop`, called from `single_pass`). |
| `INJECT_MOD ...` | Keyword removed, rest kept. |
| `USE_STDLIB`, `USE_UH` | Line replaced by the preprocessed stdlib or user header (`dsvm_preprocessor.get_import_lineobjs`, spliced in `run_all` after the first `single_pass`). Later occurrences are dropped. If the import's preprocessed listing is empty (e.g. an all-comment header), the `USE_*` line is kept and fails as `Unknown symbol "USE_UH"` (verified by running the compiler). Without an import dict (header editor, CLI) the word is an ordinary name and also fails as an unknown symbol. |

There is no line continuation.

Whitespace: a line of only spaces, tabs or special whitespace (no-break space, form feed) is empty; in a STRING or STRINGLN block it is typed text (B164, compiler 2.0.5). A tab ends a command word like a space (B166, `dsvm_preprocessor.get_first_word`). Since compiler 2.0.6 this holds for the commands whose argument is text too: the text after `STRING<tab>` is typed as written (B167), and for `ELSE<tab>IF` and `FUNCTION<tab>name` (B168). One tab after the command is replaced in `dsvm_preprocessor.single_pass` (`replace_command_tab`), not in the lines of a text block and, for `FUNCTION`, not inside a Python string that is open over several lines. More than one space or tab between `ELSE` and `IF` still fails (with a `//` from a DEFINE it is a plain `ELSE`).

### 4.2 Expressions

Operators (`dsvm_make_bytecode.arith_lookup`): `== != < <= > >=`, `+ - * / % **`, `<< >>` (arithmetic shift), `| & ^`, `and or` (via `&& ||`), unary `~ not -` (via `!` for not). Signed 32-bit. Unsigned operations are functions: `ULT ULTE UGT UGTE UDIV UMOD LSR(a, b)`. `and`/`or` **do not short-circuit**. Rejected: chained comparisons, multiple assignment targets, keyword arguments. `x += 1` is supported. Integer constants are masked to 32 bits (`dsvm_make_bytecode.make_instruction_pushc`). Also rejected: unary `+` (`Unsupported Operation: UAdd`), `is`/`in`, conditional expressions (`Unknown AST Node`), non-integer constants (`Unsupported Constant`).

### 4.3 Built-in commands (`dsvm_common.ds_builtin_func_lookup`)

Arguments after a command are separated by spaces (`dsvm_ds2py.make_arg_func`). The first reading is one argument per space. If that cannot compile, the words are grouped into exactly the expected number of expressions, only when there is one way to do it (`group_spaced_args`, B31): `DELAY 10 + 5`, `DELAY add(5, 5)`, `MOUSE_MOVE 10 - 5 3` and `MOUSE_MOVE 1  2` compile. A sign attached to its operand starts a new argument, so `MOUSE_MOVE 10 -5` is (10, -5), and `DELAY x -1` fails; a lone `+` or `-` between spaces joins its neighbours. Lines over `MAX_SPACED_WORDS` words or `MAX_SPACED_CHARS` characters are not grouped when the command takes two or more arguments. A line with no single grouping fails with the one-argument-per-space text.

| Command | Args | Opcode | Notes |
|---|---|---|---|
| `DELAY n` | 1 | 64 | ms |
| `MOUSE_MOVE x y` | 2 | 68 | |
| `MOUSE_SCROLL a b` | 2 | 67 | `MOUSE_WHEEL x` = `MOUSE_SCROLL 0 x` |
| `SWC_SET n r g b` | 4 | 70 | `SWCOLOR r g b` = `SWC_SET 0 r g b` |
| `SWC_FILL r g b` | 3 | 69 | |
| `SWC_RESET n` | 1 | 71 | |
| `OLED_CURSOR x y` | 2 | 74 | |
| `OLED_UPDATE`, `OLED_CLEAR`, `OLED_RESTORE` | 0 | 76, 77, 78 | |
| `OLED_LINE`, `OLED_RECT`, `OLED_CIRCLE` | 4, 5, 4 | 79, 80, 81 | 5th RECT arg meaning UNCERTAIN (likely fill) |
| `BCLR` | 0 | 82 | UNCERTAIN: clears button event buffer |
| `SKIP_PROFILE n` | 1 | 83 | `NEXT_PROFILE` / `PREV_PROFILE` = `SKIP_PROFILE 1` / `-1` |
| `DP_SLEEP` | 0 | 85 | |
| `RANDCHR(mask)` | 1 | 86 | `RANDOM_LOWERCASE_LETTER` etc. are DEFINEs to `RANDCHR(0x101..0x10f)` |
| `RANDINT(a,b)`, `RANDUINT(a,b)` | 2 | 16, 17 | returns value |
| `PUTS x`, `HIDTX x` | 1 | 87, 88 | |
| `PEEK8/PEEKU8/PEEK16/PEEKU16/PEEK32(addr)` | 1 | 24-28 | returns value |
| `POKE8/16/32(addr, v)` | 2 | 29-31 | |
| `HALT` | 0 | 11 | |

String-argument commands (`dsvm_common.ds_str_func_lookup | ds_keypress_func_lookup`) take the rest of the line verbatim (`repr`):

| Command | Result |
|---|---|
| `STRING text` | type text (opcode 72); over `STRING_MAX_SIZE = 256` chars is split into several `STRING` lines (`dsvm_preprocessor.split_str_cmd`) |
| `STRINGLN text` | type text + Enter (73); over 256 chars becomes `STRING` chunks plus an `ENTER` key line, not `STRINGLN` |
| `OLED_PRINT text` / `OLED_CPRINT text` | `OLED_OPTPRINT(0, 'text')` / `OLED_OPTPRINT(1, 'text')` (75, `dsvm_ds2py.run_all`); 1 presumably means centred (UNCERTAIN, firmware-defined) |
| `GOTO_PROFILE name` | switch profile by name (84) |
| `KEYDOWN k` / `KEYUP k` | press/release one key (65 / 66), exactly 1 arg |

Strings can embed variables: `$name` optionally followed by a printf spec matching `^%[-+ #0]*([0-9]+)?(\.[0-9]+)?[duxX]` (`dsvm_make_bytecode.extract_printf_specifier`; encoding in §8). The name is the **longest prefix** of the following text that resolves (reserved var, then arg/local of the enclosing function, then global; `dsvm_make_bytecode.get_partial_varname_addr` and `var_name_to_address_lookup_only_for_strprint`), so `$xyz` with only `x` declared prints `x` followed by literal `yz`.

### 4.4 Keys and combos

`dsvm_common.ds_hid_keyname_dict` maps names to `(code, type)`; types `KEY_TYPE_CHAR=1`, `MODIFIER=2`, `SPECIAL=3`, `MEDIA=4`, `MOUSE_BUTTON=11`. Includes `ENTER ESC BACKSPACE TAB SPACE`, arrows (`UP`/`UPARROW` ...), `HOME END PAGEUP PAGEDOWN INSERT DELETE`, locks, `F1-F24`, keypad `KP_*`, Japanese/Korean keys, modifiers `CTRL SHIFT ALT GUI` and right-hand variants (bitmask 0x01-0x80), media `MK_NEXT MK_PREV MK_STOP MK_EJECT MK_PP MK_MUTE MK_VOLUP MK_VOLDOWN`, mouse `LMOUSE RMOUSE MMOUSE BMOUSE FMOUSE`.

A line whose first word is a key name is a **combo** (`dsvm_preprocessor.parse_combo`): up to 10 tokens; non-key tokens must be single characters from `valid_combo_chars`. `CTRL SHIFT t` -> `KEYDOWN CTRL`, `KEYDOWN SHIFT`, `KEYDOWN t`, `KEYUP t`, `KEYUP SHIFT`, `KEYUP CTRL`. The KDOWN/KUP operand is `((type & 0xff) << 8) | (code & 0xff)` (`dsvm_make_bytecode.get_key_combined_value`, B27); a single non-key character has `KEY_TYPE_CHAR` and the code `get_char_key_code` gives: its code point up to U+00FF, 0x80 for `€`, and an `Invalid Key` error for any other character (B130). Non-key tokens are lowercased only for the validity check; the original case is emitted. `!` is a valid combo token since the bug sweep (B60): `CTRL !` compiles to `KEYDOWN CTRL`, `KEYDOWN !` (0x21), `KEYUP !`, `KEYUP CTRL`. Before, the operator rewrite turned it into ` not ` and the line failed with "Invalid combo character". A combo whose first word becomes a key name only through a DEFINE (`DEFINE K CTRL` then `K !`) is still rejected, because the first word is checked before DEFINE replacement.

Aliases and non-obvious codes in `dsvm_common.ds_hid_keyname_dict` (built from the `kw_*` constants above it). These values are part of the firmware contract, like the opcodes:

| Names | Code | Type | Note |
|---|---|---|---|
| `ESC`, `ESCAPE` | `0x29` | SPECIAL | |
| `UP`/`UPARROW`, `DOWN`/`DOWNARROW`, `LEFT`/`LEFTARROW`, `RIGHT`/`RIGHTARROW` | `0x52`, `0x51`, `0x50`, `0x4F` | SPECIAL | |
| `PAUSE`, `BREAK` | `0x48` | SPECIAL | `BREAK` is a key, not a loop statement (use `LBREAK`) |
| `MENU`, `APP` | `0x65` | SPECIAL | |
| `POWER` | `0x66` | SPECIAL | |
| `SPACE` | `0x20` | **CHAR** | the only named key of type CHAR |
| `F1`-`F12`, `F13`-`F24` | `0x3A`-`0x45`, `0x68`-`0x73` | SPECIAL | |
| `CTRL`/`CONTROL`, `SHIFT`, `ALT`/`OPTION`, `GUI`/`WINDOWS`/`COMMAND` | `0x01`, `0x02`, `0x04`, `0x08` | MODIFIER | bitmask |
| `RCTRL`/`RCONTROL`, `RSHIFT`, `RALT`/`ROPTION`, `RWINDOWS`/`RCOMMAND` | `0x10`, `0x20`, `0x40`, `0x80` | MODIFIER | bitmask; there is no `RGUI` |
| `MK_NEXT`, `MK_PREV`, `MK_STOP`, `MK_EJECT`, `MK_PP`, `MK_MUTE`, `MK_VOLUP`, `MK_VOLDOWN` | `0x01`, `0x02`, `0x04`, `0x08`, `0x10`, `0x20`, `0x40`, `0x80` | MEDIA | bitmask, not HID usage IDs |
| `LMOUSE`, `RMOUSE`, `MMOUSE`, `BMOUSE`, `FMOUSE` | 1, 2, 4, 8, 16 | MOUSE_BUTTON (11) | |
| `RO`, `KATAKANAHIRAGANA`, `YEN`, `HENKAN`, `MUHENKAN`, `KPJPCOMMA`, `HANGEUL`, `HANJA`, `KATAKANA`, `HIRAGANA`, `ZENKAKUHANKAKU` | `0x87`-`0x8C`, `0x90`-`0x94` | SPECIAL | |

`dsvm_common.KEY_TYPE_UNKNOWN = 0` exists but is never emitted. `dsvm_common.kw_MK_VOLMUTE` is the Python name; the duckyScript word is `MK_MUTE`.

**Reserved names** (`dsvm_common.is_ds_keyword`, used by `dsvm_preprocessor.is_valid_var_name` and `dsvm_make_bytecode.classify_name`): a VAR, function, argument or DEFINE name is rejected ("Invalid Variable Name") when it is (a) a Python keyword (`in`, `is`, `not`, `pass`, `def`, `class`, `None`, `True`, `lambda`, ...), (b) the value of any module-level `kw_*` constant in `dsvm_common.py` (for example `END`, `UP`, `APP`, `MENU`, `RO`, `YEN`, `LOOP`, `VAR`, `$`, `//`), or (c) any key name in the table above (`F1`, `SPACE`, ...). Names may use only ASCII letters, digits and `_`, and may not start with a digit. Names are case-sensitive, so `end` is allowed while `END` is not. The reserved variables (`_DEFAULTDELAY` ... `_GV31`) can be assigned but not re-declared with `VAR` ("Re-declaration of reserved variable", `dsvm_preprocessor.check_var_declare`).

**Python pass-through.** Any line that is not a recognised keyword, builtin, combo or block statement is handed to `ast.parse` unchanged except for `replace_operators` and DEFINE substitution (`dsvm_ds2py.run_all`). Assignments (`x = 1`, `x += 1`) and user function calls work this way. Other Python syntax that parses (`for`, `import`, subscripts, string literals, `lambda`) fails later in codegen with "Unknown AST Node" or "Unsupported ..." rather than in the preprocessor.

### 4.5 Default DEFINEs (`dsvm_preprocessor.get_default_def_dict`)

`RANDOM_*` -> `RANDCHR(mask)`; `DEFAULTDELAY`/`DEFAULTCHARDELAY`/`CHARJITTER` -> assignment to `_DEFAULTDELAY=` etc.; `MOUSE_WHEEL`; `FUNCTION ` -> `FUN `; `END_FUNCTION` -> `END_FUN`; `TRUE`/`FALSE` -> `1`/`0`; `OLED_PRINT` -> `OLED_LPRINT`; `_IS_NUMLOCK_ON`/`_IS_CAPSLOCK_ON`/`_IS_SCROLLLOCK_ON` -> bit tests on `_KBLED_BITFIELD`; `PASS` -> `pass`; obsolete `_STR_PRINT_FORMAT`/`_STR_PRINT_PADDING` -> `_DSVM_DUMMY`; `SWCOLOR` -> `SWC_SET 0`.

### 4.6 Errors

Preprocessor errors (examples): "`X` is already defined", "missing END_IF at end", "ELSE IF must be before ELSE", "Missing condition after ELSE IF", "No space after ELSE IF" (both from `check_else_ifs`, after the imports are in), "BREAK outside WHILE", "RETURN outside function", "Expected N args, got M", "No more than 10 combos", "Invalid combo character", "Duplicate var name", "Nothing before REPEAT", "Invalid REPEAT count", "Missing profile name". Codegen errors: "Unknown symbol \"x\" [in function \"f()\"]", "Function X() not found", "Wrong number of arguments", "Invalid arguments" (keyword args), "Multiple Comparators", "Multiple Assignments", "Unsupported Operation: X". A recursive DEFINE raises `dsvm_preprocessor.RecursiveDefineError` (a `ValueError`, "Recursive DEFINE") from `replace_defines` (`replace_DEFINE` before 2.0.2). A Python `SyntaxError` is mapped back to its DS line. Since the bug sweep (B64, `dsvm_make_bytecode.parser_error_comment`) Python's bare "invalid syntax" becomes "Unknown command or invalid syntax" (Python's specific messages such as "'(' was never closed" are kept), and `error_line_str` has no trailing newline. Since compiler 2.0.3 `error_line_str` is the user's own line (`ds_line.orig_content`) for these errors and for codegen errors, in the script and in an import. It was the transpiled Python line (`MOUSE_MOVE(1, ,, 2)`), and for a codegen error in an import an unrelated line of the script. Since compiler 2.0.4 a preprocessor error gives `orig_content` too (B163). An unclosed block gives the line that opens it, the line its number names; if both imports have a line with that number, source and text are `''` (DEFINE lines do not count, they open no block; B165). An error that only `symtable` finds (`nonlocal a`) is reported like a parser error (B162, `dsvm_make_bytecode.syntax_error_result`). A line number inside one of Python's messages (`on line N`, `(detected at line N)`) is mapped to the script line by `dsvm_ds2py.map_line_reference`; it is cut when the error or the named line is in an import or was made by the compiler, when the message has several numbers, and when the transpiled text holds a bare CR (B161). An error on an imported DEFINE has the line of that DEFINE, not line 1 (B165).

Line attribution: imported lines have negative `orig_lnum_sf1`; `compile_result.error_source_fn` names the source of the error line (B32, fixed; before, `check_syntax` showed `Errors in USE_UH` / `Click "Edit Headers" Button.` for any negative line, even if the error was in the stdlib). `syntax_check.syntax_report` keeps that text for a `USE_UH` (or unknown) source and shows `Errors in <import>` plus the message for another import. An unclosed block is reported by line number only; when both imports have a line other than a DEFINE with that number the source is unknown (`''`). Exceptions caught by `make_dsb_no_exception` take their line from this compile's `rdict['latest_orig_ds_lnum_sf1']` (its text from `rdict['latest_orig_ds_line']`), which `_make_dsb` hands back through a per-call holder. The holder is filled only after preprocessing succeeds, so an exception raised inside the preprocessor reports line 0, except "Recursive DEFINE", which carries its own line and source (compiler 2.0.2). Before step 3 it came from the module global `global_context_dict` and reported the previous compile's line (B28).

## 5. Name resolution and memory map

`dsvm_make_bytecode.classify_name` order: DS keyword (error) -> reserved variable -> function argument (symtable) -> function local (`VAR`-declared in that function) -> global (`VAR`-declared at top level) -> "Unknown symbol".

Flat 16-bit address space (constants in `dsvm_common`, from `STACK_BASE_ADDR` to the `PGV_*` and reserved-variable tables):

| Range | Contents |
|---|---|
| `0x0000` .. | Bytecode then string pool (the `.dsb` image; presumably loaded at address 0, UNCERTAIN) |
| up to `MAX_BIN_SIZE = 0xEFFF - 512 - 16 = 60911` | Image size limit |
| below `0xEFFF` (`STACK_BASE_ADDR`) | Stack; at least `MIN_STACK_SIZE_BYTES = 512` plus `STACK_MOAT_BYTES = 16` reserved between image and stack. Growth direction is firmware-defined (presumably downward, UNCERTAIN) |
| `0xF000-0xF3FF` | User globals, 4 bytes each, assigned in **alphabetical** order, max 256 (`MAX_UDV_COUNT`) |
| `0xF400-0xFBFF` | Not used by the compiler |
| `0xFC00-0xFDFF` (`PGV_*`), `0xFC00 + 4*n` | `_GV0`..`_GV31` (only 32 of the 128 slots are named). "PGV" presumably means persistent global variable; persistence is firmware behaviour (UNCERTAIN) |
| `0xFE00 + 4*n` | Reserved variables (table below) |
| `0xFFFF` | `_DSVM_DUMMY`; a store to it becomes `DROP` |

Reserved variables (`0xFE00 + 4*n`):

| n | Name | n | Name | n | Name |
|---|---|---|---|---|---|
| 0 | `_DEFAULTDELAY` | 10 | `_EPILOGUE_ACTIONS` | 20 | `_RTC_YEAR` |
| 1 | `_DEFAULTCHARDELAY` | 11 | `_TIME_S` | 21 | `_RTC_MONTH` |
| 2 | `_CHARJITTER` | 12 | `_ALLOW_ABORT` | 22 | `_RTC_DAY` |
| 3 | `_RANDOM_MIN` | 13 | `_BLOCKING_READKEY` | 23 | `_RTC_HOUR` |
| 4 | `_RANDOM_MAX` | 14 | `_KBLED_BITFIELD` | 24 | `_RTC_MINUTE` |
| 5 | `_RANDOM_INT` | 15 | `_DONT_REPEAT` | 25 | `_RTC_SECOND` |
| 6 | `_TIME_MS` | 16 | `_THIS_KEYID` | 26 | `_RTC_WDAY` |
| 7 | `_READKEY` | 17 | `_DP_MODEL` | 27 | `_RTC_YDAY` |
| 8 | `_LOOP_SIZE` | 18 | `_RTC_IS_VALID` | 28 | `_SW_BITFIELD` |
| 9 | `_KEYPRESS_COUNT` | 19 | `_RTC_UTC_OFFSET` | | |

Function frames: argument i at `FP + 4*(i+1)`, local i at `FP - 4*(i+1)` (locals sorted alphabetically, `dsvm_make_bytecode.group_vars`). Arguments are pushed right to left. What `CALL` saves and where is firmware-defined (UNCERTAIN).

## 6. Instruction set (opcode constants in `dsvm_common`)

One-byte opcode plus optional little-endian payload. Codes, names and lengths below are verified against the source; the semantics column is inferred from how the compiler uses each opcode, and the VM's real behaviour is firmware-defined. PUSHC8 has a 1-byte payload, PUSHC32 4 bytes, all other payload opcodes 2 bytes (`pack_to_two_bytes`: `<H` if >= 0 else `<h`).

| Code | Name | Len | Operand / semantics |
|---|---|---|---|
| 0 | NOP | 1 | label holder |
| 1 | PUSHC16 | 3 | push u16 constant (also final form of PUSHSTR) |
| 2 | PUSHI | 3 | push value at absolute address |
| 3 | PUSHR | 3 | push FP-relative (s16) |
| 4 | POPI | 3 | pop to absolute address |
| 5 | POPR | 3 | pop to FP-relative |
| 6 | BRZ | 3 | pop; branch to code address if zero |
| 7 | JMP | 3 | jump |
| 8 | ALLOC | 3 | reserve N locals (<= 255) |
| 9 | CALL | 3 | call code address |
| 10 | RET | 3 | return; operand = arg count to drop; top of stack = return value |
| 11 | HALT | 1 | stop |
| 12 / 13 | PUSH0 / PUSH1 | 1 | |
| 14 / 15 | DROP / DUP | 1 | |
| 16 / 17 | RANDINT / RANDUINT | 1 | pop 2, push 1 |
| 18 | PUSHC32 | 5 | u32 constant |
| 19 | PUSHC8 | 2 | u8 constant |
| 24-28 | PEEK8, PEEKU8, PEEK16, PEEKU16, PEEK32 | 1 | |
| 29-31 | POKE8, POKE16, POKE32 | 1 | |
| 32-37 | EQ, NOTEQ, LT, LTE, GT, GTE | 1 | signed |
| 38-43 | ADD, SUB, MULT, DIV, MOD, POW | 1 | |
| 44, 45 | LSL, ASR | 1 | |
| 46-48 | BITOR, BITXOR, BITAND | 1 | |
| 49, 50 | LOGIAND, LOGIOR | 1 | not short-circuit |
| 51-57 | ULT, ULTE, UGT, UGTE, UDIV, UMOD, LSR | 1 | unsigned |
| 60-62 | BITINV, LOGINOT, USUB | 1 | unary |
| 64 | DELAY | 1 | |
| 65, 66 | KDOWN, KUP | 1 | |
| 67, 68 | MSCL, MMOV | 1 | |
| 69-71 | SWCF, SWCC, SWCR | 1 | LED colours |
| 72, 73 | STR, STRLN | 1 | arg = string address |
| 74-81 | OLED_CUSR, OLED_PRNT, OLED_UPDE, OLED_CLR, OLED_REST, OLED_LINE, OLED_RECT, OLED_CIRC | 1 | |
| 82 | BCLR | 1 | |
| 83 | SKIPP | 1 | |
| 84 | GOTOP | 1 | arg = string address |
| 85 | SLEEP | 1 | |
| 86 | RANDCHR | 1 | |
| 87 | PUTS | 1 | |
| 88 | HIDTX | 1 | |
| 255 | VMVER | 3 | always first; operand = `DS_VM_VERSION` (2) |
| 128 | PUSHSTR (virtual) | 3 | resolved to PUSHC16 + string address |
| 129 | HCF (virtual) | 0 | must never survive resolve |

Builtins with no return value get a trailing `PUSH0` so every call leaves one value; statement calls are stored to `_DSVM_DUMMY`, which becomes `DROP`.

`uv run python -m dsvm_common` runs `dsvm_common.generate_c_code()` (helpers `print_C_opcode_len_lookup` and `print_C_opcode_def`), printing an `opcode_len_lookup[100]` table (unused slots are `255`; `VMVER` = 255 lies outside it) and `#define OP_*` lines for the non-virtual opcodes. **Opcode numbers, lengths, memory map, string markers and `DS_VM_VERSION` must match the firmware.**

## 7. Codegen

- Expressions: post-order, right operand pushed before left (`dsvm_myast.postorder_walk`).
- Constants: smallest of PUSHC8/16/32; a one-character string with code <= 0xFF becomes its ordinal.
- IF: test, `BRZ skip`, body, [`JMP end`, `NOP If_skip@N`, else body], `NOP If_end@N`. N is a per-compile counter (`dsvm_myast.make_label`; it was the DS line number before step 3, B8), so labels never collide. Labels never reach the `.dsb`: they resolve to addresses.
- WHILE: `NOP While_start@N`, test, `BRZ While_end@N`, body, `JMP start`, `NOP While_end@N`. `CONTINUE` = `JMP start`, `LBREAK` = `JMP end`, using `ctx_dict['while_start_label'/'while_end_label']` (`dsvm_make_bytecode.visit_node`). `postorder_walk` restores the enclosing loop's labels after a `WHILE` body, so a `CONTINUE`/`LBREAK` after a nested loop targets its own loop (B1, fixed in step 2).
- Functions: `NOP func_<name>`, `ALLOC <locals>`, body, then `PUSH0; RET argc` if the last instruction is not RET.
- Root code, then `HALT`, then each function in definition order.
- `compile_to_bin`: assign addresses (root first), map NOP labels to addresses, resolve string payloads that are labels to addresses, ALLOC to local count, PUSHI/POPI to absolute addresses, PUSHR/POPR to FP offsets; append de-duplicated strings after the code; PUSHSTR -> PUSHC16.

## 8. `.dsb` format

No header besides VMVER; no checksum or symbol table.

```
offset 0  FF 02 00           VMVER 2
offset 3  <root code> 0B     ... HALT
          <function code>    in definition order
          <string pool>      unique strings, UTF-8, each NUL-terminated, first-use order
```

Variables inside strings: absolute (global/reserved) `1F <u16 addr LE> <spec> 1F`; FP-relative (arg/local) `1E <s16 offset LE> <spec> 1E`. An unresolvable `$name` stays literal.

Example (verified by an earlier reader): `VAR $x = 5` / `STRING hi $x%d!` ->

```
ff 02 00 | 13 05 | 04 00 f0 | 01 0d 00 | 48 | 0b | 68 69 20 1f 00 f0 25 64 1f 21 00
VMVER 2    PUSHC8 5 POPI F000 PUSHC16 13 STR  HALT  "hi " [1F F000 "%d" 1F] "!" NUL
```

## 9. Optimizer (`dsvm_optimizer.py`)

- AST level (`dsvm_optimizer.optimize_ast`):
  - Dead function removal (reachability from top-level calls using a LIFO worklist) when `remove_unused_func=True`; the header editor check passes False (`header_check.store_and_check`; line 1280 at `e8d5d58`).
  - Constant folding of BinOp (C-style `/` and `%`), single Compare, BoolOp. UnaryOp is not folded (`-1` is `PUSH1; USUB`). A fold gives exactly what the VM's `binop_*` functions compute on signed 32-bit operands (B24, compiler 2.0.2): operands and results wrap (`to_int32`), `c_style_div` and `c_style_mod` truncate toward zero (`(0 - 7) % 3` folds to -1, not Python's 2), and `vm_pow` gives 0 for a negative exponent and takes no time for a huge one. Left unfolded for the device: division and modulo by zero (the script stops there), `INT32_MIN / -1` and `% -1`, and shifts outside 0..31, whose result C leaves to the CPU. So `1 << (0 - 1)` compiles to a runtime shift, like `1 << -1`. `and`/`or` with constants fold to 0 or 1; a one-character literal counts as its code (`'\0'` is false).
- Instruction level: `dsvm_optimizer.replace_dummy_with_drop`; peephole `dsvm_optimizer.optimize_pass`: drop `PUSH0; DROP`, `POPx X; PUSHx X` -> `DUP; POPx X`, PUSHCn 0/1 -> PUSH0/PUSH1 (label kept), remove `ALLOC` for a function with no locals. Single pass, so `PUSHC8 0; DROP` is not removed. Runs before address resolution, so the `POP`/`PUSH` match compares variable names.

## 10. Standard library and user header

- `dpconfig/adapters/ds_stdlib.py` (since step L3): fallback source `ds_stdlib.default_stdlib_code` defines `WAITKEY`, `MEMSET`, `ABS`, `MIN`, `MAX` (`ABS` used `_UNSIGNED_MATH`, which is not a reserved variable, so it compiled only if unused, B33; fixed in the bug sweep: `ABS` no longer reads it. A `dpds_stdlib_*.txt` already in app data keeps its own `ABS` until it is fetched again). Cached as `<app_save_path>/dpds_libs/dpds_stdlib_<unixtime>.txt` (`shared.ext_lib_path`); `ds_stdlib.ensure_dpds_stdlib` writes the fallback as `dpds_stdlib_0.txt` when no file exists (stamp 0 counts as no cached copy, so the next fetch downloads; B111, fixed in step 8.5), and `ds_stdlib.get_latest_stdlib_lines` returns the newest file or the fallback. `ds_stdlib.fetch_update` downloads `ds_stdlib.stdlib_url` (`raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt`) unless the newest file is under `STDLIB_CHECK_INTERVAL_HOURS = 12` old, with a timeout of `STDLIB_FETCH_TIMEOUT_S = 30` s by default (`STARTUP_FETCH_TIMEOUT_S = 5` s for the startup call), through an injectable `fetch` (`http_fetch`, step 6). It writes the new file whole (a temporary file, then a move), then deletes the older ones. Called at startup on a daemon thread (`startup_checks.load_stdlib`, from `tk_gui.start_gui`, step 8.5; Save and Export wait for it; lines 253-255 at `e8d5d58`) and forced (`force_fetch=True`) from the header window (`ui_header_editor.stdlib_fetch_click`; lines 1191-1193 at `e8d5d58`). The UI text says "Updates checked daily" (`ui_header_editor._STDLIB_INFO`; line 1214 at `e8d5d58`), but the interval is 12 h.
- GUI builds `{"USE_UH": header_lines, "USE_STDLIB": stdlib_lines}` (`compile_service.build_import_dict`; was `duckypad_config.get_import_name_to_strlist_dict`, lines 269-270 at `e8d5d58`) and passes it through `preprocess_import_str_dict`, which runs `run_all` on each import and re-adds its DEFINEs; on failure the import's own lines are used and its DEFINEs are not re-added (before the B53 fix in step 2 it read `define_dict` first and raised `KeyError`).
- **Where the code lives.** `user_header.txt` is stored on the device and in every backup (`profile_store._write_user_header`; lines 932-939 at `e8d5d58`), but the stdlib source is **never** written to the device or to backups. It exists only in the local `dpds_libs/` cache. `USE_STDLIB` splices the stdlib source into each key's program before compiling, so the `.dsb` files contain whatever stdlib version this PC had at Save time. Two PCs with different cached stdlib versions produce different `.dsb` files from the same profiles, and the first Save after a stdlib update rewrites every key that uses `USE_STDLIB`, because Save recompiles all keys. Dead-function removal keeps only the stdlib functions a key reaches (§9).
- **Imported DEFINEs.** `preprocess_import_str_dict` re-inserts each import's user DEFINEs at the top of the import listing (tagged with the import's name as `source_fn`), so they become global DEFINEs of every script that uses the import, and of no other script. A key script that DEFINEs the same name with a different value fails with "<name> is already defined in USE_UH" (or `USE_STDLIB`) on the key's own DEFINE line, whichever comes first (`find_script_define_conflict` in `single_pass`; B51, fixed). Before the fix the error was on the import line and the GUI said "Errors in USE_UH". A clash between two imports is still reported on the import line.
- **Error source.** `compile_result.error_source_fn` says where the error line comes from: `main` (`DSVM_DEFAULT_FN`) for the script, the import name for an imported (negative) line. The GUI's live check uses it to name the import (`syntax_check.syntax_report`, B32, fixed).
- **Cost.** The import dict, including a full `run_all` over the stdlib and the header, is built once per Save (`compile_service.compile_all_scripts` caches `build_import_dict`, so it is built when the first key compiles; each compile then deep-copies it twice, in `compile_save_listing` and in `_make_dsb`, B2) and rebuilt for every live check that sees changed text (`script_editor_flow.check_syntax`; line 1876 at `e8d5d58`).

## 11. Firmware compatibility constraints

| Constraint | Value | Source |
|---|---|---|
| Bytecode version | `DS_VM_VERSION = 2` (also an unused duplicate `dsvm_common.DSVM_VERSION = 2`) | `dsvm_make_bytecode.DS_VM_VERSION` |
| Opcode values and lengths | §6 | opcode constants in `dsvm_common` |
| Memory map, 4-byte vars | §5 | address constants in `dsvm_common` |
| String var markers | `0x1E`, `0x1F` | `dsvm_make_bytecode.var_boundary_fp_rel`, `var_boundary_udgv` |
| Max image | 60911 bytes (Save: must be under 60911, `compile_service._is_too_large`, B38; on a 2020 at most 57343, B121) | `dsvm_common.MAX_BIN_SIZE` |
| Key operand | `((type & 0xff) << 8) \| (code & 0xff)` | `dsvm_make_bytecode.get_key_combined_value` |
| Supported firmware | `3.0.0` to `3.10.0` for both models | `fw_window.FW_WINDOWS` (lines 208-211 of `duckypad_config.py` at `e8d5d58`) |

VM history per the changelog string above `DS_VM_VERSION` in `dsvm_make_bytecode.py`: v0 original duckyPad, v1 Pro with VMVER, v2 (2025-11-23) flat memory map, single stack, 32-bit values. The configurator never checks the device's VM version; it relies on the firmware version window.

## 12. Known compiler defects

See [tech-debt.md](tech-debt.md) for full detail. Summary:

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
| Module-global state (`global_context_dict`, `print_asm`, `already_imported_header_set`); not re-entrant. **Fixed in step 3:** all per compile ([architecture.md §4.2](architecture.md)) | [architecture.md §4.2](architecture.md), `dsvm_make_bytecode._make_dsb`, `dsvm_preprocessor.run_all` |
| `DEFINE X a//b//c` failed as "already defined": `new_define` cut the comment at the last `//`, the comment pass at the first. **Fixed in the bug sweep (B59):** both cut at the first `//` (`strip_define_comment`). The `//` of `://` starts no comment since compiler 2.0.2 (B30) | `dsvm_preprocessor.strip_define_comment` |
| An identity `DEFINE` (`DEFINE LONGNAME LONGNAME`) stopped other DEFINEs on the same line from being replaced. Fixed in compiler 2.0.1 (B58); golden `087_define_identity_order` changed | `dsvm_preprocessor.replace_DEFINE_once`, `replace_defines` |
| `CTRL !` rejected as "Invalid combo character" (`!` rewritten to ` not `). **Fixed in the bug sweep (B60):** `replace_line_operators` keeps `!` on combo lines | `dsvm_preprocessor.replace_line_operators` |
| Errors only Python's parser catches said "invalid syntax", with a trailing newline in `error_line_str`. **Fixed in the bug sweep (B64):** "Unknown command or invalid syntax", no newline (error text only). `error_line_str` is the user's line since compiler 2.0.3, for preprocessor errors since 2.0.4 (B163) | `dsvm_make_bytecode.parser_error_comment`, `_make_dsb`, `dsvm_common.ds_line.orig_content` |
