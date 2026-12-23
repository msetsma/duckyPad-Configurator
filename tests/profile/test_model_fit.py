"""dpc-7yv: the app never uses one duckyPad model's profiles on the other (owner decision 2026-12-23).

A duckyPad 2020 and a duckyPad Pro are not compatible. A tree loaded for a 2020 that holds a Pro's key
numbers is refused, and so is a profile ``.zip`` exported for the other model.
"""

import zipfile
from pathlib import Path

import pytest
from profile_support import TREES

from dpconfig.adapters import profile_store, profile_transfer
from dpconfig.adapters.shared import zip_directory
from dpconfig.domain.device_model import DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD
from dpconfig.domain.domain_errors import ProfileImportError, ProfileLoadError


PRO, DP20 = DP_MODEL_DUCKYPAD_PRO, DP_MODEL_OG_DUCKYPAD


def test_a_pro_tree_loaded_for_a_2020_is_refused_and_names_both_models() -> None:
    """The Pro tree has key 20; a 2020 has keys 1 to 15, so its layout would drop that key (dpc-ig6)."""
    with pytest.raises(ProfileLoadError) as caught:
        profile_store.load_tree(str(TREES / 'pro_typical'), is_dir_for_dp24=False)
    text = str(caught.value)
    assert 'for a duckyPad Pro, not a duckyPad 2020' in text
    assert 'profile Coding has key 20' in text


def test_a_2020_tree_still_loads_for_a_2020() -> None:
    loaded = profile_store.load_tree(str(TREES / 'dp20_typical'), is_dir_for_dp24=False)
    assert loaded.profiles


def _profile_dir(tmp_path: Path, config: str) -> Path:
    folder = tmp_path / 'src' / 'profile_A'
    folder.mkdir(parents=True)
    (folder / 'config.txt').write_text(config, encoding='utf-8')
    for number in (int(line.split()[0][1:]) for line in config.splitlines() if line.startswith('z')):
        (folder / f'key{number}.txt').write_text('STRING hi\n', encoding='utf-8')
    return folder


def _exported(tmp_path: Path, model: int, config: str = 'z1 One\n') -> str:
    """A zip as Export writes it for a ``model`` session: the Pro layout, marked with the model."""
    zip_path = str(tmp_path / 'exported.zip')
    profile_transfer.zip_profile_folder(str(_profile_dir(tmp_path, config)), zip_path, model)
    return zip_path


def _unmarked(tmp_path: Path, config: str) -> str:
    """A zip an older version exported, or one zipped by hand: no model mark."""
    zip_path = str(tmp_path / 'old.zip')
    zip_directory(str(_profile_dir(tmp_path, config)), zip_path)
    return zip_path


@pytest.mark.parametrize('model', [PRO, DP20], ids=['pro', 'dp20'])
def test_an_export_imports_on_its_own_model(tmp_path: Path, model: int) -> None:
    profile = profile_transfer.import_profile_zip(_exported(tmp_path, model), str(tmp_path / 'tmp'), model)
    assert profile.name == 'A'


@pytest.mark.parametrize(
    ('made_for', 'target', 'names'),
    [(DP20, PRO, ('duckyPad 2020', 'duckyPad Pro')), (PRO, DP20, ('duckyPad Pro', 'duckyPad 2020'))],
    ids=['dp20_on_pro', 'pro_on_dp20'],
)
def test_an_export_for_the_other_model_is_refused(
    tmp_path: Path, made_for: int, target: int, names: tuple[str, str]
) -> None:
    with pytest.raises(ProfileImportError) as caught:
        profile_transfer.import_profile_zip(_exported(tmp_path, made_for), str(tmp_path / 'tmp'), target)
    assert f'exported from a {names[0]}, and the open profiles are for a {names[1]}' in str(caught.value)


def test_the_export_mark_is_the_zip_comment(tmp_path: Path) -> None:
    with zipfile.ZipFile(_exported(tmp_path, DP20)) as zipf:
        assert zipf.comment == b'duckyPad model: 2020'


def test_an_unmarked_zip_with_pro_only_keys_is_refused_on_a_2020(tmp_path: Path) -> None:
    """An unmarked zip has the Pro layout; key 4 (column 4) and key 21 (an encoder) have no 2020 key."""
    zip_path = _unmarked(tmp_path, 'z1 One\nz4 Four\nz21 Knob\n')
    with pytest.raises(ProfileImportError) as caught:
        profile_transfer.import_profile_zip(zip_path, str(tmp_path / 'tmp'), DP20)
    assert 'keys a duckyPad 2020 does not have (Pro keys 4, 21), so it is for a duckyPad Pro' in str(caught.value)


@pytest.mark.parametrize('target', [PRO, DP20], ids=['pro', 'dp20'])
def test_an_unmarked_zip_that_fits_a_2020_imports_on_either_model(tmp_path: Path, target: int) -> None:
    """Older exports of a 2020 profile have no mark: one whose keys all fit a 2020 still imports."""
    zip_path = _unmarked(tmp_path, 'z1 One\nz5 Five\n')
    assert profile_transfer.import_profile_zip(zip_path, str(tmp_path / 'tmp'), target).name == 'A'


def test_an_unmarked_pro_zip_imports_on_a_pro(tmp_path: Path) -> None:
    zip_path = _unmarked(tmp_path, 'z4 Four\nz21 Knob\n')
    assert profile_transfer.import_profile_zip(zip_path, str(tmp_path / 'tmp'), PRO).name == 'A'
