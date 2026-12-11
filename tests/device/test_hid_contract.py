"""The HID contract: the app's opcodes and info-reply parser against both firmware forks.

``tests/fixtures/hid_contract/<model>.json`` holds facts copied from one commit of each firmware
fork (the ``#define`` lines of ``hid_task.h`` and the info reply's ``hid_tx_buf`` lines of
``hid_task.c``) with the repo, commit and source URLs. Refresh it when a fork moves
(docs/device-protocol.md §4.2). Every opcode the app sends must have the same number in each
model's firmware, or be a known gap with the roadmap row that closes it.
"""

import ast
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from device.fake_hid import FakeFirmware, FakeHidBus
from dpconfig.adapters import hid_common, hid_transport


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / 'tests' / 'fixtures' / 'hid_contract'
ROADMAP = ROOT / 'docs' / 'roadmap.md'
DP_CTL = ROOT / 'tools' / 'hw' / 'dp_ctl.py'
MODELS = ('dp20', 'pro')
FRAME_SIZE = 64
OPCODE_BYTE = 2
INFO_OPCODE = 0

_DEFINE = re.compile(r'#define (HID_(?:COMMAND|RESPONSE)_\w+)\s+(\w+)')
_TX_LINE = re.compile(r'hid_tx_buf\[(\d+)\] = (.+?);')

# dp_ctl's own names for the runtime opcodes it sends, and the firmware's names for them.
DP_CTL_NAMES = {
    'GOTO_NUMBER': 'HID_COMMAND_GOTO_PROFILE_BY_NUMBER',
    'PREV': 'HID_COMMAND_PREV_PROFILE',
    'NEXT': 'HID_COMMAND_NEXT_PROFILE',
    'SET_LED': 'HID_COMMAND_SET_LED_SINGLE',
    'SLEEP': 'HID_COMMAND_SLEEP',
    'WAKE': 'HID_COMMAND_WAKEUP',
    'GOTO_NAME': 'HID_COMMAND_GOTO_PROFILE_BY_NAME',
}

# The app's status codes and the firmware's names for them.
STATUS_NAMES = {
    'HID_RESPONSE_OK': hid_common.HID_RESPONSE_OK,
    'HID_RESPONSE_GENERIC_ERROR': hid_common.HID_RESPONSE_ERROR,
    'HID_RESPONSE_BUSY': hid_common.HID_RESPONSE_BUSY,
    'HID_RESPONSE_NO_PROFILE': hid_transport.STATUS_NO_PROFILE,
}


def _contract(model: str) -> dict[str, Any]:
    return json.loads((CONTRACT / f'{model}.json').read_text(encoding='utf-8'))


def _defines(contract: Mapping[str, Any]) -> dict[str, int]:
    found = [_DEFINE.fullmatch(line) for line in contract['defines']]
    assert all(found), 'every fixture line is one #define'
    return {m[1]: int(m[2], 0) for m in found if m}


def _app_opcodes() -> dict[str, int]:
    return {name: getattr(hid_transport, name) for name in hid_transport.__all__ if name.startswith('HID_COMMAND_')}


def _field_of(value: str, model_value: int) -> str | None:
    """Which info-reply field a ``hid_tx_buf[n] = value`` line fills; None for the report ID."""
    if value.startswith('fw_version_'):
        return 'version'
    if value == 'HID_RESPONSE_OK':
        return 'status'
    if value == str(model_value):
        return 'model'
    if 'get_uuid' in value or 'esp_mac_addr' in value:
        return 'serial'
    return None


def _host_bytes_from_firmware(info: Mapping[str, Any]) -> dict[str, list[int]]:
    """The host byte of each field, from the firmware's ``hid_tx_buf`` lines and its report-ID offset."""
    fields: dict[str, list[int]] = {}
    for line in info['lines']:
        match = _TX_LINE.match(line)
        assert match, line
        field = _field_of(match[2], info['model_value'])
        if field is not None:
            fields[field] = [*fields.get(field, []), int(match[1]) + info['tx_buf_to_host_offset']]
    return fields


def _reply(host_bytes: Mapping[str, list[int]], model_value: int) -> list[int]:
    """A 64-byte info reply as the host reads it, with distinct values in the version and serial bytes."""
    reply = [0] * FRAME_SIZE
    reply[0] = 4
    for index, byte in zip(host_bytes['version'], (3, 7, 101), strict=True):
        reply[index] = byte
    for index, byte in zip(host_bytes['serial'], (0xDE, 0xAD, 0xBE, 0xEF), strict=True):
        reply[index] = byte
    reply[host_bytes['model'][0]] = model_value
    reply[host_bytes['status'][0]] = hid_common.HID_RESPONSE_OK
    return reply


@pytest.mark.parametrize('model', MODELS)
def test_fixture_names_its_fork_commit(model: str) -> None:
    firmware = _contract(model)['firmware']
    assert firmware['repo'].startswith('msetsma/')
    assert re.fullmatch(r'[0-9a-f]{40}', firmware['commit'])
    for source in ('defines_from', 'info_reply_from'):
        assert f'github.com/{firmware["repo"]}/blob/{firmware["commit"]}/' in firmware[source]


@pytest.mark.parametrize('model', MODELS)
def test_every_app_opcode_matches_the_firmware_or_is_a_known_gap(model: str) -> None:
    contract = _contract(model)
    firmware = _defines(contract)
    gaps = contract['known_gaps']
    for name, number in _app_opcodes().items():
        if name in gaps:
            continue
        assert firmware.get(name) == number, f'{name} = {number} in the app, {firmware.get(name)} in {model} firmware'


