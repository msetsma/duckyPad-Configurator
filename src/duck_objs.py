import logging
import os
from pathlib import Path

import profile_codec
from domain_errors import ProfileLoadError
from dp_constants import MAX_KEY_COUNT, MAX_PROFILE_COUNT, profile_info_dot_txt
from text_io import open_text_reader, read_text


logger = logging.getLogger(__name__)

class dp_key(object):
    def __str__(self):
        ret = ""
        ret += str('...............') + '\n'
        ret += "path:\t" + str(self.path) + '\n'
        ret += "name:\t" + str(self.name) + '\n'
        ret += "name2:\t" + str(self.name_line2) + '\n'
        ret += "index:\t" + str(self.index) + '\n'
        ret += "color:\t" + str(self.color) + '\n'
        ret += "abort:\t" + str(self.allow_abort) + '\n'
        ret += "norep:\t" + str(self.dont_repeat) + '\n'
        ret += "scr:\t" + str(len(self.script)) + " characters\n"
        ret += "scr_r:\t" + str(len(self.script_on_release)) + " characters\n"
        ret += str('...............') + '\n'
        return ret

    def __init__(self, path_on_press=None, path_on_release=None):
        self.path = path_on_press
        self.path_on_release = path_on_release
        self.name = None
        self.name_line2 = None
        self.index = None
        self.color = None
        self.script = ''
        self.script_on_release = ''
        self.binary_array = None
        self.binary_array_on_release = None
        self.allow_abort = False
        self.dont_repeat = False

def _key_from_config(key_config: profile_codec.KeyConfig, slot: int) -> 'dp_key':
    """A loaded key in key-list ``slot`` holding the config.txt lines of ``key_config``."""
    key = dp_key()
    # B26 fixed: index is always the 1-based key number of the key's slot.
    key.index = slot + 1
    key.name = key_config.name
    key.name_line2 = key_config.name_line2
    key.color = key_config.color
    key.allow_abort = key_config.allow_abort
    key.dont_repeat = key_config.dont_repeat
    return key

# -----------------------------------------------------------

def get_script(path: str | None) -> str:
    """The key script in ``path``; '' when there is no such file.

    B57 fixed: a file that exists but cannot be read raises OSError or
    ValueError (it used to read as '', and the next Save wrote that over it).
    """
    if path is None or os.path.exists(path) is False:
        return ""
    return read_text(path)


def _key_file_names(number: int) -> tuple[str, str]:
    """The press and release script file names of key ``number``."""
    return f'key{number}.txt', f'key{number}-release.txt'


def _read_script_or_none(path: Path) -> str | None:
    """``get_script(path)``, or None (logged) when the file exists but cannot be read (B57)."""
    try:
        return get_script(str(path))
    except (OSError, ValueError) as e:
        logger.warning('load_from_path: cannot read %s: %s', path, e)
        return None

