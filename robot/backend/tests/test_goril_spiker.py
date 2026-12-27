import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from app.services import agent_desk, goril_spiker as g, market_card as mc, studio_crew, telegram_link as tl
from app.storage.docstore import MemoryDocStore


@pytest.fixture
def st(monkeypatch, tmp_path):
    s = MemoryDocStore()
    monkeypatch.setattr(g, "_store", lambda: s)
    monkeypatch.setattr(g, "_ok", lambda want=True: True)
    monkeypatch.setattr(g, "_open", lambda r: r["market"] != "us_equities")
    monkeypatch.setattr(g, "_account", lambda: {"open": 2, "initial": 100000, "today": -300})
    monkeypatch.setattr(studio_crew, "CLIPS", tmp_path)
    monkeypatch.setattr(tl, "creds", lambda: ("t", "-1"))
    g._S.update(flash=None, ask=0.0, busy=False, last=None)
    return s


def at(h, m=0):
    return datetime(2026, 12, 26, h, m, tzinfo=ZoneInfo("Europe/Istanbul"))


def test_schedule_and_retry(st):
    assert g.due(at(8, 59)) is None and g.due(at(12)) is None
    assert g.due(at(21, 1))[0] == "2026-12-26/21" == g.due(at(22, 50))[0]
    st.put("meta", "goril", {"slot": "2026-12-26/21", "tries": 1, "ts": at(21, 1).timestamp()})
    assert g.due(at(21, 3)) is None and g.due(at(21, 10))
    st.put("meta", "goril", {"slot": "2026-12-26/21", "tries": 2, "ts": at(21, 10).timestamp()})
    assert g.due(at(21, 40)) is None
    st.put("meta", "goril", {"slot": "2026-12-26/21", "tries": 1, "ts": 0, "done": True})
    assert g.due(at(21, 40)) is None


def test_flash_gap_and_stale(st):
    t = at(12).timestamp()
    g._S["flash"] = {"_t": t}
    assert g.due(at(12))[0] == "flash"
    st.put("meta", "goril", {"flash": [t - 600]})
    assert g.due(at(12)) is None
    g._S["flash"] = {"_t": t - 4000}
    st.put("meta", "goril", {})
    assert g.due(at(12)) is None


def test_script_is_from_data_and_honest(st):
    sc = g.bulletin(21)
    text = " ".join(t for t, _ in sc["lines"])
    assert "Hisse" not in sc["scenes"] and len(sc["scenes"]) == 3 and "Goril sinyali" in text and "tavsiye" not in text and "2 açık işlem" in text and "yüzde 0,3 ekside" in text
    for r in sc["scenes"].values():
        assert g._say(r["price"]) in text
        if not r["go"]:
            assert "işlem yok" in text
    assert "SİMÜLASYON" in g.caption(sc)


def test_flash_uses_position_levels(st):
    sc = g.flash({"market": "crypto", "symbol": "BTC/USDT", "side": "short", "entry": 40000.0, "stop": 41000.0, "target": 38000.0})
    t = " ".join(x for x, _ in sc["lines"])
    assert "satış" in t and "40.000" in t and "kâr yüzde 5" in t and "zarar yüzde 2,5" in t and mc.levels(next(iter(sc["scenes"].values())), sc["pos"])["stop"] == 41000


def test_video_is_made_and_sent(st, monkeypatch):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg yok")
    tone = (.3 * np.sin(np.arange(g.SR) / 20)).astype("float32")
    monkeypatch.setattr(g, "speak", lambda lines, w: ([tone] * len(lines), "spiker"))
    sent = []
    monkeypatch.setattr(tl, "call", lambda m, **k: sent.append((m, k)))
    crew = studio_crew.StudioCrew(st)
    monkeypatch.setattr(g, "bulletin", lambda h=None: {**BASE(), "lines": [("Merhaba.", "giris"), ("Bitcoin.", "Kripto")]})
    g._S["ask"] = 1.0
    v = g.tick(crew)
    m, k = sent[0]
    assert v["status"] == "done" and v["sent"] and m == "sendVideo" and k["file"][3][4:8] == b"ftyp" and crew.videos[0]["id"] == v["id"] and not crew.busy and g.view()["last"]["voice"] == "spiker"
    monkeypatch.setattr(tl, "call", lambda m, **k: (_ for _ in ()).throw(tl.TgError("Kanal bulunamadı")))
    g._S["ask"] = 1.0
    assert g.tick(crew)["error"] == "Kanal bulunamadı" and not g.view()["last"]["sent"] and not g.view()["busy"]


