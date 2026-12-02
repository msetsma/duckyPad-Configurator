"""Process-wide setup the app runs at import of ``duckypad_config`` (step L1b, from ``shared``).

``configure_process`` points OpenSSL at certifi's CA bundle (``SSL_CERT_FILE``)
and prints the DSVM reminder line, which ``shared`` did at its first import.
"""

import os

import certifi

from dpconfig.adapters.console_log import console


__all__ = ['DSVM_REMINDER', 'configure_process']

DSVM_REMINDER = "NOTE TO MYSELF: Don't forget to include latest DSVM compiler! Copy and replace."


def configure_process() -> None:
    """Set ``SSL_CERT_FILE`` to certifi's bundle and print the DSVM reminder."""
    os.environ['SSL_CERT_FILE'] = certifi.where()
    console.info('%s', DSVM_REMINDER)
