"""Export (save all to temp_dir, zip the selection) and import of profile zips.

Goldens: tests/fixtures/profile/goldens/export/<tree>.json. Hand-built import
archives (errors, a bare ``profile`` folder, Pro key numbering) are pinned by
``IMPORT_ARCHIVES`` in ``test_profile_scenarios.py``.
"""

import zipfile
from pathlib import Path

import pytest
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
    service_export(profiles, setting, job)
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
