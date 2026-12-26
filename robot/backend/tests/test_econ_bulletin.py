import os
os.environ.update(DATA_MODE="simulated", STUDIO_AUTO="0", NEWSROOM="0", FLOOR="0", ECON_DEMO="1", BULLETIN="0")
def test_bulletin(tmp_path):
    from app.services import econ_bulletin as b, econ_video as ev
    ev.DEMO = True; b.DIR = tmp_path
    d = b.make()
    assert d["events"] and d["short_plan"] and d["long"]["themes"]
    assert len(list(tmp_path.glob("*_gunluk-bulten.*"))) >= 3
    assert list(tmp_path.glob("*slayt.html")) and d["crew"]["agents"] and d["crew"]["system"]
    sl = b.to_slides(d); assert sl.count("class='s") >= 6 and "Bülten Ajanları" in sl and "Çalışan Sistem" in sl
    assert "tavsiyesi değildir" in b.to_md(d)
    assert b.load(d["date"])["md"].startswith("# Günlük")


def test_live_trades(tmp_path, monkeypatch):
    from datetime import datetime
    from app.services import econ_bulletin as b, econ_video as ev
    ev.DEMO = True; b.DIR = tmp_path
    noon, make = datetime.now().replace(hour=12, minute=0).timestamp(), ev._demo_events      # gece koşunca örnek olaylar ertesi güne kaymasın
    monkeypatch.setattr(ev, "_demo_events", lambda now: make(noon)); monkeypatch.setitem(ev._CACHE, "t", 0)
    d = b.build()
    assert d["trades"] and all(t["net"] in ("AL", "SAT", "BEKLE") for t in d["trades"])
    assert b._act("Tahvil getirisi", "↑") == "SAT" and b._act("Dolar", "↑") == "AL"
    assert any(a["name"] == "Canlı Bülten Ajanı" for a in d["crew"]["agents"])
    b._diff(None, d); import copy; n = copy.deepcopy(d)
    r = next(x for x in n["events"] if x["impact"] == "High" and not x["actual"]); r["actual"] = "9"; r["surprise"] = "üstünde"
    old = copy.deepcopy(d); n["trades"] = b._trades(n["events"]); b._diff(old, n)
    assert b.live(0)["msgs"] and "açıklandı" in b.live(0)["msgs"][-1]["text"]
    assert "AL/SAT" in b.to_md(d) and "AL / SAT" in b.to_slides(d)
