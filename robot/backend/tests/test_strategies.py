import numpy as np
from types import SimpleNamespace as S
from app.analysis import strategies as st


class F(S):
    def __len__(self):
        return len(self.c)


def mk(n=900, drift=0.0004, seed=3):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, 0.012, n)))
    o = np.concatenate([[100], c[:-1]])
    return F(o=o, h=np.maximum(o, c) * 1.003, l=np.minimum(o, c) * 0.997, c=c, v=np.ones(n))


def test_all_strategies_run_and_rank():
    r = st.evaluate(mk(), 365)
    assert len(r["strategies"]) == len(st.STRATEGIES)
    sh = [x["test"]["sharpe"] for x in r["strategies"]]
    assert sh == sorted(sh, reverse=True)


def test_no_lookahead_future_change_does_not_alter_past_positions():
    f = mk(); g = mk()
    g.c = g.c.copy(); g.c[-50:] *= 1.5; g.h = np.maximum(g.h, g.c); g.o = g.o.copy()
    for sid, (_, _, fn, grid, _) in st.STRATEGIES.items():
        p = next(iter(st._grid(grid)))
        a, b = fn(f, **p), fn(g, **p)
        assert np.array_equal(a[:-51], b[:-51]), sid


def test_costs_reduce_returns():
    f = mk(); pos = st.s_sma_cross(f, 10, 50)
    assert st._returns(f, pos, 0.01).sum() < st._returns(f, pos, 0.0).sum()


def test_too_short_raises():
    import pytest
    with pytest.raises(ValueError):
        st.evaluate(mk(200), 365)
