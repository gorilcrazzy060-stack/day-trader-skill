#!/usr/bin/env python3
"""v0.12 · DJ Canlı Hat: ajanlar sürekli parça besteler, en iyi kesiti KENDİLERİ seçer,
YouTube (16:9) ve Short (9:16) videoyu üretir, kalite kapısından geçirir, isteğe bağlı yükler.

Her adım bir olay olarak (ajan, mesaj, saat) `uretim/canli/olaylar.jsonl` dosyasına ve
`uretim/canli/index.html` sayfasına yazılır. Sayfa 3 sn'de bir yenilenir: ajanların ne yaptığını
ve neden yaptığını canlı izlersiniz.

Kullanım (backend klasöründen):
  python tools/dj_live.py                          # durdurulana kadar üretir (Ctrl+C)
  python tools/dj_live.py --count 4 --workers 2    # 4 parça üretip biter
  DJ_YT_UPLOAD=1 YOUTUBE_ACCESS_TOKEN=... python tools/dj_live.py   # YouTube'a yükleme (private)

Dürüstlük notları:
  • Ajan kararları kural tabanlıdır (LLM değil). Rakamlar gerçek ses ölçümünden gelir.
  • Sesler sentezlenir: örnek (sample), telifli eser veya dış ses kullanılmaz.
  • Render tarayıcıda (Chromium, OfflineAudioContext) yapılır; hızı CPU'ya bağlıdır.
  • YouTube yükleme yalnız DJ_YT_UPLOAD=1 ve anahtar varsa çalışır. Varsayılan gizlilik "private".
  • TikTok'a otomatik yükleme yok: TikTok Content Posting API onayı gerektirir. Her parça için
    tiktok.txt (açıklama + etiketler) hazırlanır.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import multiprocessing as mp
import os
import pathlib
import sys
import time
import random
import urllib.parse
import urllib.request
import wave

ROOT = pathlib.Path(__file__).resolve().parents[1]  # backend/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402

from app.services import dj_produce as dp  # noqa: E402  (yayın ajanları, başlık, bölüm, etiket)
from app.services import dj_studio as dj  # noqa: E402  (besteci)
from app.services import dj_styles  # noqa: E402  (tarzlar)
import dj_produce as P  # noqa: E402  (tools/dj_produce.py: render işçisi, kapak, ffmpeg kodlayıcı)

CUSTOM_AGENTS = {
    "besteci": ("Besteci", "Parça bestesi"),
    "ses": ("Ses motoru", "Render (tarayıcı)"),
    "video": ("Video motoru", "MP4 kodlama (ffmpeg)"),
    "gorsel": ("Görsel ajanı", "Arka plan seçimi"),
    "tarz": ("Tarz ajanı", "Tarz tasarımı ve seçimi"),
    "sistem": ("Sistem", "Hat yönetimi"),
}
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
YT_TOKEN_URL = "https://oauth2.googleapis.com/token"


def who(key: str) -> tuple[str, str]:
    if key in CUSTOM_AGENTS:
        return CUSTOM_AGENTS[key]
    for k, n, r, _ in dp.YAYIN_AJANLAR:
        if k == key:
            return n, r
    return key, ""


def mmss(sec: float) -> str:
    return dp.mmss(sec)


# ------------------------------------------------------------------ ses okuma, kesit seçimi, kalite kapısı

def read_mono(path: pathlib.Path) -> tuple[np.ndarray, int]:
    """16-bit PCM WAV'ı mono float32 (-1..1) olarak okur."""
    with wave.open(str(path), "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError("16-bit WAV bekleniyor")
    x = np.frombuffer(raw, dtype="<i2").reshape(-1, ch).astype(np.float32) / 32768.0
    return x.mean(axis=1), sr


def pick_short(wav_path: pathlib.Path, T: dict, target_sec: float) -> dict:
    """Kırpıcı ajan: parçayı bar bar tarar, en güçlü `target_sec` pencereyi seçer.

    Skor = 0.7 × (normalize enerji) + 0.3 × (pencere içinde bir drop varsa 1).
    Başlangıç her zaman bir bar sınırında olur, böylece kesit ritmin ortasından kopmaz.
    """
    mono, sr = read_mono(wav_path)
    bs = dp.bar_sec(T)
    total_bars = int(T["total_bars"])
    dur = len(mono) / sr
    nb = max(4, min(total_bars, int(round(target_sec / bs))))
    length = nb * bs
    cs = np.concatenate(([0.0], np.cumsum(mono.astype(np.float64) ** 2)))
    drops = [(s["start"], s["name"]) for s in dp.sections_timed(T) if s["kind"] == "drop"]
    cands = []
    for b in range(0, total_bars - nb + 1):
        s0 = b * bs
        e0 = min(s0 + length, dur)
        if e0 - s0 < 3:
            break
        s, e = int(s0 * sr), int(e0 * sr)
        energy = math.sqrt((cs[e] - cs[s]) / max(1, e - s))
        drop = next(((d, n) for d, n in drops if s0 + bs <= d <= s0 + 0.6 * length), None)
        cands.append((energy, s0, e0, drop))
    if not cands:
        raise ValueError("Kırpılacak pencere yok")
    emax = max(c[0] for c in cands) or 1.0
    best = max(cands, key=lambda c: 0.7 * c[0] / emax + 0.3 * (c[3] is not None))
    energy, s0, e0, drop = best
    drop_name = drop[1] if drop else (drops[0][1] if drops else "giriş")
    return {
        "start": round(s0, 2), "length": round(e0 - s0, 2),
        "score": round(0.7 * energy / emax + 0.3 * (drop is not None), 3),
        "energy_db": round(20 * math.log10(energy + 1e-9), 1),
        "drop_inside": drop is not None, "drop_name": drop_name, "candidates": len(cands),
    }


def qc_wav(path: pathlib.Path, T: dict) -> dict:
    """Kalite kapısı: süre, seviye, kırpılma ve sessizlik ölçülür. Sorun varsa video üretilmez."""
    mono, sr = read_mono(path)
    dur = len(mono) / sr
    fr = int(0.05 * sr)
    k = len(mono) // fr
    frms = np.sqrt((mono[: k * fr].reshape(k, fr) ** 2).mean(axis=1))
    rms_db = 20 * math.log10(math.sqrt(float((mono ** 2).mean())) + 1e-9)
    clip = float((np.abs(mono) >= 0.99).mean())
    silence = float((frms < 1e-3).mean())
    problems = []
    if dur < float(T["duration"]) - 2:
        problems.append("süre beklenenden kısa")
    if clip > 0.001:
        problems.append("kırpılma (clipping)")
    if not -20 <= rms_db <= -5:
        problems.append("ses seviyesi uygunsuz")
    if silence > 0.3:
        problems.append("çok fazla sessizlik")
    return {"duration": round(dur, 2), "rms_db": round(rms_db, 1), "peak": round(float(np.abs(mono).max()), 3),
            "clip_ratio": round(clip, 5), "silence": round(silence, 3), "ok": not problems, "problems": problems}


# ------------------------------------------------------------------ görsel arka plan

def image_bg(img_path: pathlib.Path, out: pathlib.Path, W: int, H: int, title: str, sub: str, anchor: float = 0.25) -> pathlib.Path:
    """Kendi görselinizi arka plan yapar.

    • Oran hedefe yakınsa (ör. dikey foto → 9:16): ortadan kırpar; dikey kırpma noktası anchor ile.
    • Oran çok farklıysa (ör. yatay ya da kare görsel → 9:16): görseli kırpmadan ortalar, arkasına
      aynı görselin bulanık bir kopyasını koyar. Böylece hiçbir kadraj kesilmez.
    Üst ve alt karartılır, başlık ve alt satır üste yazılır. Dalga formu ffmpeg'de alt kısma bindirilir.
    """
    from PIL import Image, ImageDraw, ImageFilter
    src = Image.open(img_path).convert("RGB")
    fit_mode = abs(math.log((src.width / src.height) / (W / H))) > 0.30
    if not fit_mode:
        scale = max(W / src.width, H / src.height)
        im = src.resize((math.ceil(src.width * scale), math.ceil(src.height * scale)), Image.LANCZOS)
        x, y = (im.width - W) // 2, int((im.height - H) * anchor)  # anchor 0 = en üst, 1 = en alt
        canvas = im.crop((x, y, x + W, y + H))
    else:
        bscale = max(W / src.width, H / src.height)
        bg = src.resize((math.ceil(src.width * bscale), math.ceil(src.height * bscale)), Image.LANCZOS)
        bx, by = (bg.width - W) // 2, (bg.height - H) // 2
        canvas = bg.crop((bx, by, bx + W, by + H)).filter(ImageFilter.GaussianBlur(max(20, W // 40)))
        # ön plan: en-boy oranı korunarak sığdırılır; alt kısma dalga formu için yer bırakılır
        box_w, box_h = int(W * 0.92), int(H * (0.42 if H > W else 0.80))
        fg = src.copy()
        fg.thumbnail((box_w, box_h), Image.LANCZOS)
        cy = int(H * (0.42 if H > W else 0.50)) - fg.height // 2
        canvas.paste(fg, ((W - fg.width) // 2, max(0, cy)))
    arr = np.asarray(canvas, dtype=np.float32)
    t = np.linspace(0, 1, H)
    alpha = np.maximum(np.clip(1 - t / 0.25, 0, 1) * 0.75, np.clip((t - 0.55) / 0.45, 0, 1) * 0.85)
    dark = np.array([8, 10, 16], np.float32)
    arr = arr * (1 - alpha[:, None, None]) + dark * alpha[:, None, None]
    im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im, "RGBA")
    f1, f2 = P.font(max(44, W // 16)), P.font(max(30, W // 30))
    y0 = int(H * 0.07)
    for line in P.wrap(d, title, f1, W - 120)[:2]:
        d.text((60, y0), line, font=f1, fill=(255, 255, 255, 255))
        y0 += int(f1.size * 1.15)
    d.text((60, y0 + 10), sub, font=f2, fill=(230, 236, 245, 255))
    im.save(out)
    return out


def list_images(arg: str) -> list[pathlib.Path]:
    """--gorsel: virgülle dosya yolları ya da bir klasör. Sıralı liste döner."""
    if not arg:
        return []
    items = []
    for part in (x.strip() for x in arg.split(",") if x.strip()):
        pth = pathlib.Path(part)
        if pth.is_dir():
            items += sorted(q for q in pth.iterdir() if q.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        elif pth.exists():
            items.append(pth)
        else:
            raise SystemExit(f"Görsel bulunamadı: {pth}")
    return items


# ------------------------------------------------------------------ YouTube yükleme (isteğe bağlı)

def yt_enabled() -> bool:
    return os.environ.get("DJ_YT_UPLOAD") == "1"


def yt_access_token() -> str | None:
    tok = os.environ.get("YOUTUBE_ACCESS_TOKEN")
    if tok:
        return tok
    cid, secret, rt = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and rt):
        return None
    data = urllib.parse.urlencode({"client_id": cid, "client_secret": secret, "refresh_token": rt,
                                   "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(urllib.request.Request(YT_TOKEN_URL, data=data), timeout=30) as r:
        return json.loads(r.read())["access_token"]


def yt_upload(path: pathlib.Path, title: str, description: str, tags: list[str], privacy: str) -> str:
    """YouTube Data API v3 resumable yükleme. Döner: video kimliği.

    Not: Bu yol bu ortamda gerçek bir YouTube hesabına karşı denenmedi. İlk çalıştırmada
    kısa bir test yükleyip (privacy=private) sonucu kontrol edin.
    """
    token = yt_access_token()
    if not token:
        raise RuntimeError("YouTube anahtarı yok (YOUTUBE_ACCESS_TOKEN ya da YT_CLIENT_ID/YT_CLIENT_SECRET/YT_REFRESH_TOKEN)")
    size = path.stat().st_size
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "tags": tags[:15], "categoryId": "10"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    req = urllib.request.Request(YT_UPLOAD_URL, data=json.dumps(meta, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                                          "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    with urllib.request.urlopen(req, timeout=60) as r:
        location = r.headers["Location"]
    req2 = urllib.request.Request(location, data=path.read_bytes(), method="PUT",
                                  headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                                           "Content-Length": str(size)})
    with urllib.request.urlopen(req2, timeout=900) as r:
        return json.loads(r.read())["id"]


# ------------------------------------------------------------------ canlı akış (olay günlüğü + sayfa)

class Feed:
    def __init__(self, out: pathlib.Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.log_path = out / "olaylar.jsonl"
        self.t0 = time.time()
        self.events: list[dict] = []
        self.tracks: dict[str, dict] = {}
        self.queue: list[dict] = []  # yayın kuyruğu: en iyi Short'u seçmek için

    def say(self, key: str, msg: str, track: str | None = None, level: str = "info") -> None:
        name, role = who(key)
        ev = {"clock": time.strftime("%H:%M:%S"), "t": round(time.time() - self.t0, 1), "key": key,
              "agent": name, "role": role, "msg": msg, "track": track, "level": level}
        self.events.append(ev)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        print(f"[{ev['clock']}] {name}: {msg}", flush=True)
        self.write_page()

    def save_manifest(self) -> None:
        (self.out / "manifest.json").write_text(json.dumps(list(self.tracks.values()), ensure_ascii=False, indent=2), encoding="utf-8")

    def write_page(self) -> None:
        esc = html.escape
        cards = []
        for r in sorted(self.tracks.values(), key=lambda x: x["slug"], reverse=True):
            badge = {"hazır": "ok", "reddedildi": "bad", "hata": "bad"}.get(r["status"], "wait")
            links = []
            if r.get("youtube"):
                links.append(f'<a href="{esc(r["youtube"])}">YouTube 16:9</a>')
            if r.get("short"):
                links.append(f'<a href="{esc(r["short"])}">Short 9:16</a>')
            if r.get("pack"):
                links.append(f'<a href="{esc(r["pack"])}">Yayın paketi</a>')
            score = f' · Short skoru {r["score"]}' if r.get("score") is not None else ""
            up = f'<div class="up">▶ Yüklendi: <a href="{esc(r["upload"])}">{esc(r["upload"])}</a></div>' if r.get("upload") else ""
            thumb = f'<img class="th" src="{esc(r["thumb"])}" alt="">' if r.get("thumb") else ""
            style = f' · Tarz: {esc(r["style"])}' if r.get("style") else ""
            cards.append(
                f'<div class="card">{thumb}<div class="top"><b>{esc(r["title"])}</b><span class="b {badge}">{esc(r["status"])}</span></div>'
                f'<div class="meta">{esc(r["genre"])}{style} · {r["bpm"]} BPM · {esc(r["key"])} · {r["duration"]} sn{score}</div>'
                f'<div class="links">{" ".join(links)}</div>{up}</div>')
        feed = []
        for ev in reversed(self.events[-200:]):
            feed.append(
                f'<div class="ev lv-{esc(ev["level"])}"><span class="clk">{ev["clock"]}</span> '
                f'<span class="ag">{esc(ev["agent"])}</span> <span class="rl">{esc(ev["role"])}</span>'
                f'<div class="msg">{esc(ev["msg"])}</div></div>')
        done = sum(1 for r in self.tracks.values() if r["status"] == "hazır")
        uploaded = sum(1 for r in self.tracks.values() if r.get("upload"))
        page = (PAGE.replace("__DONE__", str(done)).replace("__TOTAL__", str(len(self.tracks)))
                .replace("__QUEUED__", str(len(self.queue))).replace("__UPLOADED__", str(uploaded))
                .replace("__CARDS__", "\n".join(cards) or "<p class='muted'>Henüz parça yok.</p>")
                .replace("__FEED__", "\n".join(feed) or "<p class='muted'>Ajanlar hazırlanıyor…</p>"))
        (self.out / "index.html").write_text(page, encoding="utf-8")


PAGE = """<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="3">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DJ Canlı Hat</title>
<style>
:root{--bg:#070a12;--panel:#0e1420;--line:#1d2535;--tx:#e6ecf5;--mut:#8b96a8;--ok:#22c55e;--bad:#ef4444;--wait:#f59e0b}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--tx)}
header{padding:16px 20px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:14px;align-items:baseline}
h1{margin:0;font-size:20px} .stat{color:var(--mut);font-size:14px}
.grid{display:grid;grid-template-columns:1fr 1.2fr;gap:16px;padding:16px}
@media(max-width:820px){.grid{grid-template-columns:1fr}}
h2{font-size:15px;margin:0 0 10px;color:var(--mut);font-weight:600;text-transform:uppercase;letter-spacing:.05em}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:10px}
.top{display:flex;justify-content:space-between;gap:10px;align-items:start}
.meta{color:var(--mut);font-size:13px;margin-top:4px}
.links{margin-top:8px;display:flex;gap:12px;flex-wrap:wrap;font-size:14px}
a{color:#7dd3fc}
.b{font-size:12px;padding:2px 8px;border-radius:999px;border:1px solid currentColor;white-space:nowrap}
.b.ok{color:var(--ok)} .b.bad{color:var(--bad)} .b.wait{color:var(--wait)}
.up{margin-top:8px;font-size:13px;color:var(--ok)}
.th{width:100%;border-radius:8px;margin-bottom:10px;display:block;aspect-ratio:16/9;object-fit:cover}
.feed{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px;max-height:78vh;overflow:auto}
.ev{padding:8px 6px;border-bottom:1px dashed var(--line)} .ev:last-child{border-bottom:0}
.clk{font-family:ui-monospace,monospace;color:var(--mut);font-size:12px} .ag{font-weight:600;margin-left:6px}
.rl{color:var(--mut);font-size:12px;margin-left:6px} .msg{margin-top:3px;font-size:14px;line-height:1.45}
.lv-warn .msg{color:var(--wait)} .lv-error .msg{color:var(--bad)}
.muted{color:var(--mut)}
.note{padding:0 16px 16px;color:var(--mut);font-size:12px}
</style></head>
<body>
<header><h1>DJ Canlı Hat</h1>
<span class="stat">Hazır __DONE__ / __TOTAL__ parça</span><span class="stat">Yayın kuyruğu __QUEUED__</span><span class="stat">YouTube'a yüklenen __UPLOADED__</span>
<span class="stat">Sayfa 3 sn'de bir yenilenir</span></header>
<div class="grid">
<section><h2>Parçalar ve videolar</h2>__CARDS__</section>
<section><h2>Ajanlar düşünürken</h2><div class="feed">__FEED__</div></section>
</div>
<p class="note">Kurallı ajanlar (LLM değil). Sesler sentezlenir; örnek ya da telifli ses yoktur. Yayından önce telif ve içerik beyanını kendiniz kontrol edin.</p>
</body></html>
"""


# ------------------------------------------------------------------ hat: besteci → render → kırpıcı → QC → video → kuyruk → yükleme

def _dispatch(feed: Feed) -> None:
    """Dağıtım ajanı: kuyruktaki en yüksek skorlu Short'u seçer; yükleme açıksa yükler."""
    if not feed.queue:
        return
    best = max(feed.queue, key=lambda q: q["score"])
    if not yt_enabled():
        feed.say("dagitim", f"yükleme kapalı (DJ_YT_UPLOAD=1 ve YouTube anahtarı ile açılır). Kuyrukta {len(feed.queue)} parça; "
                             f"en iyi Short: «{best['title']}» (skor {best['score']}).", best["slug"])
        return
    feed.queue.remove(best)
    rec = feed.tracks[best["slug"]]
    try:
        vid = yt_upload(best["short"], best["pack"]["titles"]["short"], best["pack"]["description"], best["pack"]["tags"],
                        os.environ.get("DJ_YT_PRIVACY", "private"))
        rec["upload"] = f"https://youtube.com/shorts/{vid}"
        feed.say("dagitim", f"Short yüklendi ({os.environ.get('DJ_YT_PRIVACY', 'private')}): {rec['upload']}", best["slug"])
    except Exception as e:  # noqa: BLE001
        feed.say("dagitim", f"yükleme başarısız: {e}", best["slug"], "error")
    feed.save_manifest()


def handle_track(p: dict, feed: Feed, ff: str, short_sec: float, gorseller: list | None = None) -> None:
    T, folder, slug = p["T"], p["folder"], p["slug"]
    _idx, wav_s, took = p["ar"].get()  # render hatası burada yükselir
    wav = pathlib.Path(wav_s)
    rec = feed.tracks[slug]
    feed.say("ses", f"render tamam: {T['duration']} sn ses, {took:.0f} sn içinde üretildi.", slug)

    q = qc_wav(wav, T)
    if not q["ok"]:
        rec["status"] = "reddedildi"
        feed.say("qc", "REDDETTİ: " + ", ".join(q["problems"]) + ". Video üretilmedi; WAV klasörde incelemek için duruyor.", slug, "warn")
        feed.save_manifest()
        return
    feed.say("qc", f"geçti: süre {q['duration']} sn, ortalama seviye {q['rms_db']} dBFS, kırpılma %{q['clip_ratio'] * 100:.2f}, "
                   f"sessizlik %{q['silence'] * 100:.0f}.", slug)

    pack = dp.publish_pack(T, {"short_sec": short_sec})
    win = pick_short(wav, T, short_sec)
    pack["short"].update({"start": win["start"], "length": win["length"], "drop": win["drop_name"]})
    where = f"«{win['drop_name']}» drop'unu içeriyor" if win["drop_inside"] else "drop içermiyor, en güçlü bölüm"
    kirpici_line = (f"Kesit seçildi: {mmss(win['start'])}–{mmss(win['start'] + win['length'])} ({win['length']:.0f} sn), "
                    f"enerji {win['energy_db']} dBFS, {where}. {win['candidates']} olası pencere tarandı; skor {win['score']}.")
    for ag in pack["agents"]:
        if ag["key"] == "kirpici":
            ag["line"] = kirpici_line
    for ag in pack["agents"]:
        if ag["key"] not in ("qc", "dagitim"):
            feed.say(ag["key"], ag["line"], slug)

    color = dp.GENRE_HEX.get(T["genre"], "#38bdf8")
    rgb = P.hex2rgb(color)
    if gorseller:
        img = gorseller[p["idx"] % len(gorseller)]
        feed.say("gorsel", f"arka plan: {img.name} ({len(gorseller)} görselden sırayla seçildi). Dikeyde üst kısım kırpılıyor, "
                           f"başlık üstte, dalga formu altta.", slug)
        sub = f"{T['style']['name']} · {T['bpm']} BPM · {T['key_name']}"
        yt_bg = image_bg(img, folder / "_yt_bg.png", 1920, 1080, T["title"], sub, anchor=0.05)  # yatayda yüz üstte kalsın
        from PIL import Image as _Im
        _Im.open(yt_bg).convert("RGB").resize((480, 270)).save(folder / "thumb.jpg", quality=85)
        feed.tracks[slug]["thumb"] = f"{slug}/thumb.jpg"
        sh_bg = image_bg(img, folder / "_short_bg.png", 1080, 1920, T["title"], sub)
    else:
        cover = P.make_cover(T, folder / "cover.png", rgb)
        yt_bg = P.make_yt_bg(T, cover, folder / "_yt_bg.png", rgb)
        sh_bg = P.make_short_bg(T, cover, folder / "_short_bg.png", rgb, win["drop_name"])
    feed.say("video", "YouTube 16:9 kodlanıyor…", slug)
    P.encode_youtube(ff, wav, yt_bg, folder / "youtube.mp4", color)
    feed.say("video", "Short 9:16 kodlanıyor…", slug)
    P.encode_short(ff, wav, sh_bg, folder / "short.mp4", color, win["start"], win["length"])
    for name in ("_yt_bg.png", "_short_bg.png"):
        (folder / name).unlink(missing_ok=True)

    py, ps = P._probe(folder / "youtube.mp4"), P._probe(folder / "short.mp4")
    ok = (py.get("width"), py.get("height")) == (1920, 1080) and (ps.get("width"), ps.get("height")) == (1080, 1920) \
        and (ps.get("duration") or 0) <= 60
    qc_all = {"wav": q, "youtube": py, "short": ps, "ok": bool(ok)}
    video_line = (f"YouTube {py.get('width', '-')}×{py.get('height', '-')} {py.get('duration', '-')} sn; "
                  f"Short {ps.get('width', '-')}×{ps.get('height', '-')} {ps.get('duration', '-')} sn; "
                  f"{'kontrol geçti' if ok else 'BOYUT UYARISI'}.")
    feed.say("video", video_line, slug, "info" if ok else "warn")
    for ag in pack["agents"]:  # paket dosyasındaki QC satırı gerçek ölçümle güncellenir
        if ag["key"] == "qc":
            ag["line"] = f"Video kontrolü: {video_line}"

    P.write_pack(folder, T, pack, qc_all)
    (folder / "tiktok.txt").write_text(
        f"{pack['short']['caption']}\n\n{pack['hashtags']}\n\nÖzgün sentez; sample ve telifli ses yok.\n", encoding="utf-8")

    rec.update({"status": "hazır" if ok else "uyarı", "score": win["score"], "youtube": f"{slug}/youtube.mp4",
                "short": f"{slug}/short.mp4", "pack": f"{slug}/pack.txt"})
    feed.queue.append({"score": win["score"], "slug": slug, "title": T["title"], "short": folder / "short.mp4", "pack": pack})
    feed.save_manifest()
    _dispatch(feed)


def choose_style(i: int, base: int, genre: str, gname: str, catalog: list[dict], feed: Feed, path: pathlib.Path | None,
                 slug_hint: str) -> dict:
    """Tarz ajanı: türün tarzı az ise yeni tarz tasarlar; değilse en az kullanılan tarzı seçer.
    Yeni tarzlar katalog dosyasına kaydedilir, böylece bir sonraki çalıştırmada da birikir."""
    same = [x for x in catalog if x["genre"] == genre]
    rs = random.Random(base * 7919 + i)
    if len(same) < 2 or rs.random() < 0.3:
        st = dj_styles.build_style(random.Random(base * 1009 + i), genre, gname, sid=f"{genre}-{base + i}")
        names = {x["name"] for x in catalog}
        k = 2
        while st["name"] in names:  # aynı ad iki kez kullanılmasın
            st["name"] = f"{st['name'].split(' #')[0]} #{k}"
            k += 1
        catalog.append(st)
        st["uses"] = 1
        feed.say("tarz", f"yeni tarz tasarladım: «{st['name']}». {len(st['over']['prog'])} akor döngüsü, swing %{round(st['over']['swing'] * 100)}, "
                         f"{st['over']['chat']}'lik hi-hat, tempo kayması {st['bpm_shift']:+d}, bas {st['over']['bw']}, "
                         f"bu türde {len(same) + 1}. tarz.", slug_hint)
    else:
        st = min(same, key=lambda x: (x.get("uses", 0), catalog.index(x)))
        st["uses"] = st.get("uses", 0) + 1
        feed.say("tarz", f"mevcut tarz seçildi: «{st['name']}» (kullanım {st['uses']}, bu türde {len(same)} tarz arasından).", slug_hint)
    if path is not None:
        dj_styles.save_catalog(path, catalog)
    return st


def compose_next(i: int, base: int, counts: dict, moods: list, feed: Feed, out: pathlib.Path,
                 catalog: list[dict] | None = None, catalog_path: pathlib.Path | None = None) -> dict:
    """Besteci ajanı: en az üretilen türü seçer, ruh halini sırayla değiştirir, tarzı tarz ajanına bırakır."""
    order = list(dj.GENRES)
    g = min(order, key=lambda k: (counts[k], order.index(k)))
    prev = counts[g]
    counts[g] += 1
    mood = moods[i % len(moods)]
    slug = f"{i + 1:03d}-{g}-{(base + i) % 10**9}"
    st = None
    if catalog is not None:
        st = choose_style(i, base, g, dj.GENRES[g]["name"], catalog, feed, catalog_path, slug)
    T = dj.compose(g, mood, None, None, base + i, None, style=st)
    slug = f"{i + 1:03d}-{g}-{T['seed']}"
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)
    feed.tracks[slug] = {"slug": slug, "title": T["title"], "genre": T["genre_name"], "bpm": T["bpm"], "key": T["key_name"],
                         "duration": T["duration"], "status": "işleniyor", "score": None, "youtube": None, "short": None,
                         "pack": None, "upload": None, "style": T["style"]["name"], "thumb": None}
    feed.say("besteci", f"«{T['title']}» için {T['genre_name']} seçtim: bu türden {prev} parça üretilmişti, en az üretilen tür bu. "
                        f"Tarz: {T['style']['name']}. {T['bpm']} BPM, {T['key_name']}, ruh hali {T['mood_name']}.", slug)
    return {"T": T, "folder": folder, "slug": slug, "idx": i}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DJ Canlı Hat v0.12 — ajanlar sürekli parça, kesit ve video üretir")
    ap.add_argument("--count", type=int, default=0, help="kaç parça (0 = durdurulana kadar)")
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 2), help="paralel tarayıcı render sayısı")
    ap.add_argument("--queue", type=int, default=0, help="aynı anda render'a giren parça (0 = workers+1)")
    ap.add_argument("--seed", type=int, default=None, help="taban tohum (varsayılan: zamana bağlı)")
    ap.add_argument("--short-sec", type=float, default=dp.SHORT_SEC, help="Short süresi, 5-60 sn")
    ap.add_argument("--out", default=str(ROOT.parent / "uretim" / "canli"))
    ap.add_argument("--gorsel", default="", help="arka plan görselleri: virgülle dosya yolları ya da bir klasör")
    a = ap.parse_args(argv)
    if not 5 <= a.short_sec <= 60:
        raise SystemExit("--short-sec 5 ile 60 arasında olmalı")
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        raise SystemExit("playwright gerekli: pip install playwright && playwright install chromium")
    ff = P.ffmpeg_exe()
    gorseller = list_images(a.gorsel)

    out = pathlib.Path(a.out)
    feed = Feed(out)
    queue_n = a.queue or a.workers + 1
    base = a.seed if a.seed is not None else int(time.time()) % 100000
    feed.say("sistem", f"Canlı hat başladı: {a.workers} tarayıcı, sıra {queue_n}, "
                       f"hedef {str(a.count) + ' parça' if a.count else 'durdurulana kadar'}, Short {a.short_sec:.0f} sn, "
                       f"arka plan: {str(len(gorseller)) + ' kendi görseliniz' if gorseller else 'üretilmiş kapak'}. "
                       f"YouTube yükleme: {'AÇIK' if yt_enabled() else 'kapalı'}.")

    counts = {g: 0 for g in dj.GENRES}
    moods = list(dj.MOODS)
    styles_path = out / "tarzlar.json"
    catalog = dj_styles.load_catalog(styles_path)
    feed.say("tarz", f"tarz kataloğu: {len(catalog)} tarz yüklendi ({styles_path.name}).")
    pending: list[dict] = []
    started = 0
    pool = mp.get_context("spawn").Pool(processes=a.workers, initializer=P._worker_init)
    try:
        while True:
            while len(pending) < queue_n and (a.count == 0 or started < a.count):
                p = compose_next(started, base, counts, moods, feed, out, catalog, styles_path)
                p["ar"] = pool.apply_async(P._render_job, ((started, p["T"], str(p["folder"] / "track.wav")),))
                pending.append(p)
                started += 1
            for p in [x for x in pending if x["ar"].ready()]:
                pending.remove(p)
                try:
                    handle_track(p, feed, ff, a.short_sec, gorseller)
                except Exception as e:  # noqa: BLE001
                    feed.tracks[p["slug"]]["status"] = "hata"
                    feed.say("sistem", f"{p['slug']} işlenemedi: {e}", p["slug"], "error")
                    feed.save_manifest()
            if not pending and a.count and started >= a.count:
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        feed.say("sistem", "Durduruldu (Ctrl+C). Bekleyen render'lar iptal edildi.", level="warn")
    finally:
        pool.terminate()
    hazir = sum(1 for r in feed.tracks.values() if r["status"] in ("hazır", "uyarı"))
    feed.say("sistem", f"Bitti: {len(feed.tracks)} parça üretildi, {hazir} video hazır, kuyrukta {len(feed.queue)}.")
    feed.save_manifest()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
