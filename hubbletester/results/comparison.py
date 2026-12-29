"""Сравнение нескольких моделей на одних и тех же данных: таблицы, общие графики и PDF.

    folder = make_comparison({"wCDM": fits_w, "CPL": fits_cpl}, "reports", reference=lcdm, language="KZ")

У каждой модели fits это словарь {подпись данных: результат run_cobaya}, как в make_report. Точкой отсчета служит
reference (плоская ΛCDM), а если ее нет, то первая модель. Рядом с общим отчетом в отдельных папках лежат обычные
отчеты о каждой модели.
"""
from dataclasses import dataclass
from html import escape

from ..data import chronometers_33
from ..sampling.lcdm import standard_names
from ..texts import markup, say, using
from . import plots, tables
from .figures import Gallery, data_names, safe_name
from .report import CRITERIA, Pdf, Report, fill_folder, new_folder
from .tables import rich
from .text import latex_name

LCDM = "ΛCDM"


@dataclass(frozen=True)
class Comparison:
    """models: {модель: {подпись данных: результат}}, вместе с точкой отсчета; curves: то же с Kinematics."""
    models: dict
    main: str
    curves: dict
    flat: bool      # main это плоская ΛCDM

    @property
    def groups(self):
        """{подпись данных: {модель: результат}}: только те данные, на которых посчитаны хотя бы две модели."""
        labels = dict.fromkeys(label for fits in self.models.values() for label in fits)
        found = {label: {name: fits[label] for name, fits in self.models.items() if label in fits} for label in labels}
        return {label: group for label, group in found.items() if len(group) > 1}

    def reference(self, label):
        """С какой моделью сравнивать: с главной, а если она на этих данных не посчиталась, то с первой."""
        group = self.groups[label]
        return self.main if self.main in group else next(iter(group))

    def names(self, label):
        """{имя: {модель: имя параметра в ней}}. Omega_m и Omega_m0 это один и тот же параметр."""
        out = {}
        for model, fit in self.groups[label].items():
            standard = {own: name for name, own in standard_names(fit.names).items()}
            for own in fit.names:
                out.setdefault(standard.get(own, own), {})[model] = own
        return out

    def shared(self, label):
        """Параметры, которые есть у всех моделей."""
        return {name: own for name, own in self.names(label).items() if len(own) == len(self.groups[label])}

    def warnings(self):
        out = [f"{escape(model)}, {warning}" for model, fits in self.models.items() for warning in tables.warnings(fits)]
        wide = {}
        for label, group in self.groups.items():
            if any(fit.log_z is None for fit in group.values()):
                continue
            for own in self.names(label).values():
                if len({tuple(map(float, group[model].priors[name])) for model, name in own.items()}) > 1:
                    model, name = next(iter(own.items()))
                    wide[latex_name(group[model], name)] = None
        return out + [rich("compare.priors", name=f"${name}$") for name in wide]


def make_comparison(models, folder="reports", reference=None, language=None):
    """Сохраняет сравнение и отчеты о каждой модели. Возвращает папку, в которую они легли.

    models      {название модели: {подпись данных: результат run_cobaya}}
    reference   {подпись данных: результат run_lcdm}; если ΛCDM уже есть среди models, можно передать ее название
    language    "RU", "KZ" или "EN"; None: язык, выбранный в set_language
    """
    return build_comparison(models, folder, reference, language)[1].folder


def build_comparison(models, folder="reports", reference=None, language=None):
    """То же, но возвращает (Comparison, Report сравнения, {модель: Report})."""
    with using(language):
        models = {name: fits for name, fits in models.items() if fits}
        everything = {**({LCDM: reference} if isinstance(reference, dict) and reference else {}), **models}
        if isinstance(reference, dict) and LCDM in models:
            raise ValueError(say("ui.error.same_names", LCDM))
        main = reference if isinstance(reference, str) and reference in models else next(iter(everything), None)
        if main in models:          # точка отсчета всегда стоит первой
            everything = {main: models[main], **everything}
        item = Comparison(everything, main, {name: plots.all_kinematics(fits) for name, fits in everything.items()},
                          bool(reference))
        if not item.groups:
            raise ValueError(say("notebook.one_model"))
        folder = new_folder(folder, "+".join(models) if len("+".join(models)) <= 60 else "")
        pictures = _save_figures(item, folder)
        _ComparisonPdf(item, pictures).save(folder / "comparison.pdf")
        reports = {}
        for number, (name, fits) in enumerate(models.items(), 1):
            inside = folder / f"{number}_{safe_name(name)}"
            inside.mkdir()
            reports[name] = fill_folder(inside, fits, everything[main] if item.flat and name != main else None,
                                        item.curves[name])      # сравнивается только с ΛCDM
    return item, Report(folder / "comparison.pdf", pictures, item.curves), reports


