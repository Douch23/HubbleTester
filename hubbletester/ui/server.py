"""Локальный сервер страницы: python -m hubbletester

Он виден только с этого компьютера (адрес 127.0.0.1) и отвечает только своей странице: чужой сайт, открытый в том же
браузере, запустить расчет не сможет.
"""
import base64
import json
import mimetypes
import signal
import sys
import threading
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from ..results.report import LOGO, formula_picture
from ..sampling import ACCURACY, count_cores
from ..texts import LANGUAGES, TEXTS, markup, say
from . import desktop, folders
from .form import MAX_MODELS, NUISANCE, FormError, InputError, describe_formula, errors, read_form
from .job import Job
from .update import install_version, new_version

PAGE = Path(__file__).parent / "page"
PORT = 8765
NAME = "HubbleTester"
RESTART = 3         # с этим кодом программа выходит после обновления, start.sh запускает ее снова


class App:
    """То, что страница просит у программы. Одновременно идет только один расчет."""

    def __init__(self):
        self.job, self.lock, self.updated = None, threading.Lock(), False
        self.folder, self.places = desktop.report_folder(), None

    def start_page(self):
        """Все, что нужно странице сразу после открытия."""
        texts = {name.removeprefix("ui."): {language: markup(text) for language, text in entry.items()}
                 for name, entry in TEXTS.items() if name.startswith("ui.")}
        return {"texts": texts, "languages": LANGUAGES, "accuracy": ACCURACY, "cores": count_cores(), "max_models": MAX_MODELS,
                "folder": self.folder, "nuisance": {name: limits for name, (_, limits) in NUISANCE.items()}}

    def formula(self, data):
        with self.lock:         # matplotlib не рассчитан на несколько потоков
            out = describe_formula(data, language_of(data))
            if formula := out.pop("formula", None):
                picture = formula_picture(formula, "svg")
                out["picture"] = picture and "data:image/svg+xml;base64," + base64.b64encode(picture.getvalue()).decode()
                out["readback"] = formula.readback
        return out

    def state(self):
        job = self.job
        return {**job.state(), "settings": job.data} if job else {"status": "none"}

    def start(self, data):
        with self.lock:
            language = data["language"] = language_of(data)
            if self.job and self.job.busy:
                return {"errors": errors([("start", InputError("busy"))], language)}
            try:
                read_form(data)
            except FormError as error:
                return {"errors": errors(error.problems, language)}
            if self.job:
                self.job.stop()
            self.job = Job(data)
            return self.state()

    def stop(self, _=None):
        with self.lock:
            if self.job:
                self.job.stop()
        return self.state()

    def translate(self, data):
        with self.lock:
            if self.job and self.job.state()["status"] == "done":
                self.job.translate(language_of(data))
        return {}

    def new_version(self):
        return {"version": new_version()}

    def update(self, data):
        """Ставит новую версию. После ответа сервер закроется, и программа запустится заново."""
        with self.lock:
            try:
                if self.job and self.job.busy:
                    raise InputError("busy")
                install_version()
            except InputError as error:
                return {"error": error.message(language_of(data))}
            self.updated = True
        return {}

    def open_folder(self, _):
        result = self.state().get("result")
        return {"opened": bool(result) and desktop.open_folder(result["folder"])}

    def folders(self, data):
        """Окно выбора папки: открыть папку path или, если задано name, сначала создать в ней новую."""
        with self.lock:
            if self.places is None:             # Windows отвечает не сразу, поэтому спрашиваем один раз
                self.places = desktop.places()
        path = str(data.get("path") or "")
        try:
            if "name" in data:
                path = folders.create(path, str(data["name"]))
            return folders.show(path, self.places)
        except InputError as error:
            return {"error": error.message(language_of(data))}

    def file(self, path):
        """Файл страницы, расчета (job/...) или готового отчета (report/...); None, если такого нет."""
        if path == "logo.ico":
            return LOGO
        kind, _, rest = path.partition("/")
        folder, name = PAGE, path or "index.html"
        if kind in ("job", "report"):
            state = self.state()
            _, _, name = rest.partition("/")                # первым идет имя расчета, чтобы браузер не показал старый файл
            folder = self.job and (self.job.folder if kind == "job" else Path(state.get("result", {}).get("folder", PAGE)))
        if not folder:
            return None
        found = (folder / name).resolve()
        return found if found.is_relative_to(folder.resolve()) and found.is_file() else None


def language_of(data):
    language = str(data.get("language", "")).upper()
    return language if language in LANGUAGES else "EN"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def allowed(self):
        """Запрос пришел от самой страницы, а не от другого сайта."""
        hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or urlsplit(origin).netloc in hosts)

    def do_GET(self):
        app, path = self.server.app, unquote(urlsplit(self.path).path).lstrip("/")
        if not self.allowed():
            return self.reply(403)
        if path == "api/start_page":
            return self.reply(200, app.start_page())
        if path == "api/state":
            return self.reply(200, app.state())
        if path == "api/new_version":
            return self.reply(200, app.new_version())
        if path == "api/name":
            return self.reply(200, {"name": NAME})
        found = app.file(path)
        if not found:
            return self.reply(404)
        kind = mimetypes.guess_type(found.name)[0] or "application/octet-stream"
        self.reply(200, found.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))

    def do_POST(self):
        app, path = self.server.app, urlsplit(self.path).path
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        action = {"/api/formula": app.formula, "/api/start": app.start, "/api/stop": app.stop,
                  "/api/translate": app.translate, "/api/open_folder": app.open_folder, "/api/update": app.update,
                  "/api/folders": app.folders}.get(path)
        # чужая страница не может отправить application/json без разрешения сервера
        if not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.reply(403)
        if not action:
            return self.reply(404)
        try:
            answer = action(json.loads(body))
        except Exception:
            traceback.print_exc()
            return self.reply(500)
        self.reply(200, answer)
        if app.updated:
            self.server.shutdown()

    def reply(self, code, body=b"", kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        """В окне терминала нужны только важные сообщения."""


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.app = App()

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, address)      # закрытая вкладка это не ошибка


def already_running(port):
    """На этом порту уже открыт HubbleTester?"""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://localhost:{port}/api/name", timeout=2) as answer:
            return json.load(answer).get("name") == NAME
    except (OSError, ValueError, AttributeError):
        return False


def main():
    desktop.connect_windows()
    for port in range(PORT, PORT + 20):
        try:
            server = Server(port)
            break
        except OSError:
            if already_running(port):           # программу запустили второй раз: просто открыть ее страницу
                return desktop.open_page(f"http://localhost:{port}")
    else:
        sys.exit(f"Ports {PORT}-{PORT + 19} are busy.")

    def leave(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, leave)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, leave)     # окно терминала закрыли
    address = f"http://localhost:{port}"
    print("\n\n".join(say("ui.terminal", address=address, lang=language) for language in LANGUAGES), flush=True)
    if "--same-page" not in sys.argv:           # после обновления страница уже открыта, она обновится сама
        desktop.open_page(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        server.app.stop()
    if server.app.updated:
        sys.exit(RESTART)
