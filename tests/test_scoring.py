from dataclasses import replace
from unittest.mock import patch

import cv2 as cv
import numpy as np
import pytest
from PIL import Image

from focuspick.align import Box, RegionMatcher
from focuspick.analysis import Canceled, Request, analyze
from focuspick.detail import InvalidRegion, detail
from focuspick.photos import DEMO, DEMO_RECT, PhotoCache, PhotoError, decode, stamp

from .charts import edge


def demo_request(rect=DEMO_RECT, ref=0, **options):
    return Request(DEMO, DEMO[ref], (0, 0), Box(*rect), (1280, 1024), **options)


@pytest.fixture(scope="module")
def cache():
    return PhotoCache()


@pytest.mark.parametrize("ref", range(6))
def test_winner_follows_local_focus(cache, ref):
    a = analyze(demo_request(ref=ref), cache)
    b = analyze(demo_request((730, 245, 170, 150), ref=ref), cache, previous=a)
    assert len(a.valid) == len(b.valid) == 6
    assert a.best.key == DEMO[3] and b.best.key == DEMO[1]
    assert a.best.relative == pytest.approx(100)
    assert a.gap > 3 and b.gap > 3


def test_out_of_region_data_never_enters_score(cache):
    frame = cache.load(DEMO[0])
    box = Box(*DEMO_RECT)
    image = cache.load(DEMO[3]).rgb.copy()
    box.crop(image)[:] = box.crop(frame.rgb)
    assert detail(box.crop(image)) == detail(box.crop(frame.rgb))
    # The full image remains independent of the original.
    assert detail(image) != detail(frame.rgb)


def test_random_grain_is_not_texture():
    image = np.random.default_rng(42).integers(0, 256, (1024, 1280, 3), dtype=np.uint8)
    with pytest.raises(InvalidRegion):
        detail(image)


@pytest.mark.parametrize("size", [(16, 16), (41, 34), (1024, 870)])
def test_empty_texture_is_not_a_winner(size):
    with pytest.raises(InvalidRegion):
        detail(np.full((*size, 3), 127, dtype=np.uint8))


def test_noise_exposure_and_motion(cache):
    src = Box(*DEMO_RECT).crop(cache.load(DEMO[3]).rgb)
    a = detail(src).value
    blurred = cv.GaussianBlur(src, (0, 0), 1.35)
    grain = np.random.default_rng(12).normal(0, 12, (*src.shape[:2], 1))
    noisy = np.clip(blurred + grain, 0, 255).astype("uint8")
    dark = np.rint(src * 0.68 + 11).astype("uint8")
    assert a > detail(blurred).value
    assert a > detail(noisy).value
    assert detail(dark).value > detail(blurred).value
    assert a > detail(cv.blur(src, (5, 1))).value


@pytest.mark.parametrize("gain", [0.55, 0.75, 0.85])
def test_near_focus_with_brightness_change(cache, gain):
    pixels = Box(*DEMO_RECT).crop(cache.load(DEMO[3]).rgb)
    dimmer = np.rint(pixels * gain).astype("uint8")
    soft = np.rint(cv.GaussianBlur(pixels.astype("float32"), (0, 0), 0.4)).astype("uint8")
    measured = detail(dimmer).value
    assert measured == pytest.approx(detail(pixels).value, rel=0.01)
    assert measured > detail(soft).value


@pytest.mark.parametrize("gain, warn", [(0.65, True), (0.85, False)])
def test_compare_exposure(tmp_path, cache, gain, warn):
    pixels = cache.load(DEMO[3]).rgb.astype("float32")
    names = (str(tmp_path / "soft.png"), str(tmp_path / "sharp.png"))
    Image.fromarray(np.rint(cv.GaussianBlur(pixels, (0, 0), 0.4)).astype("uint8")).save(names[0])
    Image.fromarray(np.rint(pixels * gain).astype("uint8")).save(names[1])
    for ref in names:
        req = replace(demo_request(), keys=names, reference=ref, version=stamp(ref))
        result = analyze(req, cache)
        assert result.best.key == names[1]
        assert result.brightness_differs is warn


