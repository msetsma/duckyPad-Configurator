import logging
import os
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

import profile_codec
from shared import MAX_KEY_COUNT, MAX_PROFILE_COUNT, profile_info_dot_txt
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

def get_script(path):
    if path is None or os.path.exists(path) is False:
        return ""
    try:
        return read_text(path)
    except Exception as e:
        print('get_script exception:', e)
        return ""

class dp_profile(object):
    def add_key_if_doesnt_exist(self, index):
        if self.keylist[index] is None:
            self.keylist[index] = dp_key()
            self.keylist[index].index = index + 1

    def read_config(self, path: str) -> Mapping[int, profile_codec.KeyConfig]:
        """Load config.txt in ``path``; stop at the first line that does not parse.

        B4: the lines not loaded go to ``unparsed_config_lines`` as (line
        number, text) for the load report; Save does not write them back.
        Returns the keys read, by key-list slot; ``load_from_path`` adds them.
        """
        self.unparsed_config_lines = ()
        try:
            # B54: UTF-8 with a legacy fallback (was the locale encoding).
            with open_text_reader(Path(path) / 'config.txt') as configfile:
                config_lines = [line.rstrip('\r\n') for line in configfile]
        except (OSError, ValueError) as e:
            logger.info('read_config: %s %s', path, e)
            return MappingProxyType({})
        parsed = profile_codec.parse_config(config_lines)
        if parsed.error is not None:
            # The first bad line ends the read: it and every later line are lost.
            logger.info('read_config: %s %s', path, parsed.error)
        self._apply_settings(parsed.settings)
        self.unparsed_config_lines = parsed.unparsed_lines
        return parsed.keys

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
        for slot, key_config in self.read_config(path).items():
            this_key = _key_from_config(key_config, slot)
            # Scripts come from the key number in the file (key0.txt for 'z0').
            this_key.script = get_script(str(Path(path) / f'key{key_config.number}.txt'))
            this_key.script_on_release = get_script(str(Path(path) / f'key{key_config.number}-release.txt'))
            self.keylist[slot] = this_key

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
    if os.path.exists(profile_info_txt_path) and os.path.isfile(profile_info_txt_path):
        return build_profile_with_pfinfo_txt(root_dir_path, profile_info_txt_path)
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
