"""Put ``tools/release`` on the path: the release tooling is a script folder, not a package."""

import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools' / 'release'))
