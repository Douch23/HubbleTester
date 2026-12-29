"""Таблицы результатов: одни и те же для PDF и для страницы в браузере.

Каждая функция возвращает строки таблицы, первая строка это заголовок. Ячейки в разметке <sub>, <super>, <b>. Число с
разными ошибками вверх и вниз размечает table_number. Строка из одной ячейки это подзаголовок на всю ширину таблицы.
"""
from html import escape

from ..texts import markup, say
from .criteria import criteria, differences
from .kinematics import Z_MAX
from .text import latex_name, model_name, table_number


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
                     *(table_number(fit.interval(name)) if name in fit.names else "" for fit in fits.values())])
    if any("rdrag" in fit.names for fit in fits.values()):
        rows.append([rich("report.hubble_rdrag"),
                     *(table_number(fit.hubble_rdrag()) if "rdrag" in fit.names else "" for fit in fits.values())])
    return rows


def expansion(curves):
    """Переход к ускорению и значения q, j, ω_eff сегодня. curves: {подпись: Kinematics}."""
    return [[rich("common.data"), *_expansion_titles()],
            *([escape(label), *_expansion_cells(item)] for label, item in curves.items())]


def _expansion_titles():
    return [rich("report.transition"), "q(0)", "j(0)", "ω<sub>eff</sub>(0)"]


def _expansion_cells(item):
    return [table_number(item.transition()), *(table_number(item.now(name)) for name in "qjw")]


def om(curves):
    """Диагностика Om(z). curves: {подпись: Kinematics}."""
    return [[rich("common.data"), *OM_TITLES], *([escape(label), *_om_cells(item)] for label, item in curves.items())]


OM_TITLES = ("Om(0)", "Om(1)", "Om(0) − Om(1)")


def _om_cells(item):
    return [table_number(value) for value in (item.now("Om"), item.at("Om", 1), item.om_change())]


def expansion_notes(curves):
    """Пояснения для расчетов, где переход к ускорению есть не во всех точках цепочки."""
    return [rich("report.transition_share" if item.transition() else "report.transition_none", label=label,
                 zmax=f"{Z_MAX:g}", share=f"{100 * item.transition_share:.0f}")
            for label, item in curves.items() if item.transition_share < 0.99]


def criteria_values(groups, best=False):
    """groups: {подпись данных: {модель: результат}}. best: выделить лучшие значения."""
    rows = [[rich("report.model_column"), "χ²<sub>min</sub>", "χ²/(N−k)", "k", "N", "AIC", "BIC", "DIC", "LogZ"]]
    nested = any(fit.log_z is not None for group in groups.values() for fit in group.values())
    for label, group in groups.items():
        found = {name: criteria(fit) for name, fit in group.items()}
        top = {kind: min(getattr(c, kind) for c in found.values()) for kind in ("aic", "bic", "dic")}
        if all(c.log_z is not None for c in found.values()):
            top["log_z"] = max(c.log_z for c in found.values())

        def cell(c, kind, text):
            return f"<b>{text}</b>" if best and getattr(c, kind) == top.get(kind) else text
        rows.append([escape(label)])
        for name, c in found.items():
            log_z = "" if c.log_z is None else cell(c, "log_z", f"{minus(c.log_z)} ± {c.log_z_error:.2f}")
            rows.append([escape(name), *(f"{x:.2f}" for x in (c.chi2, c.chi2_per_dof)), str(c.k), str(c.n),
                         *(cell(c, kind, f"{getattr(c, kind):.2f}") for kind in ("aic", "bic", "dic")), log_z])
    return rows if nested else [row[:8] for row in rows]     # LogZ есть только у PolyChord


def with_reference(fits, reference):
    """{подпись данных: {модель: результат, "ΛCDM": результат}} для criteria_values."""
    return {label: {model_name(fit, "report.model_column"): fit, **({"ΛCDM": reference[label]} if label in reference else {})}
            for label, fit in fits.items()}


def comparison(fits, reference):
    """Модель минус ΛCDM по каждому критерию и вывод словами."""
    model = model_name(next(iter(fits.values())), "report.model_column")
    rows = [[rich("report.criterion"), rich("report.difference", model=model), rich("report.meaning")]]
    for label, lcdm in reference.items():
        rows.append([escape(label)])
        rows += [[item.name, _difference(item), escape(item.verdict())] for item in differences(fits[label], lcdm)]
    return rows


def _difference(item):
    return minus(item.value) + (f" ± {item.error:.2f}" if item.error is not None else "")


# --- несколько моделей рядом: groups это {подпись данных: {модель: результат}} ---
def models_differences(groups, reference):
    """Разности критериев с моделью reference(label) и вывод словами в той же ячейке."""
    kinds = ["AIC", "BIC", "DIC"]
    if any(fit.log_z is not None for group in groups.values() for fit in group.values()):
        kinds.append("LogZ")
    rows = [[rich("report.model_column"), *(f"Δ{kind}" for kind in kinds)]]
    for label, group in groups.items():
        base = reference(label)
        rows.append([escape(label)])
        for name, fit in group.items():
            if name != base:
                found = {item.name: item for item in differences(fit, group[base], base)}
                rows.append([escape(name), *(f"<b>{_difference(found[kind])}</b><br/>{escape(found[kind].verdict())}"
                                             if kind in found else "" for kind in kinds)])
    return rows


def models_parameters(groups, names):
    """names(label): {имя: {модель: имя параметра в ней}}. Общие параметры моделей стоят в одной строке."""
    models = list(dict.fromkeys(name for group in groups.values() for name in group))
    rows = [[rich("common.parameter"), *map(escape, models)]]
    for label, group in groups.items():
        rows.append([escape(label)])
        for own in names(label).values():
            model, name = next(iter(own.items()))
            rows.append([markup(f"${latex_name(group[model], name)}$"),
                         *(table_number(group[m].interval(own[m])) if m in own else "" for m in models)])
        if "rdrag" in next(iter(group.values())).names:
            rows.append([rich("report.hubble_rdrag"),
                         *(table_number(group[m].hubble_rdrag()) if m in group else "" for m in models)])
    return rows


def models_expansion(groups, curves):
    """curves: {модель: {подпись данных: Kinematics}}."""
    return _models_rows(groups, curves, _expansion_titles(), _expansion_cells)


def models_om(groups, curves):
    return _models_rows(groups, curves, OM_TITLES, _om_cells)


def _models_rows(groups, curves, titles, cells):
    rows = [[rich("report.model_column"), *titles]]
    for label, group in groups.items():
        rows.append([escape(label)])
        rows += [[escape(name), *cells(curves[name][label])] for name in group]
    return rows
