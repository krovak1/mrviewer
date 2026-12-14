#!/bin/bash
# Postaví dist/mrviewer_VERSION_all.deb (spustit z kořene projektu nebo odkudkoli)
set -e
cd "$(dirname "$0")/../.."
[ -f mrviewer/resources/icon.png ] || python3 packaging/make_icons.py
VER=$(grep -m1 '^version' pyproject.toml | cut -d'"' -f2)
PKG=build/deb/mrviewer_${VER}_all
rm -rf build/deb && mkdir -p "$PKG/DEBIAN" "$PKG/usr/lib/python3/dist-packages" \
  "$PKG/usr/bin" "$PKG/usr/share/applications" "$PKG/usr/share/doc/mrviewer" \
  "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/usr/share/icons/hicolor/scalable/apps"
cp -r mrviewer "$PKG/usr/lib/python3/dist-packages/"
find "$PKG" -name __pycache__ -prune -exec rm -rf {} +
printf '#!/usr/bin/python3\nfrom mrviewer.app import main\nmain()\n' > "$PKG/usr/bin/mrviewer"
chmod 755 "$PKG/usr/bin/mrviewer"
cp packaging/mrviewer.desktop "$PKG/usr/share/applications/"
cp mrviewer/resources/icon.png "$PKG/usr/share/icons/hicolor/256x256/apps/mrviewer.png"
cp mrviewer/resources/icon.svg "$PKG/usr/share/icons/hicolor/scalable/apps/mrviewer.svg"
cp LICENSE "$PKG/usr/share/doc/mrviewer/copyright"
SIZE=$(du -sk "$PKG/usr" | cut -f1)
cat > "$PKG/DEBIAN/control" <<EOF
Package: mrviewer
Version: $VER
Section: graphics
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-pyqt6, python3-pydicom, python3-numpy, python3-pil
Recommends: python3-nibabel, python3-venv, python3-gdcm
Installed-Size: $SIZE
Maintainer: Marek Chromy <marek@example.com>
Description: Univerzalni prohlizec lekarskych snimku
 MR Viewer otevira DICOM (GE a dalsi), NIfTI, NRRD, MetaImage, Analyze, MGH,
 PAR/REC a bezne obrazky. Listovani rezy, roviny MPR, okno/jas, hlavicky,
 export do PNG a PDF, zjednoduseny rezim pro laiky.
 Pouze pro prohlizeni, neni zdravotnicky prostredek.
EOF
install -m755 packaging/deb/postinst packaging/deb/postrm "$PKG/DEBIAN/"
(cd "$PKG" && find usr -type f -exec md5sum {} + > DEBIAN/md5sums)
find "$PKG" -type d -exec chmod 755 {} +
find "$PKG" -type f ! -path "*/usr/bin/*" ! -path "*/DEBIAN/postinst" ! -path "*/DEBIAN/postrm" -exec chmod 644 {} +
mkdir -p dist
dpkg-deb --root-owner-group --build "$PKG" "dist/mrviewer_${VER}_all.deb"
echo "Hotovo: dist/mrviewer_${VER}_all.deb"
