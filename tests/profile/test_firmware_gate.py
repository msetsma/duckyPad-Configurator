"""Connect's firmware gate and the firmware update label (``fw_gate``).

Step 7.3 moved the window and the verdict to ``fw_window``. Step 7.7 moved the
dialogs, the routing to the update pages and the label from
the original GUI script to ``fw_gate`` over ``ui_ports.FwGatePorts``;
these tests pin them to the text and behaviour at ``3ed70df``.
"""

from dataclasses import dataclass, field

import pytest

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.service_layer import fw_gate
from dpconfig.service_layer.ui_ports import FwGatePorts
from dpconfig.service_layer.update_label import UpdateLabel


DP20_PAGE = 'https://dekunukem.github.io/duckyPad/firmware_updates_and_version_history.html'
PRO_PAGE = 'https://dekunukem.github.io/duckyPad-Pro/doc/fw_update.html'


@dataclass  # gate: mutable: a recording test fake; tests flip fw_status between calls
class FakeFirmwareGui:
    """Records dialogs, opened pages, the app-update click and what the label showed."""

    answer: bool = True
    fw_status: int = 0
    asked: list[tuple[str, str]] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    app_update_clicks: int = 0
    shown: list[UpdateLabel] = field(default_factory=list)

    def askokcancel(self, title: str | None = None, message: str | None = None, *, buttons: object = None) -> bool:
        self.asked.append((str(title), str(message)))
        return self.answer

    def open_url(self, url: str) -> None:
        self.opened.append(url)

    def app_update_click(self) -> None:
        self.app_update_clicks += 1

    def show(self, style: UpdateLabel) -> None:
        self.shown.append(style)


def _ports(gui: FakeFirmwareGui) -> FwGatePorts:
    return FwGatePorts(
        dialogs=gui,
        label=gui,
        open_url=gui.open_url,
        app_update_click=gui.app_update_click,
        fw_status=lambda info: gui.fw_status,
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
    """The window edges live in ``fw_window``; the glue only branches on OK.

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
    assert gui.shown == [UpdateLabel('Firmware (3.2.0): Up to date', clickable=False)]


def test_label_update_available_is_clickable() -> None:
    gui = FakeFirmwareGui(fw_status=1)
    ports = _ports(gui)
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_OG_DUCKYPAD, '3.2.0'))
    text = 'Firmware (3.2.0): Update available! Click me!'
    assert gui.shown == [UpdateLabel(text, clickable=True)]


def test_label_unknown_is_not_clickable() -> None:
    """B98: a label for an unknown firmware takes no click."""
    gui = FakeFirmwareGui(fw_status=1)
    ports = _ports(gui)
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    gui.fw_status = 2
    fw_gate.print_fw_update_label(ports, _info(DP_MODEL_DUCKYPAD_PRO, '3.2.0'))
    assert gui.shown[-1] == UpdateLabel('Firmware: Unknown', clickable=False)


def _fork_info(model: int, version: str, fork_api: int) -> dict[str, object]:
    return {**_info(model, version), 'fork_api': fork_api}


@pytest.mark.parametrize('model', [DP_MODEL_OG_DUCKYPAD, DP_MODEL_DUCKYPAD_PRO])
@pytest.mark.parametrize('version', ['1.0.0', '0.0.1', '3.10.101', '255.255.255'])
def test_a_fork_build_passes_whatever_its_own_version_b187(model: int, version: str) -> None:
    gui = FakeFirmwareGui()
    assert fw_gate.is_dp_fw_valid(_ports(gui), _fork_info(model, version, 1)) == 0
    assert gui.asked == []


def test_a_fork_build_with_a_newer_fork_api_asks_for_an_app_update() -> None:
    gui = FakeFirmwareGui()
    assert fw_gate.is_dp_fw_valid(_ports(gui), _fork_info(DP_MODEL_DUCKYPAD_PRO, '1.4.0', 2)) == 2
    assert gui.asked == [
        (
            'Info',
            (
                'duckyPad firmware too new!\n\nCurrent: 1.4.0 (fork API 2)\nSupported: fork API up to 1.\n\n'
                'See how to update this app?'
            ),
        )
    ]
    assert gui.app_update_clicks == 1


def test_stock_firmware_with_fork_api_zero_keeps_the_window() -> None:
    gui = FakeFirmwareGui(answer=False)
    assert fw_gate.is_dp_fw_valid(_ports(gui), _fork_info(DP_MODEL_DUCKYPAD_PRO, '3.10.101', 0)) == 2
    assert gui.asked[0][1].startswith('duckyPad firmware too new!\n\nCurrent: 3.10.101\nSupported: Between')
