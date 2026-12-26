"""Таблицы результатов: одни и те же для PDF и для страницы в браузере.

Каждая функция возвращает строки таблицы, первая строка это заголовок. Ячейки в разметке <sub>, <super>.
"""
from html import escape

from ..texts import markup, say
from .criteria import criteria, differences
from .kinematics import Z_MAX
from .text import latex_name, model_name, plain_number


def rich(name, /, **values):
    """Текст из texts/report.txt с разметкой."""
    return markup(say(name, **values))


def minus(value, form=".2f"):
    return f"{value:{form}}".replace("-", "−")


def warnings(fits):
    """Чему в результатах не стоит доверять."""
    return [markup(f"{label}: {warning}") for label, fit in fits.items()
            for warning in fit.warnings({name: f"${latex_name(fit, name)}$" for name in fit.names})]


def parameters(fits):
    latex = {name: latex_name(fit, name) for fit in fits.values() for name in fit.names}
    rows = [[rich("common.parameter"), *map(escape, fits)]]
    for name, symbol in latex.items():
        rows.append([markup(f"${symbol}$"),
                     *(plain_number(fit.interval(name)) if name in fit.names else "" for fit in fits.values())])
    if any("rdrag" in fit.names for fit in fits.values()):
        rows.append([rich("report.hubble_rdrag"),
                     *(plain_number(fit.hubble_rdrag()) if "rdrag" in fit.names else "" for fit in fits.values())])
    return rows


def expansion(curves):
    """Переход к ускорению и значения q, j, ω_eff сегодня. curves: {подпись: Kinematics}."""
    rows = [[rich("common.data"), rich("report.transition"), "q(0)", "j(0)", "ω<sub>eff</sub>(0)"]]
    return rows + [[escape(label), plain_number(item.transition()), *(plain_number(item.now(name)) for name in "qjw")]
                   for label, item in curves.items()]


def expansion_notes(curves):
    """Пояснения для расчетов, где переход к ускорению есть не во всех точках цепочки."""
    return [rich("report.transition_share" if item.transition() else "report.transition_none", label=label,
                 zmax=f"{Z_MAX:g}", share=f"{100 * item.transition_share:.0f}")
            for label, item in curves.items() if item.transition_share < 0.99]


def criteria_values(fits, reference):
    rows = [[rich("common.data"), rich("report.model_column"), "χ²<sub>min</sub>", "χ²/(N−k)", "k", "N", "AIC", "BIC",
             "DIC", "LogZ"]]
    for label, fit in fits.items():
        for name, item in ((escape(model_name(fit)), fit), ("ΛCDM", reference.get(label))):
            if item:
                c = criteria(item)
                log_z = "" if c.log_z is None else f"{minus(c.log_z)} ± {c.log_z_error:.2f}"
                rows.append([escape(label), name, *(f"{x:.2f}" for x in (c.chi2, c.chi2_per_dof)), str(c.k), str(c.n),
                             *(f"{x:.2f}" for x in (c.aic, c.bic, c.dic)), log_z])
    return rows


def comparison(fits, reference):
    """Модель минус ΛCDM по каждому критерию и вывод словами."""
    model = model_name(next(iter(fits.values())), "report.model_column")
    rows = [[rich("common.data"), rich("report.criterion"), rich("report.difference", model=model),
             rich("report.meaning")]]
    for label, lcdm in reference.items():
        for item in differences(fits[label], lcdm):
            error = f" ± {item.error:.2f}" if item.error is not None else ""
            rows.append([escape(label), item.name, minus(item.value) + error, escape(item.verdict())])
    return rows
