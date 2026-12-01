"""Step 6: compile_all_scripts preprocesses the user header and stdlib once per Save.

Every compile still works on its own deep copy of that import dict (B2 stays
fixed), so the bytecode equals compiling each key on its own.
"""

import pytest
from profile_support import key_at, make_setting

import compile_service
import dsvm_preprocessor
import duck_objs
from domain_errors import CompileError


STDLIB_PRESS = 'USE_STDLIB\nMEMSET(0, 0, 4)\n'
STDLIB_RELEASE = 'USE_STDLIB\nMEMSET(8, 1, 2)\n'
KEYS = {
    0: (STDLIB_PRESS, STDLIB_RELEASE),
    1: (STDLIB_RELEASE, ''),
    4: ('USE_STDLIB\nVAR m = MAX(3, 9)\n', STDLIB_PRESS),
    7: ('STRING plain\n', ''),
}


def _profile(name: str) -> duck_objs.dp_profile:
    profile = duck_objs.dp_profile()
    profile.name = name
    for slot, (press, release) in KEYS.items():
        profile.add_key_if_doesnt_exist(slot)
        key = key_at(profile, slot)
        key.name = f'K{slot + 1}'
        key.script = press
        key.script_on_release = release
    return profile


def _count_preprocess(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = dsvm_preprocessor.preprocess_import_str_dict

    def counting(import_str_dict: dict[str, list[str]]) -> dict[str, list[object]]:
        calls.append(1)
        return real(import_str_dict)

    monkeypatch.setattr(dsvm_preprocessor, 'preprocess_import_str_dict', counting)
    return calls


def _bytecode(profiles: list[duck_objs.dp_profile]) -> list[tuple[bytes | None, bytes | None]]:
    return [
        (key.binary_array, key.binary_array_on_release)
        for profile in profiles
        for key in profile.keylist
        if key is not None
    ]


def test_imports_built_once_per_save(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _count_preprocess(monkeypatch)
    compile_service.compile_all_scripts([_profile('A'), _profile('B')], make_setting())
    assert len(calls) == 1


def test_no_keys_builds_no_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _count_preprocess(monkeypatch)
    compile_service.compile_all_scripts([duck_objs.dp_profile()], make_setting())
    assert calls == []


def test_shared_imports_give_the_same_bytes_as_per_key_imports() -> None:
    # B2: one shared import dict must compile exactly like a fresh one per key.
    together = [_profile('A'), _profile('B')]
    compile_service.compile_all_scripts(together, make_setting())
    alone = [_profile('A'), _profile('B')]
    for profile in alone:
        for key in profile.keylist:
            if key is not None:
                compile_service.compile_key(key, make_setting())
    assert _bytecode(together) == _bytecode(alone)
    assert all(press is not None for press, _ in _bytecode(together))


def test_compile_key_uses_a_prebuilt_import_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    setting = make_setting()
    imports = compile_service.build_import_dict(setting)
    calls = _count_preprocess(monkeypatch)
    first = _profile('A')
    for slot in KEYS:
        compile_service.compile_key(key_at(first, slot), setting, imports)
    assert calls == []
    second = _profile('A')
    for slot in KEYS:
        compile_service.compile_key(key_at(second, slot), setting)
    assert _bytecode([first]) == _bytecode([second])


def test_import_build_failure_still_names_the_first_key(monkeypatch: pytest.MonkeyPatch) -> None:
    # The import dict is built when the first key compiles, so a failure there
    # keeps the dialog text that names that key.
    def broken(import_str_dict: dict[str, list[str]]) -> dict[str, list[object]]:
        raise ValueError(f'bad header {sorted(import_str_dict)}')

    monkeypatch.setattr(dsvm_preprocessor, 'preprocess_import_str_dict', broken)
    profile = _profile('P')
    with pytest.raises(CompileError) as info:
        compile_service.compile_all_scripts([profile], make_setting())
    assert str(info.value).startswith('ERROR on Profile [P] Key [K1]:\n-------\nbad header')
