import os
import json
from glob import glob
from collections.abc import Callable
from .collections import make_list


def get_dir_files(
        dir: str | list[str],
        ext: str | list[str] = "*",
        recursive: bool = True,
        key: Callable | None = None
) -> list[str]:
    """Returns a `list` with all the files inside folder with extension `ext`.
    It supports a recursive search and searching in more than one root folder
    at a time if `recursive=True` and `dir` is a `list` of `str`,
    respectively.

    Args:
        dir (str | list[str]): Folder(s) to be searched.
        ext (str | list[str]): File extensions to be considered. Accepts `*`
            as a wild card.
        recursive (bool): If `True`, the search inside each folder will be
            recursive.
        key (Callable | None): Key function to sort the results. If it is not
            provided, files will be sorted alphabetically.

    Returns:
        `list` of `str` with the path to each retrieved file.

    Raises:
        FileNotFoundError: If one of the folder(s) cannot be found.
    """
    dir = make_list(dir)
    ext = make_list(ext)

    # Expand user and vars
    for idx, dir_ in enumerate(dir):
        dir[idx] = os.path.expanduser(os.path.expandvars(dir_))

    # Extensions without a leading dot only match the extension itself
    for idx, ext_ in enumerate(ext):
        if ext_ != "*" and not ext_.startswith("."):
            ext[idx] = f".{ext_}"

    # Check dirs exist before fetching content
    for dir_ in dir:
        if not os.path.isdir(dir_):
            raise FileNotFoundError(f"Folder not found: '{dir_}'")

    all_files = []

    # Search dirs
    for dir_ in dir:
        for ext_ in ext:
            if recursive:
                all_files.extend(
                    list(
                        glob(
                            os.path.join(dir_, "**", f"*{ext_}"),
                            recursive=True
                        )
                    )
                )
            else:
                all_files.extend(list(glob(os.path.join(dir_, f"*{ext_}"))))
    
    # Remove duplicates (e.g. a recursive search with the `*` extension)
    all_files = list(dict.fromkeys(all_files))

    # Filter out folders with file-like names (e.g. ending in .wav extension)
    flagged_files = []

    for file in all_files:
        if not os.path.isfile(file):
            flagged_files.append(file)
    
    for flagged_file in flagged_files:
        all_files.remove(flagged_file)

    return sorted(all_files, key=key)


def get_path_error(
        path: str,
        type: str,
        ext: list[str] | None = None
) -> str | None:
    """Checks that a path exists and has the expected type and extension.

    Args:
        path (str): Path to check.
        type (str): Either `file` or `dir`.
        ext (list[str] | None): Valid file extensions, with or without a
            leading dot and ignoring case. If `None`, any extension is valid.

    Returns:
        (str | None): Reason why the path is not valid, or `None` if it is.
    """
    if type == "dir":
        return None if os.path.isdir(path) else f"Folder {path!r} not found"

    if not os.path.isfile(path):
        return f"File {path!r} not found"

    valid_exts = [f".{e.lstrip('.')}" for e in ext or []]

    if valid_exts and not path.lower().endswith(
        tuple(e.lower() for e in valid_exts)
    ):
        return f"File {path!r} should have extension " + " or ".join(valid_exts)

    return None


def write_json(file: str, obj: dict, mode: int = 0o666) -> None:
    """Writes a `.json` file atomically, so that readers never see a partially
    written file.

    Args:
        file (str): Output `.json` file.
        obj (dict): Data to write.
        mode (int): File permissions, before applying the user `umask`.
    """
    def opener(path: str, flags: int) -> int:
        return os.open(path, flags, mode)

    tmp_file = f"{file}.{os.getpid()}.tmp"

    with open(tmp_file, "w", encoding="utf-8", opener=opener) as f:
        json.dump(obj, f, indent=2)

    os.replace(tmp_file, file)


def read_json(file: str) -> dict | None:
    """Reads a `.json` file.

    Args:
        file (str): Input `.json` file.

    Returns:
        (dict | None): File data, or `None` if it does not exist or is not
            valid.
    """
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)

    except (OSError, ValueError):
        return None
