"""Verification scaffolding for the verify-duckypad-app skill, never imported by the app's code.

dpv.mjs puts this folder on PYTHONPATH and sets DPV_CORE_HOME for the debug shell. Only the Python
core imports sitecustomize, so only the core moves its home folder: its app-data folder (platformdirs
expands %USERPROFILE%) and the pad copy library (~/.duckypad_config) land in the run's home/.
The shell's WebView2 keeps the real USERPROFILE: with it changed, WebView2 ignores --remote-debugging-port.
"""

import os


_home = os.environ.get('DPV_CORE_HOME')
if _home:
    os.environ['USERPROFILE'] = _home
