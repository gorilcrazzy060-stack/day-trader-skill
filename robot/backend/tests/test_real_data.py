"""Uygulamada yalnız gerçek veri: örnek kayıt eklenmez, eskisi silinir, fiyat alınamazsa uydurulmaz."""
import os

os.environ.setdefault("DATA_MODE", "simulated")

import time

import pytest

from app.core import runtime
from app.services import market_feed as feed
from app.storage.docstore import MemoryDocStore, SqliteDocStore
from app.storage.sources import BaseSources, purge_demo


def _stores(tmp_path):
    out = [MemoryDocStore(), SqliteDocStore(str(tmp_path / "a.db"))]
    try:
        import sqlalchemy as sa
        from app.storage.docstore import SqlDocStore
        out.append(SqlDocStore(sa.create_engine(f"sqlite:///{tmp_path / 'b.db'}")))
    except ImportError:
        pass
    return out


def test_old_sample_rows_are_ignored_then_deleted(tmp_path):
    for st in _stores(tmp_path):
        st.put("meta", "demo_seeded", {"at": 1})
        st.put("demo_news", "dn1", {"title": "x", "symbols": ["AAPL"], "age_hours": 1})
        st.put("demo_forecast", "df1", {"symbol": "AAPL"})
        st.put("fundamental", "AAPL", {"symbol": "AAPL", "pe": 9, "demo": True})
        st.put("fundamental", "MSFT", {"symbol": "MSFT", "pe": 30})
        st.put("paper", "1", {"keep": 1})
        s = BaseSources(st)
        assert s.recent_news() == [] and s.news_articles(["AAPL"], 0) == [] and s.analyst_forecasts("AAPL") == [] and s.analyst_stats() == {}
        assert s.fundamentals("AAPL") is None and s.fundamentals("MSFT")["pe"] == 30
        assert purge_demo(st) == 3 and purge_demo(st) == 0
        assert not st.list("demo_news") and not st.list("demo_forecast") and st.get("fundamental", "AAPL") is None
        assert st.get("fundamental", "MSFT") and st.get("paper", "1") == {"keep": 1}


def test_no_invented_prices_when_feed_is_down(monkeypatch):
    from app.services import agent_desk, daytrader
    monkeypatch.setattr(runtime.CFG, "data_mode", "auto")
    monkeypatch.setattr(feed, "_live_frame", lambda *a: (_ for _ in ()).throw(OSError("kapalı")))
    for d in (feed._CACHE, feed._LIVE_LAST, feed._FAIL_UNTIL):
        monkeypatch.setattr(feed, "_CACHE" if d is feed._CACHE else "_LIVE_LAST" if d is feed._LIVE_LAST else "_FAIL_UNTIL", {})
    with pytest.raises(feed.FeedError):
        agent_desk.run("crypto", "BTC/USDT")
    with pytest.raises(daytrader.DTError):
        daytrader.full_run("crypto", "BTC/USDT")
