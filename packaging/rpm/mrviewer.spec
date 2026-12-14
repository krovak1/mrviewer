Name:           mrviewer
Version:        1.3.0
Release:        1%{?dist}
Summary:        Prohlizec DICOM snimku magneticke rezonance
License:        MIT
BuildArch:      noarch
Source0:        mrviewer-%{version}.tar.gz
BuildRequires:  python3-devel
Requires:       python3-pyqt6
Requires:       python3-pydicom
Requires:       python3-numpy
Requires:       python3-pillow
Recommends:     python3-nibabel

%description
MR Viewer otevira DICOM snimky magneticke rezonance (GE a dalsi): listovani rezy,
zoom, okno/jas, DICOM tagy, export do PNG a PDF. Pouze pro prohlizeni.

%prep
%setup -q

%build

%install
install -d %{buildroot}%{python3_sitelib}
cp -r mrviewer %{buildroot}%{python3_sitelib}/
find %{buildroot}%{python3_sitelib} -name __pycache__ -prune -exec rm -rf {} +
install -d %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/mrviewer <<'EOF'
#!/usr/bin/python3
from mrviewer.app import main
main()
EOF
chmod 755 %{buildroot}%{_bindir}/mrviewer
install -Dm644 packaging/mrviewer.desktop %{buildroot}%{_datadir}/applications/mrviewer.desktop
install -Dm644 mrviewer/resources/icon.png %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/mrviewer.png
install -Dm644 mrviewer/resources/icon.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/mrviewer.svg

%files
%license LICENSE
%{python3_sitelib}/mrviewer/
%{_bindir}/mrviewer
%{_datadir}/applications/mrviewer.desktop
%{_datadir}/icons/hicolor/*/apps/mrviewer.*

%changelog
* Mon Dec 14 2026 Marek Chromy <marek@example.com> - 1.3.0-1
- Motivy Tmavy, Sedy a Musle (jako ostatni aplikace)

* Mon Dec 14 2026 Marek Chromy <marek@example.com> - 1.2.0-1
- Podpora NIfTI, NRRD, MetaImage, Analyze, MGH, PAR/REC, PNG/JPEG/TIFF, roviny MPR, rezim pro laiky

* Mon Dec 14 2026 Marek Chromy <marek@example.com> - 1.1.0-1
- Svetly/tmavy motiv, novy vzhled, jedna instance aplikace

* Mon Dec 14 2026 Marek Chromy <marek@example.com> - 1.0.0-1
- Prvni verze
