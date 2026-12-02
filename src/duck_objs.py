import profile_codec
from dp_constants import MAX_KEY_COUNT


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

class dp_profile(object):
    def add_key_if_doesnt_exist(self, index):
        if self.keylist[index] is None:
            self.keylist[index] = dp_key()
            self.keylist[index].index = index + 1

    def __str__(self):
        ret = ""
        ret += str('-----Profile info-----') + '\n'
        ret += "path:\t" + str(self.path) + '\n'
        ret += "name:\t" + str(self.name) + '\n'
        ret += "bg_color:\t" + str(self.bg_color) + '\n'
        ret += "kd_color:\t" + str(self.kd_color) + '\n'
        ret += "dim_unused:\t" + str(self.dim_unused) + '\n'
        ret += "key count:\t" + str(len([x for x in self.keylist if x is not None])) + '\n'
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
        self.unparsed_config_lines: tuple[profile_codec.NumberedLine, ...] = ()
        self.unreadable_key_files: tuple[str, ...] = ()

class dp_global_settings:
    """The user header and stdlib lines every key's USE_UH / USE_STDLIB compiles against."""

    def __init__(self, user_header_line_list: list[str] | None = None, stdlib_line_list: list[str] | None = None) -> None:
        self.user_header_line_list: list[str] = [] if user_header_line_list is None else user_header_line_list
        self.stdlib_line_list: list[str] = [] if stdlib_line_list is None else stdlib_line_list
