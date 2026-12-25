import os
os.environ["STUDIO_AUTO"] = "0"
import shutil
import pytest
from app.services import studio_crew as sc
from app.services import video_render as vr

SAYS = {a: f"{a} konuşuyor." for a in ["spotter", "prior", "edge", "kelly", "closer", "taker"]}
SER = [100 + i * 0.4 + (i % 4) for i in range(60)]


def _m(kind="open", pnl=12.5):
    f = {"entry": 110.0, "stop": 106.0, "target": 118.0, "risk_amt": 100.0, "price": 110.0}
    if kind == "close":
        f.update(exit=114.0, pnl=pnl, r=pnl / 100, reason="Hedefe ulaştı")
    return sc.make_moment(kind, sym="BTC/USDT", market="crypto", side=1, series=SER, says=SAYS, facts=f)


def test_moment_scores_dialogue_and_package_are_honest():
    o, c, cl = _m("open"), _m("close", 12.5), _m("close", -9.0)
    assert o["score"] > c["score"] - 0.1 and cl["score"] >= sc.MIN_SCORE and _m("near")["score"] < sc.MIN_SCORE
    assert len(sc.dialogue(o)) == 6 and "kanıt değildir" in sc.dialogue(c)[3][2]
    assert "Kayıp" in sc.dialogue(cl)[3][2] and "zarar" in sc.hook_line(cl)
    pk = sc.package(o, sc.dialogue(o), [("hook", 0, 2.8, -1), ("line", 2.8, 4, 0), ("end", 20.0, 4, -1)], sc.hook_line(o))
    assert pk["compliance"]["ok"] and sc.FOOTER in pk["description"] and len(pk["title"]) <= 100 and len(pk["chapters"]) == 3
    mt = sc.meeting(cl, "Dürüst sonuç günü", sc.dialogue(cl), pk)
    assert any("Zarar da yayınlanır" in x["text"] for x in mt) and mt[-1]["who"] == "KURUCU BAŞ"


def test_near_dedup_and_best_selection():
    cr = sc.StudioCrew()
    assert cr.add_moment(_m("near")) and cr.add_moment(_m("near")) is None
    assert cr.best() is None
    cr.add_moment(_m("open"))
    assert cr.best()["kind"] == "open"


@pytest.mark.skipif(not (vr.tools_status()["pillow"] and vr.tools_status()["ffmpeg"]), reason="Pillow/ffmpeg yok")
def test_make_clip_and_compile(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "CLIPS", tmp_path / "static" / "clips")
    cr = sc.StudioCrew()
    for k in ("open", "close"):
        m = cr.add_moment(_m(k))
        v = cr.make_clip(m["id"])
        assert v["status"] == "done", v
        assert (tmp_path / "static" / v["file"]).exists() and v["sec"] > 8 and v["package"]["compliance"]["ok"]
    assert cr.moments[m["id"]]["status"] == "video"
    out = cr.compile_day()
    assert (tmp_path / "static" / out["file"]).exists() and out["sec"] > 15
    assert shutil.which("ffprobe")


def test_live_feed_state_and_boot_start():
    cr = sc.StudioCrew()
    vid = {"id": "v1", "sym": "BTC/USDT"}
    cr.stage(vid, "AVCI", "BTC anını seçti", 5)
    cr.stage(vid, "KURGU", "Kareler çiziliyor", 40)
    st = cr.state()
    assert st["now"]["agent"] == "KURGU" and st["now"]["pct"] == 40
    assert st["agents"]["AVCI"]["state"] == "çalışıyor" and st["agents"]["TAKVİM"]["state"] == "bekliyor"
    assert st["events"][0]["agent"] == "KURGU" and len(st["events"]) == 2      # en yeni üstte
    cr._finish(vid)
    st = cr.state()
    assert st["now"] == {} and st["agents"]["AVCI"]["state"] == "bitti"
    shots = cr._shots([("hook", 0.0, 2.5, 0), ("line", 2.5, 4.0, 0), ("end", 6.5, 3.0, 0)], [("narrator", "", "x")], "Kanca", "BTC/USDT", None, {"name": "Ece"}, "SONUÇ")
    assert [s["title"] for s in shots][0] == "Açılış" and shots[-1]["title"] == "Kapanış"


def test_studio_starts_at_boot():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "app" / "services" / "bootstrap.py").read_text(encoding="utf-8")
    assert "studio_crew.get_crew().start()" in src
