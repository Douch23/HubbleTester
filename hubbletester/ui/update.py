"""Обновление программы. Новая версия это новый тег вида v1.2 на GitHub, он появляется вместе с релизом."""
import os
import subprocess

from ..sampling.cobaya_run import CODE
from .form import InputError


def _git(*command):
    """git в папке программы. Пароль не спрашивает: отвечать на такой вопрос было бы некому."""
    return subprocess.run(["git", "-C", str(CODE), *command], capture_output=True, text=True, errors="replace", timeout=60,
                          stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def new_version():
    """Тег версии, которой здесь еще нет. None, если обновлять нечего или проверить не получилось."""
    if not (CODE / ".git").exists():            # программу скачали архивом
        return None
    try:
        if _git("fetch", "--quiet", "--tags", "origin").returncode:
            return None
        tags = _git("tag", "--list", "v*", "--sort=-version:refname").stdout.split()
        return tags[0] if tags and _git("merge-base", "--is-ancestor", tags[0], "HEAD").returncode else None
    except (OSError, subprocess.TimeoutExpired):        # нет git или интернета
        return None


def install_version():
    """Переходит на новую версию. Свои правки в файлах не теряются: если они мешают, git откажется обновлять."""
    version = new_version()
    if not version:
        return
    done = _git("merge", "--quiet", "--ff-only", version)
    if done.returncode:
        raise InputError("update", done.stderr.strip())
