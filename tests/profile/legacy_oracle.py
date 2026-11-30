"""Reference oracle: the profile load/save logic of the GUI, minus the GUI.

``src/duckypad_config.py`` builds the Tk UI and enters ``mainloop`` at import
time, so its serializer cannot be imported by tests. This module is a faithful,
minimally adapted copy of the non-UI parts, taken from commit 63a9fb0
(``src/duckypad_config.py`` is byte-identical at e55d3c3):

=====================================  ===========================================
Oracle function                        Source (src/duckypad_config.py @ 63a9fb0)
=====================================  ===========================================
get_import_name_to_strlist_dict        269-270
convert_key_order_dp20_to_dp24         381-391
load_user_header                       393-400
load_root_folder                       402-438 (select_root_folder, data part only)
clean_input / invalid_filename_chars   778-788
dp24_to_dp20_lookup_1idx               865
dp20_to_dp24_lookup_0idx               866
get_appropriate_key_index              868-871
validate_data_objs                     873-884
compile_all_scripts                    886-915
save_everything                        917-1022
import_profile_zip                     1919-1938 (import_profile_click)
save_profile_to_temp_dir               1940-1946
zip_profiles                           1948-1957
export_profiles                        1975-1984 (pf_select_button_click core)
=====================================  ===========================================

Adaptations, none of which changes the bytes written:

* Globals become parameters: ``profile_list``, ``this_global_setting`` and the
  save target. ``THIS_DUCKYPAD`` / ``dp_obj`` stays a ``hid_common.dp_type``.
* ``messagebox.showerror`` + ``return False`` becomes a raised ``OracleError``
  subclass carrying the exact message the dialog would have shown.
* Tk status updates (``dp_root_folder_display``, ``root.update``), ``print`` and
  the cosmetic ``time.sleep(0.05)`` after each ``os.mkdir`` are dropped.
  ``os.mkdir`` itself becomes ``Path.mkdir`` (same ``FileExistsError``).
* ``open()`` calls that relied on the locale encoding / platform newline take
  them from a ``TextPlatform``; the default ``TextPlatform()`` passes ``None``
  for both, which is exactly the original call. Tests pass explicit values so
  goldens do not depend on the CI machine.
* ``os.path.join`` becomes ``str(Path(a) / b)``: the same file, but separators
  in the stored ``path`` strings are normalised (tests compare relative paths).
* Files opened without ``with`` (B22) are opened with ``with``; the write order
  inside ``config.txt`` (key lines, profile lines, then ``SWCOLOR_`` lines
  interleaved with key-file writes) is unchanged.
* ``'... %d %d %d' % color`` becomes ``_fmt_rgb``, which renders each element
  with ``%d`` semantics (int truncation). A colour that is not a 3-tuple still
  fails the save, with a different exception text.
* ``load_user_header`` caught ``Exception``; here it catches ``OSError`` and
  ``ValueError`` (``UnicodeDecodeError``), the only errors ``open``/iterate
  raise there.
* The device-type prompts of ``select_root_folder`` are UI and are not copied;
  the caller states the source model with ``is_dir_for_dp24``.

Do not "fix" anything here: this file is the characterization reference.
Known bugs it reproduces are tagged with their docs/tech-debt.md IDs.
"""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import dsvm_make_bytecode
import dsvm_preprocessor
import duck_objs
from dsvm_common import MAX_BIN_SIZE, make_list_of_ds_line_obj_from_str_listing
from hid_common import DP_MODEL_DUCKYPAD_PRO, dp_type
from shared import (
    MAX_KEY_COUNT,
    delete_path,
    ensure_dir,
    get_profile_dir,
    make_final_script,
    profile_info_dot_txt,
    stdlib_source_tag_NO_SPACE,
    unzip_to_own_directory,
    user_header_dot_txt,
    user_header_source_tag_NO_SPACE,
    zip_directory,
)


