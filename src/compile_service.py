"""Compile every key script to DSVM bytecode the way Save does, without Tk.

Errors are raised as ``domain_errors.CompileError`` whose text is the dialog
message the GUI shows. The compiler itself (``dsvm_*``) is vendored and called
exactly as before; the known quirks of this call sequence are kept on purpose
and tagged with their docs/tech-debt.md IDs.
"""

import copy
from collections.abc import Callable, Mapping, Sequence
from functools import cache, partial
from typing import Protocol

import dsvm_make_bytecode
import dsvm_preprocessor
from domain_errors import CompileError, ScriptTooLargeError
from dsvm_common import MAX_BIN_SIZE, compile_result, make_list_of_ds_line_obj_from_str_listing
from duck_objs import dp_global_settings, dp_key, dp_profile
from script_text import is_blank_script
from shared import make_final_script, stdlib_source_tag_NO_SPACE, user_header_source_tag_NO_SPACE


__all__ = ['ImportDict', 'KeyFlags', 'build_import_dict', 'compile_all_scripts', 'compile_key', 'compile_save_listing']

# Import name (USE_UH / USE_STDLIB) -> preprocessed line objects.
ImportDict = Mapping[str, list[object]]
COMPILE_FAILED_MESSAGE = 'Compile failed'


class KeyFlags(Protocol):
    """The per-key flags ``make_final_script`` turns into prepended lines."""

    @property
    def allow_abort(self) -> bool:
        """``ab`` in config.txt: any key press aborts the script."""
        ...

    @property
    def dont_repeat(self) -> bool:
        """``dr`` in config.txt: holding the key does not repeat it."""
        ...


def build_import_dict(setting: dp_global_settings) -> ImportDict:
    """Preprocess the user header and stdlib for ``USE_UH`` / ``USE_STDLIB``."""
    str_dict = {
        user_header_source_tag_NO_SPACE: setting.user_header_line_list,
        stdlib_source_tag_NO_SPACE: setting.stdlib_line_list,
    }
    return dsvm_preprocessor.preprocess_import_str_dict(str_dict)


def _save_line_objs(script: str, flags: KeyFlags) -> list[object]:
    # Save strips spaces/tabs before the first line only, then prepends the flag lines.
    return make_list_of_ds_line_obj_from_str_listing(make_final_script(flags, script.lstrip(' \t').split('\n')))


def _compile_line_objs(line_objs: list[object], import_dict: ImportDict) -> compile_result:
    # B2 (fixed): the compiler mutates the imported line objects in place
    # (flip_import_line_number, run_all), so every compile gets its own deep copy.
    fresh_imports = copy.deepcopy(dict(import_dict))
    return dsvm_make_bytecode.make_dsb_with_exception(line_objs, import_name_to_line_obj_dict=fresh_imports)


def compile_save_listing(script: str, flags: KeyFlags, import_dict: ImportDict) -> compile_result:
    """Compile one script exactly as Save does; compiler exceptions propagate."""
    return _compile_line_objs(_save_line_objs(script, flags), import_dict)


def _require_success(result: compile_result) -> bytes:
    if result.is_success is False:
        raise CompileError(COMPILE_FAILED_MESSAGE)
    return result.bin_array


def compile_key(this_key: dp_key, setting: dp_global_settings, import_dict: ImportDict | None = None) -> bytes:
    """Compile a key's press (and release) script into ``binary_array`` (``_on_release``).

    Returns the press bytecode. The key object is updated in place because Save
    writes the bytecode from it; a blank release script sets
    ``binary_array_on_release`` to None (B5, B48). ``import_dict`` is the
    prebuilt ``build_import_dict(setting)`` (Save builds it once for all keys);
    without it the key builds its own.
    """
    press_objs = _save_line_objs(this_key.script, this_key)
    # B2 (fixed): each compile works on its own deep copy of the import dict.
    if import_dict is None:
        import_dict = build_import_dict(setting)
    press = _require_success(_compile_line_objs(press_objs, import_dict))
    this_key.binary_array = press
    # B48: a whitespace/newline-only release script is empty.
    # B5: an empty release script resets the bytecode, so no stale .dsb is written.
    if is_blank_script(this_key.script_on_release):
        this_key.binary_array_on_release = None
    else:
        release = compile_save_listing(this_key.script_on_release, this_key, import_dict)
        this_key.binary_array_on_release = _require_success(release)
    return press


def _compile_or_raise(
    this_profile: dp_profile, this_key: dp_key, setting: dp_global_settings, imports: Callable[[], ImportDict]
) -> bytes:
    try:
        # The import dict is built inside the try, so a failure names the key, as before.
        press = compile_key(this_key, setting, imports())
    except Exception as e:
        # The GUI showed str(e) for any exception the compiler raised.
        raise CompileError(f'ERROR on Profile [{this_profile.name}] Key [{this_key.name}]:\n-------\n{e}') from e
    return press


def _is_too_large(press: bytes, release: bytes | None) -> bool:
    # B38: Save rejects >= MAX_BIN_SIZE, the compiler only > MAX_BIN_SIZE.
    return len(press) >= MAX_BIN_SIZE or (release is not None and len(release) >= MAX_BIN_SIZE)


def compile_all_scripts(profiles: Sequence[dp_profile], setting: dp_global_settings) -> None:
    """Compile every key of every profile, stopping at the first failure.

    Raises ``CompileError`` (or ``ScriptTooLargeError``) carrying the dialog text.
    The user header and stdlib are preprocessed once, when the first key compiles;
    every compile still gets its own deep copy (B2).
    """
    imports = cache(partial(build_import_dict, setting))
    for this_profile in profiles:
        for this_key in this_profile.keylist:
            if this_key is None:
                continue
            press = _compile_or_raise(this_profile, this_key, setting, imports)
            if _is_too_large(press, this_key.binary_array_on_release):
                msg = f'Script size too large!\n\nProfile: {this_profile.name}\nKey: {this_key.name}'
                raise ScriptTooLargeError(msg)
