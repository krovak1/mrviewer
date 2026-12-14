"""Načítání ne-DICOM formátů (bez závislosti na Qt).

Objemová data (NIfTI, Analyze, MGH, MINC, PAR/REC, NRRD, MetaImage) se převedou
do jednotného pole disp[S, R, C]: řezy zdola nahoru, řádky zepředu dozadu,
sloupce zprava doleva pacienta (radiologická konvence).
"""
import gzip
import os
import re
import zlib

import numpy as np

NIBABEL_EXT = (".nii.gz", ".nii", ".mgz", ".mgh", ".hdr", ".par", ".mnc")
VOLUME_EXT = NIBABEL_EXT + (".nrrd", ".nhdr", ".mha", ".mhd")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp")
COMPANION_EXT = (".rec", ".raw", ".zraw")

FORMAT_NAMES = {
    ".nii": "NIfTI", ".nii.gz": "NIfTI", ".hdr": "Analyze", ".mgh": "FreeSurfer MGH",
    ".mgz": "FreeSurfer MGH", ".par": "Philips PAR/REC", ".mnc": "MINC",
    ".nrrd": "NRRD", ".nhdr": "NRRD", ".mha": "MetaImage", ".mhd": "MetaImage",
}
PLANES = ("axial", "coronal", "sagittal")


def kind_of(path):
    low = path.lower()
    if low.endswith(VOLUME_EXT):
        return "volume"
    if low.endswith(IMAGE_EXT):
        return "image"
    if low.endswith(COMPANION_EXT):
        return "skip"
    if low.endswith(".img"):
        base = path[:-4]
        if any(os.path.exists(base + e) for e in (".hdr", ".HDR", ".Hdr")):
            return "skip"
    return "dicom"


def format_name(path):
    low = path.lower()
    for ext, name in FORMAT_NAMES.items():
        if low.endswith(ext):
            return name
    return "obrázek"


class Volume:
    def __init__(self, disp, spacing, name, fmt, header=None):
        self.disp = disp
        self.spacing = tuple(float(s) if s else 1.0 for s in spacing)  # (S, R, C)
        self.name = name
        self.fmt = fmt
        self.header = header or []
        self._sample = None

    def count(self, plane):
        s, r, c = self.disp.shape
        return {"axial": s, "coronal": r, "sagittal": c}[plane]

    def slice(self, plane, k):
        d = self.disp
        if plane == "axial":
            return d[k]
        if plane == "coronal":
            return d[::-1, k, :]
        return d[::-1, :, k]

    def aspect(self, plane):
        sS, sR, sC = self.spacing
        return {"axial": (sC, sR), "coronal": (sC, sS), "sagittal": (sR, sS)}[plane]

    def sample(self):
        if self._sample is None:
            self._sample = np.asarray(self.disp[::2, ::4, ::4], dtype=np.float32)
        return self._sample


# ------------------------------------------------------------------ nibabel --
def read_nibabel(path):
    try:
        import nibabel as nib
    except ImportError:
        raise RuntimeError("Pro NIfTI, Analyze, MGH, MINC a PAR/REC je potřeba knihovna nibabel "
                           "(pip install nibabel nebo apt install python3-nibabel).")
    img = nib.load(path)
    rows = []
    try:
        for k in img.header.keys():
            v = img.header[k]
            rows.append((k, "", "", str(np.asarray(v).tolist() if hasattr(v, "tolist") else v)))
    except Exception:
        pass
    try:
        img = nib.as_closest_canonical(img)
    except Exception:
        pass
    data = np.asanyarray(img.dataobj)
    if data.dtype.names:
        raise RuntimeError("Barevné (RGB) objemy tohoto formátu zatím nejsou podporované.")
    nvol = 1
    while data.ndim > 3:
        nvol *= data.shape[-1]
        data = data[..., 0]
    if data.ndim == 2:
        data = data[:, :, None]
    if data.dtype == np.float64:
        data = data.astype(np.float32)
    zooms = list(img.header.get_zooms()[:3]) + [1.0] * 3
    disp = data.transpose(2, 1, 0)[:, ::-1, ::-1]
    if nvol > 1:
        rows.insert(0, ("Počet objemů", "", "", f"{nvol} (zobrazen první)"))
    return Volume(disp, (zooms[2], zooms[1], zooms[0]), os.path.basename(path),
                  format_name(path), rows)


