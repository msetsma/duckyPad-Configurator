"""Process-wide setup each program runs at start (step L1b, from ``shared``).

``configure_process`` points OpenSSL at certifi's CA bundle (``SSL_CERT_FILE``),
which ``shared`` did at its first import.
"""

import os

import certifi


__all__ = ['configure_process']


def configure_process() -> None:
    """Set ``SSL_CERT_FILE`` to certifi's bundle."""
    os.environ['SSL_CERT_FILE'] = certifi.where()
