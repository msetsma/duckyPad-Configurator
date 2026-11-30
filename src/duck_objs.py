import logging
import os
from pathlib import Path

from shared import MAX_KEY_COUNT, MAX_PROFILE_COUNT, profile_info_dot_txt
from text_io import open_text_reader, read_text


logger = logging.getLogger(__name__)

# config.txt lines read_config understands, checked in this order. Profile
# lines match the start of the line; key lines match the first word.
_CONFIG_COLOR_LINES = (('BG_COLOR ', 'bg_color'), ('KEYDOWN_COLOR ', 'kd_color'))
_CONFIG_FLAG_LINES = (
    ('DIM_UNUSED_KEYS 0', 'dim_unused', False),
    ('IS_LANDSCAPE 1', 'is_landscape', True),
    ('UPPER_HS 1', 'is_upper_re_halfstep', True),
    ('LOWER_HS 1', 'is_lower_re_halfstep', True),
)
# config.txt words whose other values are the defaults Save leaves out, so
# skipping such a line loses nothing.
_DEFAULT_VALUE_DIRECTIVES = frozenset({'DIM_UNUSED_KEYS', 'IS_LANDSCAPE', 'UPPER_HS', 'LOWER_HS'})


def _is_lost_config_line(first_word: str) -> bool:
    """True for a non-blank config.txt line that no rule of read_config used (B4)."""
    return first_word.strip() != '' and first_word not in _DEFAULT_VALUE_DIRECTIVES


def _parse_rgb(line: str) -> tuple[int, int, int]:
    """The three numbers after the first word of a color line (extra words are ignored)."""
    words = line.split(' ')
    return (int(words[1]), int(words[2]), int(words[3]))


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
            self.keylist[index].index = index

    def _key_at(self, index: int) -> 'dp_key':
        """The key in ``index``, created first if the slot is empty (as add_key_if_doesnt_exist)."""
        key = self.keylist[index]
        if key is None:
            key = dp_key()
            key.index = index
            self.keylist[index] = key
        return key

    def _apply_profile_line(self, line: str) -> bool:
        for prefix, attr in _CONFIG_COLOR_LINES:
            if line.startswith(prefix):
                setattr(self, attr, _parse_rgb(line))
                return True
        for prefix, attr, value in _CONFIG_FLAG_LINES:
            if line.startswith(prefix):
                setattr(self, attr, value)
                return True
        return False

    def _apply_key_line(self, line: str, words: list[str]) -> bool:
        # The key is created before the rest of the line is read, so a line that
        # fails part way still leaves its key in the model (characterized).
        first = words[0]
        if first.startswith('z'):
            key = self._key_at(int(first[1:]) - 1)
            key.name = words[1]
        elif first.startswith('x'):
            key = self._key_at(int(first[1:]) - 1)
            key.name_line2 = words[1]
        elif first.startswith('ab'):
            self._key_at(int(words[1]) - 1).allow_abort = True
        elif first.startswith('dr'):
            self._key_at(int(words[1]) - 1).dont_repeat = True
        elif first.startswith('SWCOLOR_'):
            key = self._key_at(int(first.split('_')[-1]) - 1)
            key.color = _parse_rgb(line)
        else:
            return False
        return True

    def _apply_config_line(self, line: str) -> bool:
        """Load one config.txt line (line ending removed). False when no rule used it.

        Raises ValueError or IndexError on a line it cannot parse.
        """
        while '  ' in line:
            line = line.replace('  ', ' ')
        words = line.split(' ', 1)
        if self._apply_profile_line(line) or self._apply_key_line(line, words):
            return True
        return not _is_lost_config_line(words[0])

    def read_config(self, path):
        """Load config.txt in ``path``; stop at the first line that does not parse.

        B4: the lines not loaded go to ``unparsed_config_lines`` as (line
        number, text) for the load report; Save does not write them back.
        """
        self.unparsed_config_lines = ()
        try:
            # B54: UTF-8 with a legacy fallback (was the locale encoding).
            with open_text_reader(Path(path) / 'config.txt') as configfile:
                config_lines = [line.rstrip('\r\n') for line in configfile]
        except (OSError, ValueError) as e:
            logger.info('read_config: %s %s', path, e)
            return
        unparsed = []
        for line_number, line in enumerate(config_lines, start=1):
            try:
                is_loaded = self._apply_config_line(line)
            except (ValueError, IndexError) as e:
                # The first bad line ends the read: it and every later line are lost.
                logger.info('read_config: %s %s', path, e)
                unparsed += list(enumerate(config_lines, start=1))[line_number - 1:]
                break
            if not is_loaded:
                unparsed.append((line_number, line))
        self.unparsed_config_lines = tuple(unparsed)

    def load_from_path(self, path):
        folder_name = os.path.basename(os.path.normpath(path))
        if not folder_name.startswith('profile'):
            print("invalid profile folder:", folder_name)
            return
        self.path = path
        self.name = folder_name.split('_', 1)[-1]
        self.read_config(path)
        for this_key in self.keylist:
            if this_key is not None:
                on_press_path = os.path.join(path, f'key{this_key.index+1}.txt')
                on_release_path = os.path.join(path, f'key{this_key.index+1}-release.txt')
                this_key.script = get_script(on_press_path)
                this_key.script_on_release = get_script(on_release_path)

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
        self.bg_color = (84,22,180)
        self.kd_color = None
        self.dim_unused = True
        self.is_landscape = False
        self.is_upper_re_halfstep = False
        self.is_lower_re_halfstep = False
        self.unparsed_config_lines = ()

