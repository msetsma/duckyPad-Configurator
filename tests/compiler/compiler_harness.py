"""Drive the duckyScript compiler exactly the way the GUI does, without Tk.

`duckypad_config.py` builds its whole UI at import time, so the tests cannot
call its functions. Its Save path now lives in `compile_service`, which these
helpers call directly; the others copy the GUI's compiler call sequences line
for line (as of commit e8d5d58):

- `check_syntax_compile` runs `syntax_check.check_listing`, which `check_syntax`
  calls: raw `script.split('\\n')`, a fresh import dict, `make_dsb_no_exception`.
- `save_compile_one` / `save_compile_key` compile `compile_service.save_listing`
  (`script.lstrip(' \\t').split('\\n')`, `make_final_script`) with the raising
  `make_dsb_with_exception`, so the goldens keep the compiler's raw outcome
  (exception type and text). Save itself calls `make_dsb_no_exception` through
  `compile_service.compile_save_listing` and builds its dialog text from the
  result (B21, B63 fixed; tests/profile/test_save_compile_errors.py);
  `save_compile_key` builds ONE import dict for the
  on-press and on-release compiles, like `compile_service.compile_key`; each compile
  deep-copies it (B2, fixed).
- `header_editor_compile` mirrors `ui_header_editor.HeaderEditor.check` (step 7.8; was
  `check_user_header_syntax` in `duckypad_config.py`).

The import dict comes from `compile_service.build_import_dict`
(`{'USE_UH': header lines, 'USE_STDLIB': stdlib lines}`, preprocessed). Tests use the
built-in fallback stdlib (`ds_stdlib.default_stdlib_code`) so results do not
depend on a downloaded copy.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import compile_service
import ds_stdlib
import dsvm_make_bytecode
import syntax_check
from dsvm_common import compile_result, make_list_of_ds_line_obj_from_str_listing
from duck_objs import dp_global_settings
from script_text import is_blank_script
from shared import user_header_source_tag_NO_SPACE


__all__ = [
    'DEFAULT_STDLIB_LINES',
    'KeyFlags',
    'build_import_dict',
    'check_syntax_compile',
    'describe_exception',
    'describe_result',
    'header_editor_compile',
    'read_header_lines',
    'read_script_text',
    'save_compile_key',
    'save_compile_one',
]

DEFAULT_STDLIB_LINES: tuple[str, ...] = tuple(ds_stdlib.default_stdlib_code.splitlines())
# Marker the goldens keep for a Save compile that failed without raising. It was
# the whole Save dialog text before B21; Save now names the line and message.
SAVE_ERROR_MESSAGE = 'Compile failed'
_OBJECT_ADDRESS = re.compile(r' at 0x[0-9A-Fa-f]+')
# Messages that embed an AST node: Python < 3.14 prints '<ast.IfExp object at 0x..>',
# 3.14 prints 'IfExp(test=...)'. Keep only the node class so goldens are version-independent.
_AST_NODE_MESSAGE = re.compile(r'^(Unknown AST Node|Unsupported leaf node): (?:<ast\.)?(\w+).*$', re.DOTALL)

COMPILER_ERRORS = (
    ValueError,
    NameError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    RecursionError,
    OverflowError,
    ZeroDivisionError,
)

JsonValue = str | int | bool | None | list['JsonValue'] | dict[str, 'JsonValue']
JsonDict = dict[str, JsonValue]


@dataclass(frozen=True)
class KeyFlags:
    """The two per-key flags `make_final_script` reads (config.txt `ab`/`dr`)."""

    allow_abort: bool = False
    dont_repeat: bool = False


NO_FLAGS = KeyFlags()


def read_script_text(path: Path) -> str:
    """Read a key script the way `duck_objs.get_script` does (UTF-8, universal newlines)."""
    raw = path.read_bytes().decode('utf-8')
    return raw.replace('\r\n', '\n').replace('\r', '\n')


def read_header_lines(path: Path) -> list[str]:
    """Read `user_header.txt` the way `load_user_header` does (one entry per file line)."""
    lines = read_script_text(path).split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    return lines


def build_import_dict(
    header_lines: Sequence[str], stdlib_lines: Sequence[str] = DEFAULT_STDLIB_LINES
) -> dict[str, list[object]]:
    """Build the preprocessed import dict with the service both GUI call sites use."""
    setting = dp_global_settings(user_header_line_list=list(header_lines), stdlib_line_list=list(stdlib_lines))
    return dict(compile_service.build_import_dict(setting))


def check_syntax_compile(
    script: str, header_lines: Sequence[str], stdlib_lines: Sequence[str] = DEFAULT_STDLIB_LINES
) -> compile_result:
    """Compile one script like the live syntax check (`check_syntax`)."""
    return syntax_check.check_listing(script.split('\n'), build_import_dict(header_lines, stdlib_lines))


def _save_compile_with_dict(script: str, flags: KeyFlags, import_dict: Mapping[str, list[object]]) -> JsonDict:
    line_objs = make_list_of_ds_line_obj_from_str_listing(compile_service.save_listing(script, flags))
    try:
        # The compiler deep-copies the import dict itself (B2, fixed).
        result = dsvm_make_bytecode.make_dsb_with_exception(line_objs, import_name_to_line_obj_dict=dict(import_dict))
    except COMPILER_ERRORS as exc:  # the raw compiler outcome; Save turns it into a failed result (B63)
        return describe_exception(exc)
    described = describe_result(result)
    if not result.is_success:
        described['gui_message'] = SAVE_ERROR_MESSAGE
        return described
    # The goldens record the raw compiler call; Save's own entry point must give the same bytecode.
    production = compile_service.compile_save_listing(script, flags, import_dict)
    assert production.is_success, production.error_comment
    assert production.bin_array == result.bin_array
    return described


def save_compile_one(
    script: str,
    header_lines: Sequence[str],
    flags: KeyFlags = NO_FLAGS,
    stdlib_lines: Sequence[str] = DEFAULT_STDLIB_LINES,
) -> JsonDict:
    """Compile one on-press script like `compile_all_scripts` (fresh import dict)."""
    import_dict = build_import_dict(header_lines, stdlib_lines)
    return _save_compile_with_dict(script, flags, import_dict)


def save_compile_key(press: str, release: str, header_lines: Sequence[str], flags: KeyFlags = NO_FLAGS) -> JsonDict:
    """Compile a key's press and release scripts from one import dict, copied per compile (B2)."""
    import_dict = build_import_dict(header_lines)
    press_outcome = _save_compile_with_dict(press, flags, import_dict)
    outcome: JsonDict = {'press': press_outcome, 'release': None}
    if press_outcome.get('is_success') is not True:
        return outcome
    # B48: a whitespace/newline-only release script is not compiled.
    if not is_blank_script(release):
        outcome['release'] = _save_compile_with_dict(release, flags, import_dict)
    return outcome


