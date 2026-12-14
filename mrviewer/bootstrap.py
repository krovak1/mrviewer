r"""Při prvním spuštění stáhne chybějící balíčky (jen standardní knihovna Pythonu).

Balíčky se instalují do uživatelského virtuálního prostředí (bez sudo a bez zásahu do systému):
  Linux:   ~/.local/share/mrviewer/venv-pyX.Y
  Windows: %LOCALAPPDATA%\MRViewer\venv-pyX.Y
Prostředí vzniká s --system-site-packages, takže balíčky nainstalované přes apt/dnf se využijí.

Vynucení instalace: mrviewer --install-deps     Vypnutí: MRVIEWER_NO_BOOTSTRAP=1
"""
import importlib
import importlib.util
import os
import subprocess
import sys
import threading

REQUIRED = (("PyQt6", "PyQt6"), ("pydicom", "pydicom"), ("numpy", "numpy"),
            ("PIL", "pillow"), ("nibabel", "nibabel"))
OPTIONAL = (("pylibjpeg", "pylibjpeg"), ("libjpeg", "pylibjpeg-libjpeg"),
            ("openjpeg", "pylibjpeg-openjpeg"))
TITLE = "MR Viewer - první spuštění"


def data_dir():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MRViewer")
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "mrviewer")


def venv_dir():
    return os.path.join(data_dir(), f"venv-py{sys.version_info[0]}.{sys.version_info[1]}")


def venv_python(venv=None):
    venv = venv or venv_dir()
    return os.path.join(venv, "Scripts", "python.exe") if os.name == "nt" else os.path.join(venv, "bin", "python")


def have(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def missing(pairs):
    return [pip for mod, pip in pairs if not have(mod)]


def activate_venv():
    """Přidá site-packages uživatelského prostředí do sys.path (pokud existuje)."""
    venv = venv_dir()
    if os.name == "nt":
        sp = os.path.join(venv, "Lib", "site-packages")
    else:
        sp = os.path.join(venv, "lib", f"python{sys.version_info[0]}.{sys.version_info[1]}", "site-packages")
    if os.path.isdir(sp) and sp not in sys.path:
        sys.path.append(sp)
        importlib.invalidate_caches()
        return True
    return False


class Reporter:
    """Okno s průběhem (tkinter), jinak výpis do terminálu."""

    def __init__(self, total):
        self.total, self.done, self.text = total, 0, "Připravuji..."
        self.root = None
        try:
            import tkinter as tk
            from tkinter import ttk
            self.tk, self.ttk = tk, ttk
            self.root = tk.Tk()
            self.root.title(TITLE)
            self.root.resizable(False, False)
            frm = ttk.Frame(self.root, padding=18)
            frm.pack()
            ttk.Label(frm, text="Stahuji potřebné balíčky, jen poprvé.\nMůže to trvat několik minut.",
                      justify="left").pack(anchor="w")
            self.label = ttk.Label(frm, text=self.text, width=58)
            self.label.pack(anchor="w", pady=(10, 4))
            self.bar = ttk.Progressbar(frm, length=420, mode="determinate", maximum=max(total, 1))
            self.bar.pack()
            self.root.update()
        except Exception:
            self.root = None

    def update(self, text, done=None):
        if done is not None:
            self.done = done
        self.text = text
        if self.root is None:
            print(f"[MR Viewer] ({self.done}/{self.total}) {text}", file=sys.stderr, flush=True)

    def pump(self):
        if self.root is not None:
            self.label.config(text=self.text)
            self.bar["value"] = self.done
            self.root.update()

    def close(self):
        if self.root is not None:
            try:
                self.root.destroy()
            except Exception:
                pass

    def error(self, msg):
        print(f"[MR Viewer] CHYBA: {msg}", file=sys.stderr, flush=True)
        if self.root is not None:
            try:
                from tkinter import messagebox
                messagebox.showerror(TITLE, msg)
            except Exception:
                pass


def run(cmd):
    kw = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    p = subprocess.run(cmd, **kw)
    return p.returncode, p.stdout or ""


def install(required, optional):
    steps = []
    if required or optional:
        steps.append("Vytvářím uživatelské prostředí")
    steps += [f"Instaluji {p}" for p in required] + [f"Instaluji {p} (volitelné)" for p in optional]
    rep = Reporter(len(steps))
    state = {"err": None}

    def work():
        n = 0
        try:
            vpy = venv_python()
            if not os.path.exists(vpy):
                rep.update("Vytvářím uživatelské prostředí...", n)
                os.makedirs(data_dir(), exist_ok=True)
                rc, out = run([sys.executable, "-m", "venv", "--system-site-packages", venv_dir()])
                if rc != 0:
                    raise RuntimeError("Nepodařilo se vytvořit virtuální prostředí.\n"
                                       "Na Debianu/Ubuntu nainstaluj: sudo apt install python3-venv\n\n" + out[-600:])
            n += 1
            base = [vpy, "-m", "pip", "install", "--disable-pip-version-check", "--no-input"]
            for pkg in required:
                rep.update(f"Stahuji a instaluji {pkg}...", n)
                rc, out = run(base + [pkg])
                if rc != 0:
                    raise RuntimeError(f"Instalace balíčku {pkg} selhala (je připojení k internetu?).\n\n" + out[-800:])
                n += 1
            for pkg in optional:
                rep.update(f"Stahuji volitelný balíček {pkg}...", n)
                run(base + [pkg])  # selhání volitelných balíčků nevadí
                n += 1
            rep.update("Hotovo", n)
        except Exception as ex:  # noqa: BLE001
            state["err"] = str(ex)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    while t.is_alive():
        rep.pump()
        t.join(0.1)
    rep.pump()
    rep.close()
    if state["err"]:
        rep.error(state["err"])
        raise SystemExit(1)


def ensure():
    if getattr(sys, "frozen", False) or os.environ.get("MRVIEWER_NO_BOOTSTRAP"):
        return
    force = "--install-deps" in sys.argv
    if force:
        sys.argv.remove("--install-deps")
    activate_venv()
    marker = os.path.join(data_dir(), "optional-done")
    req = missing(REQUIRED)
    opt = missing(OPTIONAL) if (force or not os.path.exists(marker)) else []
    if not req and not opt:
        return
    install(req, opt)
    os.makedirs(data_dir(), exist_ok=True)
    with open(marker, "w") as f:
        f.write("ok\n")
    activate_venv()
    importlib.invalidate_caches()
    still = missing(REQUIRED)
    if still:
        print("[MR Viewer] Stále chybí: " + ", ".join(still), file=sys.stderr)
        raise SystemExit(1)
