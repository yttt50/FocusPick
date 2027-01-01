"""Exports are deliberately create-only. No routine here rewrites or moves an input."""

from __future__ import annotations

import csv
import shutil
from contextlib import contextmanager
from pathlib import Path

from .analysis import Ranking, Result
from .photos import DEMO, PhotoError, name, stamp


@contextmanager
def create_new(preferred: Path, binary=False):
    # Retain existing files even if the file picker or another process races this save.
    for i in range(1, 10001):
        p = (
            preferred
            if i == 1
            else preferred.with_name(f"{preferred.stem} ({i}){preferred.suffix}")
        )
        try:
            out = p.open("xb") if binary else p.open("x", encoding="utf-8-sig", newline="")
        except FileExistsError:
            continue
        try:
            with out:
                yield out, p
        except BaseException:
            # Only clean up the incomplete new file we opened exclusively.
            try:
                if p.is_file() and not p.is_symlink():
                    p.unlink()
            except OSError:
                pass
            raise
        return
    raise FileExistsError("存在太多同名文件")


def copy_photo(src: Result, directory: str | Path) -> Path:
    if src.key in DEMO:
        raise PhotoError("示例只用于体验，请导入自己的照片")
    initial = stamp(src.key)
    if src.version and initial != src.version:
        raise PhotoError("原文件已变化，请重新分析")
    path = Path(directory) / name(src.key)
    with open(src.key, "rb") as begin, create_new(path, True) as (out, p):
        shutil.copyfileobj(begin, out, length=1024 * 1024)
        if stamp(src.key) != initial or out.tell() != initial[1]:
            raise PhotoError("复制期间文件发生变化")
    return p


def _cell(value):
    s = str(value)
    return (
        "'" + s
        if s.lstrip().startswith(("=", "-", "+", "@")) or s.startswith(("\t", "\r", "\n"))
        else s
    )


def write_csv(ranking: Ranking, path: str | Path) -> Path:
    req = ranking.request
    path = Path(path)
    if path.suffix.lower() != ".csv":
        path = path.with_name(path.name + ".csv")
    with create_new(path) as (out, dest):
        rows = csv.writer(out)
        rows.writerow(
            [
                "名次",
                "文件名",
                "组内相对分",
                "照片细节值",
                "MTF50 (cy/px)",
                "斜边角度 (°)",
                "照片宽",
                "照片高",
                "选区 X",
                "选区 Y",
                "选区宽",
                "选区高",
                "偏移 X",
                "偏移 Y",
                "匹配相关系数",
                "位置模式",
                "基准照片",
                "备注",
                "文件位置",
            ]
        )
        for r in ranking.results:
            m = r.match
            mode = "手动定位" if r.key in req.manual else ("自动对齐" if req.align else "固定位置")
            rows.writerow(
                [
                    r.rank if r.rank and ranking.best else "",
                    _cell(name(r.key)),
                    round(r.relative, 3) if r.ok and ranking.best else "",
                    round(r.value, 6) if r.ok and not req.mtf else "",
                    round(r.value, 6) if r.ok and req.mtf else "",
                    round(r.reading.angle, 3) if r.ok and req.mtf else "",
                    *(r.size or ("", "")),
                    *(m.box if m else ("",) * 4),
                    m.dx if m else "",
                    m.dy if m else "",
                    round(m.confidence, 5) if m and m.confidence is not None else "",
                    mode,
                    _cell(name(req.reference)),
                    _cell(r.error or r.notes),
                    _cell(r.key if r.key not in DEMO else "模拟示例"),
                ]
            )
    return dest