__all__ = [
    'DEFAULT_PLATFORM',
    'CompileError',
    'ExportJob',
    'OracleError',
    'ProfileImportError',
    'SaveError',
    'ScriptTooLargeError',
    'TextPlatform',
    'clean_input',
    'compile_all_scripts',
    'convert_key_order_dp20_to_dp24',
    'dp20_to_dp24_lookup_0idx',
    'dp24_to_dp20_lookup_1idx',
    'export_profiles',
    'get_appropriate_key_index',
    'get_import_name_to_strlist_dict',
    'import_profile_zip',
    'invalid_filename_characters',
    'load_root_folder',
    'load_user_header',
    'make_dp_type',
    'save_everything',
    'save_profile_to_temp_dir',
    'validate_data_objs',
    'zip_profiles',
]


class OracleError(Exception):
    """A path where the GUI showed an error dialog and gave up."""


class CompileError(OracleError):
    """``compile_all_scripts`` failed (duckypad_config.py:909-915)."""


class ScriptTooLargeError(CompileError):
    """A ``.dsb`` reached ``MAX_BIN_SIZE`` (duckypad_config.py:907-909)."""


class SaveError(OracleError):
    """``save_everything`` raised while writing (duckypad_config.py:1018-1022)."""


class ProfileImportError(OracleError):
    """``import_profile_click`` showed an error (duckypad_config.py:1929-1934)."""


@dataclass(frozen=True)
class TextPlatform:
    """Encoding / newline used where the GUI relied on platform defaults.

    ``None`` means "whatever ``open()`` picks on this machine" (faithful).
    """

    encoding: str | None = None
    newline: str | None = None


DEFAULT_PLATFORM = TextPlatform()


@dataclass(frozen=True)
class ExportJob:
    """Inputs of one export (pf_select_button_click, duckypad_config.py:1967-1986)."""

    selection: Sequence[int]
    temp_dir_path: str
    output_dir: str


def make_dp_type(device_type: int) -> dp_type:
    """A ``dp_type`` with ``device_type`` set, as Connect / export do."""
    dp_obj = dp_type()
    dp_obj.device_type = device_type
    return dp_obj


# ---------------------------------------------------------------- loading


def get_import_name_to_strlist_dict(setting_obj: duck_objs.dp_global_settings) -> dict[str, list[str]]:
    """duckypad_config.py:269-270."""
    return {
        user_header_source_tag_NO_SPACE: setting_obj.user_header_line_list,
        stdlib_source_tag_NO_SPACE: setting_obj.stdlib_line_list,
    }


def convert_key_order_dp20_to_dp24(profile_list: Sequence[duck_objs.dp_profile]) -> None:
    """duckypad_config.py:381-391. Does not update ``dp_key.index`` (B26)."""
    for this_profile in profile_list:
        new_klist = [None] * MAX_KEY_COUNT
        for this_key in this_profile.keylist:
            if this_key is None:
                continue
            dp24_index = dp20_to_dp24_lookup_0idx.get(this_key.index)
            if dp24_index is None or dp24_index < 0 or dp24_index >= MAX_KEY_COUNT:
                continue
            new_klist[dp24_index] = this_key
        this_profile.keylist = new_klist


def load_user_header(
    path: str, setting_obj: duck_objs.dp_global_settings, platform: TextPlatform = DEFAULT_PLATFORM
) -> None:
    """duckypad_config.py:393-400. A missing file keeps the old header (B16)."""
    try:
        with open(path, encoding=platform.encoding) as f:
            cleaned_lines = [line.rstrip('\r\n') for line in f]
        setting_obj.user_header_line_list = cleaned_lines
    except (OSError, ValueError):
        return


