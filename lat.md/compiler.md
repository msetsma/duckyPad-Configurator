# Compiler

Each key's duckyScript compiles to DSVM bytecode, a `.dsb` file the firmware's stack VM runs. The compiler lives in an external package; this repo only calls it.

Language reference, instruction set and memory map are in [[docs/duckyscript-compiler.md]].

## How it compiles

The compiler has no parser of its own. It rewrites duckyScript into Python source and lets CPython parse it.

A preprocessor validates blocks and expands `DEFINE`, `REPEAT`, loops, key combos and imports, line by line. Each line is then rewritten into a Python statement (`IF x == 1 THEN` becomes `if x == 1:`). `ast.parse` and `symtable` build the tree and scopes, a post-order walk emits stack-machine instructions, and a final pass resolves addresses and emits bytes. One result is that expressions follow Python grammar and precedence.

The output is `VMVER 2` (`FF 02 00`), the root code ending in `HALT`, function code, then a pool of NUL-terminated UTF-8 strings. There is no header, checksum or symbol table.

## Call sites

The app calls the compiler in three places. All three use the entry point that turns exceptions into a failed result, never one that raises.

- Save: [[src/dpconfig/service_layer/compile_service.py#compile_all_scripts]] compiles every key, prepending `$_ALLOW_ABORT` and `$_DONT_REPEAT` lines for the key's flags, and rejects a `.dsb` at or over the size limit ([[src/dpconfig/service_layer/compile_service.py#_is_too_large]]).
- Live check: [[src/dpconfig/service_layer/script_editor_flow.py#check_syntax]] compiles the raw script after 0.75 s of no typing and marks the error line.
- Header editor: checks the user header with dead-function removal off, so unused header functions still get checked.

## User header and stdlib

Scripts can pull in shared code with `USE_UH` (the user header) and `USE_STDLIB` (the standard library). Both splice source into the key's program before compiling.

[[src/dpconfig/service_layer/compile_service.py#build_import_dict]] builds both imports once per Save. `user_header.txt` lives on the device and in every backup. The stdlib never does: it sits only in the local `dpds_libs/` cache, fetched at startup, with [[src/dpconfig/adapters/ds_stdlib.py#ensure_dpds_stdlib]] writing a built-in fallback when none exists. So two PCs with different stdlib versions produce different `.dsb` files from the same profiles.

## Firmware coupling

Opcode values, `DS_VM_VERSION`, the memory map and the size cap must match the firmware. Changing bytecode output needs a firmware-compat check.

The supported firmware window is in [[domain#Firmware window]]. The pin and fork rules are in [[decisions#Compiler fork and pin]].
