#!/usr/bin/env python3
"""v0.9 · DJ Üretim Hattı (toplu üretim).

Her tür için ÖZGÜN parça üretir ve üç çıktı verir:
  • track.wav     — tam parça, 44.1 kHz stereo (tarayıcı ses motoru: static/dj.js → djWav)
  • youtube.mp4   — 1920×1080 yatay video (kapak + dalga formu), tam parça
  • short.mp4     — 1080×1920 dikey Short (~45 sn, ilk drop'tan)
  • pack.json/txt — YouTube başlık, açıklama, bölüm damgaları, etiketler ve yayın ajanlarının kararları

Kullanım (backend klasöründen):
  python tools/dj_produce.py                       # 13 türün hepsi, enerjik, 1'er parça
  python tools/dj_produce.py --genres techno,trance --mood karanlik --seed 500
  python tools/dj_produce.py --no-video            # sadece WAV

Gereksinimler: Python 3.11+, numpy, Pillow, playwright (+ Chromium), ffmpeg (PATH'te ya da imageio-ffmpeg).
Hiçbir ses örneği, telifli eser veya dış ses servisi kullanılmaz; her şey sentezlenir.
"""
from __future__ import annotations

import argparse
import base64
import json
import multiprocessing as mp
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]  # backend/
sys.path.insert(0, str(ROOT))

from app.services import dj_produce as dp  # noqa: E402
from app.services import dj_studio as dj  # noqa: E402

STATIC = ROOT / "app" / "static"
DEFAULT_OUT = ROOT.parent / "uretim"

# ------------------------------------------------------------------ araçlar

def ffmpeg_exe() -> str:
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        raise SystemExit("ffmpeg bulunamadı. Kurun veya `pip install imageio-ffmpeg` çalıştırın.") from None


