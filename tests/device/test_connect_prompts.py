"""Dialog text Connect shows when the HID scan fails (``scan_duckypads()`` is ``None``).

B17 (fixed in step 2): on Windows a failed scan showed no message and Connect
did nothing. Every platform now gets a message.
"""

import pytest

from dpconfig.service_layer import connect_prompts


@pytest.mark.parametrize('platform', ['darwin', 'linux', 'win32', 'cygwin', 'freebsd14'])
def test_every_platform_gets_a_scan_failed_message(platform: str) -> None:
    text = connect_prompts.scan_failed_text(platform)
    assert text.startswith('duckyPad detected, but ')


def test_mac_text_offers_a_local_folder() -> None:
    assert connect_prompts.scan_failed_text('darwin') == (
        'duckyPad detected, but I need additional permissions!\n\nOr open a local folder.'
    )


def test_linux_text_offers_a_local_folder() -> None:
    assert connect_prompts.scan_failed_text('linux') == (
        'duckyPad detected, but please run me in sudo!\n\nOr open a local folder.'
    )


def test_windows_text_offers_a_local_folder() -> None:
    assert connect_prompts.scan_failed_text('win32') == (
        "duckyPad detected, but I couldn't talk to it!\n\n"
        '* Close other apps using duckyPad\n\n'
        '* Unplug and replug it\n\n'
        '* Try another USB port\n\n'
        'Or open a local folder.'
    )


def test_other_platforms_share_the_windows_text() -> None:
    assert connect_prompts.scan_failed_text('freebsd14') == connect_prompts.scan_failed_text('win32')


@pytest.mark.parametrize(('platform', 'expected'), [('darwin', True), ('linux', False), ('win32', False)])
def test_only_mac_asks_yes_no(platform: str, expected: bool) -> None:
    assert connect_prompts.scan_failed_asks_yes_no(platform) is expected


def test_not_found_text_offers_a_local_folder() -> None:
    assert connect_prompts.NOT_FOUND_TEXT == (
        'duckyPad not found!\n\n* Use Upper USB Port\n\n* Ensure not in Bluetooth Mode\n\n'
        '* Try Another Cable\n\n* Try an USB Hub\n\nOr open a local folder.'
    )


def test_a_scan_that_finds_a_duckypad_has_no_hint() -> None:
    found = [{'dp_model': 2, 'serial': 'P1', 'hid_path': b'p1', 'fw_version': '3.0.0'}]
    assert connect_prompts.scan_hint(found, connect_prompts.UDEV_RULE_HINT) is None


@pytest.mark.parametrize(
    ('found', 'open_failed_hint', 'question'),
    [
        ([], None, connect_prompts.NOT_FOUND_TEXT),
        (None, None, connect_prompts.scan_failed_text('win32')),
        (None, connect_prompts.UDEV_RULE_HINT, connect_prompts.open_failed_text(connect_prompts.UDEV_RULE_HINT)),
    ],
    ids=['not_found', 'not_opened', 'not_opened_with_hint'],
)
def test_a_hint_is_its_question_without_the_folder_offer(
    found: list[dict[str, object]] | None, open_failed_hint: str | None, question: str
) -> None:
    """The empty state shows what the question said, less "Or open a local folder." (F18 R8)."""
    hint = connect_prompts.scan_hint(found, open_failed_hint)
    assert hint is not None
    assert f'{hint.title}\n\n{hint.text}\n\nOr open a local folder.' == question
