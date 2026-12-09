"""F17: what a firmware file must be before ``flash`` writes it, per duckyPad model (pure, no I/O).

A duckyPad Pro (ESP32-S3) installs ``DPP_FW_<version>_<crc32>.bin`` from its card at boot, and only
when the file's CRC32 appears in its name (upstream ``shared.c``: ``fw_update_check``). The file is an
ESP-IDF app image: magic 0xE9, chip id 9 (ESP32-S3) at offset 12, the app description magic at
offset 32, at most one OTA partition (0x1F0000, ``partitions.csv``) long.

A duckyPad 2020 (STM32F072C8) takes ``duckypad_v<version>.dfu`` through its ROM USB DFU bootloader:
a DfuSe file (prefix ``DfuSe`` v1, the image size, then targets of elements) whose suffix names
0483:df11 and carries the DFU CRC, with every element inside the 64 KB of flash at 0x08000000. The
targets, at least one, each with at least one element, fill the image up to the suffix exactly.

The version is the one in the file name: neither image carries the firmware version in a fixed
place. Sources and the commits read: docs/firmware-update.md.
"""

import re
import struct
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import DuckypadError


__all__ = [
    'DP20_FLASH_BASE',
    'DP20_FLASH_SIZE',
    'DP20_NAME_FORM',
    'NAME_PATTERNS',
    'PRO_MAX_SIZE',
    'PRO_NAME_FORM',
    'FirmwareImage',
    'FirmwareImageError',
    'check_image',
    'pro_file_name',
    'version_in_name',
]

PRO_NAME_FORM = 'DPP_FW_<version>_<crc32>.bin'
DP20_NAME_FORM = 'duckypad_v<version>.dfu'
NAME_PATTERNS: Mapping[int, re.Pattern[str]] = MappingProxyType(
    {
        DP_MODEL_DUCKYPAD_PRO: re.compile(r'DPP_FW_(?P<version>\d+\.\d+\.\d+)_(?P<crc>[0-9a-f]{1,8})\.bin'),
        DP_MODEL_OG_DUCKYPAD: re.compile(r'duckypad_v(?P<version>\d+\.\d+\.\d+)\.dfu'),
    }
)
_NAME_FORMS: Mapping[int, str] = MappingProxyType(
    {DP_MODEL_DUCKYPAD_PRO: PRO_NAME_FORM, DP_MODEL_OG_DUCKYPAD: DP20_NAME_FORM}
)

PRO_MAX_SIZE = 0x1F0000  # one OTA app partition (upstream partitions.csv)
_ESP_IMAGE_MAGIC = 0xE9
_ESP32_S3_CHIP_ID = 9
_APP_DESC_MAGIC = 0xABCD5432
_APP_DESC_OFFSET = 32  # 24-byte image header + 8-byte first segment header
_PRO_MIN_SIZE = _APP_DESC_OFFSET + 80  # through the project name of the app description

DP20_FLASH_BASE = 0x0800_0000
DP20_FLASH_SIZE = 64 * 1024  # STM32F072C8
_DFUSE_PREFIX = struct.Struct('<5sBIB')
_DFUSE_SUFFIX = struct.Struct('<HHHH3sBI')
_DFUSE_TARGET = struct.Struct('<6sBI255sII')
_DFUSE_ELEMENT = struct.Struct('<II')
_STM32_DFU_ID = (0x0483, 0xDF11)


class FirmwareImageError(DuckypadError):
    """A firmware file that is not for this duckyPad model, or not whole; ``flash`` writes nothing."""


@dataclass(frozen=True)
class FirmwareImage:
    """A firmware file that passed ``check_image``: its model, name, version (from the name), size and what the header says."""

    model: int
    name: str
    version: str
    size: int
    detail: str


def pro_file_name(version: str, data: bytes) -> str:
    """The name a Pro installs ``data`` under: the CRC32 in lowercase hex without leading zeros (``make_fw.py``)."""
    return f'DPP_FW_{version}_{zlib.crc32(data) & 0xFFFFFFFF:x}.bin'


def version_in_name(model: int, name: str) -> str | None:
    """The firmware version a file name of ``model`` carries, or None when the name is not of that model's form."""
    pattern = NAME_PATTERNS.get(model)
    match = pattern.fullmatch(name) if pattern is not None else None
    return match['version'] if match is not None else None


def _check_pro(name: str, version: str, data: bytes) -> str:
    if len(data) < _PRO_MIN_SIZE:
        raise FirmwareImageError(f'{name} is too short ({len(data)} bytes) to be a duckyPad Pro firmware')
    if len(data) > PRO_MAX_SIZE:
        raise FirmwareImageError(f'{name} is {len(data)} bytes, larger than the app partition ({PRO_MAX_SIZE} bytes)')
    if data[0] != _ESP_IMAGE_MAGIC:
        raise FirmwareImageError(f'{name} is not an ESP32 app image (first byte {data[0]:#04x}, not 0xe9)')
    (chip_id,) = struct.unpack_from('<H', data, 12)
    if chip_id != _ESP32_S3_CHIP_ID:
        raise FirmwareImageError(f'{name} is not for an ESP32-S3 (chip id {chip_id}, not {_ESP32_S3_CHIP_ID})')
    (desc_magic,) = struct.unpack_from('<I', data, _APP_DESC_OFFSET)
    if desc_magic != _APP_DESC_MAGIC:
        raise FirmwareImageError(f'{name} has no ESP-IDF app description at offset {_APP_DESC_OFFSET}')
    expected = pro_file_name(version, data)
    if name != expected:
        raise FirmwareImageError(
            f'the CRC32 in {name} does not match its contents: the duckyPad Pro would refuse it '
            f'("FW File CRC ERROR"). A whole file of this version is named {expected}'
        )
    build = data[_APP_DESC_OFFSET + 16 : _APP_DESC_OFFSET + 48].split(b'\0')[0].decode('ascii', 'replace')
    project = data[_APP_DESC_OFFSET + 48 : _APP_DESC_OFFSET + 80].split(b'\0')[0].decode('ascii', 'replace')
    return f'ESP32-S3 app image, project {project}, build {build}'


