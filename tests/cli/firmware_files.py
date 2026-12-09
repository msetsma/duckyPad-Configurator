"""Synthetic firmware files for the F17 tests: the layout of upstream's files, none of their bytes.

``pro_image`` builds an ESP32-S3 app image as ``DPP_FW_*.bin`` holds one (image header, segment
header, app description); ``pro_name`` names it as upstream's ``make_fw.py`` does, with the file's
CRC32. ``dfuse_file`` builds a DfuSe file as ``duckypad_v*.dfu`` holds one (prefix, one target with
one element, suffix with the DFU CRC). See docs/firmware-update.md section 2.
"""

import struct
import zlib


__all__ = ['dfuse_file', 'pro_image', 'pro_name']


def pro_image(size: int = 4096, *, chip_id: int = 9, magic: int = 0xE9, project: bytes = b'tusb_hid') -> bytes:
    """An app image of ``size`` bytes: magic, chip id at 12, the app description magic at 32."""
    header = bytes([magic, 5, 2, 0x2F]) + bytes(8) + struct.pack('<H', chip_id) + bytes(10)
    segment = bytes(8)
    desc = struct.pack('<II8x', 0xABCD5432, 0) + b'3.1.0-test'.ljust(32, b'\0') + project.ljust(32, b'\0')
    body = header + segment + desc
    return body + bytes((i * 7) % 251 for i in range(size - len(body)))


def pro_name(version: str, data: bytes) -> str:
    """``DPP_FW_<version>_<crc32 in lowercase hex>.bin``, as upstream's ``make_fw.py`` names a build."""
    return f'DPP_FW_{version}_{zlib.crc32(data) & 0xFFFFFFFF:x}.bin'


def dfuse_file(
    payload_size: int = 2048, *, address: int = 0x0800_0000, vid: int = 0x0483, pid: int = 0xDF11, bad_crc: bool = False
) -> bytes:
    """A DfuSe file with one target (alt 0) holding one element of ``payload_size`` bytes at ``address``."""
    payload = bytes((i * 13) % 256 for i in range(payload_size))
    element = struct.pack('<II', address, len(payload)) + payload
    target = b'Target' + bytes([0]) + struct.pack('<I', 1) + b'ST...'.ljust(255, b'\0')
    target += struct.pack('<II', len(element), 1) + element
    image_size = 11 + len(target)
    prefix = b'DfuSe' + bytes([1]) + struct.pack('<I', image_size) + bytes([1])
    body = prefix + target + struct.pack('<HHHH', 0, pid, vid, 0x011A) + b'UFD' + bytes([16])
    crc = (zlib.crc32(body) ^ 0xFFFFFFFF) & 0xFFFFFFFF
    if bad_crc:
        crc ^= 1
    return body + struct.pack('<I', crc)
