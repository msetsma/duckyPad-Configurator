"""F17: the checks a firmware file passes before ``flash`` writes it (``fw_image``, pure)."""

import struct
import zlib

import pytest

from cli.firmware_files import dfuse_element, dfuse_file, dfuse_target, dfuse_wrap, pro_image, pro_name
from dpconfig.domain import fw_image
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.fw_image import FirmwareImageError, check_image


def test_a_pro_image_named_as_upstream_names_it_passes() -> None:
    data = pro_image()
    image = check_image(DP_MODEL_DUCKYPAD_PRO, pro_name('3.3.5', data), data)
    assert image.model == DP_MODEL_DUCKYPAD_PRO
    assert image.version == '3.3.5'
    assert image.size == len(data)
    assert 'ESP32-S3' in image.detail
    assert 'tusb_hid' in image.detail


@pytest.mark.parametrize(
    ('name', 'reason'),
    [
        ('tusb_hid.bin', 'DPP_FW_<version>_<crc32>.bin'),
        ('DPP_FW_3.3.5.bin', 'DPP_FW_<version>_<crc32>.bin'),
        ('DPP_FW_3.3.5_7e717835.BIN', 'DPP_FW_<version>_<crc32>.bin'),
        ('duckypad_v3.0.4.dfu', 'DPP_FW_<version>_<crc32>.bin'),
    ],
)
def test_a_pro_file_with_another_name_is_refused(name: str, reason: str) -> None:
    with pytest.raises(FirmwareImageError, match=reason.replace('.', r'\.')):
        check_image(DP_MODEL_DUCKYPAD_PRO, name, pro_image())


def test_a_pro_file_whose_crc_does_not_match_its_name_is_refused_with_the_right_name() -> None:
    data = pro_image()
    wrong = 'DPP_FW_3.3.5_12345678.bin'
    with pytest.raises(FirmwareImageError, match=pro_name('3.3.5', data)):
        check_image(DP_MODEL_DUCKYPAD_PRO, wrong, data)


def test_upstream_writes_the_crc_without_leading_zeros_and_so_does_the_check() -> None:
    assert fw_image.pro_file_name('3.3.5', b'') == 'DPP_FW_3.3.5_0.bin'


@pytest.mark.parametrize(
    ('data', 'reason'),
    [
        (pro_image(magic=0x7F), 'not an ESP32 app image'),
        (pro_image(chip_id=0), 'not for an ESP32-S3'),
        (b'\xe9' * 20, 'too short'),
        (pro_image(fw_image.PRO_MAX_SIZE + 1), 'larger than'),
    ],
)
def test_a_pro_file_that_is_not_an_esp32_s3_app_is_refused(data: bytes, reason: str) -> None:
    with pytest.raises(FirmwareImageError, match=reason):
        check_image(DP_MODEL_DUCKYPAD_PRO, pro_name('3.3.5', data), data)


def test_a_pro_image_without_the_app_description_is_refused() -> None:
    data = bytearray(pro_image())
    data[32:36] = b'\0\0\0\0'
    with pytest.raises(FirmwareImageError, match='app description'):
        check_image(DP_MODEL_DUCKYPAD_PRO, pro_name('3.3.5', bytes(data)), bytes(data))


def test_a_2020_dfuse_file_passes() -> None:
    data = dfuse_file()
    image = check_image(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu', data)
    assert (image.model, image.version, image.size) == (DP_MODEL_OG_DUCKYPAD, '3.0.4', len(data))
    assert '0483:df11' in image.detail
    assert '0x08000000' in image.detail


@pytest.mark.parametrize(
    ('data', 'reason'),
    [
        (dfuse_file(bad_crc=True), 'CRC'),
        (dfuse_file(vid=0x1234), '0483:df11'),
        (dfuse_file(address=0x2000_0000), 'flash'),
        (dfuse_file(payload_size=fw_image.DP20_FLASH_SIZE + 4), 'flash'),
        (b'DfuSe' + bytes(10), 'too short'),
        (b'NotDfuSe' + dfuse_file()[8:], 'not a DfuSe file'),
    ],
)
def test_a_2020_file_that_is_not_a_matching_dfuse_file_is_refused(data: bytes, reason: str) -> None:
    with pytest.raises(FirmwareImageError, match=reason):
        check_image(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu', data)


@pytest.mark.parametrize(
    ('data', 'reason'),
    [
        # the element claims 10 bytes more than it holds: its end runs into the suffix
        (dfuse_wrap(dfuse_target([dfuse_element(64, claimed_size=74)]), 1), 'runs past the end of the image'),
        # the prefix counts one target, the image holds a second one after it
        (dfuse_wrap(dfuse_target([dfuse_element()]) * 2, 1), 'targets end at byte'),
        # bytes after the last target that no target holds
        (dfuse_wrap(dfuse_target([dfuse_element()]) + bytes(300), 1), 'targets end at byte'),
        (dfuse_wrap(dfuse_target([dfuse_element()]), 0), 'no DfuSe target'),
        (dfuse_wrap(dfuse_target([]), 1), 'no DfuSe element'),
    ],
)
def test_a_2020_file_whose_targets_do_not_fill_the_image_exactly_is_refused(data: bytes, reason: str) -> None:
    with pytest.raises(FirmwareImageError, match=reason):
        check_image(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu', data)


def test_a_2020_file_with_two_targets_of_elements_passes() -> None:
    targets = dfuse_target([dfuse_element(64), dfuse_element(32, address=0x0800_1000)]) + dfuse_target(
        [dfuse_element(16, address=0x0800_2000)], alt=1
    )
    image = check_image(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu', dfuse_wrap(targets, 2))
    assert image.detail.count('bytes at') == 3


def test_a_2020_dfuse_file_whose_image_size_is_wrong_is_refused() -> None:
    data = bytearray(dfuse_file())
    data[6] ^= 1
    body = bytes(data[:-4])
    data[-4:] = struct.pack('<I', (zlib.crc32(body) ^ 0xFFFFFFFF) & 0xFFFFFFFF)
    with pytest.raises(FirmwareImageError, match='image size'):
        check_image(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu', bytes(data))


@pytest.mark.parametrize('name', ['duckypad_v3.0.4.bin', 'DPP_FW_3.0.4_0.bin', 'duckypad_3.0.4.dfu'])
def test_a_2020_file_with_another_name_is_refused(name: str) -> None:
    with pytest.raises(FirmwareImageError, match=r'duckypad_v<version>\.dfu'):
        check_image(DP_MODEL_OG_DUCKYPAD, name, dfuse_file())


def test_an_unknown_model_is_refused_before_the_file_is_read() -> None:
    with pytest.raises(FirmwareImageError, match='unknown duckyPad model 99'):
        check_image(99, 'x.bin', b'')


def test_the_version_in_a_name_is_parsed_per_model() -> None:
    assert fw_image.version_in_name(DP_MODEL_DUCKYPAD_PRO, 'DPP_FW_3.3.5_7e717835.bin') == '3.3.5'
    assert fw_image.version_in_name(DP_MODEL_OG_DUCKYPAD, 'duckypad_v3.0.4.dfu') == '3.0.4'
    assert fw_image.version_in_name(DP_MODEL_OG_DUCKYPAD, 'DPP_FW_3.3.5_7e717835.bin') is None
