"""Устанавливает то, чего нет в pip: python -m hubbletester.install

PolyChord скачивается с его официальной страницы на GitHub и собирается на этом компьютере. Данные сверхновых и
BAO скачивает Cobaya из своих хранилищ. Все ложится внутрь окружения Python, поэтому вместе с ним и удаляется.
"""
import os
import shutil
import subprocess
import sys
import time

from .sampling.cobaya_run import DATASETS, PACKAGES_PATH
from .sampling.messages import PACKAGES, command
from .texts import say

COMPONENTS = ["polychord", *(dataset.component for dataset in DATASETS.values() if dataset.folder)]
ATTEMPTS = 3        # загрузка с GitHub иногда обрывается; то, что уже установлено, второй раз не скачивается

POLYCHORD = PACKAGES_PATH / "code" / "PolyChordLite"
POLYCHORD_VERSION = "1.20.1"        # та, которую ждет Cobaya
# Без этих правок PolyChord не работает в новых системах, например в Ubuntu 26.04: файл, что заменить, на что.
# На расчет они не влияют.
FIXES = [
    # сборка идет в пустом окружении, а Open MPI 5 без HOME не запускается
    ("setup.py", 'env["PATH"] = os.environ["PATH"]',
     'env["PATH"] = os.environ["PATH"]; env["HOME"] = os.path.expanduser("~")'),
    # библиотеку, которой нужен исполняемый стек, новые системы не загружают; gfortran 14 и новее умеет обойтись без него
    ("Makefile_gnu", "# clang uses a different",
     'ifeq "$(shell expr `gfortran -dumpversion | cut -f1 -d.` \\>= 14)" "1"\n'
     "FFLAGS += -ftrampoline-impl=heap\nendif\n\n# clang uses a different"),
    # пропущенные запятые в форматах вывода: gfortran 15 останавливает на них расчет
    ("src/polychord/read_write.F90", 'A, """ (Still Active)""', 'A, ","" (Still Active)""'),
    ("src/polychord/feedback.f90", 'F5.2"" (still evaluating)""', 'F5.2,"" (still evaluating)""'),
    ("src/polychord/read_write.F90", 'F8.2 "" per slice', 'F8.2, "" per slice'),
    ("src/polychord/feedback.f90", 'F15.2 "" per slice', 'F15.2, "" per slice'),
]


def download_polychord():
    """Скачивает PolyChord и вносит FIXES. False, если скачать не получилось."""
    from cobaya.install import download_github_release
    if not download_github_release(str(POLYCHORD.parent), "PolyChord/PolyChordLite", POLYCHORD_VERSION):
        return False
    for name, old, new in FIXES:
        file = POLYCHORD / name
        text = file.read_text(encoding="utf-8")
        if old not in text:
            raise RuntimeError(f"PolyChord {POLYCHORD_VERSION}, {name}: {old}")
        file.write_text(text.replace(old, new), encoding="utf-8")
    return True


def build_polychord():
    environment = {**os.environ, "PWD": str(POLYCHORD), "CC": "mpicc", "CXX": "mpicxx"}
    return subprocess.call([sys.executable, "setup.py", "build"], cwd=POLYCHORD, env=environment)


def install():
    """Код завершения: 0, если все установлено."""
    built = PACKAGES_PATH / "polychord.txt"     # появляется, когда PolyChord собран
    # --no-set-global: не менять настройки другой Cobaya, если она есть у пользователя
    cobaya = [sys.executable, "-m", "cobaya", "install", *COMPONENTS, "--no-set-global",
              "--packages-path", str(PACKAGES_PATH)]
    code = 1
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(5)
        if not built.exists():
            if not download_polychord():
                continue
            code = build_polychord()
            if code:                            # повторять сборку бесполезно
                return code
            built.write_text(POLYCHORD_VERSION, encoding="utf-8")
        code = subprocess.call(cobaya)          # проверяет PolyChord и скачивает данные
        if code == 0:
            break
    return code


def main():
    missing = [tool for tool in ("make", "gfortran", "mpicc", "mpirun") if not shutil.which(tool)]
    if missing:
        print(say("install.missing", ", ".join(missing), command(PACKAGES)))
        return 1
    code = install()
    print(say("install.done" if code == 0 else "install.failed"))
    return code


if __name__ == "__main__":
    sys.exit(main())
