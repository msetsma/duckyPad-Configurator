# duckyScript compiler (DSVM)

Paths are under `src/`. The six `dsvm_*.py` files are vendored copies of `duckyPad/DuckStack/ds_compiler`, pulled by `resources/_pull_dsvm.py` from the fork `msetsma/DuckStack` (no revision is recorded: it lists `ds_compiler` on branch `master` through the GitHub contents API and downloads every `.py` file into the current directory, `resources/_pull_dsvm.py:6-35`). Since step 2 the script pulls from the fork `msetsma/DuckStack`, which carries our compiler fixes (B1, B7, B53) on top of upstream `master`; fix a compiler bug in the fork first, then mirror it here (see [build-and-release.md §7](build-and-release.md)). The bug sweep's fixes (B59, B60, B64) are fork commit `75d1752` on branch `fix/b30-b58-b59-b60-b64`, not pushed yet. The vendored `dsvm_common.py` and `dsvm_make_bytecode.py` lag fork `master` (upstream reserved variables `e3054d2`, which need a firmware-compat check, and two unused CLI helpers; [tech-debt.md §2](tech-debt.md)). Firmware semantics are not in this repo; where the meaning of an opcode depends on the VM, it is marked UNCERTAIN.

## 1. Core idea

The compiler has no parser of its own:

1. **Preprocess line by line** (`dsvm_preprocessor.run_all`, 643-804): validate block structure, expand DEFINE / REPEAT / LOOPn / key combos / STRING blocks / imports, compute an indent level per line.
2. **Rewrite each duckyScript line into a Python statement** (`dsvm_ds2py.run_all`, 58-136): `IF x == 1 THEN` -> `if x == 1:`, `STRING hi` -> `STRING('hi')`, `FUN f(a)` -> `def f(a):`, a bare call `f()` -> `_DSVM_DUMMY = f()`.
3. **Let CPython parse it**: lines are joined with 4 spaces per indent level (`dsline_to_source`, `dsvm_common.py:766-771`, via `get_pretty_ds_line_list`, 750-754), then `ast.parse` (`dsvm_make_bytecode.py:605`) and `symtable.symtable` (621) for scopes.
4. **Walk the AST post-order** (`dsvm_myast.postorder_walk`, 59-168) emitting stack-machine instructions via `visit_node` (`dsvm_make_bytecode.py:201-288`).
5. **Resolve and emit bytes** (`compile_to_bin`, `dsvm_make_bytecode.py:437-570`).

Consequence: expressions follow **Python grammar and precedence**. The preprocessor only rewrites `$` (removed), `&&` -> `and`, `||` -> `or`, `!` -> `not` (protecting `!=`) (`replace_operators`, `dsvm_common.py:854-860`; skipped for `DEFINE` lines and for string-argument commands; called from `dsvm_preprocessor.py:361,701` and `dsvm_ds2py.py:68`). Since the bug sweep (B60) the cleanup pass calls `replace_line_operators` (`dsvm_preprocessor.py:398-402`): on a key combo line (first word a key name) it rewrites only the parts between the `!` characters, so `CTRL !` presses `!`; every other line goes through `replace_operators` as before.

## 2. Pipeline

