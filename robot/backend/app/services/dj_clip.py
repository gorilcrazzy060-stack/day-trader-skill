"""v0.11 · DJ klip birleştirici: tarayıcıda kesilip birleştirilen WAV'ı YouTube (16:9) veya Short/TikTok (9:16) MP4'e çevirir.

Ses tarayıcıda hazırlanır (kesit + birleştirme), sunucu yalnızca görsel + ffmpeg kodlamasını yapar.
"""
from __future__ import annotations

import base64
import io
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from app.services.video_render import _font, ffmpeg_exe

MAX_WAV_BYTES = 8 * 1024 * 1024  # ~90 sn mono 22 kHz 16-bit
FORMATS = {"short": (1080, 1920), "youtube": (1920, 1080)}


def _ffmpeg() -> str:
    ff = ffmpeg_exe() or shutil.which("ffmpeg")
    if not ff:
        raise RuntimeError("ffmpeg bulunamadı (pip install imageio-ffmpeg)")
    return ff


def wav_seconds(data: bytes) -> float:
    """WAV başlığından süreyi okur (yalnızca PCM)."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("Geçerli bir WAV dosyası değil")
    pos, rate, ch, bits, dsize = 12, 0, 0, 0, 0
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if cid == b"fmt ":
            ch = struct.unpack("<H", data[pos + 10:pos + 12])[0]
            rate = struct.unpack("<I", data[pos + 12:pos + 16])[0]
            bits = struct.unpack("<H", data[pos + 22:pos + 24])[0]
        if cid == b"data":
            dsize = size
            break
        pos += 8 + size + (size & 1)
    if not rate or not bits:
        raise ValueError("WAV başlığı okunamadı")
    return dsize / (rate * ch * bits / 8)


def _background(path: Path, W: int, H: int, title: str, color: str) -> None:
    from PIL import Image, ImageDraw
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) if color.startswith("#") and len(color) == 7 else (56, 189, 248)
    im = Image.new("RGB", (W, H), (6, 8, 16))
    d = ImageDraw.Draw(im)
    for y in range(H):  # dikey degrade: alt kısma doğru renk
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(6 + (c - 6) * t * 0.35) for c in rgb))
    f = _font(max(48, W // 14))
    y = H // 3 if H > W else H // 4
    words, line, lines = title.split(), "", []
    for w in words:
        cand = (line + " " + w).strip()
        if d.textlength(cand, font=f) <= W - 120 or not line:
            line = cand
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    for ln in lines[:3]:
        d.text((W // 2, y), ln, font=f, fill=(255, 255, 255), anchor="mt")
        y += int(f.size * 1.2)
    im.save(path)


def build_mp4(wav: bytes, title: str, color: str = "#38bdf8", fmt: str = "short") -> bytes:
    """WAV baytlarından MP4 üretir. fmt: 'short' (1080x1920) veya 'youtube' (1920x1080)."""
    if fmt not in FORMATS:
        raise ValueError("Biçim 'short' veya 'youtube' olmalı")
    if len(wav) > MAX_WAV_BYTES:
        raise ValueError("Klip çok büyük; en fazla yaklaşık 90 saniye")
    secs = wav_seconds(wav)
    if secs < 3:
        raise ValueError("Klip en az 3 saniye olmalı")
    W, H = FORMATS[fmt]
    ff = _ffmpeg()
    with tempfile.TemporaryDirectory(prefix="djclip_") as tmp:
        t = Path(tmp)
        (t / "in.wav").write_bytes(wav)
        _background(t / "bg.png", W, H, title[:120], color)
        wh = (W, 440) if fmt == "short" else (W, 300)
        y = H - 520 if fmt == "short" else 700
        col = color.lstrip("#") if color.startswith("#") and len(color) == 7 else "38bdf8"
        fc = (f"[1:a]afade=t=in:st=0:d=0.4,afade=t=out:st={max(0, secs - 1.0):.2f}:d=1,"
              f"showwaves=s={wh[0]}x{wh[1]}:mode=cline:colors=0x{col}|0xffffff:rate=30,format=rgba,colorchannelmixer=aa=0.9[w];"
              f"[0:v][w]overlay=0:{y}:shortest=1[v]")
        out = t / "out.mp4"
        r = subprocess.run([ff, "-y", "-loglevel", "error", "-loop", "1", "-i", str(t / "bg.png"), "-i", str(t / "in.wav"),
                            "-filter_complex", fc, "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "27", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "128k",
                            "-t", f"{secs:.2f}", "-movflags", "+faststart", str(out)], capture_output=True, text=True, timeout=240)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError("Video kodlanamadı: " + (r.stderr or "")[-300:])
        return out.read_bytes()


def build_mp4_b64(wav_b64: str, title: str, color: str, fmt: str) -> dict:
    try:
        wav = base64.b64decode(wav_b64, validate=True)
    except Exception as e:  # noqa: BLE001
        raise ValueError("WAV verisi geçersiz") from e
    mp4 = build_mp4(wav, title, color, fmt)
    return {"mp4_b64": base64.b64encode(mp4).decode("ascii"), "bytes": len(mp4), "format": fmt, "seconds": round(wav_seconds(wav), 2)}
