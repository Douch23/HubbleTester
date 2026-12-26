"""Правдоподобия наборов данных.

У каждого правдоподобия одинаковый вид: name, size (число точек) и chi2(hubble), где hubble это
функция z -> H(z). Поэтому в объединенном анализе chi2 разных наборов просто складываются.
"""
from .chronometers import ChronometerLikelihood

__all__ = ["ChronometerLikelihood"]
