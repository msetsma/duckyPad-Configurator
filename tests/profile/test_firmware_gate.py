"""Connect's firmware gate and the firmware update label (``fw_gate``).

Step 7.3 moved the window and the verdict to ``fw_window``. Step 7.7 moved the
dialogs, the routing to the update pages and the label from
``duckypad_config.py`` to the Tk-free ``fw_gate`` over ``ui_ports.FwGatePorts``;
these tests pin them to the text and behaviour at ``3ed70df``.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import pytest

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.service_layer import fw_gate
from dpconfig.service_layer.ui_ports import FwGatePorts
from dpconfig.service_layer.update_label import LabelColors, UpdateLabel


DP20_PAGE = 'https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html'
PRO_PAGE = 'https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html'


@dataclass  # gate: mutable: a recording test fake; tests flip fw_status between calls
class FakeFirmwareGui:
    """Records dialogs, opened pages, the app-update click and what the label showed, with its click."""

    answer: bool = True
    fw_status: int = 0
    asked: list[tuple[str, str]] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    app_update_clicks: int = 0
    shown: list[UpdateLabel] = field(default_factory=list)
    clicks: list[Callable[[], object] | None] = field(default_factory=list)

    def askokcancel(self, title: str | None = None, message: str | None = None) -> bool:
        self.asked.append((str(title), str(message)))
        return self.answer

    def open_url(self, url: str) -> None:
        self.opened.append(url)

    def app_update_click(self) -> None:
        self.app_update_clicks += 1

    def show(self, style: UpdateLabel, on_click: Callable[[], object] | None) -> None:
        self.shown.append(style)
        self.clicks.append(on_click)


def _ports(gui: FakeFirmwareGui) -> FwGatePorts:
    return FwGatePorts(
        dialogs=gui,
        label=gui,
        open_url=gui.open_url,
        app_update_click=gui.app_update_click,
        fw_status=lambda info: gui.fw_status,
        label_colors=LabelColors(fg='FG', bg='DEFAULT'),
    )


def _info(model: int, version: str) -> dict[str, object]:
    return {'dp_model': model, 'fw_version': version, 'serial': 'S'}


@pytest.mark.parametrize(('model', 'page'), [(DP_MODEL_OG_DUCKYPAD, DP20_PAGE), (DP_MODEL_DUCKYPAD_PRO, PRO_PAGE)])
def test_too_old_asks_then_opens_the_firmware_page(model: int, page: str) -> None:
    gui = FakeFirmwareGui()
    ports = _ports(gui)
    assert fw_gate.is_dp_fw_valid(ports, _info(model, '2.9.9')) == 1
    assert gui.asked == [
        (
            'Info',
            'duckyPad firmware too old!\n\nCurrent: 2.9.9\nSupported: Between 3.0.0 and 3.10.0.\n\nSee how to update it?',
        )
    ]
    assert gui.opened == [page]
    assert gui.app_update_clicks == 0


def test_too_new_asks_then_opens_the_app_update_page() -> None:
    gui = FakeFirmwareGui()
    ports = _ports(gui)
    assert fw_gate.is_dp_fw_valid(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.11.0')) == 2
    assert gui.asked == [
        (
            'Info',
            'duckyPad firmware too new!\n\nCurrent: 3.11.0\nSupported: Between 3.0.0 and 3.10.0.\n\nSee how to update this app?',
        )
    ]
    assert gui.app_update_clicks == 1
    assert gui.opened == []


@pytest.mark.parametrize('version', ['2.0.0', '4.0.0'])
def test_cancel_opens_nothing(version: str) -> None:
    gui = FakeFirmwareGui(answer=False)
    ports = _ports(gui)
    assert fw_gate.dpp_is_fw_compatible(ports, _info(DP_MODEL_OG_DUCKYPAD, version)) is False
    assert len(gui.asked) == 1
    assert gui.opened == []
    assert gui.app_update_clicks == 0


def test_supported_firmware_passes_without_a_dialog() -> None:
    """The window edges live in ``fw_window`` (tests/ui); the glue only branches on OK.

    ``dpp_is_fw_compatible`` also refreshes the firmware update label.
    """
    gui = FakeFirmwareGui()
    ports = _ports(gui)
    assert fw_gate.is_dp_fw_valid(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.9.0')) == 0
    assert gui.shown == []
    assert fw_gate.dpp_is_fw_compatible(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.9.0')) is True
    assert gui.shown[-1].text == 'Firmware (3.9.0): Up to date'
    assert gui.asked == []


def test_unknown_model_is_unknown_without_a_dialog_or_version_parse() -> None:
    gui = FakeFirmwareGui()
    ports = _ports(gui)
    assert fw_gate.is_dp_fw_valid(ports, _info(99, 'not a version')) == 3
    assert fw_gate.dpp_is_fw_compatible(ports, _info(99, 'not a version')) is False
    assert gui.asked == []
    fw_gate.fw_update_click(ports, _info(99, '3.0.0'))
    assert gui.opened == []


def test_label_up_to_date() -> None:
    gui = FakeFirmwareGui(fw_status=0)
    ports = _ports(gui)
    assert fw_gate.print_fw_update_label(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.2.0')) == '3.2.0'
    assert gui.shown == [UpdateLabel('Firmware (3.2.0): Up to date', 'FG', 'DEFAULT', clickable=False)]
    assert gui.clicks == [None]


def test_label_update_available_is_clickable() -> None:
    gui = FakeFirmwareGui(fw_status=1)
    ports = _ports(gui)
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_OG_DUCKYPAD, '3.2.0'))
    text = 'Firmware (3.2.0): Update available! Click me!'
    assert gui.shown == [UpdateLabel(text, 'black', 'orange', clickable=True)]
    handler = gui.clicks[-1]
    assert handler is not None
    handler()
    assert gui.opened == [DP20_PAGE]


def test_label_unknown_drops_the_click() -> None:
    """B98: the cursor that goes with it is the Tk adapter's, ``test_ui_dashboard.test_update_label_adapter``."""
    gui = FakeFirmwareGui(fw_status=1)
    ports = _ports(gui)
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    gui.fw_status = 2
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    assert gui.shown[-1] == UpdateLabel('Firmware: Unknown', 'FG', 'DEFAULT', clickable=False)
    assert gui.clicks[-1] is None
