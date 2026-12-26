"""Связь с рабочим столом: где он, как открыть страницу и папку. В WSL рабочий стол и браузер берутся из Windows."""
import platform
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

WSL = "microsoft" in platform.release().lower()
SYSTEM32 = "/mnt/c/Windows/System32"


def _output(*command):
    """Вывод команды или пустая строка, если она не сработала."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", errors="replace").strip() if done.returncode == 0 else ""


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
        powershell = shutil.which("powershell.exe") or f"{SYSTEM32}/WindowsPowerShell/v1.0/powershell.exe"
        # без UTF-8 испортились бы имена пользователей на кириллице
        found = _output(powershell, "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                        "[Environment]::GetFolderPath('Desktop')").lstrip("\ufeff")
        if found:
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
