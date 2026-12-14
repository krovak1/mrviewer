#!/bin/bash
# Spustit na Fedore/RHEL/openSUSE:  sudo dnf install rpm-build python3-devel
set -e
cd "$(dirname "$0")/../.."
[ -f mrviewer/resources/icon.png ] || python3 packaging/make_icons.py
VER=$(grep -m1 "^version" pyproject.toml | cut -d'"' -f2)
TOP=$PWD/build/rpm
rm -rf "$TOP" && mkdir -p "$TOP"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
tar --exclude=build --exclude=dist --exclude=__pycache__ --exclude=.git \
    --transform "s,^\.,mrviewer-$VER," -czf "$TOP/SOURCES/mrviewer-$VER.tar.gz" .
cp packaging/rpm/mrviewer.spec "$TOP/SPECS/"
rpmbuild --define "_topdir $TOP" -bb "$TOP/SPECS/mrviewer.spec"
mkdir -p dist && cp "$TOP"/RPMS/noarch/*.rpm dist/
echo "Hotovo:"; ls dist/*.rpm