FONT_CANDIDATES = [
    os.environ.get("STUDIO_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
]


def font(size: int):
    from PIL import ImageFont
    for p in FONT_CANDIDATES:
        if p and os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    raise SystemExit("Türkçe karakterli bir .ttf bulunamadı. STUDIO_FONT ortam değişkeni ile yol verin.")


def wrap(draw, text: str, fnt, maxw: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def hex2rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# ------------------------------------------------------------------ görseller (PIL + numpy)

def _gradient(w: int, h: int, color: tuple[int, int, int], strength: float = 0.35):
    import numpy as np
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((x - w * 0.2) / w) ** 2 + ((y - h * 0.15) / h) ** 2)
    k = np.clip(1.0 - d * 1.1, 0, 1) * strength
    base = np.array([5, 7, 13], np.float32)
    col = np.array(color, np.float32)
    img = base * (1 - k[..., None]) + col * k[..., None]
    return img.clip(0, 255).astype(np.uint8)


def make_cover(T: dict, out: pathlib.Path, color: tuple[int, int, int]) -> pathlib.Path:
    from PIL import Image, ImageDraw
    S = 1080
    im = Image.fromarray(_gradient(S, S, color, 0.55))
    d = ImageDraw.Draw(im, "RGBA")
    cx, cy, R = S // 2, 430, 330
    for r in range(R, 60, -22):  # plak halkaları
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, 28 + (R - r) // 6), width=3)
    d.ellipse([cx - 120, cy - 120, cx + 120, cy + 120], fill=color + (255,))
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(5, 7, 13, 255))
    f1, f2 = font(64), font(38)
    y = 800
    for line in wrap(d, T["title"], f1, S - 120)[:2]:
        d.text((S // 2, y), line, font=f1, fill=(255, 255, 255, 255), anchor="mt")
        y += 76
    d.text((S // 2, y + 18), f"{T['genre_name']} · {T['bpm']} BPM · {T['camelot']}", font=f2, fill=(230, 236, 245, 230), anchor="mt")
    im.save(out)
    return out


def make_yt_bg(T: dict, cover: pathlib.Path, out: pathlib.Path, color: tuple[int, int, int]) -> pathlib.Path:
    from PIL import Image, ImageDraw
    W, H = 1920, 1080
    im = Image.fromarray(_gradient(W, H, color, 0.4))
    im.paste(Image.open(cover).convert("RGB").resize((560, 560)), (120, 150))
    d = ImageDraw.Draw(im, "RGBA")
    tx = 740
    f1, f2, f3 = font(92), font(46), font(36)
    y = 190
    for line in wrap(d, T["title"], f1, W - tx - 120)[:3]:
        d.text((tx, y), line, font=f1, fill=(255, 255, 255, 255))
        y += 108
    d.text((tx, y + 20), f"{T['genre_name']} · {T['mood_name']}", font=f2, fill=(230, 236, 245, 255))
    d.text((tx, y + 84), f"{T['bpm']} BPM · {T['key_name']} · Camelot {T['camelot']}", font=f2, fill=hex_tuple(color, 255))
    d.text((tx, y + 160), "Özgün sentez · sample ve telifli ses yok", font=f3, fill=(170, 180, 195, 255))
    d.text((tx, y + 210), "DJ Üretim Hattı v0.9", font=f3, fill=(120, 130, 146, 255))
    im.save(out)
    return out


def make_short_bg(T: dict, cover: pathlib.Path, out: pathlib.Path, color: tuple[int, int, int], drop_name: str) -> pathlib.Path:
    from PIL import Image, ImageDraw
    W, H = 1080, 1920
    im = Image.fromarray(_gradient(W, H, color, 0.45))
    im.paste(Image.open(cover).convert("RGB").resize((700, 700)), (190, 230))
    d = ImageDraw.Draw(im, "RGBA")
    f1, f2, f3 = font(74), font(44), font(34)
    y = 1000
    for line in wrap(d, T["title"], f1, W - 140)[:3]:
        d.text((W // 2, y), line, font=f1, fill=(255, 255, 255, 255), anchor="mt")
        y += 88
    d.text((W // 2, y + 24), f"{T['genre_name']} · {T['bpm']} BPM", font=f2, fill=hex_tuple(color, 255), anchor="mt")
    d.text((W // 2, 1790), f"«{drop_name}» · özgün sentez", font=f3, fill=(170, 180, 195, 255), anchor="mt")
    im.save(out)
    return out


def hex_tuple(rgb: tuple[int, int, int], a: int) -> tuple[int, int, int, int]:
    return (*rgb, a)


# ------------------------------------------------------------------ ses render (Playwright, dj.js)

_JS_CALL = """async (T) => { DJ.t = T; let cap = null; djDownload = (blob) => { cap = blob; };
  await djWav(); const bytes = new Uint8Array(await cap.arrayBuffer()); let s = ''; const CH = 0x8000;
  for (let i = 0; i < bytes.length; i += CH) s += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
  return btoa(s); }"""

_W = {}


def _page_html() -> str:
    js = (STATIC / "dj.js").read_text(encoding="utf-8")
    return ("<!doctype html><html><head><meta charset='utf-8'></head><body>"
            "<script>window.toast=function(){};</script><script>" + js + "</script></body></html>")


def _worker_init() -> None:
    from playwright.sync_api import sync_playwright
    _W["pw"] = sync_playwright().start()
    _W["br"] = _W["pw"].chromium.launch()
    _W["pg"] = _W["br"].new_page()
    _W["pg"].set_content(_page_html())


def _render_job(job: tuple[int, dict, str]) -> tuple[int, str, float]:
    idx, T, wav_path = job
    t0 = time.time()
    b64 = _W["pg"].evaluate(_JS_CALL, T)
    pathlib.Path(wav_path).write_bytes(base64.b64decode(b64))
    return idx, wav_path, time.time() - t0


# ------------------------------------------------------------------ video (ffmpeg)

def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg hatası: " + r.stderr[-600:])


def _probe(path: pathlib.Path) -> dict:
    probe = shutil.which("ffprobe")
    if not probe:
        return {"note": "ffprobe yok, ölçüm atlandı"}
    r = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,channels",
                        "-of", "json", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        return {}
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {"duration": round(float(j.get("format", {}).get("duration", 0)), 2), "width": v.get("width"), "height": v.get("height"), "audio_channels": a.get("channels")}


def encode_youtube(ff: str, wav: pathlib.Path, bg: pathlib.Path, out: pathlib.Path, hexc: str) -> None:
    col = hexc.lstrip("#")
    fc = (f"[1:a]showwaves=s=1920x300:mode=cline:colors=0x{col}|0xffffff:rate=30,format=rgba,"
          f"colorchannelmixer=aa=0.9[w];[0:v][w]overlay=0:700:shortest=1[v]")
    _run([ff, "-y", "-loglevel", "error", "-loop", "1", "-i", str(bg), "-i", str(wav), "-filter_complex", fc,
          "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-tune", "stillimage",
          "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)])


def encode_short(ff: str, wav: pathlib.Path, bg: pathlib.Path, out: pathlib.Path, hexc: str, start: float, length: float) -> None:
    col = hexc.lstrip("#")
    clip = out.with_suffix(".clip.wav")
    _run([ff, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(wav), "-c:a", "pcm_s16le", str(clip)])
    fc = (f"[1:a]afade=t=in:st=0:d=0.4,afade=t=out:st={max(0, length - 1.2):.2f}:d=1.2,"
          f"showwaves=s=1080x440:mode=cline:colors=0x{col}|0xffffff:rate=30,format=rgba,colorchannelmixer=aa=0.9[w];"
          f"[0:v][w]overlay=0:1280:shortest=1,fade=t=in:st=0:d=0.5,fade=t=out:st={max(0, length - 1.0):.2f}:d=1[v]")
    _run([ff, "-y", "-loglevel", "error", "-loop", "1", "-i", str(bg), "-i", str(clip), "-filter_complex", fc,
          "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-tune", "stillimage",
          "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-t", f"{length:.2f}", str(out)])
    clip.unlink(missing_ok=True)


# ------------------------------------------------------------------ paket ve ana akış

def write_pack(folder: pathlib.Path, T: dict, pack: dict, qc: dict) -> None:
    (folder / "pack.json").write_text(json.dumps({"track": {k: T[k] for k in ("title", "genre", "genre_name", "mood_name", "bpm", "key_name", "camelot", "seed", "duration")},
                                                  **pack, "qc": qc}, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# {pack['titles']['youtube']}", "", "## Açıklama", pack["description"], "", "## Kısa (Short) başlığı",
             pack["titles"]["short"], pack["short"]["caption"], "", "## Etiketler", ", ".join(pack["tags"]), "",
             "## Yayın ajanlarının kararları"]
    lines += [f"- {a['name']} ({a['role']}): {a['line']}" for a in pack["agents"]]
    lines += ["", "## Kalite kontrol", json.dumps(qc, ensure_ascii=False)]
    (folder / "pack.txt").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="DJ Üretim Hattı v0.9 — özgün parça + YouTube + Short")
    ap.add_argument("--genres", default="all", help="virgülle tür listesi ya da 'all' (varsayılan)")
    ap.add_argument("--mood", default="enerjik", choices=list(dj.MOODS))
    ap.add_argument("--seed", type=int, default=100, help="taban tohum; her parça seed+indeks alır")
    ap.add_argument("--bpm", type=int, default=None)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 0), help="paralel tarayıcı sayısı")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--no-video", action="store_true", help="sadece WAV ve paket")
    ap.add_argument("--short-sec", type=float, default=dp.SHORT_SEC)
    a = ap.parse_args(argv)

    genres = list(dj.GENRES) if a.genres == "all" else [g.strip() for g in a.genres.split(",") if g.strip()]
    bad = [g for g in genres if g not in dj.GENRES]
    if bad:
        raise SystemExit(f"Bilinmeyen tür: {bad}. Seçenekler: {', '.join(dj.GENRES)}")

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ff = None if a.no_video else ffmpeg_exe()

    # 1) besteci: her tür için bir parça (tamamen kural tabanlı, saf Python)
    tracks = []
    for i, g in enumerate(genres):
        T = dj.compose(g, a.mood, bpm=a.bpm, seed=a.seed + i)
        slug = f"{i + 1:02d}-{g}-{T['seed']}"
        folder = out / slug
        folder.mkdir(parents=True, exist_ok=True)
        tracks.append((i, T, folder, slug))
        print(f"[besteci] {slug}: «{T['title']}» {T['genre_name']} {T['bpm']} BPM {T['key_name']} ({T['duration']} sn)", flush=True)

    # 2) ses: tarayıcıda (dj.js djWav) paralel render
    print(f"[ses] {len(tracks)} parça, {a.workers} tarayıcı ile render ediliyor…", flush=True)
    t_all = time.time()
    jobs = [(i, T, str(folder / "track.wav")) for i, T, folder, _ in tracks]
    ctx = mp.get_context("spawn")
    with ctx.Pool(processes=min(a.workers, len(jobs)), initializer=_worker_init) as pool:
        for idx, wav, took in pool.imap_unordered(_render_job, jobs):
            print(f"[ses] tamam {pathlib.Path(wav).parent.name} ({took:.0f} sn)", flush=True)
    print(f"[ses] render süresi: {time.time() - t_all:.0f} sn", flush=True)

    # 3) görsel + video + paket + QC
    manifest = []
    for i, T, folder, slug in tracks:
        wav = folder / "track.wav"
        pack = dp.publish_pack(T, {"short_sec": a.short_sec})
        color = dp.GENRE_HEX.get(T["genre"], "#38bdf8")
        rgb = hex2rgb(color)
        qc = {"wav": _probe(wav)}
        if ff:
            cover = make_cover(T, folder / "cover.png", rgb)
            yt_bg = make_yt_bg(T, cover, folder / "_yt_bg.png", rgb)
            st, ln = pack["short"]["start"], pack["short"]["length"]
            sh_bg = make_short_bg(T, cover, folder / "_short_bg.png", rgb, pack["short"]["drop"])
            encode_youtube(ff, wav, yt_bg, folder / "youtube.mp4", color)
            encode_short(ff, wav, sh_bg, folder / "short.mp4", color, st, ln)
            (folder / "_yt_bg.png").unlink(missing_ok=True)
            (folder / "_short_bg.png").unlink(missing_ok=True)
            qc["youtube"] = _probe(folder / "youtube.mp4")
            qc["short"] = _probe(folder / "short.mp4")
            ok = (qc["youtube"].get("width"), qc["youtube"].get("height")) == (1920, 1080) and \
                 (qc["short"].get("width"), qc["short"].get("height")) == (1080, 1920) and \
                 (qc["short"].get("duration") or 0) <= 60
            qc["ok"] = bool(ok)
        for ag in pack["agents"]:
            if ag["key"] == "qc":
                ag["line"] = (f"Süre WAV {qc['wav'].get('duration')} sn; YouTube 1920×1080, Short "
                              f"{qc.get('short', {}).get('width', '-')}×{qc.get('short', {}).get('height', '-')} "
                              f"({qc.get('short', {}).get('duration', '-')} sn); "
                              f"{'geçti' if qc.get('ok', True) else 'UYARI'}.")
        write_pack(folder, T, pack, qc)
        manifest.append({"slug": slug, "title": T["title"], "genre": T["genre_name"], "bpm": T["bpm"], "key": T["key_name"],
                         "camelot": T["camelot"], "seed": T["seed"], "duration": qc["wav"].get("duration"), "folder": slug,
                         "youtube": "youtube.mp4" if ff else None, "short": "short.mp4" if ff else None, "qc_ok": qc.get("ok", None)})
        print(f"[video] {slug} hazır", flush=True)

    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = ["| # | Parça | Tür | BPM | Ton | Süre | Klasör |", "|---|---|---|---|---|---|---|"]
    rows += [f"| {n + 1} | {m['title']} | {m['genre']} | {m['bpm']} | {m['key']} | {m['duration']} sn | `{m['folder']}` |" for n, m in enumerate(manifest)]
    (out / "LISTE.md").write_text("# DJ Üretim Listesi\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"[bitti] {len(manifest)} parça → {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