@pytest.mark.parametrize("delta", [(-39, 42), (58, -41), (82, 11), (-8, 0), (0, 0)])
def test_registration(cache, delta):
    src = cache.load(DEMO[3]).rgb
    box = Box(*DEMO_RECT)
    dx, dy = delta
    dest = cv.warpAffine(src, np.float32([[1, 0, dx], [0, 1, dy]]), src.shape[1::-1])
    match = RegionMatcher(src, box).match(cv.GaussianBlur(dest, (0, 0), 1.3), box)
    assert not match.failure
    assert abs(match.dx - dx) <= 1 and abs(match.dy - dy) <= 1
    fail = RegionMatcher(src, box).match(np.zeros_like(src), box)
    assert fail.failure


def test_fixed_position_and_manual_adjustment_reuse(cache):
    request = demo_request()
    a = analyze(request, cache)
    box = a.by_key[DEMO[2]].box.shift(12, 5)
    updated = replace(request, manual={DEMO[2]: box})
    with patch.object(cache, "load", wraps=cache.load) as load:
        b = analyze(updated, cache, previous=a)
        load.assert_called_once_with(DEMO[2])
    assert b.by_key[DEMO[2]].box == box
    assert b.by_key[DEMO[2]].notes == "手动定位"
    assert a.by_key[DEMO[2]].box != box
    # Removing a file reranks without decoding. Do not mutate the original ranking.
    with patch.object(cache, "load", wraps=cache.load) as load:
        c = analyze(replace(updated, keys=DEMO[:3]), cache, previous=b)
        load.assert_not_called()
    assert c.best.key != b.best.key and b.best.key == DEMO[3]
    assert c.best.rank == 1 and b.by_key[c.best.key].rank != 1
    d = analyze(replace(request, align=False), cache, previous=c)
    assert all(r.box == request.area for r in d.valid)


def test_reuse_rechecks_file_stamps(tmp_path, cache):
    path = tmp_path / "photo.png"
    Image.fromarray(cache.load(DEMO[0]).rgb).save(path)
    req = replace(demo_request(), keys=(DEMO[0], str(path)))
    first = analyze(req, cache)
    assert first.close and first.gap == pytest.approx(0.0)
    Image.fromarray(cache.load(DEMO[3]).rgb).save(path)
    new = analyze(req, cache, previous=first)
    assert new.best.key == str(path) and not new.close
    assert new.best.version == stamp(path)
    different = replace(req, reference=str(path), version=first.by_key[str(path)].version)
    with pytest.raises(PhotoError):
        analyze(different, cache)


def test_bad_rows_and_ties(tmp_path, cache):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"unreadable")
    wrong = tmp_path / "wide.jpg"
    Image.new("RGB", (320, 120)).save(wrong)
    req = replace(demo_request(), keys=(DEMO[0], str(bad), str(wrong)))
    res = analyze(req, cache)
    assert not res.best and res.skipped == 2 and len(res.valid) == 1
    assert res.by_key[str(wrong)].error == "照片宽高比不同"
    assert res.by_key[str(bad)].error
    req = replace(req, keys=req.keys + (DEMO[3],))
    res = analyze(req, cache)
    assert res.best.key == DEMO[3] and res.skipped == 2


def test_matching_resolution(tmp_path, cache):
    p = tmp_path / "tiny.png"
    Image.fromarray(cv.resize(decode(DEMO[0]), (640, 512))).save(p)
    req = replace(demo_request(align=False), keys=(DEMO[0], str(p)))
    r = analyze(req, cache)
    assert "分辨率" in r.by_key[str(p)].notes
    assert r.by_key[str(p)].box == req.area.scale((1280, 1024), (640, 512))
    r = analyze(replace(req, mtf=True), cache)
    assert "相同分辨率" in r.by_key[str(p)].error


def test_chart_ranking(tmp_path, cache):
    keys = tuple(str(tmp_path / f"frame{i}.png") for i in range(4))
    for key, sigma in zip(keys, (2.0, 0.8, 1.4, 1.2)):
        Image.fromarray(edge(sigma)).save(key)
    req = Request(keys, keys[0], stamp(keys[0]), Box(0, 0, 184, 240), (184, 240), False, True)
    r = analyze(req, cache)
    assert [keys.index(k.key) for k in r.valid] == [1, 3, 2, 0]


def test_cancellation(cache):
    done = []

    def check():
        if len(done) >= 2:
            raise Canceled()

    with pytest.raises(Canceled):
        analyze(demo_request(), cache, lambda n, total, row: done.append(n), check)
    assert done == [1, 2]
