"""The push tests reuse the tree fixtures of ``tests/profile``, which is a plain folder of modules."""

import sys
from pathlib import Path


PROFILE_TESTS = str(Path(__file__).resolve().parents[1] / 'profile')
if PROFILE_TESTS not in sys.path:
    sys.path.insert(0, PROFILE_TESTS)