# --------------------------------------------------------------------- NRRD --
_NRRD_TYPES = {}
for _names, _dt in (
        (("signed char", "int8", "int8_t"), "i1"),
        (("uchar", "unsigned char", "uint8", "uint8_t"), "u1"),
        (("short", "short int", "signed short", "signed short int", "int16", "int16_t"), "i2"),
        (("ushort", "unsigned short", "unsigned short int", "uint16", "uint16_t"), "u2"),
        (("int", "signed int", "int32", "int32_t"), "i4"),
        (("uint", "unsigned int", "uint32", "uint32_t"), "u4"),
        (("longlong", "long long", "int64", "int64_t"), "i8"),
        (("ulonglong", "unsigned long long", "uint64", "uint64_t"), "u8"),
        (("float",), "f4"), (("double",), "f8")):
    for _n in _names:
        _NRRD_TYPES[_n] = _dt


def _decompress(body, how):
    if how in ("gzip", "gz"):
        try:
            return gzip.decompress(body)
        except Exception:
            return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(body)
    return body


def read_nrrd(path):
    with open(path, "rb") as f:
        raw = f.read()
    m = re.search(rb"\r?\n\r?\n", raw)
    head, body = (raw[:m.start()], raw[m.end():]) if m else (raw, b"")
    fields, rows = {}, []
    for ln in head.decode("latin-1").splitlines()[1:]:
        if not ln.strip() or ln.startswith("#"):
            continue
        if ":=" in ln:
            k, v = ln.split(":=", 1)
            rows.append((k.strip(), "", "", v.strip()))
        elif ":" in ln:
            k, v = ln.split(":", 1)
            fields[k.strip().lower()] = v.strip()
            rows.append((k.strip(), "", "", v.strip()))
    df = fields.get("data file") or fields.get("datafile")
    if df:
        with open(os.path.join(os.path.dirname(path), df.split()[0]), "rb") as f:
            body = f.read()
    enc = fields.get("encoding", "raw").lower()
    if enc not in ("raw", "gzip", "gz"):
        raise RuntimeError(f"NRRD kódování „{enc}“ není podporováno (jen raw a gzip).")
    dt = _NRRD_TYPES.get(fields.get("type", "").lower())
    if dt is None:
        raise RuntimeError(f"Nepodporovaný datový typ NRRD: {fields.get('type')}")
    dtype = np.dtype(("<" if fields.get("endian", "little") != "big" else ">") + dt)
    sizes = [int(x) for x in fields["sizes"].split()]
    body = _decompress(body, enc)
    skip = int(fields.get("byte skip", 0))
    count = int(np.prod(sizes))
    if skip == -1:
        body = body[len(body) - count * dtype.itemsize:]
    elif skip > 0:
        body = body[skip:]
    a = np.frombuffer(body, dtype=dtype, count=count).reshape(sizes[::-1])
    while a.ndim > 3:
        a = a[0]
    if a.ndim == 2:
        a = a[None]
    sp = [1.0, 1.0, 1.0]
    if "space directions" in fields:
        vecs = re.findall(r"\(([^)]*)\)", fields["space directions"])
        norms = [float(np.linalg.norm([float(x) for x in v.split(",")])) for v in vecs]
        if len(norms) >= 2:
            sp = (norms + [1.0])[:3] if len(norms) < 3 else norms[:3]
    elif "spacings" in fields:
        try:
            sp = [float(x) for x in fields["spacings"].split()][:3]
            sp += [1.0] * (3 - len(sp))
        except ValueError:
            pass
    disp = a
    space = fields.get("space", "").lower()
    if space in ("ras", "right-anterior-superior", "right-anterior-superior-time"):
        disp = a[:, ::-1, ::-1]
    return Volume(disp, (sp[2], sp[1], sp[0]), os.path.basename(path), "NRRD", rows)


# ---------------------------------------------------------------- MetaImage --
_MET_TYPES = {"MET_UCHAR": "u1", "MET_CHAR": "i1", "MET_SHORT": "i2", "MET_USHORT": "u2",
              "MET_INT": "i4", "MET_UINT": "u4", "MET_LONG": "i4", "MET_ULONG": "u4",
              "MET_LONG_LONG": "i8", "MET_ULONG_LONG": "u8", "MET_FLOAT": "f4",
              "MET_DOUBLE": "f8"}