@pytest.mark.parametrize('model', MODELS)
def test_known_gaps_are_still_gaps_with_an_open_roadmap_row(model: str) -> None:
    """A gap the fork closed fails here: remove it from known_gaps and check the number."""
    contract = _contract(model)
    firmware = _defines(contract)
    roadmap = ROADMAP.read_text(encoding='utf-8')
    for name, row in contract['known_gaps'].items():
        assert name in _app_opcodes(), f'{name} is not an app opcode'
        assert name not in firmware, f'{model} firmware now has {name}: drop it from known_gaps'
        assert f'| {row}. ' in roadmap, f'{row} is not an open row of docs/roadmap.md'


@pytest.mark.parametrize('model', MODELS)
def test_info_query_and_rtc_opcodes_match_the_firmware(model: str, hid_bus: FakeHidBus) -> None:
    firmware = _defines(_contract(model))
    assert hid_common.get_empty_pc_to_duckypad_buf()[OPCODE_BYTE] == INFO_OPCODE == firmware['HID_COMMAND_GET_INFO']
    hid_bus.add_device(b'pad', FakeFirmware())
    hid_common.duckypad_sync_rtc(b'pad')
    (frame,) = hid_bus.writes()
    assert bytes.fromhex(frame)[OPCODE_BYTE] == firmware['HID_COMMAND_SET_RTC']


@pytest.mark.parametrize('model', MODELS)
def test_status_codes_match_the_firmware(model: str) -> None:
    firmware = _defines(_contract(model))
    assert {name: firmware[name] for name in STATUS_NAMES} == STATUS_NAMES


def _dp_ctl_constants() -> dict[str, int]:
    tree = ast.parse(DP_CTL.read_text(encoding='utf-8'))
    found: dict[str, int] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Tuple)
            and isinstance(node.value, ast.Tuple)
        ):
            pairs = zip(node.targets[0].elts, node.value.elts, strict=True)
            found |= {
                t.id: v.value
                for t, v in pairs
                if isinstance(t, ast.Name) and isinstance(v, ast.Constant) and isinstance(v.value, int)
            }
    return {name: value for name, value in found.items() if name in DP_CTL_NAMES}


@pytest.mark.parametrize('model', MODELS)
def test_dp_ctl_opcodes_match_the_firmware(model: str) -> None:
    firmware = _defines(_contract(model))
    constants = _dp_ctl_constants()
    assert set(constants) == set(DP_CTL_NAMES)
    assert {DP_CTL_NAMES[name]: value for name, value in constants.items()} == {
        firmware_name: firmware[firmware_name] for firmware_name in DP_CTL_NAMES.values()
    }


@pytest.mark.parametrize('model', MODELS)
def test_fixture_host_bytes_follow_the_firmware_lines(model: str) -> None:
    """The Pro fills the version at hid_tx_buf[2..4]: TinyUSB puts the report ID in front, so the host reads [3..5]."""
    info = _contract(model)['info_reply']
    assert _host_bytes_from_firmware(info) == info['host_bytes']


@pytest.mark.parametrize('model', MODELS)
def test_info_parser_reads_the_bytes_the_firmware_fills(model: str) -> None:
    contract = _contract(model)
    info = contract['info_reply']
    reply = _reply(info['host_bytes'], info['model_value'])
    parsed = hid_common.make_dp_info_dict(reply, b'pad')
    assert info['model_value'] == contract['model']
    assert parsed['fw_version'] == '3.7.101'
    assert parsed['dp_model'] == contract['model']
    assert parsed['serial'] == 'DEADBEEF'


@pytest.mark.parametrize('model', MODELS)
def test_planned_fork_additions_fit_the_contract(model: str) -> None:
    """RELOAD_PROFILES and the capability and fork API bytes: free on stock firmware, or the planned value."""
    contract = _contract(model)
    firmware = _defines(contract)
    planned = contract['planned']
    taken = set(firmware.values())
    for name, number in planned['opcodes'].items():
        full_name = f'HID_COMMAND_{name}'
        assert firmware.get(full_name, number) == number
        assert full_name in firmware or number not in taken
    stock = {byte for field in contract['info_reply']['host_bytes'].values() for byte in field}
    for byte in planned['host_bytes'].values():
        assert byte not in stock
        assert byte < FRAME_SIZE


@pytest.mark.parametrize('model', MODELS)
def test_info_parser_reads_the_planned_fork_bytes(model: str) -> None:
    """The capability bits and the fork API version at the bytes both fork plans name; 0 on stock firmware."""
    contract = _contract(model)
    info = contract['info_reply']
    planned = contract['planned']['host_bytes']
    assert (planned['capability_bits'], planned['fork_api_version']) == (
        hid_common.INFO_CAPABILITIES_BYTE,
        hid_common.INFO_FORK_API_BYTE,
    )
    stock = _reply(info['host_bytes'], info['model_value'])
    parsed_stock = hid_common.make_dp_info_dict(stock, b'pad')
    assert (parsed_stock['capabilities'], parsed_stock['fork_api']) == (0, 0)
    fork = list(stock)
    fork[planned['capability_bits']] = 0b11
    fork[planned['fork_api_version']] = 1
    parsed = hid_common.make_dp_info_dict(fork, b'pad')
    assert (parsed['capabilities'], parsed['fork_api']) == (0b11, 1)
