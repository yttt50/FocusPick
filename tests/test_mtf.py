"""Compare a known continuous Gaussian response against the image-domain estimate."""

from itertools import product

import numpy as np
import pytest

from focuspick.detail import InvalidRegion
from focuspick.mtf import slanted_edge

from .charts import edge, ideal50

SIGMAS = (0.4, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0)


def test_mtf50_gaussian_reference():
    errors = []
    for a, flip, horizontal, noise in product((-7, 3, 5), (False, True), (False, True), (0.0, 1.0)):
        previous = 1.0
        for s in SIGMAS:
            chart = edge(s, a, flip, horizontal, noise=noise)
            r = slanted_edge(chart)
            assert 0 < r.value < previous
            assert abs(r.angle - abs(a)) < 0.05
            assert r.curve[0] == 1.0 and len(r.curve) == 201
            previous = r.value
            errors.append(abs(100 * (r.value / ideal50(s) - 1)))
    median, p95, worst = np.percentile(errors, [50, 95, 100])
    print(
        f"Gaussian slanted edges n={len(errors)}. Absolute relative errors: "
        f"median {median:.3f}%, P95 {p95:.3f}%, max {worst:.3f}%"
    )
    assert len(errors) == 192 and median < 1.0 and p95 < 3.0 and worst < 4.5


@pytest.mark.parametrize(
    "chart",
    [
        np.full((100, 140, 3), 100, dtype=np.uint8),
        edge(1.0, angle=0),
        edge(1.0, angle=24),
        edge(1.0, wh=(47, 96)),
        np.tile(edge(1.0), (1, 2, 1)),
        np.random.default_rng(237).integers(0, 256, (100, 140, 3), dtype=np.uint8),
    ],
    ids=["flat", "no_tilt", "steep", "small", "multiple", "random"],
)
def test_invalid_edges(chart):
    with pytest.raises(InvalidRegion):
        slanted_edge(chart)