def read_metaimage(path):
    with open(path, "rb") as f:
        raw = f.read()
    m = re.search(rb"ElementDataFile\s*=\s*([^\r\n]+)\r?\n?", raw)
    if not m:
        raise RuntimeError("V MetaImage souboru chybí ElementDataFile.")
    head = raw[:m.start()].decode("latin-1")
    datafile = m.group(1).decode("latin-1").strip()
    fields, rows = {}, []
    for ln in head.splitlines():
        if "=" in ln:
            k, v = ln.split("=", 1)
            fields[k.strip().lower()] = v.strip()
            rows.append((k.strip(), "", "", v.strip()))
    if datafile.upper() == "LOCAL":
        body = raw[m.end():]
    else:
        if any(ch in datafile for ch in "%*") or " " in datafile.strip() and datafile.split()[0].upper() == "LIST":
            raise RuntimeError("MetaImage se seznamem souborů není podporován.")
        with open(os.path.join(os.path.dirname(path), datafile), "rb") as f:
            body = f.read()
    if fields.get("elementnumberofchannels", "1") not in ("1", ""):
        raise RuntimeError("Vícekanálový MetaImage zatím není podporován.")
    dt = _MET_TYPES.get(fields.get("elementtype", "").upper())
    if dt is None:
        raise RuntimeError(f"Nepodporovaný ElementType: {fields.get('elementtype')}")
    msb = fields.get("elementbyteordermsb", fields.get("binarydatabyteordermsb", "False")).lower() == "true"
    dtype = np.dtype((">" if msb else "<") + dt)
    dims = [int(x) for x in fields["dimsize"].split()]
    if fields.get("compresseddata", "False").lower() == "true":
        body = zlib.decompressobj().decompress(body)
    count = int(np.prod(dims))
    a = np.frombuffer(body, dtype=dtype, count=count).reshape(dims[::-1])
    if a.ndim == 2:
        a = a[None]
    sp = [float(x) for x in fields.get("elementspacing", fields.get("elementsize", "1 1 1")).split()]
    sp += [1.0] * (3 - len(sp))
    disp = a
    o = fields.get("anatomicalorientation", "").upper()
    if len(o) == 3:
        if o[2] == "S":
            disp = disp[::-1]
        if o[1] == "P":
            disp = disp[:, ::-1]
        if o[0] == "L":
            disp = disp[:, :, ::-1]
    return Volume(disp, (sp[2], sp[1], sp[0]), os.path.basename(path), "MetaImage", rows)


# -------------------------------------------------------------- 2D obrázky --
def read_images(path):
    from PIL import Image, ImageSequence
    frames = []
    with Image.open(path) as im:
        info = [("Formát", "", "", str(im.format)), ("Rozměr", "", "", f"{im.width} x {im.height}"),
                ("Režim", "", "", str(im.mode))]
        for fr in ImageSequence.Iterator(im):
            if fr.mode in ("I;16", "I;16L", "I;16B", "I", "F"):
                a, rgb = np.array(fr).astype(np.float32), False
            elif fr.mode in ("L", "1"):
                a, rgb = np.array(fr.convert("L")), False
            else:
                a, rgb = np.array(fr.convert("RGB")), True
            frames.append((a, rgb))
            if len(frames) >= 2000:
                break
    return frames, info


def load_nondicom(path):
    """Vrátí seznam {'kind': 'volume'|'images', ...}; při chybě vyvolá RuntimeError."""
    low = path.lower()
    try:
        if low.endswith(NIBABEL_EXT):
            return [{"kind": "volume", "volume": read_nibabel(path)}]
        if low.endswith((".nrrd", ".nhdr")):
            return [{"kind": "volume", "volume": read_nrrd(path)}]
        if low.endswith((".mha", ".mhd")):
            return [{"kind": "volume", "volume": read_metaimage(path)}]
        frames, info = read_images(path)
        return [{"kind": "images", "frames": frames, "header": info,
                 "name": os.path.basename(path)}]
    except RuntimeError:
        raise
    except Exception as ex:
        raise RuntimeError(f"{os.path.basename(path)}: {ex}")
