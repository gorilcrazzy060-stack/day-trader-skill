"""v0.12 · DJ tarzları: her tür için tohuma bağlı, tekrarlanabilir tarz varyasyonları.

Tarz, bir türün şablonunun üstüne yazılan küçük bir değişiklik paketidir:
akor döngüleri, swing, hi-hat kalıbı, kick ve bas/lead tınısı, filtre, reverb/delay, tempo kayması,
bölüm uzunlukları. Böylece aynı türden iki parça artık aynı şarkı gibi çalmaz.

Tarzlar iki yerden gelir:
  • style_for_seed(): tohumdan deterministik tarz (uygulama ve API için varsayılan).
  • build_style() / yeni tarz: canlı hattın "Tarz ajanı" yeni tarz tasarlayıp katalog dosyasına kaydeder.

Bu modül dj_studio'ya bağımlı değildir (döngüyü önlemek için); tür adını çağıran verir.
"""
from __future__ import annotations

import json
import pathlib
import random
import zlib

PREFIX = ["Kıvılcım", "Buz", "Ateş", "Okyanus", "Gölge", "Kristal", "Hayalet", "Çelik", "İpek", "Volkan", "Neon",
          "Kum", "Gece", "Sis", "Altın", "Lacivert", "Kiraz", "Mercan", "Zümrüt", "Kehribar", "Sinyal", "Yıldız"]
DEG_W = {0: 3, 1: 1, 2: 2, 3: 2, 4: 3, 5: 3, 6: 1}  # müzikal olarak sık kullanılan dereceler
KICK_F0 = (110, 180)
KICK_F1 = (40, 58)
KICK_DECAY = (.22, .45)
WAVES_BASS = ["saw", "sine", "square", "triangle"]
WAVES_LEAD = ["saw", "square", "triangle"]


def _progs(rs: random.Random) -> list[list[int]]:
    """2-4 akor döngüsü; her biri 4 dereceden oluşur ve ilk derece tonik ya da altdominant olur."""
    out = []
    for _ in range(rs.randint(2, 4)):
        seq = [rs.choice([0, 0, 5, 3])]
        for _ in range(3):
            seq.append(rs.choices(list(DEG_W), weights=list(DEG_W.values()))[0])
        out.append(seq)
    return out


def build_style(rs: random.Random, genre: str, gname: str, sid: str | None = None) -> dict:
    """Verilen rastgele kaynaktan yeni bir tarz üretir. Aynı rs durumu aynı tarzı verir."""
    pre = rs.choice(PREFIX)
    st = {
        "id": sid or f"{genre}-{rs.randrange(16**6):06x}",
        "name": f"{pre} {gname}",
        "genre": genre,
        "over": {  # genre şablonunun üstüne yazılan alanlar
            "prog": _progs(rs),
            "swing": round(rs.uniform(0.0, 0.12), 3),
            "chat": rs.choice(["8", "16"]),
            "sc": round(rs.uniform(0.2, 0.8), 2),
            "kt": (rs.randint(*KICK_F0), rs.randint(*KICK_F1), round(rs.uniform(*KICK_DECAY), 2)),
            "bw": rs.choice(WAVES_BASS),
            "lw": rs.choice(WAVES_LEAD),
        },
        "cut_mul": round(rs.uniform(0.6, 1.4), 2),      # bas/lead/pad/arp filtre kesimi çarpanı
        "mix_add": {"rev": round(rs.uniform(-0.06, 0.12), 2), "delay": round(rs.uniform(-0.04, 0.10), 2)},
        "bpm_shift": rs.randint(-4, 4),
        "sec_scale": rs.choice([0.5, 1.0, 1.0, 1.5]),   # intro/break/outro uzunluğu
    }
    return st


def style_for_seed(seed: int, genre: str, gname: str) -> dict:
    """Tohum + tür için deterministik tarz. Her tohum farklı bir tarz verir."""
    rs = random.Random(int(seed) * 1000003 + zlib.crc32(genre.encode("utf-8")))
    return build_style(rs, genre, gname, sid=f"auto-{int(seed) % 10**6}-{genre}")


def load_catalog(path: pathlib.Path | None) -> list[dict]:
    if not path or not pathlib.Path(path).exists():
        return []
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8")).get("styles", [])
    except (ValueError, OSError):
        return []


def save_catalog(path: pathlib.Path, styles: list[dict]) -> None:
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"styles": styles}, ensure_ascii=False, indent=2), encoding="utf-8")
