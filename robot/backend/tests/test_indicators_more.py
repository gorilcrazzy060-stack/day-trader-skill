import os
os.environ.setdefault("DATA_MODE", "simulated")
import numpy as np
from app.analysis.indicators_ext import compute_catalog


class F:
    def __init__(self, n=400, vol=True):
        r = np.random.default_rng(3)
        c = 100 + np.cumsum(r.normal(0, 1, n)); self.c = c; self.o = c + r.normal(0, .3, n)
        self.h = np.maximum(self.o, c) + abs(r.normal(0, .5, n)); self.l = np.minimum(self.o, c) - abs(r.normal(0, .5, n))
        self.v = r.uniform(100, 1000, n) if vol else np.zeros(n); self.t = np.arange(n)


def test_catalog_has_many_indicators_and_valid_signals():
    cat = compute_catalog(F())
    ids = {i["id"] for i in cat["items"]}
    assert len(cat["items"]) >= 90
    for k in ("dema21", "kama", "adx2", "vortex", "chandelier", "tsi", "connors", "kst", "bbpb", "klinger", "cvd"):
        assert k in ids, k
    assert all(i["signal"] in (-1, 0, 1) and np.isfinite(i["value"]) for i in cat["items"])


def test_no_volume_still_works():
    cat = compute_catalog(F(vol=False))
    assert cat["ok"] and not any(i["group"] == "volume" and i["id"] in ("klinger", "cvd") for i in cat["items"])
