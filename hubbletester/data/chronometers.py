"""Космические хронометры: измерения H(z) и их ковариационная матрица.

    data = chronometers_33()                              # встроенный набор
    data = load_chronometers("table.csv", "matrix.txt")   # свои файлы
    data.z, data.h, data.cov
"""
import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..texts import TextError

FOLDER = Path(__file__).resolve().parents[2] / "data"


class DataError(TextError):
    """Ошибка в файлах данных. Тексты лежат в texts/messages.txt, имена начинаются с data."""
    section = "data"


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
