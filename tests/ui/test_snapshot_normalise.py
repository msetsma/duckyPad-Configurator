"""The snapshots hide names Tk makes up, never a real difference (B75, B95). No Tk needed."""

import pytest
from snapshot_normalise import CALLBACK, command_text, number_variables


def _options(*names: str) -> str:
    return '\n'.join(f'.!w{index} {{"options": {{"variable": "{name}"}}}}' for index, name in enumerate(names))


def test_a_python_callback_is_recorded_without_its_id_and_name() -> None:
    assert command_text('2280123456save_click') == command_text('1402<lambda>') == command_text('77') == CALLBACK


@pytest.mark.parametrize('value', ['', 'destroy .', '::tk::ButtonDown .b'])
def test_an_unset_command_and_a_plain_tcl_command_stay_visible(value: str) -> None:
    assert command_text(value) == value


def test_variables_made_in_another_order_give_the_same_text() -> None:
    assert number_variables(_options('PY_VAR1', 'PY_VAR0')) == number_variables(_options('PY_VAR12', 'PY_VAR34'))


def test_widgets_that_share_a_variable_stay_linked() -> None:
    linked = number_variables(_options('PY_VAR7', 'PY_VAR3', 'PY_VAR7'))
    assert linked == _options('<var 0>', '<var 1>', '<var 0>')
    assert linked != number_variables(_options('PY_VAR7', 'PY_VAR3', 'PY_VAR4'))


def test_text_and_list_variables_share_the_numbering() -> None:
    text = '{"textvariable": "PY_VAR5"} {"listvariable": "PY_VAR2"} {"variable": "PY_VAR5"}'
    expected = '{"textvariable": "<var 0>"} {"listvariable": "<var 1>"} {"variable": "<var 0>"}'
    assert number_variables(text) == expected


def test_a_name_the_app_chose_and_other_text_stay_visible() -> None:
    text = '{"text": "PY_VAR1", "variable": "script_tab"}'
    assert number_variables(text) == text