def load_root_folder(
    root_path: str,
    is_dir_for_dp24: bool,
    setting_obj: duck_objs.dp_global_settings,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> list[duck_objs.dp_profile]:
    """Data part of select_root_folder, duckypad_config.py:422-429."""
    profile_list = duck_objs.build_profile(root_path)
    user_header_file_path = str(Path(root_path) / user_header_dot_txt)
    load_user_header(user_header_file_path, setting_obj, platform)
    if is_dir_for_dp24 is False:
        convert_key_order_dp20_to_dp24(profile_list)
    return profile_list


# ---------------------------------------------------------------- names and indices

invalid_filename_characters = ['<', '>', ':', '"', '/', '\\', '|', '?', '*']


def clean_input(str_input: str, len_limit: int | None = None, is_filename: bool = True) -> str:
    """duckypad_config.py:780-788."""
    result = ''.join([x for x in str_input if 32 <= ord(x) <= 126 and x not in invalid_filename_characters])
    if is_filename is False:
        result = ''.join([x for x in str_input if 32 <= ord(x) <= 126])
    while '  ' in result:
        result = result.replace('  ', ' ')
    if len_limit is not None:
        result = result[:len_limit]
    return result.strip()


dp24_to_dp20_lookup_1idx = {
    1: 1,
    2: 2,
    3: 3,
    5: 4,
    6: 5,
    7: 6,
    9: 7,
    10: 8,
    11: 9,
    13: 10,
    14: 11,
    15: 12,
    17: 13,
    18: 14,
    19: 15,
}
dp20_to_dp24_lookup_0idx = {
    0: 0,
    1: 1,
    2: 2,
    3: 4,
    4: 5,
    5: 6,
    6: 8,
    7: 9,
    8: 10,
    9: 12,
    10: 13,
    11: 14,
    12: 16,
    13: 17,
    14: 18,
}


def get_appropriate_key_index(key_index: int, dp_type_obj: dp_type) -> int | None:
    """duckypad_config.py:868-871. Anything but dp24 means 2020 layout (B6, B13)."""
    if dp_type_obj.device_type == dp_type_obj.dp24:
        return key_index
    return dp24_to_dp20_lookup_1idx.get(key_index)


def validate_data_objs(profile_list: Sequence[duck_objs.dp_profile], save_path: str) -> None:
    """duckypad_config.py:873-884. Makes ``dp_key.index`` 1-based (B26)."""
    for this_profile in profile_list:
        this_profile.path = str(Path(save_path) / f'profile_{this_profile.name}')
        for key_index, this_key in enumerate(this_profile.keylist):
            if this_key is None:
                continue
            if this_key.script is None:
                this_key.script = ''
            if this_key.script_on_release is None:
                this_key.script_on_release = ''
            this_key.index = key_index + 1


# ---------------------------------------------------------------- compile


def _compile_listing(script: str, this_key: duck_objs.dp_key, import_dict: dict) -> bytes:
    text_list = make_final_script(this_key, script.lstrip(' \t').split('\n'))
    obj_list = make_list_of_ds_line_obj_from_str_listing(text_list)
    comp_result = dsvm_make_bytecode.make_dsb_with_exception(obj_list, import_name_to_line_obj_dict=import_dict)
    if comp_result.is_success is False:
        raise ValueError('Compile failed')
    return comp_result.bin_array


def _compile_key(this_key: duck_objs.dp_key, setting_obj: duck_objs.dp_global_settings) -> None:
    # B2: one import dict is shared by the press and the release compile.
    import_to_lineobj_dict = dsvm_preprocessor.preprocess_import_str_dict(get_import_name_to_strlist_dict(setting_obj))
    this_key.binary_array = _compile_listing(this_key.script, this_key, import_to_lineobj_dict)
    # B5: binary_array_on_release is only ever assigned, never reset.
    # B48: a script of only newlines is not empty here.
    if len(this_key.script_on_release.lstrip(' \t')) > 0:
        this_key.binary_array_on_release = _compile_listing(
            this_key.script_on_release, this_key, import_to_lineobj_dict
        )


def _require[T](value: T | None, what: str) -> T:
    # Narrowing only: the GUI code would raise TypeError at the same place.
    if value is None:
        raise TypeError(f'{what} is None')
    return value


def _is_too_large(this_key: duck_objs.dp_key) -> bool:
    # B38: the GUI rejects >= MAX_BIN_SIZE, the compiler only > MAX_BIN_SIZE.
    release = this_key.binary_array_on_release
    press = _require(this_key.binary_array, 'binary_array')
    return len(press) >= MAX_BIN_SIZE or (release is not None and len(release) >= MAX_BIN_SIZE)


def compile_all_scripts(
    profile_list: Sequence[duck_objs.dp_profile], setting_obj: duck_objs.dp_global_settings
) -> None:
    """duckypad_config.py:886-915. Raises instead of showing a dialog."""
    for this_profile in profile_list:
        for this_key in this_profile.keylist:
            if this_key is None:
                continue
            try:
                _compile_key(this_key, setting_obj)
            except Exception as e:
                error_msg = f'ERROR on Profile [{this_profile.name}] Key [{this_key.name}]:\n-------\n{e}'
                raise CompileError(error_msg) from e
            if _is_too_large(this_key):
                msg = f'Script size too large!\n\nProfile: {this_profile.name}\nKey: {this_key.name}'
                raise ScriptTooLargeError(msg)


# ---------------------------------------------------------------- save


def _fmt_rgb(color: Sequence[int]) -> str:
    red, green, blue = color
    return f'{int(red)} {int(green)} {int(blue)}'


def _write_profile_info(profile_list: Sequence[duck_objs.dp_profile], save_path: str, platform: TextPlatform) -> None:
    pf_info_file_path = Path(save_path) / profile_info_dot_txt
    with open(pf_info_file_path, 'w', encoding=platform.encoding, newline=platform.newline) as pf_info_file:
        # B3: written 1-based, so the 64th profile is "64", which the loader drops.
        pf_info_file.writelines(f'{index + 1} {this_profile.name}\n' for index, this_profile in enumerate(profile_list))


def _write_user_header(setting_obj: duck_objs.dp_global_settings, save_path: str, platform: TextPlatform) -> None:
    user_header_file_path = Path(save_path) / user_header_dot_txt
    if len(setting_obj.user_header_line_list):
        with open(user_header_file_path, 'w', encoding=platform.encoding, newline=platform.newline) as user_header_file:
            user_header_file.writelines(line + '\n' for line in setting_obj.user_header_line_list)
    else:
        delete_path(user_header_file_path)


def _config_key_lines(this_profile: duck_objs.dp_profile, dp_obj: dp_type) -> str:
    out = ''
    for this_key in this_profile.keylist:
        if this_key is None:
            continue
        correct_index = get_appropriate_key_index(this_key.index, dp_obj)
        if correct_index is None:
            continue
        out += f'z{correct_index} {this_key.name}\n'
        # B50: x<N> is written for a 2020 target too.
        if this_key.name_line2 is not None and len(this_key.name_line2) > 0:
            out += f'x{correct_index} {this_key.name_line2}\n'
        if this_key.allow_abort:
            out += f'ab {correct_index}\n'
        if this_key.dont_repeat:
            out += f'dr {correct_index}\n'
    return out


def _config_profile_lines(this_profile: duck_objs.dp_profile) -> str:
    out = f'BG_COLOR {_fmt_rgb(this_profile.bg_color)}\n'
    if this_profile.kd_color is not None:
        out += f'KEYDOWN_COLOR {_fmt_rgb(this_profile.kd_color)}\n'
    if this_profile.dim_unused is False:
        out += 'DIM_UNUSED_KEYS 0\n'
    if this_profile.is_landscape:
        out += 'IS_LANDSCAPE 1\n'
    if this_profile.is_upper_re_halfstep:
        out += 'UPPER_HS 1\n'
    if this_profile.is_lower_re_halfstep:
        out += 'LOWER_HS 1\n'
    return out


def _write_text_lf(path: str, text: str) -> None:
    # newline='' forces LF only (duckypad_config.py:979-981, 988-989).
    with open(path, 'w', encoding='utf8', newline='') as key_file:
        key_file.write(text)


def _write_key_files(this_key: duck_objs.dp_key, profile_path: str, correct_index: int) -> None:
    this_key.path = str(Path(profile_path) / f'key{correct_index}.txt')
    this_key.path_on_release = str(Path(profile_path) / f'key{correct_index}-release.txt')
    _write_text_lf(this_key.path, this_key.script)
    if this_key.path_on_release is not None and len(this_key.script_on_release) > 0:
        _write_text_lf(this_key.path_on_release, this_key.script_on_release)
    # os.path.splitext(key<N>.txt)[0] + '.dsb' / '-release.dsb' (duckypad_config.py:996-999).
    pre = Path(this_key.path).with_suffix('')
    pre.with_name(pre.name + '.dsb').write_bytes(_require(this_key.binary_array, 'binary_array'))
    if this_key.binary_array_on_release is not None:
        pre.with_name(pre.name + '-release.dsb').write_bytes(this_key.binary_array_on_release)


def _write_profile(this_profile: duck_objs.dp_profile, dp_obj: dp_type) -> None:
    profile_path = _require(this_profile.path, 'profile path')
    Path(profile_path).mkdir()
    config_path = Path(profile_path) / 'config.txt'
    with open(config_path, 'w', encoding='utf8', newline='') as config_file:
        config_file.write(_config_key_lines(this_profile, dp_obj))
        config_file.write(_config_profile_lines(this_profile))
        for this_key in this_profile.keylist:
            if this_key is None:
                continue
            correct_index = get_appropriate_key_index(this_key.index, dp_obj)
            if correct_index is None:
                continue
            _write_key_files(this_key, profile_path, correct_index)
            if this_key.color is not None:
                config_file.write(f'SWCOLOR_{correct_index} {_fmt_rgb(this_key.color)}\n')


def save_everything(
    profile_list: Sequence[duck_objs.dp_profile],
    save_path: str,
    dp_obj: dp_type,
    setting_obj: duck_objs.dp_global_settings,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> None:
    """duckypad_config.py:917-1022. Raises CompileError or SaveError instead of False."""
    compile_all_scripts(profile_list, setting_obj)
    try:
        validate_data_objs(profile_list, save_path)
        ensure_dir(save_path)
        _write_profile_info(profile_list, save_path, platform)
        _write_user_header(setting_obj, save_path, platform)
        for this_profile in profile_list:
            # B12: a duplicate name fails here, after profile_info.txt is written.
            _write_profile(this_profile, dp_obj)
    except Exception as e:
        raise SaveError(f'Save Failed:\n\n{e}') from e


# ---------------------------------------------------------------- import / export


def _unzip_profile_dir(zip_path: str, temp_dir_path: str) -> str:
    unzip_to_own_directory(zip_path, temp_dir_path)
    profile_dir = get_profile_dir(temp_dir_path)
    if profile_dir is None:
        raise ValueError('Profile not found')
    return profile_dir


def import_profile_zip(zip_path: str, temp_dir_path: str) -> duck_objs.dp_profile:
    """duckypad_config.py:1919-1938, minus the dialogs. The caller appends the result."""
    try:
        profile_dir = _unzip_profile_dir(zip_path, temp_dir_path)
    except Exception as e:
        raise ProfileImportError(f'Import Failed:\n\n{e!s}') from e
    this_profile = duck_objs.import_profile_single(profile_dir)
    if this_profile.name is None:
        raise ProfileImportError('Invalid Profile')
    return this_profile


def save_profile_to_temp_dir(
    profile_list: Sequence[duck_objs.dp_profile],
    setting_obj: duck_objs.dp_global_settings,
    temp_dir_path: str,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> None:
    """duckypad_config.py:1940-1946. Saves every profile, not just the selection (B43)."""
    shutil.rmtree(temp_dir_path, ignore_errors=True)
    save_everything(profile_list, temp_dir_path, make_dp_type(DP_MODEL_DUCKYPAD_PRO), setting_obj, platform)


def zip_profiles(profile_list: Sequence[duck_objs.dp_profile], selection_list: Sequence[int], output_dir: str) -> None:
    """duckypad_config.py:1948-1957."""
    if len(selection_list) == 0:
        return
    for pfidx in selection_list:
        if pfidx < 0 or pfidx >= len(profile_list):
            continue
        this_profile = profile_list[pfidx]
        zip_filename = f'duckyPad_Profile_{this_profile.name}.zip'
        full_output_dir = str(Path(output_dir) / zip_filename)
        zip_directory(this_profile.path, full_output_dir)


def export_profiles(
    profile_list: Sequence[duck_objs.dp_profile],
    setting_obj: duck_objs.dp_global_settings,
    job: ExportJob,
    platform: TextPlatform = DEFAULT_PLATFORM,
) -> None:
    """Core of pf_select_button_click, duckypad_config.py:1975-1984 (always Pro layout)."""
    save_profile_to_temp_dir(profile_list, setting_obj, job.temp_dir_path, platform)
    zip_profiles(profile_list, job.selection, job.output_dir)
