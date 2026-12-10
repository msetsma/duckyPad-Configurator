"""F17 ``flash``: put a firmware file on a duckyPad, with every check first; docs/firmware-update.md.

The command line (``dpconfig.entrypoints.cli``) and the new app's core (``core_process.firmware``) both run it;
``FlashUi`` is what differs: the CLI answers the questions from ``--yes``, the core asks the user.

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
older or the same version) go to ``FlashUi.ask``; without a ``FlashUi`` they are refused unless
``yes``, with the console lines of ``push``'s headless dialogs. ``FlashUi.write_question`` and
``FlashUi.confirm_write`` add the last questions before the first write to a pad (the app's button; a
command line is its own confirmation). ``FlashOutcome.pad_changed`` tells the caller that the copy to
a pad's card started, so the pad may now run other firmware.

``dry_run`` runs the same code with ``DryRunWriter`` as the write port: it reads a drive that is
already mounted, logs each write it would make, and makes none. ``flash`` never prints; the console
logger does.
"""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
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
from dpconfig.service_layer.ui_ports import DeviceInfo


__all__ = [
    'CONFIRM_TITLE',
    'DOC',
    'FLASH_WAIT_S',
    'MODELS',
    'OTHER_SESSION_TEXT',
    'PART_SUFFIX',
    'CardWriter',
    'DryRunWriter',
    'FlashAdapters',
    'FlashError',
    'FlashOutcome',
    'FlashRequest',
    'FlashUi',
    'HeldByCaller',
    'HeldLock',
    'PadBack',
    'PadSilent',
    'PadStayed',
    'PadWait',
    'flash',
    'one_core_lock',
]

MODELS = {'pro': DP_MODEL_DUCKYPAD_PRO, '2020': DP_MODEL_OG_DUCKYPAD}
FLASH_WAIT_S = 300.0  # the pad waits for a key press before it installs
DOC = 'docs/firmware-update.md'
RECOVERY = f'{DOC} section 4'
PART_SUFFIX = '.part'  # ``CardWriter.copy`` writes ``<name>.part`` first, so the pad never sees half a file
_WRITE_ERRORS = (DuckypadError, OSError)
_PRO_FW_PREFIX, _PRO_FW_SUFFIX = 'DPP_FW_', '.bin'
_PAD_DRIVE = "the duckyPad's drive"
CONFIRM_TITLE = 'Update firmware'  # ``FlashUi.confirm_write``: the last question before the first write to a pad


class FlashError(DuckypadError):
    """``flash`` cannot start, or a check before any write refused it; nothing was written."""


@dataclass(frozen=True)
class FlashRequest:
    """Which firmware to flash where: ``file`` or ``latest``; ``model`` and ``serial`` pick the pad.

    ``yes`` answers every question Yes when ``flash`` gets no ``FlashUi`` (the CLI's ``--yes``).
    """

    file: str | None = None
    latest: bool = False
    model: str | None = None
    serial: str | None = None
    to_card: str | None = None
    yes: bool = False
    dry_run: bool = False


@dataclass(frozen=True)
class FlashOutcome:
    """How a flash ended: ``ok`` after the new version answered (or a dry run passed); what it did, in order.

    ``refused`` are the titles of the questions answered No; ``manual`` the steps a duckyPad 2020 needs by hand
    (empty for a Pro). ``pad_changed``: the copy to a pad's card started (not in a dry run, not ``to_card``), so
    the pad may run other firmware now, or still be a USB drive, whether the flash ended well or not.
    """

    ok: bool
    status: str
    refused: tuple[str, ...]
    steps: tuple[str, ...]
    manual: tuple[str, ...] = ()
    pad_changed: bool = False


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
class HeldByCaller:
    """``HeldLock`` for a caller that holds the one-core lock for its whole life (the core process).

    A second ``SessionLock`` on the same file fails also in the same process, so the core must not open one.
    """

    def try_acquire(self) -> bool:
        return True

    def release(self) -> None:
        """Nothing: the caller keeps it."""


OTHER_SESSION_TEXT = 'another Configurator session (the new app) is running and may use the duckyPad; close it'


@contextmanager
def one_core_lock(lock_of: Callable[[], HeldLock], refused: Callable[[str], Exception]) -> Iterator[None]:
    """Hold the one-core lock for the ``with`` block and release it at its end, also after an error.

    While another session holds the lock, raises ``refused(OTHER_SESSION_TEXT)`` before the block runs.
    ``flash`` and the ``push`` command both run their device steps inside it.
    """
    lock = lock_of()
    try:
        if not lock.try_acquire():
            raise refused(OTHER_SESSION_TEXT)
        yield
    finally:
        lock.release()


def _no_progress(text: str) -> None:
    del text


def _no_question(info: DeviceInfo) -> tuple[str, str] | None:
    del info
    return None