```mermaid
flowchart TD
    A["Key script text"] --> A1["compile_service.make_final_script (compile_service.py:65-73; shared.py:72-79 before step L1b)<br/>prepend $_ALLOW_ABORT = 1 / $_DONT_REPEAT = 1<br/>(save path only; check_syntax skips it)"]
    A1 --> B["make_list_of_ds_line_obj_from_str_listing<br/>(dsvm_common.py:1013)"]
    IMP["user_header lines (USE_UH)<br/>stdlib lines (USE_STDLIB)"] --> IMP1["preprocess_import_str_dict<br/>(dsvm_preprocessor.py:806-821)"]
    IMP1 --> IMP2["flip_import_line_number<br/>orig_lnum *= -1 (in place)"]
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

Driver: `make_dsb_with_exception(program_listing, should_print=False, remove_unused_func=True, import_name_to_line_obj_dict=None)` (`dsvm_make_bytecode.py:579-646`). `make_dsb_no_exception` (648-661) wraps it and turns any exception into `compile_result(is_success=False)`. CLI: `python dsvm_make_bytecode.py <script> [out.dsb]` (674-706) always sets `should_print=True` and writes `pgmlst0_preprocessed.txt`, `pgmlst1_unoptimized.py`, `pgmlst2_optimized.py` into the current directory (only when `ast.parse` succeeds, 615-620).

GUI call sites (`duckypad_config.py`):

| Caller | Line | Entry point | Imports | `make_final_script` |
|---|---|---|---|---|
| `compile_service.compile_all_scripts` (save; was `duckypad_config.py:886-915` at e8d5d58) | `compile_service.py:118` | `make_dsb_with_exception` | one dict per Save, built when the first key compiles (`cache(partial(build_import_dict, setting))`); every compile, press and release, gets its own deep copy (B2 fixed) | yes (`_save_line_objs`) |
| `check_syntax` (live check) | 1863-1890 | `make_dsb_no_exception` | fresh dict per call (1876) | no, raw script |
| header editor `check_user_header_syntax` | 1268-1290 | `make_dsb_no_exception(..., remove_unused_func=False)` (1280) | none | no |

Because `check_syntax` does not prepend the `$_ALLOW_ABORT`/`$_DONT_REPEAT` lines, line numbers it reports match the editor; at save time they would be offset by 1-2 lines, and Save subtracts them. Until the bug sweep a failed save compile raised `domain_errors.CompileError("Compile failed")` (`compile_service._require_success`; a bare `ValueError` at e8d5d58, 898, 905), so the dialog showed only profile, key and "Compile failed" (B21), and an error the compiler raised showed its text with no line (B63). Since the sweep `compile_service.compile_save_listing` (`compile_service.py:78-85`) calls `make_dsb_no_exception`, and a failed result raises `CompileError` naming the script line counted without the flag lines, its text and the message (`_error_text`, `compile_service.py:101-110`), which `_compile_or_raise` re-raises as `ERROR on Profile [..] Key [..]:\n-------\nLine N: <text>\n<message>`. An imported line is named `USE_UH line N` (or the stdlib); a release script adds `(release script)`. Errors raised after the whole program is walked (`WHOLE_PROGRAM_ERRORS`: too many globals, too many locals in a function, "Bin size too large!") show the message with no line, because the compiler then reports only the last line it walked. "Compile failed" remains only when the compiler gives no message. The GUI rejects an image of `>= MAX_BIN_SIZE` bytes (907) while the compiler rejects only `> MAX_BIN_SIZE` (`dsvm_make_bytecode.py:568`). Output files: `key{N}.dsb` and `key{N}-release.dsb` next to `key{N}.txt` (996-999).

## 3. Data structures

| Name | Where | Fields |
|---|---|---|
| `ds_line` | `dsvm_common.py:647-659` | `content`, `orig_lnum_sf1` (1-based; negative = imported; 0 = synthetic), `py_lnum_sf1`, `indent_level`, `source_fn` (default `"main"`). Mutable. |
| preprocessor result `rdict` | `dsvm_preprocessor.py:406-413`, 584-597, 803 | `is_success`, `comments`, `error_line_number_starting_from_1`, `error_line_str`, `error_source_fn` (B32), `loop_state_save_needed`, `loop_size`, block tables, `dspp_listing_with_indent_level`, `user_declared_var_dict` (`{func or None: set}`), `define_dict`. Becomes the codegen context of this compile (`_make_dsb` in `dsvm_make_bytecode.py`; it was the module global `global_context_dict` before step 3), which codegen extends with `orig_listing`, `ds2py_listing`, `root_assembly_list`, `func_assembly_dict`, `symtable_root`, `func_args_dict`, `var_info_set`, `func_def_name`, `caller_func_name`, `og_ds_line`, `latest_orig_ds_lnum_sf1`, `latest_source_fn` (B32), `if_destination_label`, `while_start_label`, `while_end_label`, `func_arg_and_local_var_lookup` (599-636, `dsvm_myast.py:63,124,140-141`). |
| `compile_result` | `dsvm_common.py:449-455` | `is_success`, `error_comment`, `error_line_number_starting_from_1`, `error_line_str`, `bin_array`, `error_source_fn` (B32) |
| `reserved_func_info` | `dsvm_common.py:680-684` | `opcode`, `arg_len`, `has_return_value` |
| AST pseudo-nodes | `dsvm_myast.py:34-52` | `add_alloc`, `add_nop(label)`, `add_jmp(label)`, `add_push0`, `add_default_return(argc)` |

## 4. Language reference (as implemented)

### 4.1 Structure

| Syntax | Handling |
|---|---|
| `REM text`, `// text` | Dropped. Inline `//` cuts the rest of the line except on string commands (`dsvm_preprocessor.py:692-701`). Floor division `//` is therefore impossible. |
| `REM_BLOCK` ... `END_REM` | Body and both delimiters are prefixed with `// ` (`dsvm_preprocessor.py:658-659`) and then dropped. A `REM_BLOCK` inside an open block is just a comment line, not an error. |
| `STRING_BLOCK` ... `END_STRING` | Each body line -> `STRING <line>` (leading whitespace kept). |
| `STRINGLN_BLOCK` ... `END_STRINGLN` | Each body line -> `STRINGLN <line>`. |
| `DEFINE NAME value` | Global text macro. Name must be a valid identifier and not a keyword or key name. Redefining with a different value is an error. Substitution `\bNAME\b`, longest name first, repeated to a fixpoint; more than `max(512, 2*len)` iterations -> "Recursive DEFINE". Applies inside STRING text too, except `TRUE`/`FALSE`. Values cannot contain `//` (cut as a comment, B30, open: a fix would change the bytecode of scripts that compile today). The comment starts at the **first** `//` in every pass (`strip_define_comment`, `dsvm_preprocessor.py:73-77`; bug sweep, B59), so `DEFINE X a//b//c` defines `X` as `a`; it used to fail as "already defined" because `new_define` cut at the last `//`. |
| `VAR $x = expr` | Declares a global (top level) or a local (inside `FUN`). Duplicate in the same scope, reserved names, invalid names are errors. Assignment without `VAR` to an undeclared name -> "Unknown symbol". |
| `IF expr [THEN]` / `ELSE IF expr [THEN]` / `ELSE` / `END_IF` | `if` / `elif` / `else`. `END_IF` must be exactly that. |
| `WHILE expr` / `END_WHILE` | `while`. |
| `LBREAK`, `CONTINUE` | Only inside `WHILE`. (`BREAK` is the Pause key, not a statement.) |
| `FUN name(a, b)` / `FUNCTION ...` | `def`. No nesting, unique names and args, up to 255 args (`DSVM_FUNC_ARG_MAX_SIZE`). `END_FUN` / `END_FUNCTION`. |
| `RETURN [expr]` | Only in a function; bare `RETURN` returns 0. |
| `HALT` | Stop the script. |
| `PASS` | No-op (DEFINE to `pass`). Empty blocks are allowed (a `pass` is inserted). |
| `REPEAT n` | Repeat the previous emitted line n times, `n <= 256` (`REPEAT_MAX_SIZE`). A negative `n` passes the check and repeats nothing. Each repetition is a deep copy of the line object (B29, fixed in step 3; `dsvm_preprocessor.py:769-770`), so every copy gets its own `py_lnum_sf1`. |
| `LOOP0:`, `LOOP1:` ... | Each key press runs one branch in rotation. Becomes `IF _KEYPRESS_COUNT % _LOOP_SIZE == n`, with `_EPILOGUE_ACTIONS = 1` and `_LOOP_SIZE = max(n)+1` prepended (`dsvm_preprocessor.py:727-779`). Each branch is closed by the next `LOOPn` or by an `END_IF` appended at end of script, so everything after the last `LOOPn` belongs to that branch. Any line that merely *starts with* `LOOP` (e.g. `LOOPCOUNT = 1`) is parsed as a loop label and fails with `missing ":"` (`dsvm_preprocessor.py:87-97,514`). |
| `INJECT_MOD ...` | Keyword removed, rest kept. |
| `USE_STDLIB`, `USE_UH` | Line replaced by the preprocessed stdlib or user header (`get_import_lineobjs`, `dsvm_preprocessor.py:632-641`, spliced at 668-673, i.e. after the first `single_pass`). Later occurrences are dropped. If the import's preprocessed listing is empty (e.g. an all-comment header), the `USE_*` line is kept and fails as `Unknown symbol "USE_UH"` (verified by running the compiler). Without an import dict (header editor, CLI) the word is an ordinary name and also fails as an unknown symbol. |

