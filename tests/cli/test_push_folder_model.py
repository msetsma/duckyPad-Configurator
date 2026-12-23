"""dpc-7yv: ``push`` takes the model a folder says it is for (its name, its ``pad.json``) and refuses the other model."""

import shutil
from pathlib import Path

import pytest
from profile_support import TREES

from cli.push_fakes import FakePad, pad_info
from dpconfig.adapters.pad_copy_store import PadCopyStore, PadModel
from dpconfig.domain.device_model import DP_MODEL_OG_DUCKYPAD
from dpconfig.entrypoints.cli.push import PushError, PushRequest, push


DP20_BACKUP = 'duckyPad_backup_2026-12-10T08-00-00'
PRO_BACKUP = 'duckyPad_Pro_backup_2026-12-10T08-00-00'
SERIAL = '000000A1'


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob('*')) if p.is_file()}


def _pad(tmp_path: Path, model: str) -> FakePad:
    tree, scan = ('pro_typical', pad_info()) if model == 'pro' else ('dp20_typical', pad_info(DP_MODEL_OG_DUCKYPAD))
    card = tmp_path / 'card'
    shutil.copytree(TREES / tree, card)
    return FakePad(tmp_path=tmp_path, card=card, scan=[scan])


def _named(tmp_path: Path, name: str, tree: str) -> Path:
    """A folder called ``name`` that holds ``tree``; a 2020 tree's keys 1 to 15 also fit a Pro."""
    folder = tmp_path / 'from' / name
    shutil.copytree(TREES / tree, folder)
    return folder


def _pad_copy(tmp_path: Path, model: PadModel, serial: str | None = SERIAL) -> Path:
    """A pad copy of ``model`` (folder ``<model>-<serial>``, or ``new-1``) that holds the 2020 tree."""
    copy = PadCopyStore(tmp_path / 'library').create(model, serial=serial)
    shutil.copytree(TREES / 'dp20_typical', copy.folder, dirs_exist_ok=True)
    return copy.folder


def _sources(tmp_path: Path, which: str) -> tuple[Path, str]:
    """The folder to push and the model of the pad it is pushed to, which is the other model."""
    if which == 'dp20 backup':
        return _named(tmp_path, DP20_BACKUP, 'dp20_typical'), 'pro'
    if which == 'dp20 device copy':
        return _named(tmp_path, f'{DP20_BACKUP}_2_device_before_save', 'dp20_typical'), 'pro'
    if which == 'dp20 pad copy':
        return _pad_copy(tmp_path, '2020'), 'pro'
    if which == 'pro backup':
        return _named(tmp_path, PRO_BACKUP, 'dp20_typical'), '2020'
    return _pad_copy(tmp_path, 'pro', serial=None), '2020'


SOURCES = ['dp20 backup', 'dp20 device copy', 'dp20 pad copy', 'pro backup', 'unlinked pro pad copy']


@pytest.mark.parametrize('which', SOURCES)
def test_a_folder_that_says_its_model_is_refused_on_the_other_model(tmp_path: Path, which: str) -> None:
    """No ``--folder-model``: the folder's name or ``pad.json`` tells its model, and nothing is written."""
    folder, target = _sources(tmp_path, which)
    pad = _pad(tmp_path, target)
    card = _tree(pad.card)

    with pytest.raises(PushError, match='and the target is a duckyPad'):
        push(PushRequest(folder=str(folder), yes=True), pad.adapters())

    assert _tree(pad.card) == card
    assert not {'hid_sync', 'eject'} & set(pad.calls)


@pytest.mark.parametrize('which', SOURCES)
def test_with_model_the_folder_is_refused_before_the_scan(tmp_path: Path, which: str) -> None:
    folder, target = _sources(tmp_path, which)
    pad = _pad(tmp_path, target)

    with pytest.raises(PushError, match='and the target is a duckyPad'):
        push(PushRequest(folder=str(folder), model=target, yes=True), pad.adapters())

    assert pad.calls == []


def test_a_to_folder_target_is_refused_before_the_scan(tmp_path: Path) -> None:
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')
    to = _named(tmp_path, 'target', 'pro_typical')
    before = _tree(to)
    pad = _pad(tmp_path, 'pro')

    with pytest.raises(PushError, match='is for a duckyPad 2020, and the target is a duckyPad Pro'):
        push(PushRequest(folder=str(folder), model='pro', to_folder=str(to), yes=True), pad.adapters())

    assert (_tree(to), pad.calls) == (before, [])


def test_a_to_folder_that_says_the_other_model_is_refused(tmp_path: Path) -> None:
    """The target folder's own name tells it is a Pro's, so ``--model 2020`` does not make it a 2020."""
    folder = _named(tmp_path, 'plain', 'dp20_typical')
    to = _named(tmp_path, PRO_BACKUP, 'dp20_typical')
    before = _tree(to)

    with pytest.raises(PushError):
        push(
            PushRequest(folder=str(folder), model='2020', to_folder=str(to), yes=True),
            _pad(tmp_path, '2020').adapters(),
        )

    assert _tree(to) == before


