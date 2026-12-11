"""F19: every script the app's action builder writes compiles with the pinned compiler.

``app/src/builder/samples.json`` pairs each builder action with the script it writes; the app's
``builder/actions.test.ts`` checks the pairing, and this test runs each script through the live check
and Save's compile, so a form that writes a line the compiler rejects fails here.
"""

import json
from pathlib import Path

import pytest
from compiler.compiler_harness import check_syntax_compile, save_compile_one


SAMPLES = Path(__file__).resolve().parents[2] / 'app' / 'src' / 'builder' / 'samples.json'
SCRIPTS = [sample['script'] for sample in json.loads(SAMPLES.read_text(encoding='utf-8'))]


def test_the_samples_cover_every_action_kind() -> None:
    kinds = {sample['action']['kind'] for sample in json.loads(SAMPLES.read_text(encoding='utf-8'))}
    assert kinds == {'shortcut', 'text', 'media', 'mouse', 'delay', 'profile', 'oled'}


@pytest.mark.parametrize('script', SCRIPTS)
def test_a_builder_script_passes_the_live_check(script: str) -> None:
    result = check_syntax_compile(script, [])
    assert result.is_success, result.error_comment


@pytest.mark.parametrize('script', SCRIPTS)
def test_a_builder_script_compiles_on_save(script: str) -> None:
    outcome = save_compile_one(script + '\n', [])
    assert outcome['is_success'] is True, outcome
