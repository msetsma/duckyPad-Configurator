"""Export (save all to temp_dir, zip the selection) and import of profile zips.

Goldens: tests/fixtures/profile/goldens/export/<tree>.json.
"""

import zipfile
from pathlib import Path

import pytest
from profile_services import ExportJob, service_export, service_import
from profile_support import (
    POSIX_UTF8,
    TREE_SOURCES,
    TREES,
    check_golden,
    file_entry,
    key_at,
    load_tree,
    make_setting,
    model_snapshot,
    tree_snapshot,
)

from domain_errors import ProfileImportError


# Tree -> profile indices selected in the export dialog (out-of-range ones are skipped).
EXPORT_SELECTIONS = {'pro_typical': (0, 2, 99), 'dp20_typical': (1,)}


def _zip_snapshot(zip_path: Path) -> dict[str, object]:
    # Zip bytes hold timestamps, so only member names and contents are compared.
    with zipfile.ZipFile(zip_path) as zf:
        return {info.filename: file_entry(zf.read(info), info.filename) for info in sorted(zf.infolist(), key=str)}


def _export(tree: str, tmp_path: Path) -> dict[str, object]:
    profiles, setting = load_tree(TREES / tree, TREE_SOURCES[tree])
    job = ExportJob(EXPORT_SELECTIONS[tree], str(tmp_path / 'temp_dir'), str(tmp_path / 'zips'))
    Path(job.output_dir).mkdir()
    service_export(profiles, setting, job, POSIX_UTF8)
    zips = {p.name: _zip_snapshot(p) for p in sorted(Path(job.output_dir).iterdir())}
    imported = {}
    for name in zips:
        import_dir = tmp_path / 'import' / name
        profile = service_import(str(Path(job.output_dir) / name), str(import_dir))
        imported[name] = model_snapshot([profile], make_setting(), import_dir)
    return {
        'zips': zips,
        # B43: export saves every profile into temp_dir and re-points profile.path there.
        'temp_dir': tree_snapshot(Path(job.temp_dir_path)),
        'model_after_export': model_snapshot(profiles, setting, Path(job.temp_dir_path)),
        'imported': imported,
    }


@pytest.mark.parametrize('tree', sorted(EXPORT_SELECTIONS))
def test_export_and_reimport_match_golden(tree: str, tmp_path: Path) -> None:
    check_golden(f'export/{tree}.json', _export(tree, tmp_path))


def _write_zip(path: Path, members: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, 'w') as zf:
        for name, text in members.items():
            zf.writestr(name, text)
    return path


def test_import_without_profile_folder_fails(tmp_path: Path) -> None:
    archive = _write_zip(tmp_path / 'x.zip', {'other/config.txt': 'z1 A\n'})
    with pytest.raises(ProfileImportError) as info:
        service_import(str(archive), str(tmp_path / 'temp'))
    assert str(info.value) == 'Import Failed:\n\nProfile not found'


def test_import_too_many_members_fails(tmp_path: Path) -> None:
    archive = _write_zip(tmp_path / 'x.zip', {f'profile_A/f{i}.txt': '' for i in range(257)})
    with pytest.raises(ProfileImportError) as info:
        service_import(str(archive), str(tmp_path / 'temp'))
    assert str(info.value) == 'Import Failed:\n\nToo many files in zip archive'


def test_import_bare_profile_folder_is_named_profile(tmp_path: Path) -> None:
    """A folder named exactly 'profile' imports with name 'profile' (never 'Invalid Profile')."""
    archive = _write_zip(tmp_path / 'x.zip', {'profile/config.txt': 'z1 A\n', 'profile/key1.txt': 'STRING a\n'})
    profile = service_import(str(archive), str(tmp_path / 'temp'))
    assert profile.name == 'profile'
    assert key_at(profile, 0).script == 'STRING a\n'


def test_import_reads_pro_layout(tmp_path: Path) -> None:
    """Import assumes Pro numbering: key4 stays in slot 3 even for a 2020-made folder."""
    archive = _write_zip(tmp_path / 'x.zip', {'profile_X/config.txt': 'z4 Four\n', 'profile_X/key4.txt': 'STRING 4\n'})
    profile = service_import(str(archive), str(tmp_path / 'temp'))
    assert [i for i, k in enumerate(profile.keylist) if k is not None] == [3]