def test_a_folder_model_that_contradicts_the_folder_is_refused_before_the_scan(tmp_path: Path) -> None:
    pad = _pad(tmp_path, 'pro')
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')

    with pytest.raises(PushError) as caught:
        push(PushRequest(folder=str(folder), folder_model='pro', yes=True), pad.adapters())

    assert 'duckyPad 2020' in str(caught.value)
    assert '--folder-model pro' in str(caught.value)
    assert pad.calls == []


def test_a_name_and_pad_json_that_disagree_are_refused_and_both_named(tmp_path: Path) -> None:
    folder = _pad_copy(tmp_path, '2020')
    folder = folder.rename(folder.with_name(f'pro-{SERIAL}'))
    pad = _pad(tmp_path, 'pro')

    with pytest.raises(PushError) as caught:
        push(PushRequest(folder=str(folder), yes=True), pad.adapters())

    assert 'pad.json' in str(caught.value)
    assert 'duckyPad Pro' in str(caught.value)
    assert 'duckyPad 2020' in str(caught.value)
    assert pad.calls == []


@pytest.mark.parametrize('target', ['pro', '2020'])
def test_a_folder_that_says_the_target_model_is_pushed(tmp_path: Path, target: str) -> None:
    name = PRO_BACKUP if target == 'pro' else DP20_BACKUP
    folder = _named(tmp_path, name, 'pro_typical' if target == 'pro' else 'dp20_typical')

    outcome = push(PushRequest(folder=str(folder), yes=True), _pad(tmp_path, target).adapters())

    assert outcome.ok, outcome


def test_a_push_to_a_2020_whose_card_holds_a_pros_key_says_what_to_remove(tmp_path: Path) -> None:
    pad = _pad(tmp_path, '2020')
    with (pad.card / 'profile_Default' / 'config.txt').open('a', encoding='utf-8') as f:
        f.write('z16 Extra\n')
    (pad.card / 'profile_Default' / 'key16.txt').write_text('STRING extra\n', encoding='utf-8')

    outcome = push(PushRequest(folder=str(_named(tmp_path, 'plain', 'dp20_typical')), yes=True), pad.adapters())

    assert not outcome.ok
    [error] = outcome.errors
    assert ('z16' in error, 'card reader' in error, 'Open them as a duckyPad Pro' in error) == (True, True, False)
    assert 'hid_sync' not in pad.calls


@pytest.mark.parametrize('which', SOURCES)
def test_without_model_the_folder_is_refused_right_after_the_scan(tmp_path: Path, which: str) -> None:
    """The scanned pad's model is known before a Pro switches to USB storage or a 2020's card is read."""
    folder, target = _sources(tmp_path, which)
    pad = _pad(tmp_path, target)

    with pytest.raises(PushError, match='and the target is a duckyPad'):
        push(PushRequest(folder=str(folder), yes=True), pad.adapters())

    assert pad.calls == ['scan']


def test_a_backup_pushed_from_inside_or_in_other_case_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``push .`` from inside the backup, ``sub/..``, and the name in other case where case is ignored."""
    folder = _named(tmp_path, DP20_BACKUP, 'dp20_typical')
    (folder / 'sub').mkdir()
    monkeypatch.chdir(folder)
    spelled = ['.', str(folder / 'sub' / '..')]
    if folder.with_name(folder.name.upper()).exists():
        spelled.append(str(folder.with_name(folder.name.upper())))
    for n, path in enumerate(spelled):
        pad = _pad(tmp_path / f'pad{n}', 'pro')
        with pytest.raises(PushError, match='its name says so'):
            push(PushRequest(folder=path, yes=True), pad.adapters())
        assert pad.calls == ['scan'], path


def test_a_users_own_folder_named_like_a_backup_is_pushed_as_the_target(tmp_path: Path) -> None:
    """Only the names Save writes are a sign: ``duckyPad_backup_mine`` holds a Pro's profiles and goes to a Pro."""
    folder = _named(tmp_path, 'duckyPad_backup_mine', 'pro_typical')

    outcome = push(PushRequest(folder=str(folder), yes=True), _pad(tmp_path, 'pro').adapters())

    assert outcome.ok, outcome


@pytest.mark.parametrize(
    ('which', 'said'), [('dp20 backup', 'its name says so'), ('unlinked pro pad copy', 'pad.json')]
)
def test_the_refusal_names_what_told_the_model(tmp_path: Path, which: str, said: str) -> None:
    folder, target = _sources(tmp_path, which)

    with pytest.raises(PushError) as caught:
        push(PushRequest(folder=str(folder), yes=True), _pad(tmp_path, target).adapters())

    assert said in str(caught.value)


def test_a_to_folder_2020_card_with_a_pros_key_says_what_to_remove(tmp_path: Path) -> None:
    to = _named(tmp_path, 'card', 'dp20_typical')
    with (to / 'profile_Default' / 'config.txt').open('a', encoding='utf-8') as f:
        f.write('z16 Extra\n')
    (to / 'profile_Default' / 'key16.txt').write_text('STRING extra\n', encoding='utf-8')
    folder = _named(tmp_path, 'plain', 'dp20_typical')

    outcome = push(
        PushRequest(folder=str(folder), model='2020', to_folder=str(to), yes=True), _pad(tmp_path, '2020').adapters()
    )

    assert not outcome.ok
    [error] = outcome.errors
    assert ('z16' in error, 'remove' in error) == (True, True)
