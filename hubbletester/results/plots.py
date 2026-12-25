"""Графики результатов."""
import matplotlib.pyplot as plt
import numpy as np


def plot_hubble(result, data, curves=300):
    """H(z): точки хронометров с ошибками, медиана модели и полоса 68%. Возвращает Figure."""
    z = np.linspace(0, 1.05 * data.z.max(), 200)
    rows = np.linspace(0, len(result.samples) - 1, curves).astype(int)
    models = np.array([result.formula(z, dict(zip(result.names, point))) for point in result.samples[rows]])
    low, middle, high = np.nanpercentile(models, [15.865, 50, 84.135], axis=0)

    fig, ax = plt.subplots(figsize=(7, 4.5), layout="constrained")
    ax.fill_between(z, low, high, color="#0072B2", alpha=0.25, lw=0, label="модель, 68%")
    ax.plot(z, middle, color="#0072B2", label="модель, медиана")
    ax.errorbar(data.z, data.h, data.sigma, fmt="o", ms=4, color="0.2", elinewidth=0.9, capsize=2,
                label="хронометры, ±1σ (полная ошибка)")
    ax.set_xlabel("$z$")
    ax.set_ylabel("$H(z)$, км/с/Мпк")
    ax.set_xlim(0, z[-1])
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left", frameon=False)
    return fig
