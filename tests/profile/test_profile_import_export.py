"""Export (save all to temp_dir, zip the selection) and import of profile zips.

Goldens: tests/fixtures/profile/goldens/export/<tree>.json. Hand-built import
archives (errors, a bare ``profile`` folder, Pro key numbering) are pinned by
``IMPORT_ARCHIVES`` in ``test_profile_scenarios.py``.
"""

import zipfile
from pathlib import Path

import pytest
from app_state_support import make_session
from profile_services import ExportJob, service_export, service_import
from profile_support import (
    TREE_SOURCES,
    TREES,
    check_golden,
    file_entry,
    load_tree,
    make_setting,
    model_snapshot,
    tree_snapshot,
)
from save_fakes import GuiStub, make_save_run

from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain.dp_constants import MAX_PROFILE_NAME_LEN
from dpconfig.domain.duck_objs import dp_profile
from dpconfig.service_layer import save_flow


EXPORT_SELECTIONS = {'pro_typical': (0, 2, 99), 'dp20_typical': (1,)}


def _zip_snapshot(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path) as zf:
        return {info.filename: file_entry(zf.read(info), info.filename) for info in sorted(zf.infolist(), key=str)}


def _export(tree: str, tmp_path: Path) -> dict[str, object]:
    profiles, setting = load_tree(TREES / tree, TREE_SOURCES[tree])
    job = ExportJob(EXPORT_SELECTIONS[tree], str(tmp_path / 'temp_dir'), str(tmp_path / 'zips'))
    Path(job.output_dir).mkdir()
    service_export(profiles, setting, job)
    zips = {p.name: _zip_snapshot(p) for p in sorted(Path(job.output_dir).iterdir())}
    imported = {}
    for name in zips:
        import_dir = tmp_path / 'import' / name
        profile = service_import(str(Path(job.output_dir) / name), str(import_dir))
        imported[name] = model_snapshot([profile], make_setting(), import_dir)
    return {
        'zips': zips,
        # The export saves every profile here and re-points profile.path (B43, kept).
        'temp_dir': tree_snapshot(Path(job.temp_dir_path)),
        'model_after_export': model_snapshot(profiles, setting, Path(job.temp_dir_path)),
        'imported': imported,
    }


@pytest.mark.parametrize('tree', sorted(EXPORT_SELECTIONS))
def test_export_and_reimport_match_golden(tree: str, tmp_path: Path) -> None:
    check_golden(f'export/{tree}.json', _export(tree, tmp_path))


def _import_named(tmp_path: Path, name: str) -> tuple[list[str], list[str]]:
    """Import a zip whose profile folder extracted as ``profile_<name>``: the profile names after, and the errors."""
    profile = dp_profile()
    profile.name = name
    gui = GuiStub(open_path='p.zip')
    state = make_session(profiles=[])
    run = make_save_run(tmp_path, gui, state, import_zip=lambda zip_path, temp_dir, model: profile)
    save_flow.import_profile(state, run.ports)
    return [str(each.name) for each in state.profiles], gui.errors


@pytest.mark.parametrize('name', ['a:b', 'a<b', 'a>b', 'a"b', 'a\\b', 'a|b', 'a?b', 'a*b'])
def test_import_refuses_a_name_new_and_rename_would_change(tmp_path: Path, name: str) -> None:
    """B191: on macOS and Linux zipfile extracts ``profile_a:b`` as it is; the card has no folder for that name."""
    assert clean_input(name, MAX_PROFILE_NAME_LEN) != name
    names, errors = _import_named(tmp_path, name)
    assert names == []
    assert len(errors) == 1
    assert f'"{name}"' in errors[0]


def test_import_keeps_a_name_new_and_rename_keep(tmp_path: Path) -> None:
    assert clean_input('a_b', MAX_PROFILE_NAME_LEN) == 'a_b'
    assert _import_named(tmp_path, 'a_b') == (['a_b'], [])