There is no line continuation.

### 4.2 Expressions

Operators (`arith_lookup`, `dsvm_make_bytecode.py:38-65`): `== != < <= > >=`, `+ - * / % **`, `<< >>` (arithmetic shift), `| & ^`, `and or` (via `&& ||`), unary `~ not -` (via `!` for not). Signed 32-bit. Unsigned operations are functions: `ULT ULTE UGT UGTE UDIV UMOD LSR(a, b)`. `and`/`or` **do not short-circuit**. Rejected: chained comparisons, multiple assignment targets, keyword arguments. `x += 1` is supported. Integer constants are masked to 32 bits (`make_instruction_pushc`, `dsvm_make_bytecode.py:69-75`). Also rejected: unary `+` (`Unsupported Operation: UAdd`), `is`/`in`, conditional expressions (`Unknown AST Node`), non-integer constants (`Unsupported Constant`).

### 4.3 Built-in commands (`ds_builtin_func_lookup`, `dsvm_common.py:702-742`)

Arguments after a command are split on single spaces into call arguments (`make_arg_func`, `dsvm_ds2py.py:11-17`), so `DELAY 10 + 5` becomes `DELAY(10, +, 5)` and fails; write arguments without inner spaces (`DELAY 10+5`, `DELAY (10+5)`) or use a variable. A double space between arguments yields an empty argument (`MOUSE_MOVE(1, , 2)`) and a syntax error.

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

