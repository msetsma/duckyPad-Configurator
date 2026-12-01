"""Connect's firmware gate and the firmware update label, run as the GUI's own code.

Step 7.3 moved the window and the verdict to ``fw_window``. The dialogs, the
routing to the update pages and the label stay in ``duckypad_config.py``;
these tests pin them to the text and behaviour at ``3ed70df``.
"""

from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from gui_glue_extract import load_firmware_module, set_globals

from hid_common import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


DP20_PAGE = 'https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html'
PRO_PAGE = 'https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html'


@dataclass  # gate: mutable: a recording test fake; tests flip fw_status between calls
class FakeFirmwareGui:
    """Records dialogs, opened pages, the app-update click and the label's options and bindings."""

    answer: bool = True
    fw_status: int = 0
    asked: list[tuple[str, str]] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    app_update_clicks: int = 0
    label_config: dict[str, object] = field(default_factory=dict)
    bindings: dict[str, object] = field(default_factory=dict)

    def askokcancel(self, title: str, message: str) -> bool:
        self.asked.append((title, message))
        return self.answer

    def open_url(self, url: str) -> None:
        self.opened.append(url)

    def app_update_click(self, event: object) -> None:
        assert event is None
        self.app_update_clicks += 1

    def config(self, **options: object) -> None:
        self.label_config.update(options)

    def bind(self, sequence: str, handler: object) -> None:
        self.bindings[sequence] = handler

    def unbind(self, sequence: str) -> None:
        self.bindings.pop(sequence, None)


def _load(tmp_path: Path, gui: FakeFirmwareGui) -> ModuleType:
    glue = load_firmware_module(tmp_path)
    set_globals(
        glue,
        messagebox=gui,
        open_url_safe=gui.open_url,
        app_update_click=gui.app_update_click,
        check_update=SimpleNamespace(get_firmware_update_status=lambda info: gui.fw_status),
        dp_fw_update_label=gui,
        default_button_color='DEFAULT',
    )
    return glue


def _info(model: int, version: str) -> dict[str, object]:
    return {'dp_model': model, 'fw_version': version, 'serial': 'S'}


@pytest.mark.parametrize(('model', 'page'), [(DP_MODEL_OG_DUCKYPAD, DP20_PAGE), (DP_MODEL_DUCKYPAD_PRO, PRO_PAGE)])
def test_too_old_asks_then_opens_the_firmware_page(tmp_path: Path, model: int, page: str) -> None:
    gui = FakeFirmwareGui()
    glue = _load(tmp_path, gui)
    assert glue.is_dp_fw_valid(_info(model, '2.9.9')) == 1
    assert gui.asked == [
        (
            'Info',
            'duckyPad firmware too old!\n\nCurrent: 2.9.9\nSupported: Between 3.0.0 and 3.10.0.\n\nSee how to update it?',
        )
    ]
    assert gui.opened == [page]
    assert gui.app_update_clicks == 0


def test_too_new_asks_then_opens_the_app_update_page(tmp_path: Path) -> None:
    gui = FakeFirmwareGui()
    glue = _load(tmp_path, gui)
    assert glue.is_dp_fw_valid(_info(DP_MODEL_DUCKYPAD_PRO, '3.11.0')) == 2
    assert gui.asked == [
        (
            'Info',
            'duckyPad firmware too new!\n\nCurrent: 3.11.0\nSupported: Between 3.0.0 and 3.10.0.\n\nSee how to update this app?',
        )
    ]
    assert gui.app_update_clicks == 1
    assert gui.opened == []


@pytest.mark.parametrize('version', ['2.0.0', '4.0.0'])
def test_cancel_opens_nothing(tmp_path: Path, version: str) -> None:
    gui = FakeFirmwareGui(answer=False)
    glue = _load(tmp_path, gui)
    assert glue.dpp_is_fw_compatible(_info(DP_MODEL_OG_DUCKYPAD, version)) is False
    assert len(gui.asked) == 1
    assert gui.opened == []
    assert gui.app_update_clicks == 0


def test_supported_firmware_passes_without_a_dialog(tmp_path: Path) -> None:
    """The window edges live in ``fw_window`` (tests/ui); the glue only branches on OK.

    ``dpp_is_fw_compatible`` also refreshes the firmware update label.
    """
    gui = FakeFirmwareGui()
    glue = _load(tmp_path, gui)
    assert glue.is_dp_fw_valid(_info(DP_MODEL_DUCKYPAD_PRO, '3.9.0')) == 0
    assert gui.label_config == {}
    assert glue.dpp_is_fw_compatible(_info(DP_MODEL_DUCKYPAD_PRO, '3.9.0')) is True
    assert gui.label_config['text'] == 'Firmware (3.9.0): Up to date'
    assert gui.asked == []


def test_unknown_model_is_unknown_without_a_dialog_or_version_parse(tmp_path: Path) -> None:
    gui = FakeFirmwareGui()
    glue = _load(tmp_path, gui)
    assert glue.is_dp_fw_valid(_info(99, 'not a version')) == 3
    assert glue.dpp_is_fw_compatible(_info(99, 'not a version')) is False
    assert gui.asked == []
    glue.fw_update_click(None, _info(99, '3.0.0'))
    assert gui.opened == []


def test_label_up_to_date(tmp_path: Path) -> None:
    gui = FakeFirmwareGui(fw_status=0)
    glue = _load(tmp_path, gui)
    assert glue.print_fw_update_label(_info(DP_MODEL_DUCKYPAD_PRO, '3.2.0')) == '3.2.0'
    assert gui.label_config == {'text': 'Firmware (3.2.0): Up to date', 'fg': 'black', 'bg': 'DEFAULT'}
    assert gui.bindings == {}


def test_label_update_available_is_clickable(tmp_path: Path) -> None:
    gui = FakeFirmwareGui(fw_status=1)
    glue = _load(tmp_path, gui)
    glue.print_fw_update_label(_info(DP_MODEL_OG_DUCKYPAD, '3.2.0'))
    assert gui.label_config == {
        'text': 'Firmware (3.2.0): Update available! Click me!',
        'fg': 'black',
        'bg': 'orange',
        'cursor': 'hand2',
    }
    handler = gui.bindings['<Button-1>']
    assert callable(handler)
    handler(object())
    assert gui.opened == [DP20_PAGE]


def test_label_unknown_unbinds_and_keeps_the_cursor(tmp_path: Path) -> None:
    """Going back from "update available" unbinds the click but never resets the hand cursor (as before)."""
    gui = FakeFirmwareGui(fw_status=1)
    glue = _load(tmp_path, gui)
    glue.print_fw_update_label(_info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    gui.fw_status = 2
    glue.print_fw_update_label(_info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    assert gui.label_config == {'text': 'Firmware: Unknown', 'fg': 'black', 'bg': 'DEFAULT', 'cursor': 'hand2'}
    assert gui.bindings == {}
