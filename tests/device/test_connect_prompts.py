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


def test_mac_text_is_unchanged() -> None:
    assert connect_prompts.scan_failed_text('darwin') == (
        'duckyPad detected, but I need additional permissions!\n\n'
        'Click Yes for instructions\n\n'
        'Click No to select a folder manually.'
    )


def test_linux_text_is_unchanged() -> None:
    assert connect_prompts.scan_failed_text('linux') == (
        'duckyPad detected, but please run me in sudo!\n\nClick OK to select a folder manually.'
    )


def test_windows_text_offers_a_local_folder() -> None:
    assert connect_prompts.scan_failed_text('win32') == (
        "duckyPad detected, but I couldn't talk to it!\n\n"
        '* Close other apps using duckyPad\n\n'
        '* Unplug and replug it\n\n'
        '* Try another USB port\n\n'
        'Click OK to select a folder manually.'
    )


def test_other_platforms_share_the_windows_text() -> None:
    assert connect_prompts.scan_failed_text('freebsd14') == connect_prompts.scan_failed_text('win32')


@pytest.mark.parametrize(('platform', 'expected'), [('darwin', True), ('linux', False), ('win32', False)])
def test_only_mac_asks_yes_no(platform: str, expected: bool) -> None:
    assert connect_prompts.scan_failed_asks_yes_no(platform) is expected