String-argument commands (`ds_str_func_lookup | ds_keypress_func_lookup`, `dsvm_common.py:686-744`) take the rest of the line verbatim (`repr`):

| Command | Result |
|---|---|
| `STRING text` | type text (opcode 72); over `STRING_MAX_SIZE = 256` chars is split into several `STRING` lines (`split_str_cmd`, `dsvm_preprocessor.py:326-337`) |
| `STRINGLN text` | type text + Enter (73); over 256 chars becomes `STRING` chunks plus an `ENTER` key line, not `STRINGLN` |
| `OLED_PRINT text` / `OLED_CPRINT text` | `OLED_OPTPRINT(0, 'text')` / `OLED_OPTPRINT(1, 'text')` (75, `dsvm_ds2py.py:72-81`); 1 presumably means centred (UNCERTAIN, firmware-defined) |
| `GOTO_PROFILE name` | switch profile by name (84) |
| `KEYDOWN k` / `KEYUP k` | press/release one key (65 / 66), exactly 1 arg |

Strings can embed variables: `$name` optionally followed by a printf spec matching `^%[-+ #0]*(\d+)?(\.\d+)?[duxX]` (`extract_printf_specifier`, `dsvm_make_bytecode.py:377-388`; encoding in §8). The name is the **longest prefix** of the following text that resolves (reserved var, then arg/local of the enclosing function, then global; `dsvm_make_bytecode.py:339-363`), so `$xyz` with only `x` declared prints `x` followed by literal `yz`.

### 4.4 Keys and combos

`ds_hid_keyname_dict` (`dsvm_common.py:309-422`) maps names to `(code, type)`; types `KEY_TYPE_CHAR=1`, `MODIFIER=2`, `SPECIAL=3`, `MEDIA=4`, `MOUSE_BUTTON=11`. Includes `ENTER ESC BACKSPACE TAB SPACE`, arrows (`UP`/`UPARROW` ...), `HOME END PAGEUP PAGEDOWN INSERT DELETE`, locks, `F1-F24`, keypad `KP_*`, Japanese/Korean keys, modifiers `CTRL SHIFT ALT GUI` and right-hand variants (bitmask 0x01-0x80), media `MK_NEXT MK_PREV MK_STOP MK_EJECT MK_PP MK_MUTE MK_VOLUP MK_VOLDOWN`, mouse `LMOUSE RMOUSE MMOUSE BMOUSE FMOUSE`.

A line whose first word is a key name is a **combo** (`parse_combo`, `dsvm_preprocessor.py:339-357`): up to 10 tokens; non-key tokens must be single characters from `valid_combo_chars`. `CTRL SHIFT t` -> `KEYDOWN CTRL`, `KEYDOWN SHIFT`, `KEYDOWN t`, `KEYUP t`, `KEYUP SHIFT`, `KEYUP CTRL`. The KDOWN/KUP operand is `((type % 0xff) << 8) | (code % 0xff)` (`get_key_combined_value`, `dsvm_make_bytecode.py:190-199`); a single non-key character uses `ord(c)` with `KEY_TYPE_CHAR`. Non-key tokens are lowercased only for the validity check; the original case is emitted. `!` is a valid combo token since the bug sweep (B60): `CTRL !` compiles to `KEYDOWN CTRL`, `KEYDOWN !` (0x21), `KEYUP !`, `KEYUP CTRL`. Before, the operator rewrite turned it into ` not ` and the line failed with "Invalid combo character". A combo whose first word becomes a key name only through a DEFINE (`DEFINE K CTRL` then `K !`) is still rejected, because the first word is checked before DEFINE replacement.

Aliases and non-obvious codes in `ds_hid_keyname_dict` (`dsvm_common.py:230-306,309-422`). These values are part of the firmware contract, like the opcodes:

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

