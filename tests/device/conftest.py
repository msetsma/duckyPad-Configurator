"""Fixtures for the USB HID layer tests: a fake hidapi bus patched into ``hid``."""

from collections.abc import Callable

import hid
import pytest

from device.fake_hid import FakeHidBus
from dpconfig.adapters.progress_report import ui_print


@pytest.fixture
def hid_bus(monkeypatch: pytest.MonkeyPatch) -> FakeHidBus:
    """Replace hid.enumerate and hid.device for every src module (they all call through ``hid``)."""
    bus = FakeHidBus()
    monkeypatch.setattr(hid, 'enumerate', bus.enumerate)
    monkeypatch.setattr(hid, 'device', bus.device)
    return bus


class UiRecorder:
    """Stands in for the Tk root and StringVar that ``progress_report.ui_print`` drives.

    ``progress`` is the callback the device code gets; like the GUI's
    ``show_device_progress`` it goes through ``progress_report.ui_print`` with this
    recorder as both root and StringVar.
    """

    def __init__(self) -> None:
        self.messages: list[str] = []
        self.updates = 0

    def set(self, text: str) -> None:
        self.messages.append(text)

    def update(self) -> None:
        self.updates += 1

    def progress(self, text: str) -> None:
        ui_print(text, self, self)


@pytest.fixture
def ui() -> UiRecorder:
    return UiRecorder()


@pytest.fixture
def platform(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Set sys.platform for code that branches on it at call time."""

    def _set(name: str) -> None:
        monkeypatch.setattr('sys.platform', name)

    return _set
