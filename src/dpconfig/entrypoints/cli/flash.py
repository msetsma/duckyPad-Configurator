"""F17 ``flash``: put a firmware file on a duckyPad, with every check first; docs/firmware-update.md.

A duckyPad Pro installs ``DPP_FW_<version>_<crc32>.bin`` from the root of its SD card at boot, after a key
press on the pad. ``flash`` therefore reboots the Pro into USB storage (as Save does), copies the file as
is, ejects, reboots, asks the user to press a key on the pad, and waits for the pad to answer with the
new version inside the app's firmware window. ``to_card`` copies the file to a card in a card reader
instead. A duckyPad 2020 updates over USB DFU, which needs a new dependency: ``flash`` checks its file
and prints the manual steps, and writes nothing.

Every check runs before the first write and refuses with a message: the source (``--file`` or
``--latest``), the model, the file against the model (``fw_image``), the firmware window of an
official release, the core lock (another Configurator session), the card (another firmware file on it,
its free space). The questions that guard the pad (a local file, a version outside the window, an
older or the same version) are refused unless ``yes``, as ``push``'s headless dialogs do.

``dry_run`` runs the same code with ``DryRunWriter`` as the write port: it reads a drive that is
already mounted, logs each write it would make, and makes none. ``flash`` never prints; the console
logger does.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from dpconfig.adapters.console_log import console
from dpconfig.adapters.firmware_fetch import FirmwareFetchError, FirmwareRelease
from dpconfig.domain import fw_image, fw_window
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DuckypadError, EjectTimeoutError, NetworkError
from dpconfig.domain.fw_image import FirmwareImage, FirmwareImageError
from dpconfig.domain.fw_window import FwStatus
from dpconfig.domain.version_order import version_key
from dpconfig.entrypoints.cli.headless import HeadlessDialogs
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = [
    'DOC',
    'FLASH_WAIT_S',
    'MODELS',
    'PART_SUFFIX',
    'CardWriter',
    'DryRunWriter',
    'FlashAdapters',
    'FlashError',
    'FlashOutcome',
    'FlashRequest',
    'HeldLock',
    'PadBack',
    'PadSilent',
    'PadStayed',
    'PadWait',
    'flash',
]

MODELS = {'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD}
FLASH_WAIT_S = 300.0  # the pad waits for a key press before it installs
DOC = 'docs/firmware-update.md'
RECOVERY = f'{DOC} section 4'
PART_SUFFIX = '.part'  # ``CardWriter.copy`` writes ``<name>.part`` first, so the pad never sees half a file
_WRITE_ERRORS = (DuckypadError, OSError)
_PRO_FW_PREFIX, _PRO_FW_SUFFIX = 'DPP_FW_', '.bin'
_PAD_DRIVE = "the duckyPad's drive"


class FlashError(DuckypadError):
    """``flash`` cannot start, or a check before any write refused it; nothing was written."""


@dataclass(frozen=True)
class FlashRequest:
    """Which firmware to flash where: ``file`` or ``latest``; ``model`` and ``serial`` pick the pad."""

    file: str | None = None
    latest: bool = False
    model: str | None = None
    serial: str | None = None
    to_card: str | None = None
    yes: bool = False
    dry_run: bool = False


@dataclass(frozen=True)
class FlashOutcome:
    """How a flash ended: ``ok`` after the new version answered (or a dry run passed); what it did, in order."""

    ok: bool
    status: str
    refused: tuple[str, ...]
    steps: tuple[str, ...]


@dataclass(frozen=True)
class PadBack:
    """The pad dropped off USB after the restart and answers again: ``info`` is its info reply."""

    info: DeviceInfo


@dataclass(frozen=True)
class PadSilent:
    """The pad dropped off USB after the restart and did not answer again within the wait."""


@dataclass(frozen=True)
class PadStayed:
    """The pad never dropped off USB after the restart command: it did not restart, so it installed nothing."""


type PadWait = PadBack | PadSilent | PadStayed


class CardWriter(Protocol):
    """The write port: every call that changes the pad or its card goes through here."""

    def open_card(self, info: DeviceInfo) -> str | None:
        """The Pro's drive, after a reboot into USB storage when it is not mounted; None if it never shows up."""
        ...

    def copy(self, data: bytes, card: str, name: str) -> None:
        """Write ``data`` as ``name`` at the root of ``card``, through ``name + PART_SUFFIX`` renamed at the end."""
        ...

    def eject(self, card: str) -> None:
        """Flush and unmount the Pro's drive; ``EjectTimeoutError`` when that is not confirmed."""
        ...

    def reboot(self, info: DeviceInfo) -> None:
        """Restart the pad out of USB storage, so it finds the file."""
        ...

    def wait_for_pad(self, serial: str, timeout_s: float) -> PadWait:
        """Whether the pad dropped off USB after the restart and answered again within ``timeout_s``."""
        ...