def _save_figures(item, folder):
    gallery = Gallery(folder, say("caption.models", models=", ".join(item.models)))
    palette = plots.model_colors(item.models, item.main)
    for label, group in item.groups.items():
        data = data_names({label: next(iter(group.values()))})
        curves = {name: item.curves[name][label] for name in group}
        for name in plots.QUANTITIES:
            found = name == "q" and any(curve.transition() for curve in curves.values())
            gallery.add("kinematics", f"{'w_eff' if name == 'w' else name}_{label}",
                        plots.plot_kinematics(name, curves, palette), say(f"caption.{name}"),
                        found and say("caption.transition"), say("caption.data", data=data))
    for label, group in item.groups.items():
        if shared := item.shared(label):
            gallery.add("triangle", f"triangle_{label}", plots.plot_models_triangle(group, shared, palette),
                        say("caption.models_triangle"), say("caption.data", data=data_names({label: next(iter(group.values()))})))
    for label, group in item.groups.items():
        base = item.reference(label)
        data = say("caption.fit_data", data=data_names({label: group[base]}))
        if "CC" in group[base].chi2_parts:
            points = chronometers_33()
            gallery.add("data", f"hubble_{label}", plots.plot_models_hubble(group, points, base, palette),
                        say("caption.models_hubble", count=len(points), reference=base), data)
        if "SN" in group[base].chi2_parts:
            count = int((~group[base].likelihoods["SN"].is_calibrator).sum())
            gallery.add("data", f"supernovae_{label}", plots.plot_models_supernovae(group, base, palette),
                        say("caption.models_supernovae", count=count, reference=base), data)
        if "BAO" in group[base].chi2_parts:
            gallery.add("data", f"bao_{label}", plots.plot_models_bao(group, base, palette),
                        say("caption.models_bao", reference=base), data)
    return gallery.finish()


def about_reference(item):
    """Относительно чего посчитаны разности."""
    text = rich("compare.reference", reference=item.main)
    return f"{text} {rich('compare.flat')}" if item.flat else text


class _ComparisonPdf(Pdf):
    title = "compare.title"

    def __init__(self, item, pictures):
        super().__init__(pictures)
        self.item = item

    def contents(self):
        item, groups = self.item, self.item.groups
        self.header()
        self.text("compare.models", "subhead")
        for name, fits in item.models.items():
            formula = next(iter(fits.values())).formula
            if not formula.name:
                self.add(f"<b>{escape(name)}</b>")
            self.formula(formula)
        self.add(about_reference(item))
        self.text("compare.details")

        self.text("report.criteria", "head")
        self.text("compare.differences", "subhead", reference=item.main)
        rows = tables.models_differences(groups, item.reference)
        self.table(rows, [1.3, *[1.2] * (len(rows[0]) - 1)])
        self.text("report.scales")
        self.text("compare.not_a_proof", "item")
        if len(rows[0]) > 4:
            self.text("report.logz_priors", "item")
        self.text("compare.values", "subhead")
        self.table(tables.criteria_values(groups, best=True), CRITERIA)
        self.text("compare.best")
        self.text("report.criteria_help")

        self.text("report.parameters", "head")
        self.table(tables.models_parameters(groups, item.names), [1.1, *[1.3] * len(item.models)])
        self.text("common.median_note")
        if "BAO" in groups:
            self.text("report.bao_only")
        self.warnings(item.warnings())

        self.text("report.expansion", "head")
        self.table(tables.models_expansion(groups, item.curves), [1.4, 1.3, 1.3, 1.3, 1.3])
        self.text("report.transition_help")
        for model in item.models:
            curves = {label: curve for label, curve in item.curves[model].items() if label in groups}
            for note in tables.expansion_notes(curves):
                self.add(f"{escape(model)}, {note}", "item", bulletText="•")
        self.text("report.definitions")
        self.om(tables.models_om(groups, item.curves))
        self.images("kinematics")
        self.images("triangle", "compare.triangles")
        self.images("data", "compare.fit_to_data")
        self.sources([fit for fits in item.models.values() for fit in fits.values()])
