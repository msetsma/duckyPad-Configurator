"""Preprocessor edge cases that a single corpus script cannot express.

The corpus (`test_compiler_corpus.py`) compiles one key script against the fixed
fixture header. These tests vary the user header itself, which is preprocessed
once by `compile_service.build_import_dict` for every key (B53, fixed):

- a header that fails preprocessing must not stop the stdlib from being
  preprocessed, so `USE_STDLIB` scripts still compile;
- a header whose error comes back from the preprocessor as a tuple
  (`Empty name`, `IF` without `END_IF`) must not raise out of the import build.
"""

import pytest
from compiler.compiler_harness import DEFAULT_STDLIB_LINES, build_import_dict, check_syntax_compile, save_compile_one

from dsvm_common import ds_line
from shared import stdlib_source_tag_NO_SPACE, user_header_source_tag_NO_SPACE


BROKEN_HEADERS: tuple[tuple[str, ...], ...] = (('IF 1',), ('VAR = 5',))
STDLIB_SCRIPT = 'USE_STDLIB\nVAR m = MAX(1, 2)\nSTRING $m\n'


@pytest.mark.parametrize('header', BROKEN_HEADERS)
def test_broken_header_keeps_both_imports(header: tuple[str, ...]) -> None:
    # The header failure keeps its raw lines; the stdlib after it is still preprocessed.
    import_dict = build_import_dict(header, DEFAULT_STDLIB_LINES)
    assert set(import_dict) == {user_header_source_tag_NO_SPACE, stdlib_source_tag_NO_SPACE}
    header_lines = import_dict[user_header_source_tag_NO_SPACE]
    assert all(isinstance(line, ds_line) for line in header_lines)
    assert [line.content for line in header_lines if isinstance(line, ds_line)] == list(header)


@pytest.mark.parametrize('header', BROKEN_HEADERS)
def test_broken_header_does_not_break_stdlib_scripts(header: tuple[str, ...]) -> None:
    # B53 (fixed): a USE_STDLIB script compiles although the header is broken.
    assert check_syntax_compile(STDLIB_SCRIPT, header).is_success is True
    assert save_compile_one(STDLIB_SCRIPT, header)['is_success'] is True
