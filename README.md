# MR Viewer

[![build](https://github.com/krovak1/mrviewer/actions/workflows/build.yml/badge.svg)](https://github.com/krovak1/mrviewer/actions/workflows/build.yml)
[![release](https://img.shields.io/github/v/release/krovak1/mrviewer)](https://github.com/krovak1/mrviewer/releases/latest)

Univerzální prohlížeč lékařských snímků pro lékaře i laiky. Python + PyQt6.

**Pouze pro prohlížení a studijní účely, ne pro diagnostiku.**

## Podporované formáty
| Formát | Přípony | Poznámka |
|---|---|---|
| DICOM (GE, Siemens, Philips...) | .dcm, bez přípony | multiframe, série, komprimované (s pylibjpeg/gdcm) |
| NIfTI | .nii, .nii.gz | přes nibabel, 3D i 4D (zobrazí se 1. objem) |
| Analyze | .hdr + .img | přes nibabel |
| FreeSurfer MGH | .mgh, .mgz | přes nibabel |
| MINC | .mnc | přes nibabel (MINC2 vyžaduje h5py) |
| Philips PAR/REC | .par + .rec | přes nibabel |
| NRRD | .nrrd, .nhdr | raw a gzip |
| MetaImage | .mha, .mhd | raw a zlib |
| Obrázky | .png .jpg .tif .bmp .gif .webp | včetně 16bit TIFF a vícestránkových |

3D objemy lze prohlížet v rovině axiální, koronální a sagitální (Ctrl+1/2/3).

## Instalace
Hotové balíčky (`.deb`, `.rpm`, `.exe`) jsou na stránce [Releases](https://github.com/krovak1/mrviewer/releases/latest).

## První spuštění
Při spuštění ze zdrojů nebo z `.deb` si aplikace sama stáhne chybějící balíčky (PyQt6, pydicom, numpy, pillow, nibabel a volitelně pylibjpeg pro komprimované snímky). Instalují se do uživatelského prostředí (`~/.local/share/mrviewer/venv-pyX.Y`, ve Windows `%LOCALAPPDATA%\MRViewer`) bez sudo a bez zásahu do systému. Potřebuje internet a `python3-venv`. Znovu: `mrviewer --install-deps`; vypnutí: `MRVIEWER_NO_BOOTSTRAP=1`. Windows `.exe` a Linux balíčky z Releases mají vše potřebné už v sobě nebo v závislostech.

## Spuštění ze zdrojů
    pip install -r requirements.txt
    python3 -m mrviewer [složka_nebo_soubory]

## Režimy
- **Lékař** (výchozí): TR/TE, tloušťka řezu, WC/WW, zoom, ID pacienta.
- **Laik** (Ctrl+M): srozumitelný popis vyšetření (např. "Magnetická rezonance"), datum, číslo řezu a nápověda k ovládání.
- Motivy **Tmavý** (výchozí), **Šedý** a **Mušle** (Ctrl+L přepíná).

## Balíčky
- **DEB**: `./packaging/deb/build_deb.sh` -> `dist/mrviewer_VERZE_all.deb`
- **RPM**: `./packaging/rpm/build_rpm.sh` (Fedora/RHEL, `rpm-build`)
- **EXE**: `packaging\windows\build_windows.bat` (Windows, Python 3.10+)
- **Vše automaticky**: GitHub Actions workflow `.github/workflows/build.yml`.
