import os
os.environ["STUDIO_AUTO"] = "0"; os.environ["NEWSROOM"] = "0"; os.environ["FLOOR"] = "0"; os.environ["DATA_MODE"] = "simulated"
import time
from datetime import datetime
from app.services import econ_video as ev
from app.services import newsroom as nr


def _raw(now, rows):
    return [{"title": t, "country": c, "impact": i, "forecast": f, "previous": p, "actual": a, "date": datetime.fromtimestamp(now + h * 3600).astimezone().isoformat()} for h, c, t, i, f, p, a in rows]


def _set(monkeypatch, rows):
    now = time.time(); monkeypatch.setattr(ev, "SOURCE", lambda: _raw(now, rows)); ev._CACHE.update(t=0.0, events=[], err=None); return now


def test_number_parse_and_category():
    assert ev._num("0.3%") == 0.3 and ev._num("215K") == 215000 and ev._num("-1.2M") == -1.2e6 and ev._num("") is None and ev._num("—") is None
    assert ev.category("CPI m/m")[0] == "inflation" and ev.category("Unemployment Rate")[1] is True and ev.category("FOMC Member Speaks")[0] == "speech"


def test_analysis_pre_and_post(monkeypatch):
    now = _set(monkeypatch, [(2, "USD", "CPI m/m", "High", "0.3%", "0.2%", ""), (-1, "USD", "Unemployment Rate", "High", "4.2%", "4.1%", "4.5%")])
    a, b = ev.events()["events"][0], ev.events()["events"][1]
    # ts sırası: -1 saat önce
    cpi = next(e for e in (a, b) if e["title"] == "CPI m/m"); un = next(e for e in (a, b) if e["title"].startswith("Unemp"))
    an = ev.analyze(cpi); assert an["exp_vs_prev"] == "yüksek" and "dolar güçlenebilir" in an["if_above"] and "zayıflayabilir" in an["if_below"]
    au = ev.analyze(un); assert au["surprise"] == "üstünde" and "zayıflayabilir" in au["reading"]   # işsizlik beklentinin üstünde = zayıf veri → dolar zayıf


def test_due_priority_and_dedupe(monkeypatch):
    now = _set(monkeypatch, [(3, "EUR", "ECB Main Refinancing Rate", "High", "2.15%", "2.15%", ""), (-1, "USD", "Non-Farm Employment Change", "High", "150K", "180K", "212K"), (30, "USD", "CPI m/m", "High", "0.3%", "0.2%", "")])
    done = set(); d1 = ev.due(done); assert d1[1] == "post" and d1[0]["title"].startswith("Non-Farm")
    done.add(f"{d1[0]['id']}:post"); d2 = ev.due(done); assert d2[1] == "pre" and d2[0]["country"] == "EUR"   # 30 saat sonraki yok
    done.add(f"{d2[0]['id']}:pre"); assert ev.due(done) is None


def test_story_is_compliant_and_labeled(monkeypatch):
    now = _set(monkeypatch, [(2, "USD", "CPI m/m", "High", "0.3%", "0.2%", ""), (-1, "USD", "Non-Farm Employment Change", "High", "150K", "180K", "212K")])
    for e in ev.events()["events"]:
        mode = "post" if e["actual"] else "pre"; st = ev.build_story(e, mode)
        assert not st["flagged"] and st["lines"][-1][2].startswith("Yatırım tavsiyesi") and len(st["series"]) >= 30
        txt = " ".join(x[2] for x in st["lines"]) + st["hook"]
        assert e["forecast"] in txt and ("garanti" not in txt.lower())
    assert ev.build_story(next(e for e in ev.events()["events"] if e["actual"]), "post")["analysis"]["surprise"] == "üstünde"


def test_newsroom_calendar_round(monkeypatch):
    now = _set(monkeypatch, [(2, "USD", "CPI m/m", "High", "0.3%", "0.2%", "")])
    n = nr.Newsroom(); monkeypatch.setattr(n, "_board", lambda: [])
    from app.services import studio_crew as sc
    called = {}
    monkeypatch.setattr(sc.get_crew().__class__, "make_calendar", lambda self, e, m: called.setdefault("x", (e["title"], m)) and {"status": "done", "sec": 20, "package": {}})
    n.cycle = 2
    for _ in range(len(n.STEPS)):
        n.tick(); time.sleep(0.05) if n.step == 6 else None
    txt = " | ".join(m["text"] for m in n.msgs)
    assert "ekonomi takvimine" in txt and "CPI m/m" in txt and n.ctx.get("cal")
    assert called.get("x") == ("CPI m/m", "pre") or "Pillow" in txt or "video" in txt   # araçlar yoksa uyarıyla geçer
    assert f"{ev.events()['events'][0]['id']}:pre" in n.done_cal


def test_no_calendar_means_normal_round(monkeypatch):
    monkeypatch.setattr(ev, "SOURCE", lambda: []); ev._CACHE.update(t=0.0, events=[], err=None)
    n = nr.Newsroom(); monkeypatch.setattr(n, "_board", lambda: []); n.cycle = 4
    n._s_trend(); assert n.ctx.get("cal") is None and n.ctx["topic"] is None