`KEY_TYPE_UNKNOWN = 0` exists (`dsvm_common.py:301`) but is never emitted. `kw_MK_VOLMUTE` is the Python name; the duckyScript word is `MK_MUTE` (`dsvm_common.py:182`).

**Reserved names** (`is_ds_keyword`, `dsvm_common.py:1002-1011`, used by `is_valid_var_name`, `dsvm_preprocessor.py:57-67`, and `classify_name`, `dsvm_make_bytecode.py:139-140`): a VAR, function, argument or DEFINE name is rejected ("Invalid Variable Name") when it is (a) a Python keyword (`in`, `is`, `not`, `pass`, `def`, `class`, `None`, `True`, `lambda`, ...), (b) the value of any module-level `kw_*` constant in `dsvm_common.py` (for example `END`, `UP`, `APP`, `MENU`, `RO`, `YEN`, `LOOP`, `VAR`, `$`, `//`), or (c) any key name in the table above (`F1`, `SPACE`, ...). Names may use only ASCII letters, digits and `_`, and may not start with a digit. Names are case-sensitive, so `end` is allowed while `END` is not. The reserved variables (`_DEFAULTDELAY` ... `_GV31`) can be assigned but not re-declared with `VAR` ("Re-declaration of reserved variable", `dsvm_preprocessor.py:372-373`).

**Python pass-through.** Any line that is not a recognised keyword, builtin, combo or block statement is handed to `ast.parse` unchanged except for `replace_operators` and DEFINE substitution (`dsvm_ds2py.py:125-126`). Assignments (`x = 1`, `x += 1`) and user function calls work this way. Other Python syntax that parses (`for`, `import`, subscripts, string literals, `lambda`) fails later in codegen with "Unknown AST Node" or "Unsupported ..." rather than in the preprocessor.

### 4.5 Default DEFINEs (`get_default_def_dict`, `dsvm_preprocessor.py:599-624`)

`RANDOM_*` -> `RANDCHR(mask)`; `DEFAULTDELAY`/`DEFAULTCHARDELAY`/`CHARJITTER` -> assignment to `_DEFAULTDELAY=` etc.; `MOUSE_WHEEL`; `FUNCTION ` -> `FUN `; `END_FUNCTION` -> `END_FUN`; `TRUE`/`FALSE` -> `1`/`0`; `OLED_PRINT` -> `OLED_LPRINT`; `_IS_NUMLOCK_ON`/`_IS_CAPSLOCK_ON`/`_IS_SCROLLLOCK_ON` -> bit tests on `_KBLED_BITFIELD`; `PASS` -> `pass`; obsolete `_STR_PRINT_FORMAT`/`_STR_PRINT_PADDING` -> `_DSVM_DUMMY`; `SWCOLOR` -> `SWC_SET 0`.

### 4.6 Errors

Preprocessor errors (examples): "`X` is already defined", "missing END_IF at end", "ELSE IF must be before ELSE", "BREAK outside WHILE", "RETURN outside function", "Expected N args, got M", "No more than 10 combos", "Invalid combo character", "Duplicate var name", "Nothing before REPEAT", "Invalid REPEAT count", "Missing profile name". Codegen errors: "Unknown symbol \"x\" [in function \"f()\"]", "Function X() not found", "Wrong number of arguments", "Invalid arguments" (keyword args), "Multiple Comparators", "Multiple Assignments", "Unsupported Operation: X". A recursive DEFINE raises `ValueError("Recursive DEFINE")` from the preprocessor (`dsvm_preprocessor.py:37`). Python `SyntaxError` is reported with the Python line text, mapped back to the DS line number. Since the bug sweep (B64, `parser_error_comment`, `dsvm_make_bytecode.py:584-591`) Python's bare "invalid syntax" becomes "Unknown command or invalid syntax" (Python's specific messages such as "'(' was never closed" are kept), and `error_line_str` has no trailing newline; it is still the transpiled Python line (`MOUSE_MOVE(1, , 2)`), not the duckyScript line.

Line attribution: imported lines have negative `orig_lnum_sf1`; `compile_result.error_source_fn` names the source of the error line (B32, fixed; before, `check_syntax` showed `Errors in USE_UH` / `Click "Edit Headers" Button.` for any negative line, even if the error was in the stdlib). `syntax_check.syntax_report` keeps that text for a `USE_UH` (or unknown) source and shows `Errors in <import>` plus the message for another import. An unclosed block is reported by line number only; when both imports have a line with that number the source is unknown (`''`). Exceptions caught by `make_dsb_no_exception` take their line from this compile's `rdict['latest_orig_ds_lnum_sf1']`, which `_make_dsb` hands back through a per-call holder. The holder is filled only after preprocessing succeeds, so an exception raised inside the preprocessor (e.g. "Recursive DEFINE") reports line 0. Before step 3 it came from the module global `global_context_dict` and reported the previous compile's line (B28).

