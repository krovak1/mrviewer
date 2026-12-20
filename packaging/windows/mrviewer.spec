# PyInstaller spec - spustit: pyinstaller packaging/windows/mrviewer.spec
import os
root = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
a = Analysis([os.path.join(SPECPATH, "launcher.py")],
             pathex=[root],
             datas=[(os.path.join(root, "mrviewer", "resources"), "mrviewer/resources")],
             hiddenimports=["pydicom.pixels", "pydicom.encoders.native", "nibabel", "PIL"],
             excludes=["tkinter", "matplotlib", "scipy"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="MRViewer", console=False,
          icon=os.path.join(SPECPATH, "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="MRViewer")
