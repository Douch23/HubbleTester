"""Связь с рабочим столом: где он, как открыть страницу и папку. В WSL рабочий стол и браузер берутся из Windows.

python -m hubbletester.ui.desktop создает ярлык на рабочем столе Windows.
"""
import getpass
import os
import platform
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

WSL = "microsoft" in platform.release().lower()
SYSTEM32 = "/mnt/c/Windows/System32"
CODE = Path(__file__).resolve().parents[2]


def _output(*command):
    """Вывод команды или пустая строка, если она не сработала."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", errors="replace").strip() if done.returncode == 0 else ""


def _powershell(code):
    program = shutil.which("powershell.exe") or f"{SYSTEM32}/WindowsPowerShell/v1.0/powershell.exe"
    # без UTF-8 испортились бы имена пользователей на кириллице
    return _output(program, "-NoProfile", "-Command", f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; {code}"
                   ).lstrip("\ufeff")


def local_path(text):
    """Путь, который ввел человек: понимает ~, кавычки и, в WSL, пути Windows вида C:\\Users\\..."""
    text = text.strip().strip("\"'")
    if WSL and re.match(r"[A-Za-z]:([\\/]|$)", text):
        text = _output("wslpath", "-u", text) or text
    return Path(text).expanduser()


def shown_path(path):
    """Путь так, как его привык видеть человек: в WSL это путь Windows."""
    return (WSL and _output("wslpath", "-w", str(path))) or str(path)


def report_folder():
    """Папка для отчетов, которая предлагается сначала: HubbleTester на рабочем столе."""
    if WSL:
        if found := _powershell("[Environment]::GetFolderPath('Desktop')"):
            return found.rstrip("\\") + "\\HubbleTester"
    desktop = Path(_output("xdg-user-dir", "DESKTOP") or Path.home() / "Desktop")
    return str((desktop if desktop.is_dir() else Path.home()) / "HubbleTester")


def _start(*command):
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def _explorer(target):
    return _start(shutil.which("explorer.exe") or "/mnt/c/Windows/explorer.exe", target)


def open_page(address):
    if not (WSL and _explorer(address)):
        webbrowser.open(address)


def open_folder(path):
    if WSL:
        return _explorer(shown_path(path))
    return _start("open" if sys.platform == "darwin" else "xdg-open", str(path))


def create_shortcut():
    """Ярлык HubbleTester на рабочем столе Windows. True, если он появился."""
    def quoted(text):
        return "'" + str(text).replace("'", "''") + "'"
    start = f"-d {os.environ['WSL_DISTRO_NAME']} -u {getpass.getuser()} --exec bash "
    # Значок копируется в Windows: из папки WSL он виден, только пока WSL работает. Ярлык сначала создается в общей
    # папке: сохранить его сразу по пути с кириллицей Windows умеет не всегда. Двойных кавычек в командах нет, потому
    # что по дороге из WSL в Windows они могут потеряться; [char]34 это такая кавычка.
    return _powershell("; ".join((
        "$ErrorActionPreference = 'Stop'",
        "$folder = $env:LOCALAPPDATA + '\\HubbleTester'",
        "New-Item -ItemType Directory -Force $folder | Out-Null",
        f"Copy-Item -LiteralPath {quoted(shown_path(CODE / 'assets' / 'h0-icon.ico'))} ($folder + '\\h0-icon.ico')",
        "$draft = $env:PUBLIC + '\\HubbleTester.lnk'",
        "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($draft)",
        "$link.TargetPath = $env:SystemRoot + '\\System32\\wsl.exe'",
        f"$link.Arguments = {quoted(start)} + [char]34 + {quoted(CODE / 'start.sh')} + [char]34",
        "$link.IconLocation = '%LOCALAPPDATA%\\HubbleTester\\h0-icon.ico'",
        "$link.Save()",
        "Move-Item -Force -LiteralPath $draft ([Environment]::GetFolderPath('Desktop') + '\\HubbleTester.lnk')",
        "'done'"))).endswith("done")


if __name__ == "__main__":
    sys.exit(0 if WSL and create_shortcut() else 1)
