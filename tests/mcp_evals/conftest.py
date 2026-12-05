"""Put ``tools/mcp_evals`` on the path: the harness is a script folder, not a package."""

import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools' / 'mcp_evals'))
