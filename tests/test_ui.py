"""Интерфейс в браузере: проверка полей, сервер, расчет от начала до отчета, остановка."""
import http.client
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import psutil
import pytest

from hubbletester.sampling.cobaya_run import PACKAGES_PATH, count_cores
from hubbletester.texts import LANGUAGES, TEXTS
from hubbletester.ui import desktop, folders, job, server, update
from hubbletester.ui.form import FormError, describe_formula, number, read_form

LCDM = r"H_0 \sqrt{\Omega_m (1+z)^3 + 1 - \Omega_m}"
WCDM = r"H_0 \sqrt{\Omega_m (1+z)^3 + (1 - \Omega_m)(1+z)^{3(1+w)}}"
needs_mpi = pytest.mark.skipif(not shutil.which("mpirun"), reason="не установлен MPI")
needs_data = pytest.mark.skipif(not (PACKAGES_PATH / "data").is_dir(), reason="не скачаны данные")


def rows(*parameters):
    return [dict(zip(("name", "low", "high"), row)) for row in parameters]


H0_OMEGA = rows(("H_0", "50", "90"), (r"\Omega_m", "0,1", "0.5"))
W_ROWS = [*H0_OMEGA, *rows(("w", "-2", "0"))]


def model(formula=LCDM, parameters=H0_OMEGA, name=""):
    return {"model": name, "formula": formula, "parameters": parameters}


@pytest.fixture
def data(tmp_path):
    """Правильно заполненная страница."""
    return {"language": "RU", "models": [model()], "datasets": ["CC"], "separate": True, "joint": True, "lcdm": True, "sampler": "mcmc", "accuracy": "low",
            "seed": "89889", "processes": "1", "nuisance": {"Mb": ["-20", "−18"], "rdrag": ["100", "200"]},
            "folder": str(tmp_path / "Мои отчеты")}


def wrong_fields(data):
    with pytest.raises(FormError) as found:
        read_form(data)
    return {field for field, _ in found.value.problems}


# --- поля ---
def test_correct_form(data):
    form = read_form(data)
    assert form.models[0][1] == {"H_0": (50, 90), "Omega_m": (0.1, 0.5)} and form.runs == [["CC"]]
    assert form.settings.precision == 0.03 and form.folder.is_dir()
    assert not form.lcdm            # формула сама ΛCDM, сравнивать не с чем


@needs_data
def test_which_runs(data):
    data.update(datasets=["BAO", "CC"], models=[model(WCDM, W_ROWS)])
    form = read_form(data)
    assert form.runs == [["CC"], ["BAO"], ["CC", "BAO"]] and form.lcdm and list(form.nuisance) == ["rdrag"]
    assert read_form({**data, "separate": False}).runs == [["CC", "BAO"]]
    assert read_form({**data, "joint": False}).runs == [["CC"], ["BAO"]]
    assert wrong_fields({**data, "separate": False, "joint": False}) == {"datasets"}


@pytest.mark.parametrize("change, field", [
    ({"formula": ""}, "formula"),
    ({"formula": "H_0 (1+z"}, "formula"),
    ({"parameters": []}, "parameters"),
    ({"parameters": rows(("H_0", "", "90"), (r"\Omega_m", "0.1", "0.5"))}, "parameter:0:low"),
    ({"parameters": rows(("H_0", "50", "90"), ("", "", ""), (r"\Omega_m", "0.1", "abc"))}, "parameter:2:high"),
    ({"parameters": rows(("H_0", "90", "50"), (r"\Omega_m", "0.1", "0.5"))}, "parameter:0:high"),
    ({"parameters": rows(("H_0", "50", "90"), ("Н_0", "0.1", "0.5"))}, "parameter:1:name"),        # кириллица
    ({"parameters": rows(("H_0", "50", "90"), (r"\mathrm{Mb}", "0.1", "0.5"))}, "parameter:1:name"),
    ({"datasets": []}, "datasets"),
    ({"seed": "1.5"}, "seed"),
    ({"seed": "-1"}, "seed"),
    ({"processes": "0"}, "processes"),
    ({"processes": "100000"}, "processes"),
    ({"folder": ""}, "folder"),
    ({"name": "$w$CDM"}, "name"),
    ({"name": "x" * 61}, "name"),
    ({"folder": "/proc/reports"}, "folder"),
])
def test_wrong_field_is_named(data, change, field):
    if change.keys() & {"formula", "parameters", "name"}:
        change, field = {"models": [model(**change)]}, f"model:0:{field}"
    assert field in wrong_fields({**data, **change})


