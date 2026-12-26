"""Один расчет: запускает worker.py, следит за ним и останавливает."""
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime

from ..sampling.cobaya_run import CODE
from ..texts import LANGUAGES, say
from .desktop import shown_path

RUNS = CODE / "runs" / "browser"        # цепочки и журналы; отчеты ложатся туда, куда попросил человек


class Job:
    def __init__(self, data):
        """data: настройки страницы, уже проверенные read_form."""
        self.data, self.stopped, self.language = data, False, data["language"]
        self.name = f"{datetime.now():%Y-%m-%d_%H-%M-%S-%f}"
        self.folder = RUNS / self.name
        self.folder.mkdir(parents=True)
        (self.folder / "settings.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        paths = [str(CODE), *filter(None, [os.environ.get("PYTHONPATH")])]
        with open(self.folder / "worker.log", "w", encoding="utf-8") as log:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "hubbletester.ui.worker", str(self.folder)], stdin=subprocess.PIPE, stdout=log,
                stderr=subprocess.STDOUT, cwd=self.folder, start_new_session=True, text=True,
                env={**os.environ, "PYTHONPATH": os.pathsep.join(paths), "PYTHONIOENCODING": "utf-8"})

    @property
    def busy(self):
        return self.state()["status"] == "running"

    def state(self):
        try:
            state = json.loads((self.folder / "state.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            state = {"status": "running", "steps": []}
        if self.stopped:
            state["status"] = "stopped"
        elif state["status"] == "done" and state["result"]["language"] != self.language:
            state["status"] = "running"             # отчет на другом языке еще делается
        elif state["status"] == "running" and self.process.poll() is not None:
            log = shown_path(self.folder / "worker.log")
            state.update(status="failed", error={language: say("ui.error.unexpected", log, lang=language)
                                                 for language in LANGUAGES})
        if state["status"] == "running":
            for step in state["steps"]:
                if step["status"] == "running" and "folder" in step:
                    step["convergence"] = self._convergence(step["folder"])
        return {**state, "job": self.name, "now": time.time()}

    def _convergence(self, folder):
        """Последнее R-1 из файла, который ведет сэмплер MCMC. У PolyChord такого числа нет."""
        try:
            lines = (self.folder / folder / "chain.progress").read_text(encoding="utf-8").splitlines()
            return float(lines[-1].split()[3])
        except (OSError, IndexError, ValueError):
            return None

    def translate(self, language):
        """Готовый отчет на другом языке."""
        self.language = language
        self.process.stdin.write(language + "\n")
        self.process.stdin.flush()

    def stop(self):
        """Завершает расчет вместе с процессами MPI. Для готового расчета просто освобождает память."""
        if self.process.poll() is None:
            self.stopped = self.busy
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
