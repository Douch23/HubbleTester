"""Устанавливает то, чего нет в pip: python -m hubbletester.install

PolyChord скачивается с его официальной страницы на GitHub и собирается на этом компьютере. Данные сверхновых и
BAO скачивает Cobaya из своих хранилищ. Всё ложится внутрь окружения Python, поэтому вместе с ним и удаляется.
"""
import shutil
import subprocess
import sys

from .sampling.cobaya_run import DATASETS, PACKAGES_PATH
from .sampling.messages import PACKAGES

COMPONENTS = ["polychord", *(dataset.component for dataset in DATASETS.values() if dataset.folder)]


def main():
    missing = [tool for tool in ("make", "gfortran", "mpicc", "mpirun") if not shutil.which(tool)]
    if missing:
        print(f"Не хватает программ: {', '.join(missing)}. Установите их и повторите:\n    {PACKAGES}")
        return 1
    # --no-set-global: не менять настройки другой Cobaya, если она есть у пользователя
    code = subprocess.call([sys.executable, "-m", "cobaya", "install", *COMPONENTS, "--no-set-global",
                            "--packages-path", str(PACKAGES_PATH)])
    print("Готово." if code == 0 else "Установка не удалась. Скопируйте весь вывод выше и пришлите его.")
    return code


if __name__ == "__main__":
    sys.exit(main())
