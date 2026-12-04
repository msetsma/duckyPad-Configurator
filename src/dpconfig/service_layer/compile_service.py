"""Compile every key script to DSVM bytecode the way Save does, without Tk.

Errors are raised as ``domain_errors.CompileError`` whose text is the dialog
message the GUI shows: the key, the script line (counted in the user's script,
without the prepended flag lines), its text and the compiler message (B21, B63
fixed). The compiler itself (``dsvm_*``) is the ``duckstack-compiler`` package, called through its
non-raising entry point; the known quirks of this call sequence are kept on
purpose and tagged with their docs/tech-debt.md IDs.
"""

import copy
from collections.abc import Callable, Mapping, Sequence
from functools import cache, partial
from typing import Protocol

import dsvm_make_bytecode
import dsvm_preprocessor
from dsvm_common import MAX_BIN_SIZE, compile_result, ds_line, make_list_of_ds_line_obj_from_str_listing

from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import CompileError, ScriptTooLargeError
from dpconfig.domain.dp_constants import STDLIB_SOURCE_TAG_NO_SPACE, USER_HEADER_SOURCE_TAG_NO_SPACE
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.key_layout import get_appropriate_key_index
from dpconfig.domain.script_text import is_blank_script


__all__ = [
    'MAX_DSB_SIZE_DP20',
    'ImportDict',
    'KeyFlags',
    'build_import_dict',
    'compile_all_scripts',
    'compile_key',
    'compile_save_listing',
    'describe_error',
    'make_final_script',
    'save_line_objs',
    'size_error',
]

ImportDict = Mapping[str, list[object]]
# The 2020 firmware refuses a read whose end (address + size) is past EXE_BIN_END_ADDRESS_INCLUSIVE, 0xDFFF
# (dekuNukem/duckyPad 46dffb33, firmware/evo/Src/ds_vm.c, read_binexe_bytes_safe).
MAX_DSB_SIZE_DP20 = 0xDFFF
COMPILE_FAILED_MESSAGE = 'Compile failed'
RELEASE_TAG = ' (release script)'
# The compiler reports only the last line walked for these, not the faulty one.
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


def _script_lines(script: str) -> list[str]:
    """The user's lines as Save compiles them: spaces/tabs stripped before the first line only."""
    return script.lstrip(' \t').split('\n')


def save_line_objs(script: str, flags: KeyFlags) -> list[ds_line]:
    """The compiler lines of Save: the flag lines as line 0, then the script counted from 1.

    The compiler numbers the lines it makes itself 0 too, so every line number it reports,
    also one inside a message (B161), is a line of the user's script.
    """
    flag_lines = [ds_line(line, 0, orig_content='') for line in make_final_script(flags, [])]
    return [*flag_lines, *make_list_of_ds_line_obj_from_str_listing(_script_lines(script))]


def compile_save_listing(script: str, flags: KeyFlags, import_dict: ImportDict) -> compile_result:
    """Compile one script exactly as Save does; a compiler exception comes back as a failed result (B63)."""
    line_objs = save_line_objs(script, flags)
    fresh_imports = copy.deepcopy(dict(import_dict))
    return dsvm_make_bytecode.make_dsb_no_exception(line_objs, import_name_to_line_obj_dict=fresh_imports)


def _error_location(result: compile_result, listing: Sequence[str]) -> str | None:
    if (result.error_comment or '').startswith(WHOLE_PROGRAM_ERRORS):
        return None
    lnum = result.error_line_number_starting_from_1
    if lnum < 0:
        source = result.error_source_fn or USER_HEADER_SOURCE_TAG_NO_SPACE
        return f'{source} line {-lnum}'
    if 0 < lnum <= len(listing):
        return f'Line {lnum}'
    return None


def _error_text(result: compile_result, listing: Sequence[str], *, on_release: bool) -> str:
    """The dialog text of a failed compile: where it failed, then the compiler message (B21)."""
    location = _error_location(result, listing)
    message = result.error_comment or COMPILE_FAILED_MESSAGE
    if location is None:
        return f'Release script:\n{message}' if on_release else message
    lnum = result.error_line_number_starting_from_1
    line_text = listing[lnum - 1].strip() if lnum > 0 else ''
    head = f'{location}{RELEASE_TAG if on_release else ""}'
    return f'{head}: {line_text}\n{message}' if line_text else f'{head}\n{message}'