class dp_profile(object):
    def add_key_if_doesnt_exist(self, index):
        if self.keylist[index] is None:
            self.keylist[index] = dp_key()
            self.keylist[index].index = index + 1

    def read_config(self, path: str) -> profile_codec.ParsedConfig:
        """Load config.txt in ``path``; stop at the first line that does not parse.

        B4: the lines not loaded go to ``unparsed_config_lines`` as (line
        number, text) for the load report; Save does not write them back.
        Returns what was read; ``load_from_path`` adds its keys.
        """
        self.unparsed_config_lines = ()
        try:
            # B54: UTF-8 with a legacy fallback (was the locale encoding).
            with open_text_reader(Path(path) / 'config.txt') as configfile:
                config_lines = [line.rstrip('\r\n') for line in configfile]
        except (OSError, ValueError) as e:
            logger.info('read_config: %s %s', path, e)
            return profile_codec.ParsedConfig()
        parsed = profile_codec.parse_config(config_lines)
        if parsed.error is not None:
            # The first bad line ends the read: it and every later line are lost.
            logger.info('read_config: %s %s', path, parsed.error)
        self._apply_settings(parsed.settings)
        self.unparsed_config_lines = parsed.unparsed_lines
        return parsed

    def _apply_settings(self, settings: profile_codec.ProfileSettings) -> None:
        self.bg_color = settings.bg_color
        self.kd_color = settings.kd_color
        self.dim_unused = settings.dim_unused
        self.is_landscape = settings.is_landscape
        self.is_upper_re_halfstep = settings.is_upper_re_halfstep
        self.is_lower_re_halfstep = settings.is_lower_re_halfstep

    def load_from_path(self, path):
        folder_name = os.path.basename(os.path.normpath(path))
        if not folder_name.startswith('profile'):
            print("invalid profile folder:", folder_name)
            return
        self.path = path
        self.name = folder_name.split('_', 1)[-1]
        parsed = self.read_config(path)
        for slot, key_config in parsed.keys.items():
            # Scripts come from the key number in the file (key0.txt for 'z0').
            scripts = self._read_key_scripts(path, key_config.number)
            if scripts is None:
                self._leave_key_out(parsed.key_lines.get(slot, ()))
                continue
            this_key = _key_from_config(key_config, slot)
            this_key.script, this_key.script_on_release = scripts
            self.keylist[slot] = this_key

    def _read_key_scripts(self, path: str, number: int) -> tuple[str, str] | None:
        """The press and release scripts of key ``number``; None when either file cannot be read.

        B57 fixed: the file names that failed go to ``unreadable_key_files``.
        """
        press_name, release_name = _key_file_names(number)
        press = _read_script_or_none(Path(path) / press_name)
        release = _read_script_or_none(Path(path) / release_name)
        if press is None or release is None:
            failed = tuple(name for name, text in ((press_name, press), (release_name, release)) if text is None)
            self.unreadable_key_files = (*self.unreadable_key_files, *failed)
            return None
        return press, release

    def _leave_key_out(self, key_lines: tuple[profile_codec.NumberedLine, ...]) -> None:
        """B57 fixed: a key with an unreadable file stays out of the model.

        Its files are then protected by the load report and Save writes
        nothing over them; its ``config.txt`` lines are reported as lost.
        """
        self.unparsed_config_lines = tuple(sorted((*self.unparsed_config_lines, *key_lines)))

    def __str__(self):
        ret = ""
        ret += str('-----Profile info-----') + '\n'
        ret += "path:\t" + str(self.path) + '\n'
        ret += "name:\t" + str(self.name) + '\n'
        ret += "bg_color:\t" + str(self.bg_color) + '\n'
        ret += "kd_color:\t" + str(self.kd_color) + '\n'
        ret += "dim_unused:\t" + str(self.dim_unused) + '\n'
        ret += "key count:\t" + str(len([x for x in self.keylist if x is not None])) + '\n'
        # ret += "keys:\n"
        # for item in [x for x in self.keylist]:
        # 	ret += str(item) + '\n'
        # ret += str('----------------------') + '\n'
        return ret

    def __init__(self):
        super(dp_profile, self).__init__()
        self.path = None
        self.name = None
        self.keylist = [None] * MAX_KEY_COUNT
        self.bg_color = profile_codec.DEFAULT_BG_COLOR
        self.kd_color = None
        self.dim_unused = True
        self.is_landscape = False
        self.is_upper_re_halfstep = False
        self.is_lower_re_halfstep = False
        self.unparsed_config_lines = ()
        # B57: key files of this folder that could not be read (their keys were left out).
        self.unreadable_key_files: tuple[str, ...] = ()

def _read_profile_order_lines(txt_path: str) -> list[str]:
    # B54: UTF-8 with a legacy fallback (was the locale encoding).
    with open_text_reader(txt_path) as fff:
        return [line.rstrip('\r\n') for line in fff]


