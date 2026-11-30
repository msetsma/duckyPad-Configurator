"""The one rule for when a key script counts as empty (B48).

The editor, the Save compile and the profile writer all ask this question; a
script of only spaces, tabs and newlines has nothing to run, so it is empty.
"""

__all__ = ['is_blank_script']


def is_blank_script(script: str) -> bool:
    """Return True when ``script`` holds only whitespace (spaces, tabs, newlines)."""
    return not script.strip()
