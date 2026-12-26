import importlib.util
import math
import pathlib
import struct
import sys
import wave

import numpy as np
import pytest

from app.services import dj_produce as dp
from app.services import dj_studio as dj

TOOLS = pathlib.Path(__file__).resolve().parents[1] / "tools"


def _load_live():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location("dj_live", TOOLS / "dj_live.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


live = _load_live()


def _write_wav(path, mono: np.ndarray, sr: int) -> pathlib.Path:
    pcm = np.clip(mono, -1, 1)
    data = (pcm * 32767).astype("<i2")
    stereo = np.repeat(data[:, None], 2, axis=1).tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(stereo)
    return path


def test_pick_short_lands_on_the_drop(tmp_path):
    T = dj.compose("house", "enerjik", seed=7)
    sr = 22050
    bs = dp.bar_sec(T)
    secs = dp.sections_timed(T)
    drop = next(s for s in secs if s["kind"] == "drop")
    n = int(T["total_bars"] * bs * sr)
    t = np.arange(n) / sr
    mono = np.full(n, 0.03, dtype=np.float32)  # sakin giriş
    in_drop = (t >= drop["start"]) & (t < drop["start"] + drop["bars"] * bs)
    mono[in_drop] = (0.6 * np.sin(2 * math.pi * 110 * t[in_drop])).astype(np.float32)  # drop çok daha güçlü
    wav = _write_wav(tmp_path / "t.wav", mono, sr)

    win = live.pick_short(wav, T, 16)

    assert win["drop_inside"] is True
    assert win["start"] <= drop["start"] + bs  # pencere drop'a yetişiyor
    assert win["start"] + win["length"] >= drop["start"] + bs
    assert win["start"] / bs == pytest.approx(round(win["start"] / bs), abs=1e-2)  # bar sınırında başlar
    assert 0 <= win["score"] <= 1


def test_pick_short_window_stays_inside_track(tmp_path):
    T = dj.compose("techno", "karanlik", seed=3)
    sr = 22050
    n = int(T["total_bars"] * dp.bar_sec(T) * sr)
    mono = np.random.default_rng(1).uniform(-0.2, 0.2, n).astype(np.float32)
    wav = _write_wav(tmp_path / "t.wav", mono, sr)
    win = live.pick_short(wav, T, 45)
    assert win["start"] >= 0
    assert win["start"] + win["length"] <= T["total_bars"] * dp.bar_sec(T) + 0.05


def test_qc_accepts_normal_level(tmp_path):
    T = dj.compose("house", "enerjik", seed=11)
    sr = 22050
    n = int(T["duration"] * sr)
    t = np.arange(n) / sr
    mono = (0.3 * np.sin(2 * math.pi * 220 * t)).astype(np.float32)  # ~ -12 dBFS RMS
    q = live.qc_wav(_write_wav(tmp_path / "ok.wav", mono, sr), T)
    assert q["ok"] is True, q
    assert q["problems"] == []


def test_qc_rejects_clipping(tmp_path):
    T = dj.compose("house", "enerjik", seed=11)
    sr = 22050
    n = int(T["duration"] * sr)
    mono = np.ones(n, dtype=np.float32)  # tamamen kırpılmış
    q = live.qc_wav(_write_wav(tmp_path / "bad.wav", mono, sr), T)
    assert q["ok"] is False
    assert any("kırpılma" in p for p in q["problems"])


def test_qc_rejects_too_short(tmp_path):
    T = dj.compose("house", "enerjik", seed=11)
    sr = 22050
    mono = (0.3 * np.sin(np.arange(sr * 5) / sr * 6.28 * 220)).astype(np.float32)
    q = live.qc_wav(_write_wav(tmp_path / "short.wav", mono, sr), T)
    assert q["ok"] is False
    assert any("kısa" in p for p in q["problems"])


def test_youtube_upload_is_off_by_default(monkeypatch):
    monkeypatch.delenv("DJ_YT_UPLOAD", raising=False)
    assert live.yt_enabled() is False
    monkeypatch.setenv("DJ_YT_UPLOAD", "1")
    assert live.yt_enabled() is True


def test_compose_next_rotates_genres(tmp_path):
    feed = live.Feed(tmp_path / "canli")
    counts = {g: 0 for g in dj.GENRES}
    moods = list(dj.MOODS)
    seen = []
    for i in range(len(dj.GENRES)):
        p = live.compose_next(i, 100, counts, moods, feed, tmp_path / "canli")
        seen.append(p["T"]["genre"])
    assert sorted(seen) == sorted(dj.GENRES)  # her tür bir kez, en az üretilen önce
    assert (tmp_path / "canli" / "olaylar.jsonl").exists()
    assert "DJ Canlı Hat" in (tmp_path / "canli" / "index.html").read_text(encoding="utf-8")


def test_youtube_resumable_upload_protocol(tmp_path, monkeypatch):
    """Yerel sahte sunucuyla resumable yükleme akışını doğrular (gerçek YouTube'a gitmez)."""
    import http.server
    import json as _json
    import threading

    received = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received["meta"] = _json.loads(body)
            received["auth"] = self.headers.get("Authorization")
            received["size"] = self.headers.get("X-Upload-Content-Length")
            self.send_response(200)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/session/1")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_PUT(self):
            received["bytes"] = len(self.rfile.read(int(self.headers["Content-Length"])))
            out = _json.dumps({"id": "abc123"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(live, "YT_UPLOAD_URL", f"http://127.0.0.1:{srv.server_port}/upload")
        monkeypatch.setenv("YOUTUBE_ACCESS_TOKEN", "test-token")
        f = tmp_path / "short.mp4"
        f.write_bytes(b"\x00" * 1234)
        vid = live.yt_upload(f, "Başlık #shorts", "açıklama", ["DJ"], "private")
    finally:
        srv.shutdown()
    assert vid == "abc123"
    assert received["auth"] == "Bearer test-token"
    assert received["size"] == "1234"
    assert received["bytes"] == 1234
    assert received["meta"]["status"]["privacyStatus"] == "private"
    assert received["meta"]["snippet"]["title"] == "Başlık #shorts"


def test_image_bg_makes_exact_size_for_both_formats(tmp_path):
    from PIL import Image

    src = tmp_path / "foto.jpg"
    Image.new("RGB", (1250, 1730), (120, 90, 60)).save(src)
    yt = live.image_bg(src, tmp_path / "yt.png", 1920, 1080, "Test Parça Adı", "House · 126 BPM")
    sh = live.image_bg(src, tmp_path / "sh.png", 1080, 1920, "Test Parça Adı", "House · 126 BPM")
    assert Image.open(yt).size == (1920, 1080)
    assert Image.open(sh).size == (1080, 1920)


def test_list_images_accepts_folder_and_files(tmp_path):
    from PIL import Image

    for name in ("b.jpg", "a.png", "not.txt"):
        if name.endswith(".txt"):
            (tmp_path / name).write_text("x")
        else:
            Image.new("RGB", (4, 4)).save(tmp_path / name)
    imgs = live.list_images(str(tmp_path))
    assert [q.name for q in imgs] == ["a.png", "b.jpg"]
    assert live.list_images("") == []
    with pytest.raises(SystemExit):
        live.list_images(str(tmp_path / "yok.jpg"))


def test_same_genre_different_seeds_sound_different():
    import json as _json

    ts = [dj.compose("house", "enerjik", seed=s) for s in range(100, 120)]
    assert len({_json.dumps(t["progression"], sort_keys=True) for t in ts}) >= 15
    assert len({t["timbre"]["kick"]["f0"] for t in ts}) >= 8
    assert len({t["style"]["name"] for t in ts}) >= 8


def test_choose_style_grows_and_saves_catalog(tmp_path):
    from app.services import dj_styles

    feed = live.Feed(tmp_path / "canli")
    catalog: list[dict] = []
    path = tmp_path / "canli" / "tarzlar.json"
    for i in range(4):
        live.choose_style(i, 100, "house", "House", catalog, feed, path, "001-house-100")
    assert len(catalog) >= 2
    saved = dj_styles.load_catalog(path)
    assert [x["id"] for x in saved] == [x["id"] for x in catalog]
    assert all(x["genre"] == "house" for x in saved)
