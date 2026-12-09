"""Record fakes for F17 ``flash``: a duckyPad whose card is a folder, and adapters that never reach a device.

``FakeFlashPad`` plays the scan, the Pro's drive (a folder under ``tmp_path``), the official listing and
download, the core lock and the pad coming back after the update. Every call is recorded in ``calls``;
the write port's calls (``open_card``, ``copy``, ``eject``, ``reboot``, ``wait``) are what a dry run must
never make.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cli.firmware_files import dfuse_file, pro_image, pro_name
from cli.push_fakes import pad_info
from dpconfig.adapters.firmware_fetch import FirmwareRelease
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import NetworkError
from dpconfig.entrypoints.cli.flash import PART_SUFFIX, FlashAdapters, PadBack, PadSilent, PadStayed, PadWait
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = ['WRITE_CALLS', 'FakeFlashPad', 'network_down', 'official']

WRITE_CALLS = ('open_card', 'copy', 'eject', 'reboot', 'wait')


def official(model: int = DP_MODEL_DUCKYPAD_PRO, version: str = '3.3.6') -> tuple[FirmwareRelease, bytes]:
    """An official release of ``model`` and its bytes, as the listing and the download give them."""
    if model == DP_MODEL_OG_DUCKYPAD:
        data, name = dfuse_file(), f'duckypad_v{version}.dfu'
    else:
        data = pro_image()
        name = pro_name(version, data)
    url = f'https://raw.githubusercontent.com/dekuNukem/fw/master/firmware/{name}'
    return FirmwareRelease(model=model, name=name, version=version, url=url, size=len(data)), data


@dataclass(frozen=True)
class _Lock:
    held_elsewhere: bool
    calls: list[str]

    def try_acquire(self) -> bool:
        self.calls.append('lock')
        return not self.held_elsewhere

    def release(self) -> None:
        self.calls.append('unlock')


@dataclass(frozen=True)
class FakeFlashPad:
    """The pads a scan finds, the card folder, what the listing offers and what comes back after the reboot.

    ``mounted`` says whether the Pro's drive is mounted before any reboot (what a dry run can read);
    ``comes_back`` whether the pad answers after the update, with ``back_version`` (default: the release's);
    ``never_restarts`` a pad that never drops off USB after the restart command. A ``copy_error`` is
    raised after half the file is in ``<name>.part``, as a card that fills up or goes away would leave it.
    """

    tmp_path: Path
    scan_result: Sequence[DeviceInfo] | None = field(default_factory=lambda: [pad_info()])
    release: tuple[FirmwareRelease, bytes] = field(default_factory=official)
    mounted: bool = False
    lock_held_elsewhere: bool = False
    comes_back: bool = True
    never_restarts: bool = False
    back_version: str | None = None
    copy_error: BaseException | None = None
    eject_error: BaseException | None = None
    reboot_error: BaseException | None = None
    download_error: BaseException | None = None
    calls: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.card.mkdir(exist_ok=True)

    @property
    def card(self) -> Path:
        return self.tmp_path / 'card'

    # the reads
    def _scan(self) -> Sequence[DeviceInfo] | None:
        self.calls.append('scan')
        return self.scan_result

    def _find_drive(self, info: DeviceInfo) -> str | None:
        self.calls.append(f'find_drive:{info["serial"]}')
        return str(self.card) if self.mounted else None

    def _card_names(self, card: str) -> Sequence[str]:
        return sorted(path.name for path in Path(card).iterdir() if path.is_file())

    def _free_bytes(self, card: str) -> int:
        del card
        return 10_000_000

    def _newest(self, model: int) -> FirmwareRelease:
        self.calls.append(f'newest:{model}')
        if self.download_error is not None:
            raise self.download_error
        return self.release[0]

    def _download(self, release: FirmwareRelease) -> bytes:
        self.calls.append(f'download:{release.name}')
        return self.release[1]

    def _read_local(self, path: str) -> tuple[str, bytes]:
        self.calls.append('read_local')
        return Path(path).name, Path(path).read_bytes()

    # the write port
    def open_card(self, info: DeviceInfo) -> str | None:
        self.calls.append(f'open_card:{info["serial"]}')
        return str(self.card)

    def copy(self, data: bytes, card: str, name: str) -> None:
        self.calls.append(f'copy:{name}')
        if self.copy_error is not None:
            (Path(card) / (name + PART_SUFFIX)).write_bytes(data[: len(data) // 2])
            raise self.copy_error
        (Path(card) / name).write_bytes(data)

    def eject(self, card: str) -> None:
        del card
        self.calls.append('eject')
        if self.eject_error is not None:
            raise self.eject_error

    def reboot(self, info: DeviceInfo) -> None:
        self.calls.append(f'reboot:{info["serial"]}')
        if self.reboot_error is not None:
            raise self.reboot_error

    def wait_for_pad(self, serial: str, timeout_s: float) -> PadWait:
        del timeout_s
        self.calls.append(f'wait:{serial}')
        if self.never_restarts:
            return PadStayed()
        if not self.comes_back:
            return PadSilent()
        return PadBack({**pad_info(serial=serial), 'fw_version': self.back_version or self.release[0].version})

    def adapters(self) -> FlashAdapters:
        return FlashAdapters(
            scan=self._scan,
            find_drive=self._find_drive,
            writer=self,
            card_names=self._card_names,
            free_bytes=self._free_bytes,
            read_local=self._read_local,
            newest=self._newest,
            download=self._download,
            lock=lambda: _Lock(self.lock_held_elsewhere, self.calls),
        )

    def writes(self) -> list[str]:
        """The write port's calls, in order."""
        return [call for call in self.calls if call.split(':')[0] in WRITE_CALLS]

    def local_file(self, name: str, data: bytes) -> str:
        path = self.tmp_path / 'build' / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def card_tree(self) -> Mapping[str, bytes]:
        return {path.name: path.read_bytes() for path in sorted(self.card.iterdir())}


def network_down() -> NetworkError:
    return NetworkError('GET https://api.github.com failed: offline')