class HeldLock(Protocol):
    """The one-core lock (``session_lock.SessionLock``)."""

    def try_acquire(self) -> bool:
        """True when this process holds it now."""
        ...

    def release(self) -> None:
        """Drop it."""
        ...


@dataclass(frozen=True)
class FlashAdapters:
    """What ``flash`` reads (scan, drive lookup, card listing, firmware sources, lock) and its write port."""

    scan: Callable[[], Sequence[DeviceInfo] | None]
    find_drive: Callable[[DeviceInfo], str | None]
    writer: CardWriter
    card_names: Callable[[str], Sequence[str]]
    free_bytes: Callable[[str], int]
    read_local: Callable[[str], tuple[str, bytes]]
    newest: Callable[[int], FirmwareRelease]
    download: Callable[[FirmwareRelease], bytes]
    lock: Callable[[], HeldLock]


@dataclass(frozen=True)
class DryRunWriter:
    """The write port of a dry run: it looks for a drive that is mounted already, and writes nothing."""

    find_drive: Callable[[DeviceInfo], str | None]

    def open_card(self, info: DeviceInfo) -> str | None:
        console.info('flash: dry run: no reboot into USB storage; looking for a mounted drive only')
        return self.find_drive(info)

    def copy(self, data: bytes, card: str, name: str) -> None:
        """Nothing: ``flash`` logs the step it skips."""

    def eject(self, card: str) -> None:
        """Nothing."""

    def reboot(self, info: DeviceInfo) -> None:
        """Nothing."""

    def wait_for_pad(self, serial: str, timeout_s: float) -> PadWait:
        """Nothing: a dry run ends before it reads the wait."""
        del serial, timeout_s
        return PadSilent()


@dataclass(frozen=True)
class _Target:
    model: int
    info: DeviceInfo | None
    card: str | None  # a card in a card reader (``to_card``)


@dataclass(frozen=True)
class _Source:
    image: FirmwareImage
    data: bytes
    release: FirmwareRelease | None  # None for a local file
    path: str | None


@dataclass(frozen=True)
class _Run:
    request: FlashRequest
    adapters: FlashAdapters
    dialogs: HeadlessDialogs
    writer: CardWriter
    steps: list[str] = field(default_factory=list)

    def step(self, text: str) -> None:
        self.steps.append(text)
        console.info('flash: %s', text)

    def end(self, *, ok: bool, status: str) -> FlashOutcome:
        (console.info if ok else console.error)('flash: %s', status)
        return FlashOutcome(ok=ok, status=status, refused=tuple(self.dialogs.refused), steps=tuple(self.steps))

    def write_step(self, text: str) -> None:
        """A step through the write port: done, or in a dry run only named."""
        self.step(f'dry run: would {text}' if self.request.dry_run else text)

    def done(self, status: str) -> FlashOutcome:
        if self.request.dry_run:
            return self.end(ok=True, status='dry run: every check passed; nothing was written')
        return self.end(ok=True, status=status)


def _model_of(name: str | None) -> int | None:
    if name is None:
        return None
    if name not in MODELS:
        raise FlashError(f'unknown model {name!r}: use one of {", ".join(MODELS)}')
    return MODELS[name]


