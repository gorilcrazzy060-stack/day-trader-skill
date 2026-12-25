import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import commentary as cm
from app.services.terminal import get_terminal


def _boom(*a, **k):
    raise RuntimeError("offline")


def test_offline_degrades_and_emits_system_comment(monkeypatch):
    monkeypatch.setattr(cm, "fetch_stocktwits", _boom)
    monkeypatch.setattr(cm, "fetch_reddit", _boom)
    monkeypatch.setattr(cm, "fetch_analysts", _boom)
    c = cm.Commentary(get_terminal())
    c.refresh()
    assert c.sources and not any(v.get("ok") for k, v in c.sources.items() if k != "Türkçe çeviri")
    for _ in range(3):
        c.emit_one()
    snap = c.snapshot(10)
    assert set(snap) >= {"items", "sources", "every_s", "note"}
    assert snap["every_s"] == 60
    for it in snap["items"]:
        assert it["kind"] in ("investor", "expert", "system")
        assert it["text"] and it["id"]


def test_real_posts_emitted_without_duplicates(monkeypatch):
    posts = [{"id": f"p{i}", "kind": "investor", "author": "a", "source": "StockTwits", "symbol": "AAPL",
              "text": f"post {i}", "sentiment": "yükseliş", "ts": 1000 + i, "link": ""} for i in range(3)]
    monkeypatch.setattr(cm, "fetch_stocktwits", lambda: (posts, {"bull": 2, "bear": 1}))
    monkeypatch.setattr(cm, "fetch_reddit", lambda: [])
    monkeypatch.setattr(cm, "fetch_analysts", lambda: [])
    monkeypatch.setattr(cm, "to_turkish", lambda s: s)
    c = cm.Commentary(get_terminal())
    c.refresh()
    for _ in range(6):
        c.emit_one()
    ids = [i["id"] for i in c.snapshot(50)["items"]]
    assert len(ids) == len(set(ids))
    assert any(i.startswith("p") for i in ids)


def test_untranslatable_posts_are_dropped(monkeypatch):
    posts = [{"id": "e1", "kind": "investor", "author": "a", "source": "StockTwits", "symbol": "AAPL", "text": "going up", "sentiment": "nötr", "ts": 1, "link": ""}]
    monkeypatch.setattr(cm, "fetch_stocktwits", lambda: (posts, {}))
    monkeypatch.setattr(cm, "fetch_reddit", lambda: [])
    monkeypatch.setattr(cm, "fetch_analysts", lambda: [])
    monkeypatch.setattr(cm, "to_turkish", lambda s: None)
    c = cm.Commentary(get_terminal())
    c.refresh()
    assert c.pool == []          # İngilizce yorum gösterilmez
    assert c.sources["Türkçe çeviri"]["ok"] is False