def _dfuse_element(name: str, data: bytes, offset: int, image_end: int) -> tuple[int, int, int]:
    """The address, size and end offset of the element at ``offset``, inside the image and the 2020's flash."""
    if offset + _DFUSE_ELEMENT.size > image_end:
        raise FirmwareImageError(f'{name} is too short for its DfuSe elements')
    address, size = _DFUSE_ELEMENT.unpack_from(data, offset)
    end = offset + _DFUSE_ELEMENT.size + size
    if end > image_end:
        raise FirmwareImageError(
            f'the DfuSe element at byte {offset} of {name} holds {size} bytes and runs past the end of the image '
            f'(byte {image_end}): the file is damaged'
        )
    if address < DP20_FLASH_BASE or address + size > DP20_FLASH_BASE + DP20_FLASH_SIZE:
        raise FirmwareImageError(
            f"{name} writes {size} bytes at {address:#010x}, outside the 2020's {DP20_FLASH_SIZE // 1024} KB "
            f'of flash at {DP20_FLASH_BASE:#010x}'
        )
    return address, size, end


def _dfuse_targets(name: str, data: bytes, count: int, image_end: int) -> list[str]:
    """One line per element of the ``count`` targets, which must fill the image up to ``image_end`` exactly."""
    if count == 0:
        raise FirmwareImageError(f'{name} has no DfuSe target: it writes nothing')
    offset = _DFUSE_PREFIX.size
    parts: list[str] = []
    for _ in range(count):
        if offset + _DFUSE_TARGET.size > image_end:
            raise FirmwareImageError(f'{name} is too short for its DfuSe targets')
        signature, alt, _named, _target_name, _size, elements = _DFUSE_TARGET.unpack_from(data, offset)
        if signature != b'Target':
            raise FirmwareImageError(f'{name} has no DfuSe target at byte {offset}')
        if elements == 0:
            raise FirmwareImageError(f'the DfuSe target at byte {offset} of {name} has no DfuSe element')
        offset += _DFUSE_TARGET.size
        for _ in range(elements):
            address, size, offset = _dfuse_element(name, data, offset, image_end)
            parts.append(f'alt {alt}: {size} bytes at {address:#010x}')
    if offset != image_end:
        raise FirmwareImageError(
            f'the DfuSe targets end at byte {offset} of {name}, the image at byte {image_end}: the file is damaged'
        )
    return parts


def _check_dp20(name: str, version: str, data: bytes) -> str:
    del version
    if len(data) < _DFUSE_PREFIX.size + _DFUSE_SUFFIX.size + _DFUSE_TARGET.size:
        raise FirmwareImageError(f'{name} is too short ({len(data)} bytes) to be a duckyPad 2020 firmware')
    signature, prefix_version, image_size, targets = _DFUSE_PREFIX.unpack_from(data)
    if signature != b'DfuSe' or prefix_version != 1:
        raise FirmwareImageError(f'{name} is not a DfuSe file (no "DfuSe" v1 prefix)')
    _bcd, pid, vid, _dfu, ufd, length, crc = _DFUSE_SUFFIX.unpack_from(data, len(data) - _DFUSE_SUFFIX.size)
    if ufd != b'UFD' or length != _DFUSE_SUFFIX.size:
        raise FirmwareImageError(f'{name} has no DFU suffix')
    if (zlib.crc32(data[:-4]) ^ 0xFFFFFFFF) & 0xFFFFFFFF != crc:
        raise FirmwareImageError(f'the DFU CRC of {name} does not match its contents: the file is damaged')
    if (vid, pid) != _STM32_DFU_ID:
        raise FirmwareImageError(f'{name} is for USB device {vid:04x}:{pid:04x}, not the STM32 bootloader 0483:df11')
    if image_size != len(data) - _DFUSE_SUFFIX.size:
        raise FirmwareImageError(f'the image size in {name} ({image_size}) does not match the file')
    parts = _dfuse_targets(name, data, targets, image_size)
    return f'DfuSe file for 0483:df11, {"; ".join(parts)}'


_CHECKS: Mapping[int, Callable[[str, str, bytes], str]] = MappingProxyType(
    {DP_MODEL_DUCKYPAD_PRO: _check_pro, DP_MODEL_OG_DUCKYPAD: _check_dp20}
)


def check_image(model: int, name: str, data: bytes) -> FirmwareImage:
    """``data`` named ``name`` as a firmware of ``model``; ``FirmwareImageError`` says why it is not one."""
    check = _CHECKS.get(model)
    if check is None:
        raise FirmwareImageError(f'unknown duckyPad model {model}: no firmware file is known for it')
    version = version_in_name(model, name)
    if version is None:
        raise FirmwareImageError(f'{name} is not named as a firmware of this model: {_NAME_FORMS[model]}')
    detail = check(name, version, data)
    return FirmwareImage(model=model, name=name, version=version, size=len(data), detail=detail)
