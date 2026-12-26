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
from pathlib import Path

import matplotlib
from PIL import Image

matplotlib.use("Agg")       # без окон

from ..data import chronometers_33
from ..likelihoods import ChronometerLikelihood
from ..results import plot_hubble, tables
from ..results.report import build_report
from ..results.tables import rich
from ..sampling import FitError, FitSettings, quick_fit, run_cobaya, run_lcdm
from ..texts import get_language, in_all_languages, markup, plain, say, set_language
from .desktop import shown_path
from .form import read_form

PREVIEW_WIDTH = 1400


class Worker:
    def __init__(self, folder):
        self.folder = folder
        self.form = read_form(json.loads((folder / "settings.json").read_text(encoding="utf-8")))
        self.fits, self.reference, self.saved = {}, {}, {}
        self.steps = [{"kind": "quick"}]
        for datasets in self.form.runs:
            label = "+".join(datasets)
            for kind in ("model", "lcdm") if self.form.lcdm else ("model",):
                self.steps.append({"kind": kind, "label": label, "folder": f"{kind}/{label}"})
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
        if not self.step(self.steps[0], self.quick):
            return self.save(status="failed")
        for step in self.steps[1:-1]:
            datasets, folder = step["label"].split("+"), self.folder / step["folder"]
            nuisance = {name: limits for name, limits in form.nuisance.items() if _belongs(name, datasets)}
            if step["kind"] == "model":
                fit = self.step(step, lambda: run_cobaya(form.formula, form.priors, datasets, folder, settings,
                                                         nuisance=nuisance))
                self.fits.update({step["label"]: fit} if fit else {})
            elif step["label"] in self.fits:
                fit = self.step(step, lambda: run_lcdm(form.priors, datasets, folder, settings, nuisance=nuisance))
                self.reference.update({step["label"]: fit} if fit else {})
            else:
                step["status"] = "skipped"
        if not self.fits:
            self.steps[-1]["status"] = "skipped"
            return self.save(status="failed")
        self.report()

    def quick(self):
        data = chronometers_33()
        fit = quick_fit(self.form.formula, self.form.priors, [ChronometerLikelihood(data)],
                        FitSettings(seed=self.form.settings.seed))

        def shown():
            picture = f"quick_{get_language()}.png"
            plot_hubble(fit, data).savefig(self.folder / picture, dpi=150)
            return {"rows": tables.parameters({"CC": fit}), "picture": picture}
        self.state["quick"] = in_all_languages(shown)
        return True

    # --- отчет ---
    def report(self):
        language = get_language()

        def make():
            if language not in self.saved:
                self.saved[language] = self.contents(build_report(self.fits, self.form.folder, self.reference))
            return self.saved[language]
        self.save(status="done", result=self.step(self.steps[-1], make))

    def contents(self, report):
        """То же, что в отчете, для показа на странице: разделы с таблицами, пояснениями и рисунками."""
        previews = self.folder / f"preview_{get_language()}"
        previews.mkdir(exist_ok=True)

        def figures(section):
            return [self.figure(picture, previews) for picture in report.pictures if picture.section == section]

        def table(rows):
            return {"table": rows}

        def note(text):
            return {"note": text}

        sections = [
            ("report.parameters", [table(tables.parameters(self.fits)), note(rich("common.median_note"))]),
            ("report.expansion", [table(tables.expansion(report.curves)), note(rich("report.transition_help")),
                                  *map(note, tables.expansion_notes(report.curves)), *figures("kinematics")]),
        ]
        if self.reference:
            sections.append(("report.comparison", [table(tables.comparison(self.fits, self.reference)),
                                                   note(rich("report.not_a_proof"))]))
        sections += [("report.criteria", [table(tables.criteria_values(self.fits, self.reference))]),
                     ("report.triangles", figures("triangle")), ("report.fit_to_data", figures("data"))]
        return {"language": get_language(), "folder": str(report.folder), "shown_folder": shown_path(report.folder),
                "warnings": tables.warnings(self.fits),
                "sections": [{"title": rich(name), "items": items} for name, items in sections if items]}

    @staticmethod
    def figure(picture, previews):
        """Для страницы хватает уменьшенной копии: полные файлы лежат в папке отчета."""
        path = previews / f"{picture.name}.png"
        with Image.open(picture.preview) as image:
            image.thumbnail((PREVIEW_WIDTH, 2 * PREVIEW_WIDTH))
            image.save(path)
        number = say("caption.figure", number=picture.number)
        return {"figure": f"{previews.name}/{path.name}", "name": picture.name, "number": number,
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
        while worker.fits:
            set_language(requests.get())
            worker.save(status="running")
            worker.report()
    except Exception:
        traceback.print_exc()
        log = shown_path(folder / "worker.log")
        worker.save(status="failed", error=in_all_languages(lambda: say("ui.error.unexpected", log)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
