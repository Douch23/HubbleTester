"""Сам расчет, отдельным процессом: python -m hubbletester.ui.worker ПАПКА (запускает job.py).

В папке лежит settings.json с настройками страницы. Процесс пишет туда же state.json: какие шаги пройдены и что
получилось. Готовые расчеты остаются в памяти: когда со входа приходит название языка, отчет делается заново на
нем. Если вход закрылся, значит, программу закрыли, и расчет тоже завершается.
"""
import json
import os
import queue
import signal
import sys
import threading
import time
import traceback
from html import escape
from pathlib import Path

import matplotlib
from PIL import Image

matplotlib.use("Agg")       # без окон
import matplotlib.pyplot as plt

from ..data import chronometers_33
from ..likelihoods import ChronometerLikelihood
from ..results import plot_hubble, tables
from ..results.comparison import about_reference, build_comparison
from ..results.report import build_report
from ..results.tables import rich
from ..sampling import FitError, FitSettings, quick_fit, run_cobaya, run_lcdm
from ..sampling.lcdm import standard_names
from ..texts import LANGUAGES, get_language, in_all_languages, markup, plain, say, set_language
from .desktop import shown_path
from .form import read_form

PREVIEW_WIDTH = 1400


class Worker:
    def __init__(self, folder):
        self.folder = folder
        self.form = read_form(json.loads((folder / "settings.json").read_text(encoding="utf-8")))
        # fits: у каждой модели {подпись данных: результат}, reference: то же для ΛCDM
        self.fits, self.reference, self.saved = [{} for _ in self.form.models], {}, {}
        names = [{"model": i, "name": formula.name} for i, (formula, _) in enumerate(self.form.models)]
        self.steps = [{"kind": "quick", **name} for name in names]
        for datasets in self.form.runs:
            label = "+".join(datasets)
            for name in names:
                self.steps.append({"kind": "model", "label": label, "folder": f"model{name['model'] + 1}/{label}", **name})
            if self.form.lcdm:
                self.steps.append({"kind": "lcdm", "label": label, "folder": f"lcdm/{label}"})
        self.steps.append({"kind": "report"})
        for step in self.steps:
            step["status"] = "waiting"
        self.state = {"status": "running", "steps": self.steps, "started": time.time()}

    def save(self, **changes):
        self.state.update(changes)
        draft = self.folder / "state.tmp"
        draft.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        draft.replace(self.folder / "state.json")       # страница никогда не увидит половину файла

    def step(self, step, function):
        """Выполняет шаг; ошибка в одном наборе данных не мешает остальным."""
        step.update(status="running", started=time.time())
        step.pop("error", None)
        self.save()
        try:
            result = function()
            step["status"] = "done"
            return result
        except FitError as error:
            step.update(status="failed", error=in_all_languages(error.message))
        finally:
            step["seconds"] = time.time() - step["started"]
            self.save()

    # --- расчет ---
    def run(self):
        form, settings = self.form, self.form.settings
        self.state["quick"] = {language: [] for language in LANGUAGES}
        possible = set()                # модели, у которых удалась быстрая проба
        for step in self.steps[:-1]:
            if step["kind"] == "quick":
                if self.step(step, lambda: self.quick(step["model"])):
                    possible.add(step["model"])
                continue
            datasets, folder = step["label"].split("+"), self.folder / step["folder"]
            nuisance = {name: limits for name, limits in form.nuisance.items() if _belongs(name, datasets)}
            if step.get("model") in possible:
                formula, priors = form.models[step["model"]]
                fit = self.step(step, lambda: run_cobaya(formula, priors, datasets, folder, settings, nuisance=nuisance))
                self.fits[step["model"]].update({step["label"]: fit} if fit else {})
            elif step["kind"] == "lcdm" and any(step["label"] in fits for fits in self.fits):
                fit = self.step(step, lambda: run_lcdm(self.common_priors(), datasets, folder, settings, nuisance=nuisance))
                self.reference.update({step["label"]: fit} if fit else {})
            else:
                step["status"] = "skipped"
        if not any(self.fits):
            self.steps[-1]["status"] = "skipped"
            return self.save(status="failed")
        self.report()

    def common_priors(self):
        """Приоры для ΛCDM: у H_0 и Omega_m те же, что у первой модели, где эти параметры есть."""
        out = {}
        for _, priors in self.form.models:
            for name, own in standard_names(priors).items():
                out.setdefault(name, priors[own])
        return out

    def quick(self, number):
        data, (formula, priors) = chronometers_33(), self.form.models[number]
        fit = quick_fit(formula, priors, [ChronometerLikelihood(data)], FitSettings(seed=self.form.settings.seed))

        def shown():
            picture = f"quick{number + 1}_{get_language()}.png"
            figure = plot_hubble(fit, data)
            figure.savefig(self.folder / picture, dpi=150)
            plt.close(figure)
            return {"name": formula.name, "rows": tables.parameters({"CC": fit}), "picture": picture}
        for language, item in in_all_languages(shown).items():
            self.state["quick"][language].append(item)
        return True

    # --- отчет ---
    def report(self):
        language = get_language()

        def make():
            if language not in self.saved:
                self.saved[language] = self.contents()
            return self.saved[language]
        self.save(status="done", result=self.step(self.steps[-1], make))

    def contents(self):
        """Делает отчеты и возвращает то, что в них есть, для показа на странице.

        reports: список отчетов, первым идет самый важный. path: папка отчета внутри общей папки, file: сам PDF.
        """
        ready = {formula.name: fits for (formula, _), fits in zip(self.form.models, self.fits) if fits}
        total = {label for fits in ready.values() for label in fits}
        reference = self.reference or (self.form.reference if self.form.reference in ready else None)
        if len(self.form.models) > 1 and any(sum(label in fits for fits in [*ready.values(), self.reference]) > 1
                                             for label in total):
            item, report, reports = build_comparison(ready, self.form.folder, reference)
            folder = report.folder
            found = [self.comparison(item, report, folder)]
            for name, one in reports.items():
                lcdm = item.models[item.main] if item.flat and name != item.main else {}
                lcdm = {label: fit for label, fit in lcdm.items() if label in ready[name]}
                found.append(self.model(name, ready[name], lcdm, one, folder))
        else:           # одна модель или только одна из них посчиталась
            name, fits = next(iter(ready.items()))
            report = build_report(fits, self.form.folder, self.reference)
            folder = report.folder
            found = [self.model(name, fits, self.reference, report, folder)]
        return {"language": get_language(), "folder": str(folder), "shown_folder": shown_path(folder), "reports": found}

    def entry(self, title, report, folder, warnings, sections):
        path = report.folder.relative_to(folder).as_posix()
        path = "" if path == "." else path + "/"
        previews = self.folder / f"preview_{get_language()}" / path
        previews.mkdir(parents=True, exist_ok=True)

        def shown(item):
            """Рисунки раздела, таблица (список строк) или пояснение (строка)."""
            if isinstance(item, tuple):
                return [self.figure(picture, previews, path) for picture in report.pictures if picture.section == item[0]]
            return [{"table": item} if isinstance(item, list) else {"note": item}]
        sections = [(name, [part for item in items for part in shown(item)]) for name, items in sections]
        return {"title": title, "path": path, "file": report.file.name, "warnings": warnings,
                "sections": [{"title": rich(name), "items": items} for name, items in sections if items]}

    def comparison(self, item, report, folder):
        groups = item.groups
        return self.entry(rich("compare.title"), report, folder, item.warnings(), [
            ("report.criteria", [about_reference(item), tables.models_differences(groups, item.reference),
                                 rich("compare.not_a_proof"), tables.criteria_values(groups, best=True),
                                 rich("compare.best")]),
            ("report.parameters", [tables.models_parameters(groups, item.names), rich("common.median_note")]),
            ("report.expansion", [tables.models_expansion(groups, item.curves), rich("report.transition_help"),
                                  tables.models_om(groups, item.curves), rich("report.om_help"), rich("report.om_types"),
                                  rich("report.om_definition"),
                                  ("kinematics",)]),
            ("compare.triangles", [("triangle",)]), ("compare.fit_to_data", [("data",)])])

    def model(self, name, fits, reference, report, folder):
        sections = [
            ("report.parameters", [tables.parameters(fits), rich("common.median_note")]),
            ("report.expansion", [tables.expansion(report.curves), rich("report.transition_help"),
                                  *tables.expansion_notes(report.curves), tables.om(report.curves),
                                  rich("report.om_help"), rich("report.om_types"), rich("report.om_definition"),
                                  ("kinematics",)]),
        ]
        if reference:
            sections.append(("report.comparison", [tables.comparison(fits, reference), rich("report.not_a_proof")]))
        sections += [("report.criteria", [tables.criteria_values(tables.with_reference(fits, reference))]),
                     ("report.triangles", [("triangle",)]), ("report.fit_to_data", [("data",)])]
        return self.entry(escape(name), report, folder, tables.warnings(fits), sections)

    def figure(self, picture, previews, path):
        """Для страницы хватает уменьшенной копии: полные файлы лежат в папке отчета."""
        file = previews / f"{picture.name}.png"
        with Image.open(picture.preview) as image:
            image.thumbnail((PREVIEW_WIDTH, 2 * PREVIEW_WIDTH))
            image.save(file)
        number = say("caption.figure", number=picture.number)
        return {"figure": file.relative_to(self.folder).as_posix(), "name": path + "figures/" + picture.name, "number": number,
                "caption": markup(picture.caption), "text": f"{number} {plain(picture.caption)}"}


def _belongs(name, datasets):
    from ..sampling.cobaya_run import DATASETS
    return any(name in DATASETS[dataset].nuisance for dataset in datasets)


def _listen(requests):
    for line in sys.stdin:
        requests.put(line.strip())
    os.killpg(os.getpgrp(), signal.SIGTERM)     # программу закрыли: завершить и себя, и процессы MPI


def main(folder):
    requests = queue.Queue()
    threading.Thread(target=_listen, args=[requests], daemon=True).start()
    worker = Worker(folder)
    set_language(worker.form.language)
    try:
        worker.run()
        while any(worker.fits):
            set_language(requests.get())
            worker.save(status="running")
            worker.report()
    except Exception:
        traceback.print_exc()
        log = shown_path(folder / "worker.log")
        worker.save(status="failed", error=in_all_languages(lambda: say("ui.error.unexpected", log)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
