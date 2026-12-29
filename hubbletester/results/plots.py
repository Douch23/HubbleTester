"""Графики результатов. Каждая функция возвращает Figure."""
import contextlib
import functools
import io

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from scipy.constants import c

from ..texts import say
from .kinematics import kinematics
from .text import latex_name, latex_number, model_name

MODEL, LCDM, POINTS = "#0072B2", "0.35", "0.2"
SINGLE = {"CC": "#E69F00", "SN": "#0072B2", "BAO": "#009E73"}       # цвета различимы и при дальтонизме
JOINT = ("0.15", "#CC79A7", "#D55E00", "#56B4E9")
MODELS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00")   # модели на общих графиках
DASHES = ("-", "--", "-.", ":", (0, (5, 1, 1, 1, 1, 1)), (0, (8, 2)))
QUANTITIES = {"q": "$q(z)$", "j": "$j(z)$", "w": r"$\omega_{\mathrm{eff}}(z)$", "Om": "$Om(z)$"}
BAO = {     # величина в данных Cobaya: (подпись, маркер, цвет)
    "DM_over_rs": ("$D_M/r_d$", "o", "#0072B2"),
    "DH_over_rs": ("$D_H/r_d$", "s", "#D55E00"),
    "DV_over_rs": ("$D_V/r_d$", "^", "0.15"),
}
# В статье рисунок обычно уменьшают, поэтому он сделан небольшим, а надписи крупными (12-14 пунктов) и оси толстыми
SMALL, NORMAL = 12, 14
AXIS = 1.05             # на 30% толще, чем обычно в matplotlib
STYLE = {"font.size": SMALL, "axes.labelsize": NORMAL, "legend.fontsize": SMALL, "xtick.labelsize": SMALL,
         "ytick.labelsize": SMALL, "axes.linewidth": AXIS, "xtick.major.width": AXIS, "ytick.major.width": AXIS,
         "xtick.minor.width": 0.8, "ytick.minor.width": 0.8, "xtick.major.size": 4.5, "ytick.major.size": 4.5,
         "legend.handlelength": 1.8, "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
         "savefig.dpi": 300}
WIDTH = 5.8             # ширина рисунка в дюймах


# минус: ширину сглаживания GetDist выбирает сам, здесь она в полтора раза больше. Иначе на коротких цепочках видны
# случайные горбы. На числа в таблицах это не влияет: они считаются прямо по цепочке
SMOOTHING = {"ignore_rows": 0, "smooth_scale_1D": -1.5, "smooth_scale_2D": -1.5}