## 5. Name resolution and memory map

`classify_name` (`dsvm_make_bytecode.py:138-165`) order: DS keyword (error) -> reserved variable -> function argument (symtable) -> function local (`VAR`-declared in that function) -> global (`VAR`-declared at top level) -> "Unknown symbol".

Flat 16-bit address space (`dsvm_common.py:558-643`):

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

Function frames: argument i at `FP + 4*(i+1)`, local i at `FP - 4*(i+1)` (locals sorted alphabetically, `group_vars`, 313-326). Arguments are pushed right to left. What `CALL` saves and where is firmware-defined (UNCERTAIN).

## 6. Instruction set (`dsvm_common.py:457-554`)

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

`python dsvm_common.py` runs `generate_c_code()` (981-993, helpers `print_C_opcode_len_lookup` 950-966 and `print_C_opcode_def` 968-979), printing an `opcode_len_lookup[100]` table (unused slots are `255`; `VMVER` = 255 lies outside it) and `#define OP_*` lines for the non-virtual opcodes. **Opcode numbers, lengths, memory map, string markers and `DS_VM_VERSION` must match the firmware.**

## 7. Codegen

- Expressions: post-order, right operand pushed before left (`dsvm_myast.py:66-85`).
- Constants: smallest of PUSHC8/16/32; a one-character string with code <= 0xFF becomes its ordinal.
- IF: test, `BRZ skip`, body, [`JMP end`, `NOP If_skip@N`, else body], `NOP If_end@N`. N is a per-compile counter (`dsvm_myast.make_label`; it was the DS line number before step 3, B8), so labels never collide. Labels never reach the `.dsb`: they resolve to addresses.
- WHILE: `NOP While_start@N`, test, `BRZ While_end@N`, body, `JMP start`, `NOP While_end@N`. `CONTINUE` = `JMP start`, `LBREAK` = `JMP end`, using `ctx_dict['while_start_label'/'while_end_label']` (`dsvm_make_bytecode.py:241-249`). `postorder_walk` restores the enclosing loop's labels after a `WHILE` body, so a `CONTINUE`/`LBREAK` after a nested loop targets its own loop (B1, fixed in step 2).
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

- AST level (`optimize_ast`, 75-213):
  - Dead function removal (reachability from top-level calls using a LIFO worklist, 79-107) when `remove_unused_func=True`; the header editor check passes False (`duckypad_config.py:1280`).
  - Constant folding of BinOp (C-style `/` and `%`), single Compare, BoolOp. UnaryOp is not folded (`-1` is `PUSH1; USUB`). Folding uses Python big integers, not 32-bit wrap. `c_style_mod` uses `math.fmod`, which truncates like C's `%` (the remainder takes the sign of the dividend: `(0 - 7) % 3` folds to -1, not Python's 2). Before step 2 `math` was not imported and every constant `a % b` failed with `name 'math' is not defined` (B7, fixed). `c_style_mod` raises `ZeroDivisionError` for a zero divisor (`math.fmod(a, 0)` would raise `ValueError`), which `visit_BinOp` catches with `OverflowError`, so `7 % 0` is left unfolded and compiles to `MOD` for the runtime, like `/ 0`. Other `ValueError`s still escape (`1 << (0 - 1)` fails with `negative shift count`). `math.fmod` works on floats, so a folded operand beyond 2**53 loses precision (same big-integer caveat as B24). A negative constant exponent folds to 0 (`int(0.5)`).
- Instruction level: `replace_dummy_with_drop` (52-61); peephole `optimize_pass` (5-44): drop `PUSH0; DROP`, `POPx X; PUSHx X` -> `DUP; POPx X`, PUSHCn 0/1 -> PUSH0/PUSH1 (label kept), remove `ALLOC` for a function with no locals. Single pass, so `PUSHC8 0; DROP` is not removed. Runs before address resolution, so the `POP`/`PUSH` match compares variable names.

## 10. Standard library and user header

