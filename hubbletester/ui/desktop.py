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
# Отсюда запускаются программы Windows: из папки внутри WSL они на некоторых компьютерах отвечают «Invalid argument»
START_FOLDER = "/mnt/c/Windows" if WSL and Path("/mnt/c/Windows").is_dir() else None
INTEROP = Path("/run/WSL")           # здесь WSL держит каналы связи с Windows


def _output(*command, timeout=15):
    """Вывод команды или пустая строка, если она не сработала."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL,
                              cwd=START_FOLDER)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", errors="replace").strip() if done.returncode == 0 else ""


def _powershell(code, timeout=15):
    program = shutil.which("powershell.exe") or f"{SYSTEM32}/WindowsPowerShell/v1.0/powershell.exe"
    # без UTF-8 испортились бы имена пользователей на кириллице
    return _output(program, "-NoProfile", "-Command", f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; {code}",
                   timeout=timeout).lstrip("\ufeff")


def connect_windows():
    """Восстанавливает переменные, через которые WSL связан с Windows: их стирают, например, su и sudo su."""
    if not WSL:
        return
    if not os.environ.get("WSL_INTEROP"):
        sockets = sorted(INTEROP.glob("*_interop"), key=lambda path: path.stat().st_mtime, reverse=True)
        for socket in sockets:              # среди них бывают оставшиеся от закрытых окон
            os.environ["WSL_INTEROP"] = str(socket)
            if _powershell("'ok'") == "ok":
                break
        else:
            os.environ.pop("WSL_INTEROP", None)
            return
    if not os.environ.get("WSL_DISTRO_NAME"):
        # Имя системы, которая открывается по умолчанию. Если их несколько, проверяем, что программа лежит именно в ней
        name = _powershell("$all = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss'; "
                           "$id = (Get-ItemProperty $all).DefaultDistribution; "
                           "(Get-ItemProperty (Join-Path $all $id)).DistributionName")
        if name and _output(f"{SYSTEM32}/wsl.exe", "-d", name, "--exec", "cat", str(CODE / "start.sh")):
            os.environ["WSL_DISTRO_NAME"] = name


def local_path(text):
    """Путь, который ввел человек: понимает ~, кавычки и, в WSL, пути Windows вида C:\\Users\\..."""
    text = text.strip().strip("\"'")
    if WSL and re.match(r"[A-Za-z]:([\\/]|$)", text):
        text = _output("wslpath", "-u", text) or text
    return Path(text).expanduser()


def shown_path(path):
    """Путь так, как его привык видеть человек: в WSL это путь Windows."""
    return (WSL and _output("wslpath", "-w", str(path))) or str(path)


def places():
    """Рабочий стол, документы и загрузки: [{text, path}], text это имя текста после ui."""
    names = ("desktop", "documents", "downloads")
    if WSL:
        found = _powershell("[Environment]::GetFolderPath('Desktop'); [Environment]::GetFolderPath('MyDocuments'); "
                            "(New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path").splitlines()
    else:
        found = [_output("xdg-user-dir", name) for name in ("DESKTOP", "DOCUMENTS", "DOWNLOAD")]
    home = [] if WSL else [{"text": "place_home", "path": str(Path.home())}]
    return home + [{"text": f"place_{name}", "path": path.strip()} for name, path in zip(names, found)
                   if path.strip() and path.strip() != str(Path.home())]


def report_folder():
    """Папка для отчетов, которая предлагается сначала: HubbleTester на рабочем столе."""
    if WSL:
        if found := _powershell("[Environment]::GetFolderPath('Desktop')"):
            return found.rstrip("\\") + "\\HubbleTester"
    desktop = Path(_output("xdg-user-dir", "DESKTOP") or Path.home() / "Desktop")
    # в домашней папке имя HubbleTester уже занято самой программой
    return str(desktop / "HubbleTester" if desktop.is_dir() else Path.home() / "HubbleTester_reports")


def _start(*command):
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, cwd=START_FOLDER)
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
    if not os.environ.get("WSL_DISTRO_NAME"):
        return False

    def quoted(text):
        return "'" + str(text).replace("'", "''") + "'"
    start = f"-d {os.environ['WSL_DISTRO_NAME']} -u {getpass.getuser()} --exec bash "
    # Значок копируется в Windows: из папки WSL он виден, только пока WSL работает, а иногда не виден совсем. Ярлык
    # сначала создается в общей папке: сохранить его сразу по пути с кириллицей Windows умеет не всегда. Двойных кавычек
    # в командах нет, потому что по дороге из WSL в Windows они могут потеряться; [char]34 это такая кавычка.
    folder = _powershell("$folder = $env:LOCALAPPDATA + '\\HubbleTester'; "
                         "New-Item -ItemType Directory -Force $folder | Out-Null; $folder", timeout=60)
    if not folder:
        return False
    shutil.copyfile(CODE / "assets" / "h0-icon.ico", local_path(folder) / "h0-icon.ico")
    return _powershell("; ".join((
        "$ErrorActionPreference = 'Stop'",
        "$draft = $env:PUBLIC + '\\HubbleTester.lnk'",
        "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($draft)",
        "$link.TargetPath = $env:SystemRoot + '\\System32\\wsl.exe'",
        f"$link.Arguments = {quoted(start)} + [char]34 + {quoted(CODE / 'start.sh')} + [char]34",
        "$link.IconLocation = '%LOCALAPPDATA%\\HubbleTester\\h0-icon.ico'",
        "$link.Save()",
        "Move-Item -Force -LiteralPath $draft ([Environment]::GetFolderPath('Desktop') + '\\HubbleTester.lnk')",
        "'done'")), timeout=60).endswith("done")        # на новом компьютере PowerShell впервые открывается долго


if __name__ == "__main__":
    connect_windows()
    sys.exit(0 if WSL and create_shortcut() else 1)