def test_several_models(data):
    models = [model(WCDM, W_ROWS, "wCDM"), model(name="стандартная")]
    form = read_form({**data, "models": models})
    assert [formula.name for formula, _ in form.models] == ["wCDM", "стандартная"]
    assert form.reference == "стандартная" and not form.lcdm        # ΛCDM уже есть, второй раз она не нужна
    form = read_form({**data, "models": [models[0], model(WCDM, W_ROWS, "другая")]})
    assert form.lcdm and not form.reference


@pytest.mark.parametrize("names, field", [
    (("wCDM", ""), "model:1:name"), (("", "wCDM"), "model:0:name"), (("wCDM", "wcdm "), "model:1:name"),
    (("w", "ΛCDM"), "model:1:name"), (("w", "?!"), "model:1:name"), ("abcdef", "add_model")])
def test_model_names(data, names, field):
    assert wrong_fields({**data, "models": [model(WCDM, W_ROWS, name) for name in names]}) == {field}


def test_error_in_the_second_model(data):
    second = model(WCDM, rows(("H_0", "50", "90"), (r"\Omega_m", "0.1", "x"), ("w", "-2", "0")), "b")
    assert wrong_fields({**data, "models": [model(name="a"), second]}) == {"model:1:parameter:1:high"}


def test_all_errors_at_once(data):
    assert wrong_fields({**data, "datasets": [], "seed": "x", "folder": ""}) == {"datasets", "seed", "folder"}


def test_numbers():
    assert [number(text) for text in ("0,3", " −2 ", "1e-3", 5)] == [0.3, -2, 0.001, 5]


def test_formula_preview():
    data = model()
    good = describe_formula(data, "RU")
    assert good["is_lcdm"] and good["at_zero"] == "70"
    unknown = describe_formula({**data, "formula": LCDM + r"+\beta z"}, "EN")
    assert unknown["symbol"] == r"\beta" and unknown["text"][unknown["position"]:] == r"\beta z"
    negative = describe_formula({**data, "formula": r"H_0 (\Omega_m - z)"}, "EN")
    assert "at_zero" not in negative and "not positive" in negative["notes"][0]


# --- тексты ---
def test_page_texts_exist():
    page = "".join(path.read_text(encoding="utf-8") for path in server.PAGE.iterdir())
    used = set(re.findall(r'data-(?:text|label)="(\w+)"', page)) | set(re.findall(r'\btext\("(\w+)"[,)]', page))
    used |= {f"place_{name}" for name in ("home", "desktop", "documents", "downloads")}
    used |= {"step_" + kind for kind in ("quick", "model", "lcdm", "report")} | {"is_lcdm", "has_lcdm", "lcdm_help", "running", "start"}
    known = {name.removeprefix("ui.") for name in TEXTS if name.startswith("ui.")}
    assert used <= known
    errors = set(re.findall(r'InputError\("(\w+)"', "".join(
        path.read_text(encoding="utf-8") for path in Path(server.__file__).parent.glob("*.py"))))
    assert {f"error.{name}" for name in errors} <= known
    words = set(re.findall(r"\w+", page)) | used
    assert {name for name in known if "error" not in name} - words == {"terminal", "middle_problem"}      # лишних текстов нет


# --- рабочий стол Windows ---
def test_windows_paths(monkeypatch):
    calls = []

    def output(*command, **_):
        calls.append(command)
        return "/mnt/c/Users/Даурен/Desktop" if command[0] == "wslpath" else "C:\\Users\\Даурен\\Desktop"
    monkeypatch.setattr(desktop, "WSL", True)
    monkeypatch.setattr(desktop, "_output", output)
    assert desktop.report_folder() == "C:\\Users\\Даурен\\Desktop\\HubbleTester"
    assert desktop.local_path('"C:\\Users\\Даурен\\Desktop"') == Path("/mnt/c/Users/Даурен/Desktop")
    assert calls[-1] == ("wslpath", "-u", "C:\\Users\\Даурен\\Desktop")
    assert desktop.local_path("/home/x") == Path("/home/x")