def BASE():
    return {"title": "Akşam bülteni", "badge": "BÜLTEN", "scenes": {"Kripto": agent_desk.run("crypto", "BTC/USDT", "1h")}, "account": None, "pos": None}


def test_silent_when_no_voice(monkeypatch, tmp_path):
    import edge_tts
    monkeypatch.setattr(edge_tts, "Communicate", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(g.shutil, "which", lambda x: None)
    monkeypatch.setattr(g.asyncio, "sleep", lambda s: _nop())
    a = g.soundtrack(["Merhaba"], str(tmp_path), 15)
    assert a["kind"] == "sessiz" and a["total"] > 2 and not a["env"].any()


async def _nop():
    return None


def test_weak_server_makes_one_video_at_a_time(monkeypatch):
    """Zayıf sunucuda haber odası ayrı video başlatmaz (ikisi birden belleği doldurup sunucuyu düşürüyordu)."""
    from app.services import goril_spiker as g, newsroom as nr, studio_crew as sc, video_render as vr
    monkeypatch.setattr(nr.runtime, "light", lambda: True)
    monkeypatch.setattr(g, "_ok", lambda want=True: True)
    monkeypatch.setattr(sc, "get_crew", lambda: (_ for _ in ()).throw(AssertionError("video başlatıldı")))
    room = nr.Newsroom.__new__(nr.Newsroom)
    room.ctx, said = {"topic": {"s": "BTC/USDT", "m": "crypto"}, "r": {"side": "LONG"}}, []
    room.say = lambda *a, **k: said.append(a)
    room._s_video()
    assert room.ctx["no_video"] and "goril" in said[0][2]
    seen = []
    monkeypatch.setattr(vr, "_render_clip", lambda *a, **k: seen.append(vr.ONE.locked()) or {})
    monkeypatch.setattr(g, "_render", lambda *a: seen.append(vr.ONE.locked()) or {})
    vr.render_clip("x"), g.render({}, "x", "x")
    assert seen == [True, True] and not vr.ONE.locked()


def test_ready_videos_go_out_retry_and_manual(st, monkeypatch, tmp_path):
    crew, out, bad = studio_crew.StudioCrew(st), [], [2]
    monkeypatch.setattr(studio_crew, "_C", crew); monkeypatch.setattr(studio_crew, "SEND_WAIT", (0, 0, 0)); monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")

    def call(m, **k):
        if bad[0]:
            bad[0] -= 1
            raise tl.TgError("Telegram'a ulaşılamadı")
        out.append((m, k["caption"]))
    monkeypatch.setattr(tl, "call", call); monkeypatch.setattr(tl, "want", lambda: {"video": True})
    (tmp_path / "a.mp4").write_bytes(b"x")
    v = {"id": "v1", "file": "clips/a.mp4", "sym": "BTC", "status": "done", "package": {"title": "Günün anı"}}; crew.videos = [v]

    def wait():
        import threading
        [t.join(5) for t in threading.enumerate() if t.name == "video-send"]
    studio_crew._push_telegram(v); wait()
    assert out == [("sendVideo", "🎬 Günün anı\nGoril sinyali · Sanal hesap")] and v["sent"] and "send_error" not in v
    v2 = {**v, "id": "v2", "sent": False}
    monkeypatch.setattr(tl, "want", lambda: {"video": False}); studio_crew._push_telegram(v2); wait(); assert len(out) == 1      # ayardan kapalı
    studio_crew.send_video(v2); assert len(out) == 2 and v2["sent"]
    (tmp_path / "a.mp4").unlink()
    with pytest.raises(tl.TgError, match="artık sunucuda yok"):
        studio_crew.send_video(v)
    assert crew.state()["videos"][0]["gone"] and "gone" not in v


def test_early_morning_is_not_called_evening(monkeypatch, st):
    assert g.bulletin(7)["title"] == "Sabah bülteni" and g.bulletin(2)["title"] == "Akşam bülteni"
