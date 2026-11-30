"""Compiler purity (refactor step 3).

The compile state lives in each call (no module globals, B28), the compiler
copies the import dict it is given (B2 moved into the compiler), and a compile
writes nothing to stdout unless asked (`should_print`, B46). Bytecode output is
locked by the corpus goldens; these tests cover what the goldens cannot see.
"""

import copy

import pytest
from compiler.compiler_goldens import COMPILER_FIXTURES
from compiler.compiler_harness import build_import_dict, read_header_lines

import dsvm_make_bytecode
from dsvm_common import ds_line, make_list_of_ds_line_obj_from_str_listing


HEADER_LINES = read_header_lines(COMPILER_FIXTURES / 'user_header.txt')
OK_SCRIPT = 'VAR x = 1\nIF x == 1\n    STRING one\nEND_IF\nWHILE x < 3\n    x = x + 1\nEND_WHILE\n'
BAD_SCRIPT = 'STRING a\nnope = 1\n'


def _lines(script: str) -> list[object]:
    return make_list_of_ds_line_obj_from_str_listing(script.split('\n'))


def _fields(line: object) -> tuple[object, ...]:
    assert isinstance(line, ds_line)
    return (line.content, line.orig_lnum_sf1, line.indent_level)


def _snapshot(import_dict: dict[str, list[object]]) -> dict[str, list[tuple[object, ...]]]:
    return {key: [_fields(line) for line in lines] for key, lines in import_dict.items()}


def test_module_keeps_no_compile_state() -> None:
    assert not hasattr(dsvm_make_bytecode, 'global_context_dict')
    assert not hasattr(dsvm_make_bytecode, 'print_asm')


@pytest.mark.parametrize('script', [OK_SCRIPT, BAD_SCRIPT])
def test_compile_writes_nothing_to_stdout(script: str, capsys: pytest.CaptureFixture[str]) -> None:
    dsvm_make_bytecode.make_dsb_no_exception(
        _lines(script), import_name_to_line_obj_dict=build_import_dict(HEADER_LINES)
    )
    captured = capsys.readouterr()
    assert captured.out == ''


def test_compile_leaves_the_import_dict_unchanged() -> None:
    import_dict = build_import_dict(HEADER_LINES)
    before = _snapshot(import_dict)
    script = 'USE_UH\nUSE_STDLIB\nSTRING hi\n'
    first = dsvm_make_bytecode.make_dsb_with_exception(_lines(script), import_name_to_line_obj_dict=import_dict)
    assert _snapshot(import_dict) == before
    second = dsvm_make_bytecode.make_dsb_with_exception(_lines(script), import_name_to_line_obj_dict=import_dict)
    assert second.bin_array == first.bin_array


def test_same_dict_twice_equals_fresh_copies() -> None:
    import_dict = build_import_dict(HEADER_LINES)
    shared = [
        dsvm_make_bytecode.make_dsb_no_exception(_lines(OK_SCRIPT), import_name_to_line_obj_dict=import_dict)
        for _ in range(2)
    ]
    fresh = dsvm_make_bytecode.make_dsb_no_exception(
        _lines(OK_SCRIPT), import_name_to_line_obj_dict=copy.deepcopy(import_dict)
    )
    assert [r.bin_array for r in shared] == [fresh.bin_array, fresh.bin_array]