def describe_error(result: compile_result, script: str, *, on_release: bool = False) -> str:
    """The text Save shows for a failed ``compile_save_listing(script, ...)``: where it failed, then the message."""
    return _error_text(result, _script_lines(script), on_release=on_release)


def _compile_or_error(script: str, flags: KeyFlags, import_dict: ImportDict, *, on_release: bool) -> bytes:
    result = compile_save_listing(script, flags, import_dict)
    if result.is_success is False:
        raise CompileError(_error_text(result, _script_lines(script), on_release=on_release))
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
    if import_dict is None:
        import_dict = build_import_dict(setting)
    press = _compile_or_error(this_key.script, this_key, import_dict, on_release=False)
    this_key.binary_array = press
    if is_blank_script(this_key.script_on_release):
        this_key.binary_array_on_release = None
    else:
        release = _compile_or_error(this_key.script_on_release, this_key, import_dict, on_release=True)
        this_key.binary_array_on_release = release
    return press


def _compile_or_raise(
    this_profile: dp_profile, this_key: dp_key, setting: dp_global_settings, imports: Callable[[], ImportDict]
) -> None:
    try:
        compile_key(this_key, setting, imports())
    except Exception as e:
        raise CompileError(f'ERROR on Profile [{this_profile.name}] Key [{this_key.name}]:\n-------\n{e}') from e


def _is_too_large(press: bytes, release: bytes | None) -> bool:
    """B38 (fixed): the Pro firmware refuses a file of ``MAX_BIN_SIZE`` bytes, although the compiler accepts it."""
    return len(press) >= MAX_BIN_SIZE or (release is not None and len(release) >= MAX_BIN_SIZE)


def _is_too_large_for_dp20(this_key: dp_key, slot: int) -> bool:
    """B121 (fixed): the key is written to a duckyPad 2020 and one of its files is larger than that firmware reads."""
    if get_appropriate_key_index(slot + 1, DP_MODEL_OG_DUCKYPAD) is None:
        return False
    return any(
        len(data or b'') > MAX_DSB_SIZE_DP20 for data in (this_key.binary_array, this_key.binary_array_on_release)
    )


def size_error(this_key: dp_key, slot: int, device_type: int | None) -> str | None:
    """Why the compiled key in key-list ``slot`` is too large for a ``device_type`` target, or None (B38, B121)."""
    if device_type == DP_MODEL_OG_DUCKYPAD and _is_too_large_for_dp20(this_key, slot):
        return f'A duckyPad 2020 runs compiled scripts of at most {MAX_DSB_SIZE_DP20} bytes.'
    if _is_too_large(this_key.binary_array or b'', this_key.binary_array_on_release):
        return f'The firmware runs compiled scripts of less than {MAX_BIN_SIZE} bytes.'
    return None


def _check_size(this_profile: dp_profile, slot: int, this_key: dp_key, device_type: int | None) -> None:
    text = f'Script size too large!\n\nProfile: {this_profile.name}\nKey: {this_key.name}'
    if device_type == DP_MODEL_OG_DUCKYPAD and _is_too_large_for_dp20(this_key, slot):
        limit = f'A duckyPad 2020 runs compiled scripts of at most {MAX_DSB_SIZE_DP20} bytes.'
        raise ScriptTooLargeError(f'{text}\n\n{limit}')
    if _is_too_large(this_key.binary_array or b'', this_key.binary_array_on_release):
        raise ScriptTooLargeError(text)


def compile_all_scripts(
    profiles: Sequence[dp_profile],
    setting: dp_global_settings,
    after_key: Callable[[], object] | None = None,
    *,
    device_type: int | None = None,
) -> None:
    """Compile every key of every profile, stopping at the first failure.

    Raises ``CompileError`` (or ``ScriptTooLargeError``) carrying the dialog text.
    The user header and stdlib are preprocessed once, when the first key compiles;
    every compile still gets its own deep copy (B2). ``after_key`` runs after each
    compiled key (step 8.2: Save pumps Tk there); its exceptions propagate unchanged.
    ``device_type`` is the target model: a duckyPad 2020 reads less of a file than a Pro (B121).
    """
    imports = cache(partial(build_import_dict, setting))
    for this_profile in profiles:
        for slot, this_key in enumerate(this_profile.keylist):
            if this_key is None:
                continue
            _compile_or_raise(this_profile, this_key, setting, imports)
            _check_size(this_profile, slot, this_key, device_type)
            if after_key is not None:
                after_key()
