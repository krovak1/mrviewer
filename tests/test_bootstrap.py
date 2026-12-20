import os
import sys

from mrviewer import bootstrap


def test_missing_detects_absent_modules(monkeypatch):
    real = bootstrap.have
    monkeypatch.setattr(bootstrap, "have", lambda m: False if m == "nibabel" else real(m))
    assert bootstrap.missing((("nibabel", "nibabel"), ("os", "os"))) == ["nibabel"]


def test_paths_are_per_user_and_versioned(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    v = bootstrap.venv_dir()
    assert str(tmp_path) in v
    assert f"py{sys.version_info[0]}.{sys.version_info[1]}" in v


def test_ensure_noop_when_disabled(monkeypatch):
    monkeypatch.setenv("MRVIEWER_NO_BOOTSTRAP", "1")
    bootstrap.ensure()


def test_activate_venv_adds_site_packages(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    sp = os.path.join(bootstrap.venv_dir(), "Lib", "site-packages") if os.name == "nt" else os.path.join(
        bootstrap.venv_dir(), "lib", f"python{sys.version_info[0]}.{sys.version_info[1]}", "site-packages")
    os.makedirs(sp)
    monkeypatch.setattr(sys, "path", list(sys.path))
    assert bootstrap.activate_venv() is True
    assert sp in sys.path