- `ds_stdlib.py`: fallback source `default_stdlib_code` (8-53) defines `WAITKEY`, `MEMSET`, `ABS`, `MIN`, `MAX` (`ABS` used `_UNSIGNED_MATH`, which is not a reserved variable, so it compiled only if unused, B33; fixed in the bug sweep: `ABS` no longer reads it. A `dpds_stdlib_*.txt` already in app data keeps its own `ABS` until it is fetched again). Cached as `<app_save_path>/dpds_libs/dpds_stdlib_<unixtime>.txt` (`ext_lib_path`, `shared.py:28`); `ensure_dpds_stdlib` (57-71) writes the fallback when no file exists, and `get_latest_stdlib_lines` (73-100) returns the newest file or the fallback. `fetch_update` (116-169) downloads `stdlib_url` (113, `raw.githubusercontent.com/duckyPad/DPDS-Standard-Library/refs/heads/master/releases/duckypad_stdlib_latest.txt`) unless the newest file is under `STDLIB_CHECK_INTERVAL_HOURS = 12` old, with a timeout of `STDLIB_FETCH_TIMEOUT_S = 30` s by default (`STARTUP_FETCH_TIMEOUT_S = 5` s for the startup call), through an injectable `fetch` (`http_fetch`, step 6), and deletes older files. Called at startup (`duckypad_config.py:253-255`) and forced from the header window (1191-1193). The UI text says "Updates checked daily" (1214), but the interval is 12 h.
- GUI builds `{"USE_UH": header_lines, "USE_STDLIB": stdlib_lines}` (`get_import_name_to_strlist_dict`, `duckypad_config.py:269-270`) and passes it through `preprocess_import_str_dict`, which runs `run_all` on each import and re-adds its DEFINEs; on failure the import's own lines are used and its DEFINEs are not re-added (before the B53 fix in step 2 it read `define_dict` first and raised `KeyError`).
- **Where the code lives.** `user_header.txt` is stored on the device and in every backup (`duckypad_config.py:932-939`), but the stdlib source is **never** written to the device or to backups. It exists only in the local `dpds_libs/` cache. `USE_STDLIB` splices the stdlib source into each key's program before compiling, so the `.dsb` files contain whatever stdlib version this PC had at Save time. Two PCs with different cached stdlib versions produce different `.dsb` files from the same profiles, and the first Save after a stdlib update rewrites every key that uses `USE_STDLIB`, because Save recompiles all keys. Dead-function removal keeps only the stdlib functions a key reaches (§9).
- **Imported DEFINEs.** `preprocess_import_str_dict` re-inserts each import's user DEFINEs at the top of the import listing (tagged with the import's name as `source_fn`), so they become global DEFINEs of every script that uses the import, and of no other script. A key script that DEFINEs the same name with a different value fails with "<name> is already defined in USE_UH" (or `USE_STDLIB`) on the key's own DEFINE line, whichever comes first (`find_script_define_conflict` in `single_pass`; B51, fixed). Before the fix the error was on the import line and the GUI said "Errors in USE_UH". A clash between two imports is still reported on the import line.
- **Error source.** `compile_result.error_source_fn` says where the error line comes from: `main` (`DSVM_DEFAULT_FN`) for the script, the import name for an imported (negative) line. The GUI's live check uses it to name the import (`syntax_check.syntax_report`, B32, fixed).
- **Cost.** The import dict, including a full `run_all` over the stdlib and the header, is built once per Save (`compile_service.compile_all_scripts` caches `build_import_dict`, so it is built when the first key compiles; each compile then deep-copies it, B2) and rebuilt for every live check that sees changed text (`check_syntax`, `duckypad_config.py:1743`, was 1876 at e8d5d58).

## 11. Firmware compatibility constraints

| Constraint | Value | Source |
|---|---|---|
| Bytecode version | `DS_VM_VERSION = 2` (also unused duplicate `DSVM_VERSION = 2` at `dsvm_common.py:7`) | `dsvm_make_bytecode.py:35` |
| Opcode values and lengths | §6 | `dsvm_common.py:457-554` |
| Memory map, 4-byte vars | §5 | `dsvm_common.py:558-643` |
| String var markers | `0x1E`, `0x1F` | `dsvm_make_bytecode.py:391-392` |
| Max image | 60911 bytes (GUI: must be under 60911, `duckypad_config.py:907`) | `dsvm_common.py:575` |
| Key operand | `((type % 0xff) << 8) \| (code % 0xff)` | `dsvm_make_bytecode.py:190-199` |
| Supported firmware | `3.0.0` to `3.10.0` for both models | `duckypad_config.py:208-211` |

VM history per `dsvm_make_bytecode.py:14-34`: v0 original duckyPad, v1 Pro with VMVER, v2 (2025-11-23) flat memory map, single stack, 32-bit values. The configurator never checks the device's VM version; it relies on the firmware version window.

## 12. Known compiler defects

