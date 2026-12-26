"""Окно выбора папки: что показать в нем и как создать новую папку. В WSL это папки Windows."""
import os
import re
from pathlib import Path

from . import desktop
from .form import InputError

DRIVES = Path("/mnt")           # здесь WSL показывает диски Windows
FORBIDDEN = r'[\\/:*?"<>|\x00-\x1f]'


def _shown(path):
    """Диски Windows выглядят как C:\\..., папки самого Linux остаются как есть."""
    shown = desktop.shown_path(path)
    return shown if re.match(r"[A-Za-z]:", shown) else str(path)


def _drives():
    if not desktop.WSL:
        return []
    return [{"name": f"{path.name.upper()}:", "path": f"{path.name.upper()}:\\"} for path in sorted(DRIVES.iterdir())
            if len(path.name) == 1 and os.path.ismount(path)]


def _nearest(text):
    """Папка из поля ввода или ближайшая существующая над ней: папка для отчетов появляется только при расчете."""
    path = desktop.local_path(text) if text.strip() else Path.home()
    if not path.is_absolute():
        path = Path.home()
    while not path.is_dir():
        path = path.parent
    return path


def show(text, places):
    """Содержимое папки для окна выбора. Пустой path означает список дисков."""
    drives = _drives()
    places = [*places, *drives]
    if text == "" and drives:
        return {"path": "", "parent": None, "places": places, "folders": drives}
    path = _nearest(text)
    try:
        with os.scandir(path) as entries:
            names = sorted((entry.name for entry in entries if entry.name[0] not in ".$" and _is_folder(entry)),
                           key=str.casefold)
    except OSError:
        raise InputError("closed_folder", _shown(path)) from None
    shown = _shown(path)
    top = path.parent == path or (drives and path.parent == DRIVES)
    separator = "\\" if re.match(r"[A-Za-z]:", shown) else "/"
    base = shown if shown.endswith(separator) else shown + separator
    return {"path": shown, "parent": ("" if drives else None) if top else _shown(path.parent), "places": places,
            "folders": [{"name": name, "path": base + name} for name in names]}


def _is_folder(entry):
    try:
        return entry.is_dir()
    except OSError:             # служебные файлы Windows, к которым нет доступа
        return False


def create(text, name):
    """Создает папку и возвращает путь к ней. Если такая уже есть, просто открывает ее."""
    name = name.strip().rstrip(".")
    if not name:
        raise InputError("empty")
    if re.search(FORBIDDEN, name):
        raise InputError("folder_name")
    path = desktop.local_path(text) / name
    try:
        path.mkdir(exist_ok=True)
    except OSError:
        raise InputError("folder", _shown(path.parent)) from None
    return _shown(path)