def test_shortcut(tmp_path, monkeypatch):
    sent = []

    def output(*command, **_):
        if command[0] == "wslpath":
            return str(tmp_path)
        sent.append(command[-1])
        return "C:\\Users\\Даурен\\AppData\\Local\\HubbleTester" if "New-Item" in command[-1] else "done"
    monkeypatch.setattr(desktop, "WSL", True)
    monkeypatch.setattr(desktop, "_output", output)
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    assert desktop.create_shortcut()
    assert "-d Ubuntu -u " in sent[1] and str(desktop.CODE / "start.sh") in sent[1] and '"' not in "".join(sent)
    assert (tmp_path / "h0-icon.ico").read_bytes() == server.LOGO.read_bytes()


def test_windows_programs_do_not_start_in_the_program_folder(tmp_path, monkeypatch):
    """Из папки программы Windows на некоторых компьютерах ничего не запускает."""
    monkeypatch.setattr(desktop, "START_FOLDER", tmp_path)
    assert desktop._output("pwd") == str(tmp_path)
    assert desktop._start("touch", "started")
    end = time.time() + 5
    while not (tmp_path / "started").exists() and time.time() < end:
        time.sleep(0.05)
    assert (tmp_path / "started").exists()


def test_lost_connection_to_windows(tmp_path, monkeypatch):
    """Окно без переменных WSL: берется рабочий канал связи, а не самый новый, и находится имя системы."""
    for name in ("1_interop", "2_interop"):
        (tmp_path / name).touch()
    os.utime(tmp_path / "1_interop", (1, 1))

    def output(*command, **_):
        if os.environ.get("WSL_INTEROP") != str(tmp_path / "1_interop"):
            return ""
        return "Ubuntu" if "Lxss" in command[-1] else "ok"
    monkeypatch.setattr(desktop, "WSL", True)
    monkeypatch.setattr(desktop, "INTEROP", tmp_path)
    monkeypatch.setattr(desktop, "_output", output)
    for name in ("WSL_INTEROP", "WSL_DISTRO_NAME"):
        monkeypatch.setenv(name, "")
    desktop.connect_windows()
    assert os.environ["WSL_INTEROP"] == str(tmp_path / "1_interop") and os.environ["WSL_DISTRO_NAME"] == "Ubuntu"
    (tmp_path / "1_interop").unlink()
    os.environ.update(WSL_INTEROP="", WSL_DISTRO_NAME="")
    desktop.connect_windows()
    assert "WSL_INTEROP" not in os.environ and not desktop.create_shortcut()


# --- выбор папки ---
def test_choose_folder(tmp_path, client):
    for name in ("б", "А", ".скрытая"):
        (tmp_path / name).mkdir()
    (tmp_path / "файл.txt").touch()

    def ask(path, **extra):
        return client.json("/api/folders", {"language": "RU", "path": str(path), **extra})
    # папки для отчетов еще нет: открывается ближайшая над ней
    found = ask(tmp_path / "HubbleTester" / "еще")
    assert found["path"] == str(tmp_path) and [item["name"] for item in found["folders"]] == ["А", "б"]
    assert ask(found["folders"][0]["path"])["parent"] == str(tmp_path)
    assert ask("/")["parent"] is None
    assert ask(tmp_path, name=" Новая ")["path"] == str(tmp_path / "Новая") and (tmp_path / "Новая").is_dir()
    for name in ("", "..", "a/b", "a:b"):
        assert "error" in ask(tmp_path, name=name)


def test_choose_windows_folder(tmp_path, monkeypatch):
    """Диски, рабочий стол и обычные для Windows пути."""
    (tmp_path / "c" / "Users" / "Петр").mkdir(parents=True)
    (tmp_path / "c" / "$Recycle.Bin").mkdir()

    def output(*command, **_):
        if command[1] == "-u":
            return str(tmp_path / "c" / command[2][3:].replace("\\", "/"))
        return "C:\\" + str(Path(command[2]).relative_to(tmp_path / "c")).replace("/", "\\").removeprefix(".")
    monkeypatch.setattr(desktop, "WSL", True)
    monkeypatch.setattr(desktop, "_output", output)
    monkeypatch.setattr(folders, "DRIVES", tmp_path)
    monkeypatch.setattr(folders.os.path, "ismount", lambda path: True)
    desk = [{"text": "place_desktop", "path": "C:\\Users\\Петр"}]
    computer = folders.show("", desk)
    assert computer["folders"] == [{"name": "C:", "path": "C:\\"}] and computer["parent"] is None
    drive = folders.show("C:\\", desk)
    assert drive["parent"] == "" and drive["folders"] == [{"name": "Users", "path": "C:\\Users"}]
    assert folders.show("C:\\Users", desk)["folders"][0]["path"] == "C:\\Users\\Петр"
    assert folders.show("C:\\Users\\Петр\\HubbleTester", desk)["parent"] == "C:\\Users"