@dataclass(frozen=True)
class FlashUi:
    """Where ``flash``'s questions and steps go.

    ``ask(title, message)`` is a question that guards the pad: False refuses it; ``ask`` logs it. ``progress``
    gets each step as it happens. Before the first write to the pad at ``info``, ``write_question(info)`` is
    one more question (title, message) or None, then ``confirm_write`` asks ``CONFIRM_TITLE``. ``refused_hint``
    ends the status of a refused flash; ``not_found`` is the refusal when no pad matches, ``many_hint`` ends the
    one when more than one does.
    """

    ask: Callable[[str, str], bool]
    progress: Callable[[str], object] = _no_progress
    write_question: Callable[[DeviceInfo], tuple[str, str] | None] = _no_question
    confirm_write: bool = False
    refused_hint: str = ' (run again with --yes to accept)'
    not_found: str = 'no duckyPad found (check --model and --serial)'
    many_hint: str = '. Pick one with --serial'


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
    ui: FlashUi
    writer: CardWriter
    steps: list[str] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    pad_copies: list[str] = field(default_factory=list)  # the files whose copy to a pad's card started

    def step(self, text: str) -> None:
        self.steps.append(text)
        console.info('flash: %s', text)
        self.ui.progress(text)

    def end(self, *, ok: bool, status: str, manual: tuple[str, ...] = ()) -> FlashOutcome:
        (console.info if ok else console.error)('flash: %s', status)
        return FlashOutcome(
            ok=ok,
            status=status,
            refused=tuple(self.refused),
            steps=tuple(self.steps),
            manual=manual,
            pad_changed=bool(self.pad_copies),
        )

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
        raise FlashError(run.ui.not_found)
    if len(matching) > 1:
        listed = ', '.join(f'{info["serial"]} (model {info["dp_model"]})' for info in matching)
        raise FlashError(f'more than one duckyPad matches: {listed}{run.ui.many_hint}')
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
    if run.ui.ask(title, message):
        return True
    run.refused.append(title)
    return False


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
    manual = (
        '1. unplug the duckyPad 2020, hold its DFU button while you plug it in (backlight and screen stay off)',
        f'2. macOS, Linux: dfu-util --device ,0483:df11 -a 0 -D {where}',
        '   Windows: STM32 DfuSe Demo, Choose... the .dfu file, Upgrade (it may need the WinUSB driver)',
        '3. press RESET or unplug it and plug it in, then check the version: tools/hw/dp_ctl.py --model 2020 info',
    )
    for line in manual:
        run.step(line)
    if run.request.dry_run:
        return run.done('')
    return run.end(ok=False, status='the duckyPad 2020 must be flashed by hand: the steps are above', manual=manual)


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


def _confirmed(run: _Run, info: DeviceInfo, image: FirmwareImage) -> bool:
    """``FlashUi``'s last questions before the first write to the pad at ``info``; True without any."""
    if run.request.dry_run:
        return True
    question = run.ui.write_question(info)
    if question is not None and not _ask(run, *question):
        return False
    if not run.ui.confirm_write:
        return True
    return _ask(
        run,
        CONFIRM_TITLE,
        f'Put firmware {image.version} ({image.name}) on the duckyPad {info["serial"]}, which runs '
        f'{info["fw_version"]}?\n\nThe duckyPad restarts as a USB drive, gets the file on its card, then restarts '
        'and shows "Firmware Found": press any key on the duckyPad then, within '
        f'{int(FLASH_WAIT_S) // 60} minutes. Keep it plugged in until this ends. Its profiles are not changed.',
    )


def _flash_pro(run: _Run, target: _Target, source: _Source) -> FlashOutcome:
    """The card checks, the copy and (on a pad) the restart; an OS or device error ends it with the way back."""
    image, info = source.image, target.info
    if info is not None and not _confirmed(run, info, image):
        return run.end(ok=False, status=f'refused: {"; ".join(run.refused)}')
    stays = f'; {_STAYS_A_DRIVE}' if info is not None else ''
    try:
        card, problem = _open_card(run, target, image)
    except _WRITE_ERRORS as e:
        return run.end(ok=False, status=f'{e}: nothing was written to the card{stays} ({RECOVERY})')
    if problem is not None:
        return run.end(ok=False, status=problem)
    drive = card or _PAD_DRIVE
    run.write_step(f'copy {image.name} ({image.size} bytes) to the root of {drive}')
    if info is not None and not run.request.dry_run:
        run.pad_copies.append(image.name)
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
        refused = '; '.join(run.refused)
        return run.end(ok=False, status=f'refused: {refused}{run.ui.refused_hint}')
    if target.model == DP_MODEL_OG_DUCKYPAD:
        return _manual_2020(run, source)
    return _flash_pro(run, target, source)


def _answer_from_flag(request: FlashRequest) -> FlashUi:
    """The CLI's questions: Yes with ``--yes``, else refused; the console lines of ``push``'s headless dialogs."""

    def ask(title: str, message: str) -> bool:
        console.warning('%s: %s', title, ' '.join(message.split()))
        if request.yes:
            console.info('  --yes: answered Yes')
            return True
        console.warning('  refused: run again with --yes to accept')
        return False

    return FlashUi(ask=ask)


def flash(request: FlashRequest, adapters: FlashAdapters, ui: FlashUi | None = None) -> FlashOutcome:
    """Check, then flash ``request``'s firmware (see the module docstring); ``FlashError`` before any write.

    ``ui`` takes the questions and the steps; without one the questions are answered from ``request.yes``.
    """
    _check_request(request)
    writer = DryRunWriter(adapters.find_drive) if request.dry_run else adapters.writer
    run = _Run(request=request, adapters=adapters, ui=ui or _answer_from_flag(request), writer=writer)
    if request.to_card is not None:
        return _flash(run, _Target(DP_MODEL_DUCKYPAD_PRO, None, request.to_card))
    with one_core_lock(adapters.lock, FlashError):
        return _flash(run, _find_target(run))
