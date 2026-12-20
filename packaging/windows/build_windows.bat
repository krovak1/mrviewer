@echo off
REM Spustit na Windows (Python 3.10+ v PATH). Vysledek: dist\MRViewer\MRViewer.exe
cd /d "%~dp0\..\.."
python -m venv build\venv || goto :err
call build\venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install PyQt6 pydicom numpy nibabel pillow pylibjpeg pylibjpeg-libjpeg pylibjpeg-openjpeg pyinstaller || goto :err
python packaging\make_icons.py || goto :err
pyinstaller --noconfirm --clean --distpath dist --workpath build\pyi packaging\windows\mrviewer.spec || goto :err
echo.
echo Hotovo: dist\MRViewer\MRViewer.exe
echo Pro jediny instalator otevri packaging\windows\installer.iss v Inno Setup.
goto :eof
:err
echo CHYBA pri sestaveni.
exit /b 1