def _check_request(request: FlashRequest) -> None:
    if (request.file is None) == (not request.latest):
        raise FlashError('give one of --file or --latest')
    model = _model_of(request.model)
    if request.to_card is not None:
        if model == DP_MODEL_OG_DUCKYPAD:
            raise FlashError('a duckyPad 2020 does not install firmware from its card: it updates over USB DFU')
        if not Path(request.to_card).is_dir():
            raise FlashError(f'not a folder: {request.to_card}')


def _find_target(run: _Run) -> _Target:
    request = run.request
    found = run.adapters.scan()
    if found is None:
        raise FlashError('the scan for duckyPads failed')
    model = _model_of(request.model)
    matching = [
        info
        for info in found
        if (model is None or info['dp_model'] == model) and (request.serial is None or info['serial'] == request.serial)
    ]
    if not matching and model == DP_MODEL_OG_DUCKYPAD:
        run.step('no duckyPad 2020 answers over HID (one in its DFU bootloader does not): checking the file only')
        return _Target(DP_MODEL_OG_DUCKYPAD, None, None)
    if not matching:
        raise FlashError('no duckyPad found (check --model and --serial)')
    if len(matching) > 1:
        listed = ', '.join(f'{info["serial"]} (model {info["dp_model"]})' for info in matching)
        raise FlashError(f'more than one duckyPad matches: {listed}. Pick one with --serial')
    info = matching[0]
    if fw_window.window_for(info['dp_model']) is None:
        raise FlashError(f'unknown duckyPad model {info["dp_model"]}: this app knows no firmware for it')
    run.step(f'duckyPad {info["serial"]}: {fw_window.model_name(info["dp_model"])}, firmware {info["fw_version"]}')
    return _Target(info['dp_model'], info, None)


def _source(run: _Run, model: int) -> _Source:
    adapters = run.adapters
    try:
        if run.request.file is not None:
            name, data = adapters.read_local(run.request.file)
            release = None
        else:
            release = adapters.newest(model)
            run.step(f'newest official firmware: {release.name} ({release.url})')
            data = adapters.download(release)
            name = release.name
        image = fw_image.check_image(model, name, data)
    except (FirmwareFetchError, NetworkError, FirmwareImageError) as e:
        raise FlashError(str(e)) from e
    run.step(f'{image.name}: version {image.version}, {image.size} bytes, {image.detail}')
    return _Source(image=image, data=data, release=release, path=run.request.file)


def _window_text(model: int) -> str:
    window = fw_window.window_for(model)
    return f'{window.min_version} to {window.max_version}' if window is not None else 'unknown'


def _ask(run: _Run, title: str, message: str) -> bool:
    return run.dialogs.askyesno_warning(title, message)


def _version_question(run: _Run, target: _Target, image: FirmwareImage) -> bool:
    if target.info is None:
        return True
    current = str(target.info['fw_version'])
    try:
        order = (version_key(image.version) > version_key(current)) - (
            version_key(image.version) < version_key(current)
        )
    except ValueError:
        run.step(f'the pad reports firmware {current!r}, which does not parse: no version comparison')
        return True
    if order > 0:
        return True
    title = 'Older firmware' if order < 0 else 'Same firmware'
    return _ask(run, title, f'The duckyPad runs {current}; the file is {image.version}. Flash it anyway?')


def _questions(run: _Run, target: _Target, source: _Source) -> bool:
    """The checks that refuse outright, then every question (all asked, so the log lists them); True to go on."""
    image = source.image
    in_window = fw_window.check(target.model, image.version) == FwStatus.OK
    window = _window_text(target.model)
    if source.release is not None and not in_window:
        raise FlashError(f'{image.name} is version {image.version}, outside the window {window} of this app')
    answers = []
    if source.release is None:
        answers.append(
            _ask(
                run,
                'Local firmware file',
                f'{image.name} is a local file, not an official release. A firmware that does not start '
                f'needs the manual recovery in {DOC}. Flash it?',
            )
        )
        if not in_window:
            answers.append(
                _ask(
                    run,
                    'Firmware outside the window',
                    f'Version {image.version} is outside the window {window} of this app: '
                    'the app will refuse to connect to the duckyPad afterwards. Flash it?',
                )
            )
    answers.append(_version_question(run, target, image))
    return all(answers)


