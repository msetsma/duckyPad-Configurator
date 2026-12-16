"""F8 S2: ``push_stages.prepare`` and ``write`` with ports the caller passes, as F8's Deploy calls them.

Over the record fakes only. ``prepare`` holds the one-core lock for its whole ``with`` block, so a caller
can look at the loaded target before ``write``.
"""

import shutil
from pathlib import Path

from profile_support import TREES

from cli.push_fakes import FakePad, pad_info
from dpconfig.entrypoints.cli.headless import ConsoleLabel, ConsoleStatus, HeadlessDialogs, HeadlessGrid
from dpconfig.entrypoints.common.push_stages import DONE_STATUS, PushRequest, PushUi, prepare, write


def _ui(status: ConsoleStatus) -> PushUi:
    return PushUi(dialogs=HeadlessDialogs(yes=True), status=status, grid=HeadlessGrid(), label=ConsoleLabel())


def test_prepare_holds_the_lock_and_loads_the_folder_before_write_saves_it(tmp_path: Path) -> None:
    card = shutil.copytree(TREES / 'pro_typical', tmp_path / 'card')
    pad = FakePad(tmp_path=tmp_path, card=card, scan=[pad_info()])
    folder = shutil.copytree(TREES / 'pro_typical', tmp_path / 'folder')
    (folder / 'profile_Coding' / 'key2.txt').write_text('STRING pushed\n', encoding='utf-8')
    before = (card / 'profile_Coding' / 'key2.txt').read_bytes()
    status = ConsoleStatus()

    with prepare(PushRequest(folder=str(folder)), pad.adapters(), _ui(status)) as target:
        assert target is not None
        assert pad.lock_calls == ['lock']
        assert (card / 'profile_Coding' / 'key2.txt').read_bytes() == before
        assert [str(profile.name) for profile in target.session.profiles] == ['Coding', 'Media', 'Gaming']
        write(target)

    assert pad.lock_calls == ['lock', 'unlock']
    assert status.get() == DONE_STATUS
    assert (card / 'profile_Coding' / 'key2.txt').read_text(encoding='utf-8') == 'STRING pushed\n'
