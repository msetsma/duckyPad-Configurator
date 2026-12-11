"""``app/release-notes.md``: the text the release workflow puts first on a new-app release page (F2 phase 6.1)."""

import re

from src_paths import REPO

from dpconfig.service_layer import connect_prompts


NOTES = REPO / 'app' / 'release-notes.md'
WORKFLOW = REPO / '.github' / 'workflows' / 'release.yml'
RULE_LINK = re.compile(r'blob/@TAG@/(tools/hw/[^)]+)\)')


def _notes() -> str:
    return NOTES.read_text(encoding='utf-8')


def test_the_workflow_uses_the_notes_and_fills_in_the_tag() -> None:
    workflow = WORKFLOW.read_text(encoding='utf-8')
    assert 'app/release-notes.md' in workflow
    assert 's/@TAG@/$GITHUB_REF_NAME/g' in workflow


def test_every_os_has_its_install_section() -> None:
    headings = re.findall(r'^### (.+)$', _notes(), flags=re.MULTILINE)
    assert headings == ['What changed from the original app', 'Windows', 'macOS (Apple Silicon)', 'Linux (untested)']


def test_the_overview_link_names_a_file_in_the_repo() -> None:
    """F23: the short list of changes links to the plain-language overview."""
    links = re.findall(r'blob/@TAG@/(docs/[^)]+)\)', _notes())
    assert links == ['docs/fork-overview.md']
    assert (REPO / links[0]).is_file()


def test_the_unsigned_app_steps_are_there() -> None:
    """README §4 (D5): SmartScreen on Windows, Open Anyway and the Input Monitoring grant on macOS."""
    notes = _notes()
    for step in ('**Run anyway**', '**Open Anyway**', '**Input Monitoring**'):
        assert step in notes


def test_the_udev_rule_link_names_a_file_in_the_repo() -> None:
    links = RULE_LINK.findall(_notes())
    assert links == ['tools/hw/41-duckypad.rules']
    assert (REPO / links[0]).is_file()


def test_the_linux_section_says_the_package_installs_the_rule() -> None:
    """F2 5.4: the .deb and .rpm install the rule where the core's Connect hint says it is."""
    linux = _notes().split('### Linux (untested)', 1)[1]
    assert f'as `{connect_prompts.UDEV_RULE_PATH}`' in linux
    assert 'Removing the package removes the rule.' in linux