def read_profile_order_file(txt_path: str) -> list[tuple[int, str]]:
    """(number, name) per profile in profile_info.txt, sorted by number."""
    return profile_codec.parse_profile_order(_read_profile_order_lines(txt_path))


def read_profile_order_skips(txt_path: str) -> list[tuple[int, str]]:
    """Non-blank profile_info.txt lines the loader ignores, as (line number, text) (B4)."""
    return profile_codec.profile_order_skips(_read_profile_order_lines(txt_path))

def build_profile_with_pfinfo_txt(root_dir_path, profile_info_txt_path):
    my_dirs = [d for d in os.listdir(root_dir_path) if os.path.isdir(os.path.join(root_dir_path, d))]
    my_dirs = [x for x in my_dirs if x.startswith('profile_')]
    profile_info_list = read_profile_order_file(profile_info_txt_path)

    profile_list = []
    for item in profile_info_list:
        pf_number = item[0]
        pf_name = item[1]
        this_profile_folder_name = f"profile_{pf_name}"
        if this_profile_folder_name not in my_dirs:
            continue
        this_profile_folder_path = os.path.join(root_dir_path, this_profile_folder_name)
        this_profile = dp_profile()
        this_profile.load_from_path(this_profile_folder_path)
        profile_list.append(this_profile)

    return profile_list

def _legacy_profile_number(folder_name: str) -> int | None:
    """The number of a legacy ``profile<N>_<name>`` folder, or None when it is not one.

    B34 fixed: a folder named exactly ``profile``, or with no valid number
    before the first ``_``, is skipped instead of raising.
    """
    if len(folder_name) <= len('profile') or not folder_name.startswith('profile') or '_' not in folder_name:
        return None
    if not folder_name[7].isnumeric():
        return None
    try:
        return int(folder_name[7:].split('_')[0])
    except ValueError:
        return None


def build_profile_without_pfinfo_txt(root_dir_path):
    my_dirs = [d for d in os.listdir(root_dir_path) if os.path.isdir(os.path.join(root_dir_path, d))]
    numbered = [(number, d) for d in my_dirs if (number := _legacy_profile_number(d)) is not None]
    my_dirs = [d for _, d in sorted(numbered, key=lambda item: item[0])]
    my_dirs = [os.path.join(root_dir_path, d) for d in my_dirs if d.startswith("profile")]
    my_dirs = my_dirs[:MAX_PROFILE_COUNT]
    profile_list = []
    for item in my_dirs:
        this_profile = dp_profile()
        this_profile.load_from_path(item)
        profile_list.append(this_profile)
    return profile_list

def build_profile(root_dir_path):
    profile_info_txt_path = os.path.join(root_dir_path, profile_info_dot_txt)
    if Path(profile_info_txt_path).is_file():
        return build_profile_with_pfinfo_txt(root_dir_path, profile_info_txt_path)
    if Path(profile_info_txt_path).exists():
        # B65 fixed: a folder named profile_info.txt used to switch the load to
        # legacy profile<N>_<name> discovery, and Save then had to write a
        # profile_info.txt file where that folder stands.
        raise ProfileLoadError(
            f'{profile_info_dot_txt} is a folder, not a file:\n\n{profile_info_txt_path}\n\n'
            'Rename or remove that folder, then try again.'
        )
    return build_profile_without_pfinfo_txt(root_dir_path)

def import_profile_single(root_dir_path):
    this_profile = dp_profile()
    this_profile.load_from_path(root_dir_path)
    return this_profile

class dp_global_settings:
    """The user header and stdlib lines every key's USE_UH / USE_STDLIB compiles against."""

    def __init__(self, user_header_line_list: list[str] | None = None, stdlib_line_list: list[str] | None = None) -> None:
        # B35 fixed: the defaults were two shared mutable lists; each instance now gets
        # its own. A list passed in is still stored by reference.
        self.user_header_line_list: list[str] = [] if user_header_line_list is None else user_header_line_list
        self.stdlib_line_list: list[str] = [] if stdlib_line_list is None else stdlib_line_list
