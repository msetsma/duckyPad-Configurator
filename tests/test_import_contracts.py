"""The import contracts of ``[tool.importlinter]`` in ``pyproject.toml`` hold.

import-linter follows imports transitively, so a forbidden contract also fails when
a module reaches a forbidden one through a chain of imports; the report names every
link with its line number. ``test_layer_contract`` keeps the direct-import checks
and the third-party allow lists per layer, which import-linter cannot express.

It runs in a child process: ``lint_imports`` calls ``logging.config.dictConfig``,
which would disable the loggers the other tests in this process use.
"""

import subprocess
import sys

import tomllib
from src_paths import REPO, SRC
from test_layer_contract import DEVICE_MODULES


PYPROJECT = REPO / 'pyproject.toml'
LINT = (
    'from importlinter.cli import lint_imports; '
    'raise SystemExit(lint_imports(config_filename=sys.argv[1], no_cache=True, no_logo=True))'
)


# @lat: [[architecture#Architecture#Layers#Import contract test]]
def test_import_contracts_hold() -> None:
    result = subprocess.run(
        [sys.executable, '-c', f'import sys; {LINT}', str(PYPROJECT)],
        cwd=SRC,
        capture_output=True,
        text=True,
        encoding='utf-8',
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_mcp_contract_forbids_every_device_module() -> None:
    contracts = tomllib.loads(PYPROJECT.read_text(encoding='utf-8'))['tool']['importlinter']['contracts']
    mcp = next(contract for contract in contracts if contract['id'] == 'mcp-local-only')
    assert set(mcp['forbidden_modules']) == {'hid', 'tkinter', *DEVICE_MODULES}