See [tech-debt.md](tech-debt.md) for full detail. Summary:

| Defect | Where |
|---|---|
| `LBREAK`/`CONTINUE` after a nested `WHILE` jump to the inner loop's labels (labels are not saved/restored), producing wrong control flow or an infinite loop. Verified: an outer-loop `LBREAK` after an inner `WHILE` compiled to `JMP While_end@<inner>`, which re-enters the outer body forever. **Fixed in step 2 (B1):** the labels are saved and restored around the loop body | `dsvm_myast.py:135-146` |
| Constant `%` crashed (`math` not imported). **Fixed in step 2 (B7):** `import math` added; `% 0` is left to the runtime | `dsvm_optimizer.py:72-73` |
| Inserted `pass` lines got the parent's `py_lnum_sf1` but shifted Python line numbers, so later AST `lineno` values mapped to the wrong DS line (labels could collide or become `@None`; error lines and assembly comments were attributed to the wrong line). **Fixed in step 3 (B8):** Python lines are numbered after the `pass` insertion, and labels use a counter | `dsvm_ds2py.py:28-56,128-134` |
| Import line objects are mutated in place (sign flip, `VAR` stripping, `_DSVM_DUMMY` prefix, operator and DEFINE rewriting). Reusing one import dict for two compiles breaks the second. Verified: a header with `VAR g = 1` compiles once, then fails with `Unknown symbol "g"` (reported at a *positive* line, because the sign flipped back). `compile_all_scripts` did this for every key that has an on-release script. **Save path fixed in step 2 (B2):** `compile_service` gives each compile its own deep copy; since step 3 `make_dsb_with_exception` itself deep-copies the import dict, so the caller's dict is never changed | `dsvm_make_bytecode.py:572-577,584`, `dsvm_ds2py.py:62-68,131`, `duckypad_config.py:895-903` |
| `REPEAT` appended the same `ds_line` object n times; ds2py mutated it in place and overwrote `py_lnum_sf1`, so only the last copy mapped back to a DS line. **Fixed in step 3 (B29):** REPEAT appends deep copies | `dsvm_preprocessor.py:765-767`, `dsvm_ds2py.py:126-131` |
| Preprocessor exceptions reported a stale line number from the previous compile (`global_context_dict` not yet reassigned). **Fixed in step 3 (B28):** no module global; such an exception reports line 0 | `dsvm_make_bytecode.py:598,658-659` |
| An empty import listing leaves the `USE_UH`/`USE_STDLIB` line in place, which fails as an unknown symbol | `dsvm_preprocessor.py:668-673` |
| Labels keyed by line number could collide. **Fixed in step 3:** per-compile counter | `dsvm_myast.py:120-121,136-137` |
| Unconditional debug `print`s on every compile. **Fixed in step 3 (B46, compiler part):** `logging` at DEBUG, listings only with `should_print` | `dsvm_myast.py:82,112`, `dsvm_make_bytecode.py:455-459,634`, `dsvm_preprocessor.py:721` |
| `% 0xff` where `& 0xff` meant | `dsvm_make_bytecode.py:199` |
| Module-global state (`global_context_dict`, `print_asm`, `already_imported_header_set`); not re-entrant. **Fixed in step 3:** all per compile ([architecture.md §4.2](architecture.md)) | [architecture.md §4.2](architecture.md), `dsvm_make_bytecode.py:36,67`, `dsvm_preprocessor.py:631` |
| `DEFINE X a//b//c` failed as "already defined": `new_define` cut the comment at the last `//`, the comment pass at the first. **Fixed in the bug sweep (B59):** both cut at the first `//` (`strip_define_comment`). A DEFINE value still cannot hold `//` (B30, open: a fix changes the bytecode of scripts that compile today, owner decision) | `dsvm_preprocessor.py:73-77` |
| An identity `DEFINE` (`DEFINE LONGNAME LONGNAME`) stops other DEFINEs on the same line from being replaced. Open (B58): the fix changes the bytecode of golden `087_define_identity_order`, owner decision | `dsvm_preprocessor.py:18-40` |
| `CTRL !` rejected as "Invalid combo character" (`!` rewritten to ` not `). **Fixed in the bug sweep (B60):** `replace_line_operators` keeps `!` on combo lines | `dsvm_preprocessor.py:398-402` |
| Errors only Python's parser catches said "invalid syntax", with a trailing newline in `error_line_str`. **Fixed in the bug sweep (B64):** "Unknown command or invalid syntax", no newline (error text only) | `dsvm_make_bytecode.py:584-591,634-636` |
