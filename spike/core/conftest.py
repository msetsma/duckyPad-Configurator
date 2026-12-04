"""Puts ``tests/profile`` (the record fakes) on the import path of the spike tests."""

import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tests' / 'profile'))
