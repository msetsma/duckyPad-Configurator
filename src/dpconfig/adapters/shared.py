"""App-data paths and the file, zip and folder helpers (step L1b: the rest of the old ``shared``).

The constants went to ``dp_constants``, ``dp_file_op`` to ``file_op.DpFileOp``,
the URL helpers to ``web_links`` and the import-time setup to ``app_bootstrap``.
These bodies are unchanged; they move to the adapters layer in L3.
"""
import os
import shutil
from platformdirs import user_data_dir
from pathlib import Path

from dpconfig.adapters.console_log import console

__all__ = [
    'MAX_FILE_COUNT',
    'MAX_FILE_SIZE',
    'MAX_TOTAL_UNCOMPRESSED_SIZE',
    'app_save_path',
    'backup_path',
    'delete_path',
    'ensure_dir',
    'ext_lib_path',
    'get_profile_dir',
    'hid_dump_path',
    'is_safe_path',
    'last_two_levels',
    'open_directory_in_file_browser',
    'reset_directory',
    'snippet_path',
    'temp_dir_path',
    'unzip_to_own_directory',
    'zip_directory',
]


def ensure_dir(dir_path):
    os.makedirs(dir_path, exist_ok=True)

appname = 'duckypad_config'
appauthor = 'dekuNukem'
app_save_path = user_data_dir(appname, appauthor, roaming=True)
backup_path = os.path.join(app_save_path, 'profile_backups')
hid_dump_path = os.path.join(app_save_path, "hid_dump")
temp_dir_path = os.path.join(app_save_path, "temp_dir")
ext_lib_path = os.path.join(app_save_path, "dpds_libs")
snippet_path = Path(app_save_path) / 'snippets'  # F22d: one JSON file per snippet


def last_two_levels(full_path):
    return os.path.join(*full_path.split(os.sep)[-2:])

def delete_path(path):
    path = Path(path)
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.is_file():
            path.unlink()
    except Exception as e:
        console.info('delete_path: %s', e)

import zipfile

def zip_directory(source_dir_path, output_zip_path):
    top_level_folder_name = os.path.basename(os.path.normpath(source_dir_path))
    with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(source_dir_path):
            for file in files:
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, start=source_dir_path)
                arcname = os.path.join(top_level_folder_name, relative_path)
                zipf.write(file_path, arcname)

import platform
import subprocess
def open_directory_in_file_browser(path):
    system = platform.system()
    if system == 'Windows':
        os.startfile(path)
    elif system == 'Darwin':
        subprocess.run(['open', path])
    elif system == 'Linux':
        subprocess.run(['xdg-open', path])

MAX_TOTAL_UNCOMPRESSED_SIZE = 10 * 1024 * 1024
MAX_FILE_COUNT = 256
MAX_FILE_SIZE = 1 * 1024 * 1024


def is_safe_path(base_path: str, target_path: str) -> bool:
    """Return True when target_path resolves to base_path or a path inside it (zip-slip guard, B39).

    A component-wise containment test, not a string prefix: a sibling such as
    'temp_dirX' is outside 'temp_dir'. normcase folds case and separators on
    Windows; a target on another drive is outside.
    """
    base = os.path.normcase(os.path.realpath(base_path))
    target = os.path.normcase(os.path.realpath(target_path))
    try:
        return os.path.commonpath([base, target]) == base
    except ValueError:  # different drives on Windows
        return False

def reset_directory(dir_path):
    if os.path.exists(dir_path):
        shutil.rmtree(dir_path)
    os.makedirs(dir_path)

def unzip_to_own_directory(zip_file_path, output_dir_path):
    reset_directory(output_dir_path)

    with zipfile.ZipFile(zip_file_path, 'r') as zip_ref:
        infos = zip_ref.infolist()
        if len(infos) > MAX_FILE_COUNT:
            raise ValueError('Too many files in zip archive')

        total_uncompressed_size = sum(info.file_size for info in infos)
        if total_uncompressed_size > MAX_TOTAL_UNCOMPRESSED_SIZE:
            raise ValueError('Uncompressed size too large')

        for info in infos:
            if info.file_size > MAX_FILE_SIZE:
                raise ValueError(f'File {info.filename} is too large')

            extracted_path = os.path.join(output_dir_path, info.filename)
            if not is_safe_path(output_dir_path, extracted_path):
                raise ValueError(f'Unsafe file path detected: {info.filename}')

            zip_ref.extract(info, output_dir_path)

def get_profile_dir(dir_path):
    if not os.path.isdir(dir_path):
        return None
    for entry in os.listdir(dir_path):
        full_path = os.path.join(dir_path, entry)
        if os.path.isdir(full_path) and entry.startswith("profile"):
            return full_path
    return None

