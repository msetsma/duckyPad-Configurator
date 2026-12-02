"""Compile every key script to DSVM bytecode the way Save does, without Tk.

Errors are raised as ``domain_errors.CompileError`` whose text is the dialog
message the GUI shows: the key, the script line (counted in the user's script,
without the prepended flag lines), its text and the compiler message (B21, B63
fixed). The compiler itself (``dsvm_*``) is vendored and called through its
non-raising entry point; the known quirks of this call sequence are kept on
purpose and tagged with their docs/tech-debt.md IDs.
"""

import copy
from collections.abc import Callable, Mapping, Sequence
from functools import cache, partial
from typing import Protocol

import dsvm_make_bytecode
import dsvm_preprocessor
from domain_errors import CompileError, ScriptTooLargeError
from dp_constants import STDLIB_SOURCE_TAG_NO_SPACE, USER_HEADER_SOURCE_TAG_NO_SPACE
from dsvm_common import MAX_BIN_SIZE, compile_result, make_list_of_ds_line_obj_from_str_listing
from duck_objs import dp_global_settings, dp_key, dp_profile
from script_text import is_blank_script


__all__ = [
    'ImportDict',
    'KeyFlags',
    'build_import_dict',
    'compile_all_scripts',
    'compile_key',
    'compile_save_listing',
    'make_final_script',
    'save_listing',
]

# Import name (USE_UH / USE_STDLIB) -> preprocessed line objects.
ImportDict = Mapping[str, list[object]]
# Shown when the compiler gives no message of its own.
COMPILE_FAILED_MESSAGE = 'Compile failed'
RELEASE_TAG = ' (release script)'
# Errors the compiler raises after walking every statement (group_vars,
# compile_to_bin): they concern the whole program, and the line it reports is
# only the last one walked, so the dialog names no line for them.
WHOLE_PROGRAM_ERRORS = (
    'Too many user-declared global variables',
    'Too many local variables in function',
    'Bin size too large!',
)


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


def make_final_script(ds_key: KeyFlags, pgm_listing: Sequence[str]) -> list[str]:
    """``pgm_listing`` after the ``$_ALLOW_ABORT`` / ``$_DONT_REPEAT`` lines the key's flags ask for."""
    final_listing: list[str] = []
    if ds_key.allow_abort:
        final_listing.append('$_ALLOW_ABORT = 1')
    if ds_key.dont_repeat:
        final_listing.append('$_DONT_REPEAT = 1')
    final_listing += pgm_listing
    return final_listing


def build_import_dict(setting: dp_global_settings) -> ImportDict:
    """Preprocess the user header and stdlib for ``USE_UH`` / ``USE_STDLIB``."""
    str_dict = {
        USER_HEADER_SOURCE_TAG_NO_SPACE: setting.user_header_line_list,
        STDLIB_SOURCE_TAG_NO_SPACE: setting.stdlib_line_list,
    }
    return dsvm_preprocessor.preprocess_import_str_dict(str_dict)


def save_listing(script: str, flags: KeyFlags) -> list[str]:
    """The lines Save compiles: spaces/tabs stripped before the first line only, flag lines prepended."""
    return make_final_script(flags, script.lstrip(' \t').split('\n'))


def compile_save_listing(script: str, flags: KeyFlags, import_dict: ImportDict) -> compile_result:
    """Compile one script exactly as Save does; a compiler exception comes back as a failed result (B63)."""
    line_objs = make_list_of_ds_line_obj_from_str_listing(save_listing(script, flags))
    # B2 (fixed): the compiler mutates the imported line objects in place
    # (flip_import_line_number, run_all), so every compile gets its own deep copy.
    fresh_imports = copy.deepcopy(dict(import_dict))
    # B63 (fixed): the non-raising entry point keeps the line of a raised error.
    return dsvm_make_bytecode.make_dsb_no_exception(line_objs, import_name_to_line_obj_dict=fresh_imports)


def _error_location(result: compile_result, listing: Sequence[str], flag_lines: int) -> str | None:
    if (result.error_comment or '').startswith(WHOLE_PROGRAM_ERRORS):
        return None
    lnum = result.error_line_number_starting_from_1
    if lnum < 0:
        # An imported line: the number counts lines of that import (B32 names it).
        source = result.error_source_fn or USER_HEADER_SOURCE_TAG_NO_SPACE
        return f'{source} line {-lnum}'
    if flag_lines < lnum <= len(listing):
        return f'Line {lnum - flag_lines}'
    return None


def _error_text(result: compile_result, listing: Sequence[str], flags: KeyFlags, *, on_release: bool) -> str:
    """The dialog text of a failed compile: where it failed, then the compiler message (B21)."""
    location = _error_location(result, listing, len(make_final_script(flags, [])))
    message = result.error_comment or COMPILE_FAILED_MESSAGE
    if location is None:
        return f'Release script:\n{message}' if on_release else message
    lnum = result.error_line_number_starting_from_1
    line_text = listing[lnum - 1].strip() if lnum > 0 else ''
    head = f'{location}{RELEASE_TAG if on_release else ""}'
    return f'{head}: {line_text}\n{message}' if line_text else f'{head}\n{message}'


def _compile_or_error(script: str, flags: KeyFlags, import_dict: ImportDict, *, on_release: bool) -> bytes:
    result = compile_save_listing(script, flags, import_dict)
    if result.is_success is False:
        listing = save_listing(script, flags)
        raise CompileError(_error_text(result, listing, flags, on_release=on_release))
    return result.bin_array


def compile_key(this_key: dp_key, setting: dp_global_settings, import_dict: ImportDict | None = None) -> bytes:
    """Compile a key's press (and release) script into ``binary_array`` (``_on_release``).

    Returns the press bytecode. The key object is updated in place because Save
    writes the bytecode from it; a blank release script sets
    ``binary_array_on_release`` to None (B5, B48). ``import_dict`` is the
    prebuilt ``build_import_dict(setting)`` (Save builds it once for all keys);
    without it the key builds its own. A failed compile raises ``CompileError``
    naming the line and the compiler message (B21, B63).
    """
    # B2 (fixed): each compile works on its own deep copy of the import dict.
    if import_dict is None:
        import_dict = build_import_dict(setting)
    press = _compile_or_error(this_key.script, this_key, import_dict, on_release=False)
    this_key.binary_array = press
    # B48: a whitespace/newline-only release script is empty.
    # B5: an empty release script resets the bytecode, so no stale .dsb is written.
    if is_blank_script(this_key.script_on_release):
        this_key.binary_array_on_release = None
    else:
        release = _compile_or_error(this_key.script_on_release, this_key, import_dict, on_release=True)
        this_key.binary_array_on_release = release
    return press


def _compile_or_raise(
    this_profile: dp_profile, this_key: dp_key, setting: dp_global_settings, imports: Callable[[], ImportDict]
) -> bytes:
    try:
        # The import dict is built inside the try, so a failure names the key, as before.
        press = compile_key(this_key, setting, imports())
    except Exception as e:
        # str(e) is the dialog text: a CompileError names the line (B21, B63); any
        # other exception (e.g. building the import dict) shows its own text.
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
