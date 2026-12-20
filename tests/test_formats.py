import gzip
import zlib

import numpy as np
import pytest

from mrviewer import formats


def _nrrd(tmp_path, space, enc):
    a = np.arange(4 * 5 * 6).astype("<i2").reshape(4, 5, 6)
    hdr = (f"NRRD0004\ntype: short\ndimension: 3\nspace: {space}\nsizes: 6 5 4\n"
           f"space directions: (0.5,0,0) (0,0.5,0) (0,0,2)\nendian: little\nencoding: {enc}\n\n").encode()
    body = gzip.compress(a.tobytes()) if enc == "gzip" else a.tobytes()
    p = tmp_path / "t.nrrd"
    p.write_bytes(hdr + body)
    return p, a


def test_kind_of():
    assert formats.kind_of("a.nii.gz") == "volume"
    assert formats.kind_of("a.PNG") == "image"
    assert formats.kind_of("IM0001") == "dicom"
    assert formats.kind_of("x.rec") == "skip"


@pytest.mark.parametrize("enc", ["raw", "gzip"])
def test_nrrd(tmp_path, enc):
    p, a = _nrrd(tmp_path, "left-posterior-superior", enc)
    v = formats.load_nondicom(str(p))[0]["volume"]
    assert v.disp.shape == (4, 5, 6)
    assert v.spacing == (2.0, 0.5, 0.5)
    assert v.count("coronal") == 5 and v.count("sagittal") == 6
    assert v.slice("coronal", 1).shape == (4, 6)
    assert np.array_equal(v.disp, a)


def test_nrrd_ras_flips(tmp_path):
    p, a = _nrrd(tmp_path, "RAS", "raw")
    v = formats.load_nondicom(str(p))[0]["volume"]
    assert np.array_equal(v.disp, a[:, ::-1, ::-1])


def test_metaimage(tmp_path):
    a = np.arange(4 * 5 * 6).astype("<i2").reshape(4, 5, 6)
    hdr = (b"ObjectType = Image\nNDims = 3\nDimSize = 6 5 4\nElementType = MET_SHORT\n"
           b"ElementSpacing = 1 1 3\nElementByteOrderMSB = False\nAnatomicalOrientation = RAI\n"
           b"CompressedData = True\nElementDataFile = LOCAL\n")
    p = tmp_path / "t.mha"
    p.write_bytes(hdr + zlib.compress(a.tobytes()))
    v = formats.load_nondicom(str(p))[0]["volume"]
    assert np.array_equal(v.disp, a)
    assert v.spacing == (3.0, 1.0, 1.0)


def test_images(tmp_path):
    from PIL import Image
    Image.fromarray((np.random.rand(20, 30) * 255).astype("uint8")).save(tmp_path / "g.png")
    Image.fromarray((np.random.rand(20, 30, 3) * 255).astype("uint8")).save(tmp_path / "c.jpg")
    g = formats.load_nondicom(str(tmp_path / "g.png"))[0]["frames"][0]
    c = formats.load_nondicom(str(tmp_path / "c.jpg"))[0]["frames"][0]
    assert g[0].shape == (20, 30) and g[1] is False
    assert c[0].shape == (20, 30, 3) and c[1] is True
