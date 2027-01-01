import csv
import hashlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageOps

from focuspick.align import Box
from focuspick.analysis import Request, Result, analyze
from focuspick.export import copy_photo, create_new, write_csv
from focuspick.photos import DEMO, DEMO_RECT, PhotoCache, PhotoError, decode, discover, stamp


def test_discover_deduplicate_and_natural_sort(tmp_path):
    nested = tmp_path / "more"
    nested.mkdir()
    all_files = [
        tmp_path / "10.JPG",
        tmp_path / "02.png",
        tmp_path / "1.NEF",
        tmp_path / "notes.txt",
        nested / "3.heic",
    ]
    for path in all_files:
        path.touch()
    items, bad = discover([tmp_path, all_files[0], tmp_path / "10.JPG", all_files[3]])
    assert [Path(k).name for k in items] == ["1.NEF", "02.png", "10.JPG"]
    assert bad == 1


@pytest.mark.parametrize("orientation", range(1, 9))
def test_exif_orientation(tmp_path, orientation):
    path = tmp_path / f"旋转 {orientation}.JPG"
    image = Image.fromarray(
        np.random.default_rng(91).integers(0, 256, (301, 454, 3), dtype=np.uint8)
    )
    ex = Image.Exif()
    ex[274] = orientation
    image.save(path, quality=97, exif=ex)
    with Image.open(path) as im:
        expected = np.asarray(ImageOps.exif_transpose(im))
    assert np.array_equal(decode(str(path)), expected)
    thumb = PhotoCache().thumbnail(str(path))
    assert (thumb.shape[0] > thumb.shape[1]) == (orientation >= 5)


@pytest.mark.parametrize("extension", ["png", "tiff", "jpg", "webp", "bmp", "avif"])
def test_standard_decoders(tmp_path, extension):
    path = tmp_path / ("照片." + extension)
    source = np.empty((70, 120, 3), np.uint8)
    source[:] = (49, 120, 225)
    Image.fromarray(source).save(path)
    arr = decode(str(path))
    assert arr.shape == source.shape and np.max(np.abs(arr.astype(float) - source)) <= 5


@pytest.mark.parametrize("extension", ["png", "tiff"])
def test_uint16_gray(tmp_path, extension):
    path = tmp_path / ("单色." + extension)
    data = np.linspace(0, 65535, 256 * 256).astype("uint16").reshape(256, 256)
    Image.fromarray(data).save(path)
    arr = decode(str(path))
    assert arr.dtype == np.uint8 and arr.shape == (256, 256, 3)
    assert np.array_equal(arr[:, :, 1], data >> 8)


def test_alpha_compositing(tmp_path):
    path = tmp_path / "transparent.png"
    Image.new("RGBA", (40, 56), (11, 23, 110, 0)).save(path)
    assert np.all(decode(str(path)) == 128)


def test_no_source_overwrites_and_safe_csv(tmp_path):
    cache = PhotoCache(megabytes=1)
    keys = tuple(str(tmp_path / n) for n in ["=1+2.png", "+name.png", "@photo.png", "-plan.png"])
    for path, src in zip(keys, [3, 0, 1, 2]):
        Image.fromarray(decode(DEMO[src])).save(path)

    def hashes():
        return [hashlib.sha256(Path(k).read_bytes()).digest() for k in keys]

    before = hashes()
    req = Request(keys, keys[0], stamp(keys[0]), Box(*DEMO_RECT), (1280, 1024))
    report = analyze(req, cache)
    assert not cache.items
    assert report.best.key == keys[0]
    copied = copy_photo(report.best, tmp_path)
    another = copy_photo(report.best, tmp_path)
    assert copied.name == "=1+2 (2).png"
    assert another.name == "=1+2 (3).png"
    assert copied.read_bytes() == another.read_bytes() == Path(keys[0]).read_bytes()
    dest = write_csv(report, tmp_path / "排名")
    alt = write_csv(report, dest)
    assert alt.name == "排名 (2).csv"
    assert dest.read_bytes() == alt.read_bytes()
    with dest.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 5
    assert all(len(row) == len(rows[0]) for row in rows)
    assert all(row[1].startswith("'") and row[16].startswith("'") for row in rows[1:])
    assert rows[1][8:12] == list(map(str, DEMO_RECT))
    assert hashes() == before
    with Path(keys[0]).open("ab") as f:
        f.write(b"changed")
    with pytest.raises(PhotoError):
        copy_photo(report.best, tmp_path)
    with pytest.raises(PhotoError):
        copy_photo(Result(DEMO[2]), tmp_path)


def test_interrupted_output_never_removes_existing_file(tmp_path):
    path = tmp_path / "already.csv"
    path.write_bytes(b"keep this")
    with pytest.raises(RuntimeError):
        with create_new(path) as (output, dest):
            output.write("unfinished")
            raise RuntimeError("intentional")
    assert path.read_bytes() == b"keep this" and not dest.exists()
