"""What Save would keep of the model, as one comparable record (B40): the base of the unsaved-changes prompt.

``session.Session`` takes a ``ModelSnapshot`` after a load and after a Save and
compares it when the window closes. Left out: what Save, Export or a compile set
(key indexes, paths, bytecode), the load report's fields and the stdlib (a cache).

Selecting a key puts its name and script through the text boxes, whose
``<<Modified>>`` handlers store them back cleaned: the name cut to the label
limit, the script with one line break at its end. Names and scripts are
therefore compared as the boxes show them. An unnamed label line is the same as
an empty one, and no header the same as one empty line (opening and closing the
header window stores that).
"""

from dataclasses import dataclass

from dpconfig.adapters.profile_store import clean_input
from dpconfig.domain.dp_constants import KEY_NAME_MAX_CHAR_PER_LINE
from dpconfig.domain.duck_objs import dp_global_settings, dp_key, dp_profile
from dpconfig.domain.profile_codec import KeyConfig, ProfileSettings
from dpconfig.domain.script_text import is_blank_script


__all__ = ['KeySnapshot', 'ModelSnapshot', 'ProfileSnapshot', 'take_snapshot']


@dataclass(frozen=True)
class KeySnapshot:
    """One key: its label, colour and options with its 1-based slot as ``number``, and its two scripts."""

    config: KeyConfig
    script: str
    script_on_release: str


@dataclass(frozen=True)
class ProfileSnapshot:
    """One profile: name, profile-wide settings and the keys in use, in slot order."""

    name: str
    settings: ProfileSettings
    keys: tuple[KeySnapshot, ...]


@dataclass(frozen=True)
class ModelSnapshot:
    """Every profile in order, and the user header as one text."""

    profiles: tuple[ProfileSnapshot, ...]
    user_header: str


def _label_line(line: str | None) -> str:
    return clean_input(line or '', KEY_NAME_MAX_CHAR_PER_LINE, is_filename=False)


def _script_text(script: str | None) -> str:
    """``script`` as the editor shows it (``ui_text.script_text_for``)."""
    return (script or '').lstrip(' \t').rstrip('\r\n')


def _release_text(script: str | None) -> str:
    return '' if is_blank_script(script or '') else _script_text(script)


def _snapshot_key(key: dp_key, slot: int) -> KeySnapshot:
    config = KeyConfig(
        number=slot + 1,
        name=_label_line(key.name),
        name_line2=_label_line(key.name_line2),
        color=key.color,
        allow_abort=key.allow_abort,
        dont_repeat=key.dont_repeat,
    )
    return KeySnapshot(config, _script_text(key.script), _release_text(key.script_on_release))


def _snapshot_profile(profile: dp_profile) -> ProfileSnapshot:
    settings = ProfileSettings(
        bg_color=profile.bg_color,
        kd_color=profile.kd_color,
        dim_unused=profile.dim_unused,
        is_landscape=profile.is_landscape,
        is_upper_re_halfstep=profile.is_upper_re_halfstep,
        is_lower_re_halfstep=profile.is_lower_re_halfstep,
    )
    keys = tuple(_snapshot_key(key, slot) for slot, key in enumerate(profile.keylist) if key is not None)
    return ProfileSnapshot(str(profile.name), settings, keys)


def take_snapshot(profiles: list[dp_profile], settings: dp_global_settings) -> ModelSnapshot:
    """The model as it is now; two snapshots are equal when Save has nothing new to keep."""
    return ModelSnapshot(
        profiles=tuple(_snapshot_profile(profile) for profile in profiles),
        user_header='\n'.join(settings.user_header_line_list),
    )