def header_editor_compile(header_lines: Sequence[str]) -> compile_result:
    """Compile the user header like `check_user_header_syntax` (no imports, keep functions)."""
    line_objs = make_list_of_ds_line_obj_from_str_listing(list(header_lines), source_fn=user_header_source_tag_NO_SPACE)
    return dsvm_make_bytecode.make_dsb_no_exception(line_objs, remove_unused_func=False)


def _normalize(text: str) -> str:
    text = _AST_NODE_MESSAGE.sub(r'\1: <ast.\2>', text)
    return _OBJECT_ADDRESS.sub(' at 0x?', text)


def _json_text(value: object) -> str | None:
    if value is None:
        return None
    return _normalize(value if isinstance(value, str) else repr(value))


def describe_result(result: compile_result) -> JsonDict:
    """Turn a `compile_result` into deterministic JSON-ready data."""
    if result.is_success:
        return {'is_success': True, 'dsb_size': len(result.bin_array), 'dsb_hex': bytes(result.bin_array).hex()}
    line = result.error_line_number_starting_from_1
    return {
        'is_success': False,
        'error_comment': _json_text(result.error_comment),
        'error_line': line if isinstance(line, int) or line is None else repr(line),
        'error_line_str': _json_text(result.error_line_str),
    }


def describe_exception(exc: BaseException) -> JsonDict:
    """Describe an exception the GUI would show as `str(e)`."""
    return {'exception': type(exc).__name__, 'message': _normalize(str(exc))}