def _manual_2020(run: _Run, source: _Source) -> FlashOutcome:
    where = source.path or f'the file downloaded from {source.release.url if source.release else "upstream"}'
    run.step(f'a duckyPad 2020 updates over USB DFU, which this command does not write yet ({DOC} section 5)')
    run.step('1. unplug the duckyPad 2020, hold its DFU button while you plug it in (backlight and screen stay off)')
    run.step(f'2. macOS, Linux: dfu-util --device ,0483:df11 -a 0 -D {where}')
    run.step('   Windows: STM32 DfuSe Demo, Choose... the .dfu file, Upgrade (it may need the WinUSB driver)')
    run.step('3. press RESET or unplug it and plug it in, then check the version: tools/hw/dp_ctl.py --model 2020 info')
    if run.request.dry_run:
        return run.done('')
    return run.end(ok=False, status='the duckyPad 2020 must be flashed by hand: the steps are above')


def _card_problem(run: _Run, card: str, image: FirmwareImage, on_pad: bool) -> str | None:
    names = run.adapters.card_names(card)
    others = [n for n in names if n.startswith(_PRO_FW_PREFIX) and n.endswith(_PRO_FW_SUFFIX) and n != image.name]
    if others:
        tail = ' (the duckyPad stays a USB drive until you press +/- or run dp_ctl reboot)' if on_pad else ''
        return (
            f'the card already holds {", ".join(others)}: the duckyPad installs the first firmware file it '
            f'finds, so delete it from the card first{tail}'
        )
    free = run.adapters.free_bytes(card)
    if free < image.size:
        return f'the card has {free} bytes free; {image.name} needs {image.size}'
    run.step(f'card {card}: no other firmware file, {free} bytes free')
    return None


_REPLUG = 'Unplug the duckyPad and plug it in, press any key at "Firmware Found", then run "dp_ctl info"'
_STAYS_A_DRIVE = 'the duckyPad stays a USB drive until you long-press +/- or run dp_ctl reboot'


def _check_back(run: _Run, image: FirmwareImage, back: DeviceInfo, before: str) -> FlashOutcome:
    """The version the pad answers with after it restarted, against the file's and the window; ``before`` it ran."""
    version = str(back['fw_version'])
    if version != image.version:
        return run.end(
            ok=False,
            status=f'the duckyPad runs {version}, not {image.version}: the update did not install ({RECOVERY})',
        )
    if fw_window.check(back['dp_model'], version) != FwStatus.OK:
        window = _window_text(back['dp_model'])
        return run.end(ok=False, status=f'the duckyPad runs {version}, outside the window {window} of this app')
    if version == before:
        return run.done(
            f'done: the duckyPad runs {version}; it ran {before} before, a same version cannot prove the install'
        )
    return run.done(f'done: the duckyPad runs {version}')


def _verify(run: _Run, image: FirmwareImage, wait: PadWait, before: str) -> FlashOutcome:
    if isinstance(wait, PadStayed):
        return run.end(
            ok=False,
            status=(
                'the duckyPad did not restart: it never dropped off USB after the restart command, so it installed '
                f'nothing and {image.name} is still on its card. {_REPLUG} ({RECOVERY})'
            ),
        )
    if isinstance(wait, PadSilent):
        return run.end(
            ok=False,
            status=(
                f'the duckyPad did not answer within {int(FLASH_WAIT_S)} s. If it shows "Firmware Found", press a key '
                f'on it and run "dp_ctl info"; for "FW File CRC ERROR", "Failed" or a blank screen see {RECOVERY}'
            ),
        )
    return _check_back(run, image, wait.info, before)