def styled(function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        with plt.rc_context(STYLE):
            return function(*args, **kwargs)
    return wrapper


def legend_above(fig, handles):
    """Общая легенда над графиком; столбцов столько, сколько помещается."""
    longest = max(len(handle.get_label()) for handle in handles)
    fig.legend(handles=handles, loc="outside upper center", ncols=max(1, min(len(handles), 4, 56 // (longest + 6))))


def colors(fits):
    """Цвет каждого расчета: у отдельных наборов данных он всегда один и тот же."""
    joint = iter(JOINT * len(fits))
    return {label: SINGLE.get(label) or next(joint) for label in fits}


def model_colors(names, reference):
    """Цвет каждой модели при сравнении; у точки отсчета, обычно ΛCDM, он темно-серый."""
    rest = iter(MODELS * len(names))
    return {name: LCDM if name == reference else next(rest) for name in names}


# --- треугольные графики ------------------------------------------------------
def _samples(fit, label, names, own=None):
    """own: {имя на графике: имя в этой модели}, если они различаются."""
    own = own or {name: name for name in names}
    with contextlib.redirect_stdout(io.StringIO()):
        from getdist import MCSamples
        columns = [fit.names.index(own[name]) for name in names]
        return MCSamples(samples=fit.samples[:, columns], weights=fit.weights, names=names, label=label,
                         labels=[latex_name(fit, own[name]) for name in names],
                         ranges={name: fit.priors[own[name]] for name in names}, settings=SMOOTHING)


def _triangle(samples, names, palette):
    from getdist import plots
    plotter = plots.get_subplot_plotter(width_inch=1.2 + 1.35 * len(names))
    settings = plotter.settings
    settings.scaling = False
    settings.axes_fontsize, settings.axes_labelsize, settings.legend_fontsize = SMALL, NORMAL, SMALL
    settings.linewidth_contour = AXIS
    settings.alpha_filled_add, settings.figure_legend_frame = 0.7, False
    plotter.triangle_plot(samples, names, filled=True, contour_colors=palette, legend_loc="upper right")
    for ax in filter(None, plotter.subplots.flat):
        ax.spines[["top", "right"]].set_visible(True)
    for ax in plotter.subplots.diagonal():
        ax.set_ylim(0, 1.1)             # запас сверху, чтобы кривая не касалась рамки
    return plotter


@styled
def plot_triangle(fit, label="", color=MODEL):
    """Все параметры одного расчета; над диагональю медиана и 68% интервал."""
    plotter = _triangle([_samples(fit, label, fit.names)], fit.names, [color])
    for i, name in enumerate(fit.names):
        plotter.subplots[i, i].set_title(f"${latex_name(fit, name)} = {latex_number(fit.interval(name))}$",
                                         fontsize=8 if len(fit.names) < 5 else 7)      # мельче, чтобы помещалось
    return plotter.fig


@styled
def plot_triangles(fits):
    """Параметры формулы по всем расчетам сразу. fits: {подпись: результат}."""
    names, palette = list(next(iter(fits.values())).formula.params), colors(fits)
    samples = [_samples(fit, label, names) for label, fit in fits.items()]
    return _triangle(samples, names, list(palette.values())).fig


@styled
def plot_models_triangle(group, names, palette):
    """Общие параметры нескольких моделей. group: {модель: результат}, names: {имя: {модель: имя в ней}}."""
    samples = [_samples(fit, model, list(names), {name: own[model] for name, own in names.items()})
               for model, fit in group.items()]
    return _triangle(samples, list(names), [palette[model] for model in group]).fig


# --- соответствие данным ------------------------------------------------------
@styled
def plot_hubble(result, data, curves=300, reference=None):
    """H(z): точки хронометров, медиана модели и полоса 68%. reference: расчет ΛCDM для сравнения."""
    z = np.linspace(0, 1.05 * data.z.max(), 200)
    models = np.array([result.formula(z, dict(zip(result.names, point))) for point in result.draw(curves)])
    low, middle, high = np.nanpercentile(models, [15.865, 50, 84.135], axis=0)

    fig, ax = plt.subplots(figsize=(WIDTH, 4.1), layout="constrained")
    ax.fill_between(z, low, high, color=MODEL, alpha=0.25, lw=0, label=say("plot.model_band", model=model_name(result)))
    ax.plot(z, middle, color=MODEL, lw=1.8, label=say("plot.model_median", model=model_name(result)))
    if reference:
        ax.plot(z, reference.formula(z, reference.best), "--", color=LCDM, label=say("plot.lcdm_best"))
    ax.errorbar(data.z, data.h, data.sigma, fmt="o", ms=4, color=POINTS, elinewidth=1.2, capsize=2.5,
                label=say("plot.chronometers"))
    ax.set_xlabel("$z$")
    ax.set_ylabel(say("plot.hubble_axis"))
    ax.set_xlim(0, z[-1])
    ax.set_ylim(bottom=0)
    legend_above(fig, ax.get_legend_handles_labels()[0])
    return fig


def distance_modulus(fit, z, z_helio=None):
    """μ(z) в лучшей точке. Правдоподобие Pantheon+ берет множитель 1+z в гелиоцентрической системе."""
    from ..sampling.components import comoving_distance
    order = np.argsort(z)
    distance = np.empty(len(z))
    distance[order] = comoving_distance(fit.formula, fit.best, np.asarray(z)[order])
    return 5 * np.log10((1 + (z if z_helio is None else z_helio)) * distance) + 25


def binned(residual, inverse_cov, groups):
    """Среднее остатков в каждой группе и его ошибка, с полной ковариацией (обобщенный МНК)."""
    design = (groups[:, None] == np.unique(groups)).astype(float)
    cov = np.linalg.inv(design.T @ inverse_cov @ design)
    return cov @ (design.T @ (inverse_cov @ residual)), np.sqrt(np.diag(cov))


def _residual(fit):
    """(z, отклонения сверхновых от модели, их ковариация). 77 точек в галактиках с цефеидами не входят."""
    like = fit.likelihoods["SN"]
    use = ~like.is_calibrator
    z = like.zcmb[use]
    return z, like.mag[use] - fit.best["Mb"] - distance_modulus(fit, z, like.zhel[use]), like.covs["mag"][np.ix_(use, use)]


def _groups(z, residual, cov, bins):
    """Группы с равным числом сверхновых: (z, среднее отклонение, ошибка)."""
    groups = np.minimum(np.arange(len(z)) * bins // len(z), bins - 1)[np.argsort(np.argsort(z))]
    center = np.array([np.exp(np.log(z[groups == g]).mean()) for g in range(bins)])
    return center, *binned(residual, np.linalg.inv(cov), groups)


def _log_axis(ax, z):
    ax.set_xscale("log")
    ticks = [0.01, 0.03, 0.1, 0.3, 1, 2]
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.set_xticks([], minor=True)
    ax.set_xlim(0.9 * z.min(), 1.1 * z.max())


@styled
def plot_supernovae(fit, reference=None, bins=15):
    """μ(z) сверхновых и отклонения от модели. Здесь только сверхновые, по которым измеряют расстояния: 77 точек
    в галактиках с цефеидами задают M_B и от формулы H(z) не зависят."""
    like = fit.likelihoods["SN"]
    z, residual, cov = _residual(fit)
    center, mean, error = _groups(z, residual, cov, bins)
    curve = np.geomspace(z.min(), z.max(), 300)

    fig, (top, bottom) = plt.subplots(2, 1, figsize=(WIDTH, 5.4), sharex=True, height_ratios=(3, 2),
                                      layout="constrained")
    for ax, y in ((top, like.mag[~like.is_calibrator] - fit.best["Mb"]), (bottom, residual)):
        ax.errorbar(z, y, np.sqrt(np.diag(cov)), fmt=".", ms=2.5, color="0.55", elinewidth=0.4, alpha=0.45,
                    label=say("plot.supernovae"), zorder=1, rasterized=True)
    top.plot(curve, distance_modulus(fit, curve), color=MODEL, label=say("plot.model_best", model=model_name(fit)), zorder=3)
    bottom.axhline(0, color=MODEL, zorder=2)
    if reference:
        # данные смещены на M_B модели, поэтому к ΛCDM добавляется разность двух M_B
        shifted = distance_modulus(reference, curve) + reference.best["Mb"] - fit.best["Mb"]
        top.plot(curve, shifted, "--", color=LCDM, label=say("plot.lcdm_best"), zorder=4)
        bottom.plot(curve, shifted - distance_modulus(fit, curve), "--", color=LCDM, zorder=4)
    bottom.errorbar(center, mean, error, fmt="o", ms=4, color="black", capsize=2, zorder=5,
                    label=say("plot.binned"))
    top.set_ylabel(say("plot.modulus_axis"))
    bottom.set_ylabel(say("plot.modulus_residual_axis"))
    bottom.set_xlabel("$z$")
    _log_axis(bottom, z)
    bottom.set_ylim(-0.6, 0.6)
    fig.align_ylabels()
    top.legend(handles=[*top.get_legend_handles_labels()[0], bottom.get_legend_handles_labels()[0][-1]],
               loc="upper left")
    return fig


def _model_lines(ax, x, curves, palette):
    """Кривые моделей. Возвращает строки легенды."""
    out = []
    for i, (model, y) in enumerate(curves.items()):
        look = {"color": palette[model], "ls": DASHES[i % len(DASHES)], "lw": 1.8}
        ax.plot(x, y, **look, zorder=3)
        out.append(Line2D([], [], label=model, **look))
    return out


@styled
def plot_models_hubble(group, data, reference, palette):
    """H(z) всех моделей в лучших точках и разность с моделью reference. group: {модель: результат}."""
    z = np.linspace(0, 1.05 * data.z.max(), 200)
    curves = {model: fit.formula(z, fit.best) for model, fit in group.items()}
    base = group[reference]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(WIDTH, 5.4), sharex=True, height_ratios=(3, 2),
                                      layout="constrained")
    handles = _model_lines(top, z, curves, palette)
    _model_lines(bottom, z, {model: curve - curves[reference] for model, curve in curves.items()}, palette)
    look = {"fmt": "o", "ms": 4, "color": POINTS, "elinewidth": 1.2, "capsize": 2.5}
    points = top.errorbar(data.z, data.h, data.sigma, **look, label=say("plot.chronometers"))
    bottom.errorbar(data.z, data.h - base.formula(data.z, base.best), data.sigma, **look)
    top.set_ylabel(say("plot.hubble_axis"))
    bottom.set_ylabel(r"$\Delta H(z)$")
    bottom.set_xlabel("$z$")
    top.set_xlim(0, z[-1])
    top.set_ylim(bottom=0)
    fig.align_ylabels()
    legend_above(fig, [*handles, points])
    return fig


@styled
def plot_models_supernovae(group, reference, palette, bins=15):
    """Модули расстояния относительно модели reference: средние по группам и кривые остальных моделей."""
    base = group[reference]
    z, residual, cov = _residual(base)
    center, mean, error = _groups(z, residual, cov, bins)
    curve = np.geomspace(z.min(), z.max(), 300)
    zero = distance_modulus(base, curve) + base.best["Mb"]
    fig, ax = plt.subplots(figsize=(WIDTH, 4.1), layout="constrained")
    handles = _model_lines(ax, curve, {model: distance_modulus(fit, curve) + fit.best["Mb"] - zero
                                       for model, fit in group.items()}, palette)
    points = ax.errorbar(center, mean, error, fmt="o", ms=5, color="black", capsize=2.5, zorder=5,
                         label=say("plot.binned"))
    ax.set_ylabel(say("plot.delta_modulus_axis"))
    ax.set_xlabel("$z$")
    _log_axis(ax, z)
    legend_above(fig, [*handles, points])
    return fig


def bao_distance(fit, z, observable):
    """D_M, D_H или D_V в лучшей точке, деленные на r_d."""
    from ..sampling.components import comoving_distance
    across, along = comoving_distance(fit.formula, fit.best, z), c / 1e3 / fit.formula(z, fit.best)
    value = {"DM": across, "DH": along, "DV": np.cbrt(z * across**2 * along)}[observable[:2]]
    return value / fit.best["rdrag"]


@styled
def plot_bao(fit, reference=None):
    """Расстояния BAO, деленные на r_d√z (так все точки помещаются на одну шкалу), и отклонения от модели."""
    like = fit.likelihoods["BAO"]
    table, sigma = like.data, np.sqrt(np.diag(like.cov))
    curve = np.linspace(0.2, 1.05 * table["z"].max(), 200)
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(WIDTH, 5.4), sharex=True, height_ratios=(3, 2),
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
    bottom.set_ylabel(say("plot.bao_residual_axis"))
    bottom.set_xlabel("$z$")
    lines = [Line2D([], [], color="0.4", label=say("plot.model_best", model=model_name(fit)))]
    if reference:
        lines.append(Line2D([], [], color="0.4", ls="--", label=say("plot.lcdm_best")))
    handles = top.get_legend_handles_labels()[0]
    fig.align_ylabels()
    legend_above(fig, [*handles, *lines])
    return fig


@styled
def plot_models_bao(group, reference, palette):
    """Расстояния BAO относительно модели reference, в процентах: по панели на каждый вид расстояния."""
    base = group[reference]
    like = base.likelihoods["BAO"]
    table, sigma = like.data, np.sqrt(np.diag(like.cov))
    curve = np.linspace(0.2, 1.05 * table["z"].max(), 200)
    present = [name for name in BAO if (table["observable"] == name).any()]
    fig, axes = plt.subplots(len(present), 1, figsize=(WIDTH, 0.9 + 1.7 * len(present)), sharex=True, squeeze=False,
                             layout="constrained")
    for ax, observable in zip(axes[:, 0], present):
        rows = (table["observable"] == observable).to_numpy()
        z, value = table["z"].to_numpy()[rows], table["value"].to_numpy()[rows].astype(float)
        zero, expected = bao_distance(base, curve, observable), bao_distance(base, z, observable)
        handles = _model_lines(ax, curve, {model: 100 * (bao_distance(fit, curve, observable) / zero - 1)
                                           for model, fit in group.items()}, palette)
        points = ax.errorbar(z, 100 * (value / expected - 1), 100 * sigma[rows] / expected, fmt="o", ms=5, color="black",
                             capsize=2.5, zorder=5, label="DESI DR2, ±1σ")
        ax.set_ylabel(rf"$\Delta$({BAO[observable][0]}), %")
    axes[-1, 0].set_xlabel("$z$")
    fig.align_ylabels()
    legend_above(fig, [*handles, points])
    return fig


# --- кинематика ---------------------------------------------------------------
@styled
def plot_kinematics(name, curves, palette=None):
    """q(z), j(z), ω_eff(z) или Om(z) (name: "q", "j", "w", "Om"): медиана и полоса 68%. curves: {подпись: Kinematics}.

    На графике q(z) точками отмечен переход к ускорению, q = 0, а под ним показаны эти z с ошибками ±1σ.
    """
    palette = palette or colors(curves)
    found = {label: item.transition() for label, item in curves.items()} if name == "q" else {}
    found = {label: value for label, value in found.items() if value}
    if found:
        fig, (ax, strip) = plt.subplots(2, 1, figsize=(WIDTH, 4.3 + 0.3 * len(found)), sharex=True,
                                        height_ratios=(3.4, 0.3 + 0.3 * len(found)), layout="constrained")
    else:
        fig, ax = plt.subplots(figsize=(WIDTH, 4.1), layout="constrained")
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
                           textcoords="offset points", va="center", fontsize=SMALL)
    if name == "Om":        # общего уровня нет, а с сеткой видно, горизонтальна ли кривая
        ax.grid(axis="y", color="0.88", lw=0.8)
        ax.set_axisbelow(True)
    else:
        ax.axhline({"q": 0, "j": 1, "w": -1 / 3}[name], color="0.5", lw=0.9, zorder=0)
    if found:
        strip.set_yticks(range(len(found)), found)
        strip.set_ylim(len(found) - 0.4, -0.6)
        strip.set_title(say("plot.transition"), fontsize=SMALL, loc="left")
    (strip if found else ax).set_xlabel("$z$")
    ax.set_ylabel(QUANTITIES[name])
    ax.set_xlim(0, next(iter(curves.values())).z[-1])
    if name == "j":
        low, high = ax.get_ylim()
        ax.set_ylim(min(low, 0), max(high, 2))
    legend_above(fig, handles)
    return fig


def all_kinematics(fits):
    return {label: kinematics(fit) for label, fit in fits.items()}
