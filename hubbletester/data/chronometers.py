"""Космические хронометры: измерения H(z) и их ковариационная матрица.

    data = chronometers_33()                              # встроенный набор
    data = load_chronometers("table.csv", "matrix.txt")   # свои файлы
    data.z, data.h, data.cov
"""
import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).resolve().parents[2] / "data"

MESSAGES = {
    "no_file": ("Не найден файл {0}.", "File {0} is not found."),
    "columns": ("В файле {0} нет столбцов: {1}.", "File {0} has no columns: {1}."),
    "bad_row": ("Файл {0}, строка {1}: в столбце {2} не число.",
                "File {0}, line {1}: column {2} is not a number."),
    "values": ("В файле {0} должны быть z ≥ 0, H > 0 и sigma_total > 0.",
               "File {0} must have z ≥ 0, H > 0 and sigma_total > 0."),
    "cov_read": ("Файл {0} не читается как таблица чисел.", "File {0} is not a table of numbers."),
    "cov_shape": ("Ковариация имеет размер {0}, а точек {1}.", "The covariance has shape {0} for {1} points."),
    "cov_symmetric": ("Ковариационная матрица не симметрична.", "The covariance matrix is not symmetric."),
    "cov_positive": ("Ковариационная матрица не положительно определена.",
                     "The covariance matrix is not positive definite."),
    "cov_diagonal": ("Диагональ ковариации не совпадает с sigma_total при z = {0}. "
                     "Возможно, файлы от разных наборов или строки идут в разном порядке.",
                     "The covariance diagonal disagrees with sigma_total at z = {0}. "
                     "The files may belong to different sets or be ordered differently."),
}


class DataError(ValueError):
    """Ошибка в файлах данных."""

    def __init__(self, code, *args):
        self.code, self.fmt_args = code, args
        super().__init__(self.message("ru"))

    def message(self, lang="ru"):
        ru, en = MESSAGES[self.code]
        return (en if lang == "en" else ru).format(*self.fmt_args)


@dataclass(frozen=True)
class Chronometers:
    """z, H(z) в км/с/Мпк, ковариация в (км/с/Мпк)² и источник каждой точки."""
    z: np.ndarray
    h: np.ndarray
    cov: np.ndarray
    references: tuple

    @property
    def sigma(self):
        """Полная ошибка каждой точки: корень из диагонали ковариации."""
        return np.sqrt(np.diag(self.cov))

    def __len__(self):
        return len(self.z)


def load_chronometers(table, covariance):
    """Читает таблицу (CSV) и матрицу (текст), проверяет, что они подходят друг к другу."""
    table, covariance = Path(table), Path(covariance)
    for path in (table, covariance):
        if not path.is_file():
            raise DataError("no_file", path)

    z, h, sigma, references = _read_table(table)
    try:
        cov = np.loadtxt(covariance, ndmin=2)
    except ValueError:
        raise DataError("cov_read", covariance.name) from None

    if cov.shape != (len(z), len(z)):
        raise DataError("cov_shape", "×".join(map(str, cov.shape)), len(z))
    if not np.allclose(cov, cov.T, rtol=1e-6, atol=0):
        raise DataError("cov_symmetric")
    try:
        np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        raise DataError("cov_positive") from None
    wrong = np.abs(np.sqrt(np.diag(cov)) / sigma - 1) > 1e-3
    if wrong.any():
        raise DataError("cov_diagonal", z[wrong][0])
    return Chronometers(z, h, cov, references)


def chronometers_33():
    """Встроенный набор: 33 точки из папки data (источники в README)."""
    return load_chronometers(FOLDER / "cc33.csv", FOLDER / "cc33_cov.txt")


def _read_table(path):
    columns = ("z", "H", "sigma_total")
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = [c for c in (*columns, "reference") if c not in (reader.fieldnames or [])]
        if missing:
            raise DataError("columns", path.name, ", ".join(missing))
        numbers, references = [], []
        for row in reader:
            for column in columns:
                try:
                    numbers.append(float(row[column]))
                except (TypeError, ValueError):
                    raise DataError("bad_row", path.name, reader.line_num, column) from None
            references.append(row["reference"])
    z, h, sigma = np.array(numbers, dtype=float).reshape(-1, 3).T
    if not (len(z) and np.isfinite(numbers).all() and (z >= 0).all() and (h > 0).all() and (sigma > 0).all()):
        raise DataError("values", path.name)
    return z, h, sigma, tuple(references)