def _open_card(run: _Run, target: _Target, image: FirmwareImage) -> tuple[str | None, str | None]:
    """The card to write (None in a dry run that finds none mounted), and why the flash stops before the copy."""
    info = target.info
    card = target.card if info is None else run.writer.open_card(info)
    if card is None and not run.request.dry_run:
        return None, f'{_PAD_DRIVE} did not show up, so nothing was written'
    if card is None:
        run.step('card not checked: the duckyPad is not mounted as a drive, and a dry run does not reboot it')
        return None, None
    return card, _card_problem(run, card, image, on_pad=info is not None)


def _restart(run: _Run, info: DeviceInfo, drive: str, image: FirmwareImage) -> FlashOutcome:
    """Eject, restart the pad and wait for it with the new version; the file is on its card."""
    writer = run.writer
    run.write_step(f'eject {drive}')
    try:
        writer.eject(drive)
    except EjectTimeoutError as e:
        return run.end(ok=False, status=f'the eject was not confirmed ({e}); the duckyPad was not restarted')
    run.write_step(f'restart duckyPad {info["serial"]} so it finds the file')
    writer.reboot(info)
    run.write_step(f'wait up to {int(FLASH_WAIT_S)} s: press any key on the duckyPad when it shows "Firmware Found"')
    wait = writer.wait_for_pad(info['serial'], FLASH_WAIT_S)
    if run.request.dry_run:
        return run.done('')
    return _verify(run, image, wait, before=str(info['fw_version']))


def _flash_pro(run: _Run, target: _Target, source: _Source) -> FlashOutcome:
    """The card checks, the copy and (on a pad) the restart; an OS or device error ends it with the way back."""
    image, info = source.image, target.info
    stays = f'; {_STAYS_A_DRIVE}' if info is not None else ''
    try:
        card, problem = _open_card(run, target, image)
    except _WRITE_ERRORS as e:
        return run.end(ok=False, status=f'{e}: nothing was written to the card{stays} ({RECOVERY})')
    if problem is not None:
        return run.end(ok=False, status=problem)
    drive = card or _PAD_DRIVE
    run.write_step(f'copy {image.name} ({image.size} bytes) to the root of {drive}')
    try:
        run.writer.copy(source.data, drive, image.name)
    except _WRITE_ERRORS as e:
        part = f'{image.name}{PART_SUFFIX}'
        return run.end(
            ok=False,
            status=f'the copy to {drive} failed ({e}): delete {part} from the card if it is there{stays} ({RECOVERY})',
        )
    if info is None:
        run.step('eject the card, put it in the duckyPad Pro, power it, and press any key at "Firmware Found"')
        return run.done(f'{image.name} is on the card')
    try:
        return _restart(run, info, drive, image)
    except _WRITE_ERRORS as e:
        return run.end(
            ok=False, status=f'{e}: {image.name} is on its card, but no update was seen. {_REPLUG} ({RECOVERY})'
        )


def _flash(run: _Run, target: _Target) -> FlashOutcome:
    source = _source(run, target.model)
    if not _questions(run, target, source):
        refused = '; '.join(run.dialogs.refused)
        return run.end(ok=False, status=f'refused: {refused} (run again with --yes to accept)')
    if target.model == DP_MODEL_OG_DUCKYPAD:
        return _manual_2020(run, source)
    return _flash_pro(run, target, source)


def flash(request: FlashRequest, adapters: FlashAdapters) -> FlashOutcome:
    """Check, then flash ``request``'s firmware (see the module docstring); ``FlashError`` before any write."""
    _check_request(request)
    writer = DryRunWriter(adapters.find_drive) if request.dry_run else adapters.writer
    run = _Run(request=request, adapters=adapters, dialogs=HeadlessDialogs(yes=request.yes), writer=writer)
    if request.to_card is not None:
        return _flash(run, _Target(DP_MODEL_DUCKYPAD_PRO, None, request.to_card))
    lock = adapters.lock()
    try:
        if not lock.try_acquire():
            raise FlashError('another Configurator session (the new app) is running and may use the duckyPad; close it')
        return _flash(run, _find_target(run))
    finally:
        lock.release()
