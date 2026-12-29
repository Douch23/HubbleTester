"""Установка PolyChord и данных: python -m hubbletester.install"""
import pytest

from hubbletester import install


@pytest.fixture
def steps(tmp_path, monkeypatch):
    """Вместо загрузок и сборки списки готовых ответов; возвращает их и журнал вызовов."""
    answers, log = {"download": [], "build": [], "cobaya": []}, []

    def step(name):
        def run(*_):
            log.append(name)
            return answers[name].pop(0)
        return run

    monkeypatch.setattr(install, "PACKAGES_PATH", tmp_path)
    monkeypatch.setattr(install, "download_polychord", step("download"))
    monkeypatch.setattr(install, "build_polychord", step("build"))
    monkeypatch.setattr(install.subprocess, "call", step("cobaya"))
    monkeypatch.setattr(install.time, "sleep", lambda _: None)
    return answers, log


@pytest.mark.parametrize("download, build, cobaya, code, log", [
    ([True], [0], [0], 0, ["download", "build", "cobaya"]),
    ([False, True], [0], [0], 0, ["download", "download", "build", "cobaya"]),
    ([False] * 3, [], [], 1, ["download"] * 3),
    ([True], [2], [], 2, ["download", "build"]),                                    # сборку не повторяет
    ([True], [0], [1, 0], 0, ["download", "build", "cobaya", "cobaya"]),            # PolyChord второй раз не собирает
    ([True], [0], [1] * 3, 1, ["download", "build", "cobaya", "cobaya", "cobaya"]),
])
def test_attempts(steps, download, build, cobaya, code, log):
    answers, calls = steps
    answers.update(download=download, build=build, cobaya=cobaya)
    assert install.install() == code
    assert calls == log


def test_fixes_need_known_polychord(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "POLYCHORD", tmp_path)
    monkeypatch.setattr("cobaya.install.download_github_release", lambda *_: True)
    for name in {name for name, _, _ in install.FIXES}:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("\n".join(old for file, old, _ in install.FIXES if file == name), encoding="utf-8")
    assert install.download_polychord()
    assert all(new in (tmp_path / name).read_text(encoding="utf-8") for name, _, new in install.FIXES)
    (tmp_path / "setup.py").write_text("", encoding="utf-8")
    with pytest.raises(RuntimeError, match="setup.py"):
        install.download_polychord()
