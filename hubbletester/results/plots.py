"""Графики результатов. Каждая функция возвращает Figure."""
import contextlib
import functools
import io

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from scipy.constants import c

from .kinematics import kinematics
from .text import latex_name, latex_number

MODEL, LCDM, POINTS = "#0072B2", "0.35", "0.2"
SINGLE = {"CC": "#E69F00", "SN": "#0072B2", "BAO": "#009E73"}       # цвета различимы и при дальтонизме
JOINT = ("0.15", "#CC79A7", "#D55E00", "#56B4E9")
DASHES = ("-", "--", "-.", ":")
QUANTITIES = {
    "q": ("$q(z)$", "параметр замедления"),
    "j": ("$j(z)$", "параметр рывка"),
    "w": (r"$\omega_{\mathrm{eff}}(z)$", "эффективный параметр состояния"),
}
BAO = {     # величина в данных Cobaya: (подпись, маркер, цвет)
    "DM_over_rs": ("$D_M/r_d$", "o", "#0072B2"),
    "DH_over_rs": ("$D_H/r_d$", "s", "#D55E00"),
    "DV_over_rs": ("$D_V/r_d$", "^", "0.15"),
}
STYLE = {"font.size": 9, "axes.labelsize": 9, "legend.fontsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
         "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False, "savefig.dpi": 300}


# минус: ширину сглаживания GetDist выбирает сам, здесь она в полтора раза больше. Иначе на коротких цепочках видны
# случайные горбы. На числа в таблицах это не влияет: они считаются прямо по цепочке
SMOOTHING = {"ignore_rows": 0, "smooth_scale_1D": -1.5, "smooth_scale_2D": -1.5}


def styled(function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        with plt.rc_context(STYLE):
            return function(*args, **kwargs)
    return wrapper


def colors(fits):
    """Цвет каждого расчёта: у отдельных наборов данных он всегда один и тот же."""
    joint = iter(JOINT * len(fits))
    return {label: SINGLE.get(label) or next(joint) for label in fits}


# --- треугольные графики ------------------------------------------------------
def _samples(fit, label, names):
    with contextlib.redirect_stdout(io.StringIO()):
        from getdist import MCSamples
        columns = [fit.names.index(name) for name in names]
        return MCSamples(samples=fit.samples[:, columns], weights=fit.weights, names=names, label=label,
                         labels=[latex_name(fit, name) for name in names],
                         ranges={name: fit.priors[name] for name in names}, settings=SMOOTHING)


def _triangle(samples, names, palette):
    from getdist import plots
    plotter = plots.get_subplot_plotter(width_inch=min(6.7, 2.4 + 1.2 * len(names)))
    settings = plotter.settings
    settings.scaling = False
    settings.axes_fontsize, settings.axes_labelsize, settings.legend_fontsize = 8, 10, 9
    settings.alpha_filled_add, settings.figure_legend_frame = 0.7, False
    plotter.triangle_plot(samples, names, filled=True, contour_colors=palette, legend_loc="upper right")
    for ax in filter(None, plotter.subplots.flat):
        ax.spines[["top", "right"]].set_visible(True)
    for ax in plotter.subplots.diagonal():
        ax.set_ylim(0, 1.1)             # запас сверху, чтобы кривая не касалась рамки
    return plotter


@styled
def plot_triangle(fit, label="", color=MODEL):
    """Все параметры одного расчёта; над диагональю медиана и 68% интервал."""
    plotter = _triangle([_samples(fit, label, fit.names)], fit.names, [color])
    for i, name in enumerate(fit.names):
        plotter.subplots[i, i].set_title(f"${latex_name(fit, name)} = {latex_number(fit.interval(name))}$",
                                         fontsize=8 if len(fit.names) < 5 else 7)
    return plotter.fig


@styled
def plot_triangles(fits):
    """Параметры формулы по всем расчётам сразу. fits: {подпись: результат}."""
    names, palette = list(next(iter(fits.values())).formula.params), colors(fits)
    samples = [_samples(fit, label, names) for label, fit in fits.items()]
    return _triangle(samples, names, list(palette.values())).fig


# --- соответствие данным ------------------------------------------------------
@styled
def plot_hubble(result, data, curves=300, reference=None):
    """H(z): точки хронометров, медиана модели и полоса 68%. reference: расчёт ΛCDM для сравнения."""
    z = np.linspace(0, 1.05 * data.z.max(), 200)
    models = np.array([result.formula(z, dict(zip(result.names, point))) for point in result.draw(curves)])
    low, middle, high = np.nanpercentile(models, [15.865, 50, 84.135], axis=0)

    fig, ax = plt.subplots(figsize=(6.5, 4.2), layout="constrained")
    ax.fill_between(z, low, high, color=MODEL, alpha=0.25, lw=0, label="модель, 68%")
    ax.plot(z, middle, color=MODEL, label="модель, медиана")
    if reference:
        ax.plot(z, reference.formula(z, reference.best), "--", color=LCDM, label="ΛCDM, лучшая точка")
    ax.errorbar(data.z, data.h, data.sigma, fmt="o", ms=4, color=POINTS, elinewidth=0.9, capsize=2,
                label="хронометры, ±1σ (полная ошибка)")
    ax.set_xlabel("$z$")
    ax.set_ylabel("$H(z)$, км/с/Мпк")
    ax.set_xlim(0, z[-1])
    ax.set_ylim(bottom=0)
    ax.legend(loc="upper left")
    return fig


def distance_modulus(fit, z, z_helio=None):
    """μ(z) в лучшей точке. Правдоподобие Pantheon+ берёт множитель 1+z в гелиоцентрической системе."""
    from ..sampling.components import comoving_distance
    order = np.argsort(z)
    distance = np.empty(len(z))
    distance[order] = comoving_distance(fit.formula, fit.best, np.asarray(z)[order])
    return 5 * np.log10((1 + (z if z_helio is None else z_helio)) * distance) + 25


def binned(residual, inverse_cov, groups):
    """Среднее остатков в каждой группе и его ошибка, с полной ковариацией (обобщённый МНК)."""
    design = (groups[:, None] == np.unique(groups)).astype(float)
    cov = np.linalg.inv(design.T @ inverse_cov @ design)
    return cov @ (design.T @ (inverse_cov @ residual)), np.sqrt(np.diag(cov))


@styled
def plot_supernovae(fit, reference=None, bins=15):
    """μ(z) сверхновых и отклонения от модели. Здесь только сверхновые, по которым измеряют расстояния: 77 точек
    в галактиках с цефеидами задают M_B и от формулы H(z) не зависят."""
    like = fit.likelihoods["SN"]
    use = ~like.is_calibrator
    z, helio, magnitude = like.zcmb[use], like.zhel[use], like.mag[use]
    cov = like.covs["mag"][np.ix_(use, use)]
    curve = np.geomspace(z.min(), z.max(), 300)
    residual = magnitude - fit.best["Mb"] - distance_modulus(fit, z, helio)
    groups = np.minimum(np.arange(len(z)) * bins // len(z), bins - 1)[np.argsort(np.argsort(z))]
    mean, error = binned(residual, np.linalg.inv(cov), groups)
    center = np.array([np.exp(np.log(z[groups == g]).mean()) for g in range(bins)])

    fig, (top, bottom) = plt.subplots(2, 1, figsize=(6.5, 5.2), sharex=True, height_ratios=(2, 1),
                                      layout="constrained")
    for ax, y in ((top, magnitude - fit.best["Mb"]), (bottom, residual)):
        ax.errorbar(z, y, np.sqrt(np.diag(cov)), fmt=".", ms=2.5, color="0.55", elinewidth=0.4, alpha=0.45,
                    label=f"Pantheon+, {len(z)} точек, ±1σ", zorder=1, rasterized=True)
    top.plot(curve, distance_modulus(fit, curve), color=MODEL, label="модель, лучшая точка", zorder=3)
    bottom.axhline(0, color=MODEL, zorder=2)
    if reference:
        # данные смещены на M_B модели, поэтому к ΛCDM добавляется разность двух M_B
        shifted = distance_modulus(reference, curve) + reference.best["Mb"] - fit.best["Mb"]
        top.plot(curve, shifted, "--", color=LCDM, label="ΛCDM, лучшая точка", zorder=4)
        bottom.plot(curve, shifted - distance_modulus(fit, curve), "--", color=LCDM, zorder=4)
    bottom.errorbar(center, mean, error, fmt="o", ms=4, color="black", capsize=2, zorder=5,
                    label="внизу: среднее по группам, полная ковариация")
    top.set_ylabel(r"$\mu(z)$, зв. вел.")
    bottom.set_ylabel(r"$\mu - \mu_{\mathrm{модель}}$")
    bottom.set_xlabel("$z$")
    bottom.set_xscale("log")
    ticks = [0.01, 0.03, 0.1, 0.3, 1, 2]
    bottom.set_xticks(ticks, [f"{t:g}" for t in ticks])
    bottom.set_xticks([], minor=True)
    bottom.set_xlim(0.9 * z.min(), 1.1 * z.max())
    bottom.set_ylim(-0.6, 0.6)
    top.legend(handles=[*top.get_legend_handles_labels()[0], bottom.get_legend_handles_labels()[0][-1]],
               loc="upper left")
    return fig


def bao_distance(fit, z, observable):
    """D_M, D_H или D_V в лучшей точке, делённые на r_d."""
    from ..sampling.components import comoving_distance
    across, along = comoving_distance(fit.formula, fit.best, z), c / 1e3 / fit.formula(z, fit.best)
    value = {"DM": across, "DH": along, "DV": np.cbrt(z * across**2 * along)}[observable[:2]]
    return value / fit.best["rdrag"]


@styled
def plot_bao(fit, reference=None):
    """Расстояния BAO, делённые на r_d√z (так все точки помещаются на одну шкалу), и отклонения от модели."""
    like = fit.likelihoods["BAO"]
    table, sigma = like.data, np.sqrt(np.diag(like.cov))
    curve = np.linspace(0.2, 1.05 * table["z"].max(), 200)
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(6.5, 5.2), sharex=True, height_ratios=(2, 1),
                                      layout="constrained")
    for observable, (name, marker, color) in BAO.items():
        rows = (table["observable"] == observable).to_numpy()
        if not rows.any():
            continue
        z, value, error = table["z"].to_numpy()[rows], table["value"].to_numpy()[rows].astype(float), sigma[rows]
        best, model = bao_distance(fit, curve, observable), bao_distance(fit, z, observable)
        top.plot(curve, best / np.sqrt(curve), color=color, lw=1.2)
        if reference:
            lcdm = bao_distance(reference, curve, observable)
            top.plot(curve, lcdm / np.sqrt(curve), "--", color=color, lw=1)
            bottom.plot(curve, 100 * (lcdm / best - 1), "--", color=color, lw=1)
        look = {"fmt": marker, "ms": 5, "color": color, "capsize": 2, "label": name}
        top.errorbar(z, value / np.sqrt(z), error / np.sqrt(z), **look)
        shift = {"DM": -0.012, "DH": 0.012, "DV": 0}[observable[:2]]        # чтобы точки не закрывали друг друга
        bottom.errorbar(z + shift, 100 * (value / model - 1), 100 * error / model, **look)
    bottom.axhline(0, color="0.5", lw=1, zorder=0)
    top.set_ylabel(r"$D\,/\,(r_d\sqrt{z})$")
    bottom.set_ylabel("данные − модель, %")
    bottom.set_xlabel("$z$")
    lines = [Line2D([], [], color="0.4", label="модель, лучшая точка")]
    if reference:
        lines.append(Line2D([], [], color="0.4", ls="--", label="ΛCDM, лучшая точка"))
    handles = top.get_legend_handles_labels()[0]
    fig.legend(handles=[*handles, *lines], loc="outside upper center", ncols=3)
    return fig


# --- кинематика ---------------------------------------------------------------
@styled
def plot_kinematics(name, curves):
    """q(z), j(z) или ω_eff(z) (name: "q", "j", "w"): медиана и полоса 68%. curves: {подпись: Kinematics}.

    На графике q(z) точками отмечен переход к ускорению, q = 0, а под ним показаны эти z с ошибками ±1σ.
    """
    palette = colors(curves)
    found = {label: item.transition() for label, item in curves.items()} if name == "q" else {}
    found = {label: value for label, value in found.items() if value}
    if found:
        fig, (ax, strip) = plt.subplots(2, 1, figsize=(6.5, 4.3 + 0.22 * len(found)), sharex=True,
                                        height_ratios=(3.4, 0.3 + 0.22 * len(found)), layout="constrained")
    else:
        fig, ax = plt.subplots(figsize=(6.5, 4.2), layout="constrained")
    handles = []
    for i, (label, item) in enumerate(curves.items()):
        low, middle, high = item.band(name)
        color, dash = palette[label], DASHES[i % len(DASHES)]
        ax.fill_between(item.z, low, high, color=color, alpha=0.18, lw=0)
        ax.plot(item.z, middle, dash, color=color, lw=1.6)
        handles.append(Line2D([], [], color=color, ls=dash, lw=1.6, label=label))
        if label in found:
            middle, up, down = found[label]
            ax.plot(middle, 0, "o", ms=6, color=color, mec="white", mew=0.8, zorder=5)
            row = list(found).index(label)
            strip.errorbar(middle, row, xerr=[[down], [up]], fmt="o", ms=5, color=color, elinewidth=1.6, capsize=3)
            strip.annotate(f"$z_t = {latex_number(found[label])}$", (middle + up, row), xytext=(8, 0),
                           textcoords="offset points", va="center", fontsize=8)
    level = {"q": 0, "j": 1, "w": -1 / 3}[name]
    ax.axhline(level, color="0.5", lw=0.9, zorder=0)
    note = {"q": "выше линии $q = 0$: замедление, ниже: ускорение", "j": "линия $j = 1$: ΛCDM",
            "w": r"ниже линии $\omega_{\mathrm{eff}} = -1/3$: ускорение"}[name]
    if found:
        strip.set_yticks(range(len(found)), found)
        strip.set_ylim(len(found) - 0.4, -0.6)
        strip.set_title("Переход к ускорению, $q(z_t) = 0$, ±1σ", fontsize=8, loc="left")
    (strip if found else ax).set_xlabel("$z$")
    ax.set_ylabel(QUANTITIES[name][0])
    ax.set_xlim(0, next(iter(curves.values())).z[-1])
    if name == "j":
        low, high = ax.get_ylim()
        ax.set_ylim(min(low, 0), max(high, 2))
    fig.legend(handles=handles, loc="outside upper center", ncols=min(4, len(handles)), title=note, title_fontsize=8)
    return fig


def all_kinematics(fits):
    return {label: kinematics(fit) for label, fit in fits.items()}