def _parse_profile_order_line(line: str) -> tuple[int, str] | None:
    """(number, name) of one profile_info.txt line, or None when the loader ignores it."""
    line_split = line.strip(' \r\n').split(' ', 1)
    if len(line_split) < 2:
        return None
    try:
        pf_number = int(line_split[0])
    except ValueError:
        return None
    # B3 fixed: numbers are 1-based (save writes 1..64), so only > 64 is out of range.
    if pf_number > MAX_PROFILE_COUNT:
        return None
    return pf_number, line_split[1]


def _read_profile_order_lines(txt_path: str) -> list[str]:
    # B54: UTF-8 with a legacy fallback (was the locale encoding).
    with open_text_reader(txt_path) as fff:
        return [line.rstrip('\r\n') for line in fff]


def read_profile_order_file(txt_path):
    profile_num_dict = {}
    for line in _read_profile_order_lines(txt_path):
        parsed = _parse_profile_order_line(line)
        if parsed is None:
            continue
        pf_number, pf_name = parsed
        profile_num_dict[pf_name] = pf_number
    profile_info_list = []
    for key in profile_num_dict:
        profile_info_list.append((profile_num_dict[key], key))
    profile_info_list.sort(key=lambda tup: tup[0])
    return profile_info_list


def read_profile_order_skips(txt_path: str) -> list[tuple[int, str]]:
    """Non-blank profile_info.txt lines the loader ignores, as (line number, text) (B4)."""
    lines = _read_profile_order_lines(txt_path)
    return [
        (number, line)
        for number, line in enumerate(lines, start=1)
        if line.strip() != '' and _parse_profile_order_line(line) is None
    ]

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

def build_profile_without_pfinfo_txt(root_dir_path):
    my_dirs = [d for d in os.listdir(root_dir_path) if os.path.isdir(os.path.join(root_dir_path, d))]
    my_dirs = [x for x in my_dirs if x.startswith('profile') and x[7].isnumeric() and '_' in x]
    my_dirs.sort(key=lambda s: int(s[7:].split("_")[0]))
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
    def __init__(self, user_header_line_list=[], stdlib_line_list=[]):
        self.user_header_line_list = user_header_line_list
        self.stdlib_line_list = stdlib_line_list