# --- обновление ---
@pytest.fixture
def installed(tmp_path, monkeypatch):
    """Установленная программа и ее хранилище на GitHub, вместо них две маленькие папки."""
    def git(folder, *command):
        subprocess.run(["git", "-C", tmp_path / folder, "-c", "user.name=x", "-c", "user.email=x@x", "-c",
                        "commit.gpgsign=false", "-c", "tag.gpgsign=false", *command], check=True, capture_output=True)

    def release(version):
        (tmp_path / "github" / "a.txt").write_text(version)
        git("github", "add", ".")
        git("github", "commit", "-m", version)
        git("github", "tag", version)
    (tmp_path / "github").mkdir()
    git("github", "init")
    release("v1.9")
    git(".", "clone", "github", "program")
    monkeypatch.setattr(update, "CODE", tmp_path / "program")
    return release, tmp_path / "program" / "a.txt"


def test_update(installed, client):
    release, file = installed
    assert client.json("/api/new_version") == {"version": None}
    release("v1.10")
    assert client.json("/api/new_version") == {"version": "v1.10"}
    file.write_text("своя правка")
    assert "a.txt" in client.json("/api/update", {"language": "RU"})["error"]
    assert file.read_text() == "своя правка"
    file.write_text("v1.9")
    assert client.json("/api/update", {"language": "RU"}) == {}
    assert file.read_text() == "v1.10" and update.new_version() is None


def test_no_update_without_git(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "CODE", tmp_path)
    assert update.new_version() is None


# --- сервер ---
class Client:
    def __init__(self, port):
        self.port = port

    def ask(self, path, data=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        headers = {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        connection.request("GET" if data is None else "POST", path, None if data is None else json.dumps(data).encode(),
                           headers)
        answer = connection.getresponse()
        return answer.status, answer.read()

    def json(self, path, data=None):
        status, body = self.ask(path, data)
        assert status == 200
        return json.loads(body)

    def wait(self, *statuses, timeout=180):
        end = time.time() + timeout
        while time.time() < end:
            state = self.json("/api/state")
            if state["status"] in statuses:
                return state
            time.sleep(0.2)
        raise AssertionError(state)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(job, "RUNS", tmp_path / "runs")
    running = server.Server(0)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield Client(running.server_port)
    running.app.stop()
    running.shutdown()
    running.server_close()


def test_only_own_page_is_served(client, data):
    assert client.ask("/")[0] == client.ask("/app.js")[0] == client.ask("/logo.ico")[0] == 200
    for path in ("/../server.py", "/%2e%2e/server.py", "/job/x/state.json", "/report/x/report.pdf", "/nothing"):
        assert client.ask(path)[0] == 404
    assert client.ask("/api/state", Host="evil.example")[0] == 403
    assert client.ask("/api/start", data, Origin="http://evil.example")[0] == 403
    assert client.ask("/api/start", data, Content_Type="text/plain")[0] == 403


def test_errors_in_the_chosen_language(client, data):
    messages = {client.json("/api/start", {**data, "datasets": [], "language": language})["errors"][0]["message"]
                for language in LANGUAGES}
    assert messages == set(TEXTS["ui.error.no_datasets"].values())
    assert client.json("/api/state") == {"status": "none"}


def test_from_start_to_report(client, data):
    data.update(models=[model(WCDM, W_ROWS, " Моя <w> модель ")])
    assert client.json("/api/start", data)["status"] == "running"
    assert client.json("/api/start", data)["errors"][0]["field"] == "start"        # второй сразу не запустится
    state = client.wait("done", "failed")
    assert [step["status"] for step in state["steps"]] == ["done"] * 4, state
    assert state["quick"].keys() == LANGUAGES.keys()           # предварительный результат готов на всех языках
    for language, quick in state["quick"].items():
        quick, = quick
        assert quick["rows"][0][0] == TEXTS["common.parameter"][language]
        assert client.ask(f"/job/{state['job']}/{quick['picture']}")[0] == 200
    result = state["result"]
    assert Path(result["folder"]).parent == Path(data["folder"])
    # название модели: в имени папки, в таблицах страницы и в подписях к рисункам
    assert result["folder"].endswith("_Моя_w_модель")
    assert "Моя &lt;w&gt; модель" in json.dumps(result["reports"], ensure_ascii=False)
    assert "Модель: Моя <w> модель." in (Path(result["folder"]) / "captions.txt").read_text(encoding="utf-8")
    figure = next(item for section in result["reports"][0]["sections"] for item in section["items"] if "figure" in item)
    assert client.ask(f"/report/{state['job']}/report.pdf")[1].startswith(b"%PDF")
    assert client.ask(f"/report/{state['job']}/{figure['name']}.png")[0] == 200
    assert client.ask(f"/job/{state['job']}/{figure['figure']}")[0] == 200
    # тот же отчет на другом языке, без нового расчета
    client.json("/api/translate", {"language": "KZ"})
    other = client.wait("done", "failed")
    assert other["result"]["language"] == "KZ" and other["result"]["folder"] != result["folder"]
    assert other["steps"][1]["seconds"] == state["steps"][1]["seconds"]


def test_comparison_from_start_to_report(client, data):
    """Две модели и ΛCDM; третья формула невозможна, но остальным она не мешает."""
    data.update(models=[model(WCDM, W_ROWS, "wCDM"), model(r"H_0 (1+z)^{n}", rows(("H_0", "50", "90"), ("n", "0", "3")), "a/b"),
                        model(r"-H_0 (1+z)^{n}", rows(("H_0", "50", "90"), ("n", "0", "3")), "минус")])
    client.json("/api/start", data)
    state = client.wait("done", "failed")
    assert [(step["kind"], step["status"]) for step in state["steps"]] == [
        ("quick", "done"), ("quick", "done"), ("quick", "failed"), ("model", "done"), ("model", "done"),
        ("model", "skipped"), ("lcdm", "done"), ("report", "done")], state
    assert [item["name"] for item in state["quick"]["EN"]] == ["wCDM", "a/b"]
    result = state["result"]
    assert [(report["path"], report["file"]) for report in result["reports"]] == [
        ("", "comparison.pdf"), ("1_wCDM/", "report.pdf"), ("2_a_b/", "report.pdf")]
    for report in result["reports"]:
        assert client.ask(f"/report/{state['job']}/{report['path']}{report['file']}")[1].startswith(b"%PDF")
        for item in (item for section in report["sections"] for item in section["items"] if "figure" in item):
            assert client.ask(f"/report/{state['job']}/{item['name']}.pdf")[0] == 200
            assert client.ask(f"/job/{state['job']}/{item['figure']}")[0] == 200
    table = result["reports"][0]["sections"][0]["items"][1]["table"]
    assert [row[0] for row in table[1:]] == ["CC", "wCDM", "a/b"]         # точка отсчета ΛCDM сама с собой не сравнивается


def test_impossible_formula_is_explained(client, data):
    client.json("/api/start", {**data, "models": [model(r"-H_0 (1+z)^{\Omega_m}")]})
    state = client.wait("done", "failed")
    assert state["status"] == "failed" and state["steps"][0]["error"] == TEXTS["fit.undefined"]


@needs_mpi
@needs_data
def test_stop_ends_all_processes(client, data):
    data.update(datasets=["SN"], processes="2", accuracy="high")
    if count_cores() < 2:
        pytest.skip("одно ядро")
    client.json("/api/start", data)
    folder, end = client.json("/api/state")["job"], time.time() + 120
    while not (found := cobaya_processes(folder)) and time.time() < end:
        time.sleep(0.2)
    assert found
    assert client.json("/api/stop", {})["status"] == "stopped"
    psutil.wait_procs(found, timeout=10)
    assert not cobaya_processes(folder)


def cobaya_processes(folder):
    out = []
    for process in psutil.process_iter():
        try:
            if folder in process.cwd() and "cobaya" in process.cmdline():
                out.append(process)
        except psutil.Error:
            pass
    return out
