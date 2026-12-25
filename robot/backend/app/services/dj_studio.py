"""DJ Stüdyosu: DJ için özgün müzik üreten 80 uzman ajan (API anahtarı gerekmez).

Dürüstlük: ajanlar kural tabanlıdır (LLM değil). Müzik, müzik teorisi kurallarıyla (gam, akor dizisi, ritim kalıbı, aranjman) ÜRETİLİR;
hiçbir hazır parça, örnek (sample) ya da başka sanatçının eseri kullanılmaz. Ses, tarayıcıda Web Audio ile sentezlenir (dj.js).
Her ajanın satırı, parçadaki gerçek bir kararını yazar (hangi gam, hangi tempo, hangi kalıp). Aynı tohum (seed) = aynı parça.

  compose(genre, mood, bpm, key, seed, scale) -> parça (ritim, bas, akor, melodi, aranjman, miks, DJ notları)
  credits(track)                               -> 80 ajanın katkı satırları
  make(...)                                    -> {track, credits}
  plan_set(n, genre, mood, seed)               -> Camelot uyumlu, enerji eğrili DJ seti planı
"""
from __future__ import annotations

import os
import random
from app.services import dj_styles
import zlib

NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = {"DB": 1, "EB": 3, "GB": 6, "AB": 8, "BB": 10}
SCALES = {
    "minor": ("minör", [0, 2, 3, 5, 7, 8, 10]), "major": ("majör", [0, 2, 4, 5, 7, 9, 11]), "dorian": ("dorian", [0, 2, 3, 5, 7, 9, 10]),
    "phrygian": ("frigyen", [0, 1, 3, 5, 7, 8, 10]), "hicaz": ("hicaz", [0, 1, 4, 5, 7, 8, 10]), "harmonic": ("armonik minör", [0, 2, 3, 5, 7, 8, 11]),
}
LAYERS = ["Yönetim & Konsept", "Ritim", "Bas & Armoni", "Melodi & Ses", "Aranjman", "FX & Geçiş", "Miks & Mastering", "DJ Seti & Yayın"]

# ------------------------------------------------------------------ türler / ruh halleri
# kick/snare/clap: 16'lık adımlar (0-15) · chat: "8"|"16"|"off"|"none" · bass: kalıp adı · prog: derece dizileri (0 = ana ses)
GENRES: dict[str, dict] = {
    "house": dict(name="House", bpm=(122, 128), fam="club", scales=["minor", "dorian", "major"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[2, 6, 10, 14], perc="conga", shaker=True, ride=False,
                  bass="off", blen=1.5, prog=[[0, 5, 2, 6], [0, 3, 4, 3], [0, 4, 5, 3], [5, 3, 0, 4]], sev=False, swing=.05, arp=True, stab=True, sc=.6, kt=(140, 48, .30), bw="saw", lw="saw",
                  desc="dört vuruşluk kick, ofbit hi-hat ve sıcak akor vuruşlarıyla klasik kulüp ritmi", ref="gece yarısı pist ısıtma"),
    "deep": dict(name="Deep House", bpm=(116, 124), fam="club", scales=["minor", "dorian"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[6, 14], perc="conga", shaker=True, ride=False,
                 bass="sub", blen=5, prog=[[0, 3, 5, 4], [1, 4, 0, 0], [0, 5, 3, 4]], sev=True, swing=.1, arp=False, stab=True, sc=.55, kt=(125, 46, .34), bw="sine", lw="triangle",
                 desc="yumuşak akorlar, uzun sub bas ve hafif swing'li derin groove", ref="lounge / sahil barı"),
    "tech": dict(name="Tech House", bpm=(124, 129), fam="club", scales=["minor", "phrygian"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="16", ohat=[2, 6, 10, 14], perc="rim", shaker=True, ride=True,
                 bass="roll", blen=1, prog=[[0, 0, 5, 0], [0, 6, 0, 5]], sev=False, swing=.04, arp=False, stab=True, sc=.6, kt=(150, 44, .28), bw="square", lw="square",
                 desc="yuvarlanan bas hattı, tok perküsyon ve kısa akor vuruşları", ref="after-party kulüp seti"),
    "techno": dict(name="Techno", bpm=(128, 138), fam="club", scales=["minor", "phrygian"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="16", ohat=[2, 6, 10, 14], perc="rim", shaker=False, ride=True,
                   bass="roll", blen=1, prog=[[0, 0, 0, 5], [0, 0, 6, 5]], sev=False, swing=0, arp=True, stab=False, sc=.55, kt=(170, 42, .42), bw="saw", lw="square",
                   desc="sert kick, durağan armoni ve dönen 16'lık bas; hipnotik tünel hissi", ref="depo / peak-time"),
    "melodic": dict(name="Melodik Techno", bpm=(120, 126), fam="club", scales=["minor", "harmonic", "phrygian"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="16", ohat=[2, 6, 10, 14], perc="rim", shaker=True, ride=False,
                    bass="roll", blen=1, prog=[[0, 5, 2, 6], [0, 3, 5, 4], [5, 3, 0, 4]], sev=False, swing=0, arp=True, stab=False, sc=.55, kt=(150, 44, .36), bw="saw", lw="saw",
                    desc="duygusal akor geçişleri, uzun arpej ve geniş pad; gün batımı enerjisi", ref="festival gün batımı"),
    "trance": dict(name="Trance", bpm=(134, 140), fam="club", scales=["minor", "harmonic"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[2, 6, 10, 14], perc="none", shaker=False, ride=False,
                   bass="off", blen=1.6, prog=[[0, 5, 2, 6], [5, 3, 0, 4], [0, 3, 5, 6]], sev=False, swing=0, arp=True, stab=False, sc=.5, kt=(150, 46, .34), bw="saw", lw="saw",
                   desc="ofbit rolling bas, uzun lead notaları ve 16'lık arpejlerle yükselen coşku", ref="festival ana sahne"),
    "progressive": dict(name="Progressive House", bpm=(122, 130), fam="club", scales=["minor", "dorian", "major"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[2, 6, 10, 14], perc="conga", shaker=True, ride=False,
                        bass="off", blen=1.8, prog=[[0, 5, 2, 6], [0, 4, 5, 3]], sev=False, swing=.03, arp=True, stab=False, sc=.55, kt=(140, 46, .32), bw="saw", lw="saw",
                        desc="yavaş gelişen katmanlar, geniş pad ve uzun yapı bölümleri", ref="uzun set açılışı"),
    "dnb": dict(name="Drum & Bass", bpm=(168, 176), fam="club", scales=["minor", "phrygian", "harmonic"], kick=[0, 10], snare=[4, 12], clap=[], chat="8", ohat=[], perc="none", shaker=False, ride=True,
                bass="reese", blen=4, prog=[[0, 5, 3, 4], [0, 6, 5, 4]], sev=False, swing=0, arp=False, stab=True, sc=.25, kt=(160, 55, .24), bw="saw", lw="square",
                desc="kırık ritim, geniş reese bas ve hızlı tempo; enerjik breakbeat", ref="bodrum kulüp / rave"),
    "afro": dict(name="Afro House", bpm=(116, 124), fam="club", scales=["dorian", "minor"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[6, 14], perc="conga", shaker=True, ride=False,
                 bass="sub", blen=4, prog=[[0, 3, 4, 3], [0, 5, 3, 4]], sev=True, swing=.08, arp=False, stab=True, sc=.5, kt=(130, 46, .32), bw="sine", lw="triangle",
                 desc="yoğun perküsyon, dorian renk ve sıcak sub bas; dans ettiren groove", ref="plaj partisi / gün batımı"),
    "oriental": dict(name="Oryantal House", bpm=(120, 126), fam="club", scales=["hicaz"], kick=[0, 4, 8, 12], snare=[], clap=[4, 12], chat="8", ohat=[6, 14], perc="oriental", shaker=True, ride=False,
                     bass="oct", blen=1.8, prog=[[0, 0, 3, 0], [0, 1, 0, 0]], sev=False, swing=.04, arp=True, stab=True, sc=.5, kt=(135, 47, .3), bw="saw", lw="square",
                     desc="hicaz gamı, darbuka (düm-tek) kalıbı ve oktav zıplayan bas; Anadolu rengi", ref="Akdeniz kulübü / düğün sonrası parti"),
    "trap": dict(name="Trap / Hip-Hop", bpm=(130, 150), fam="hip", scales=["minor", "phrygian", "harmonic"], kick=[0, 7, 10], snare=[], clap=[8], chat="16", ohat=[], perc="rim", shaker=False, ride=False,
                 bass="808", blen=6, prog=[[0, 5, 0, 6], [0, 3, 5, 4]], sev=False, swing=0, arp=False, stab=False, sc=.1, kt=(120, 50, .25), bw="sine", lw="triangle",
                 desc="808 bas, seyrek kick ve hızlanan hi-hat dizileri", ref="sokak / araba sistemi"),
    "lofi": dict(name="Lo-fi Chill", bpm=(70, 88), fam="chill", scales=["dorian", "major", "minor"], kick=[0, 10], snare=[4, 12], clap=[], chat="8", ohat=[], perc="none", shaker=False, ride=False,
                 bass="lofi", blen=3, prog=[[1, 4, 0, 0], [0, 5, 3, 4]], sev=True, swing=.2, arp=False, stab=False, sc=.15, kt=(110, 55, .3), bw="sine", lw="triangle",
                 desc="swing'li yumuşak davul, 7'li akorlar ve sıcak bas; sakin ve nostaljik", ref="gece çalışma / kafe"),
    "synthwave": dict(name="Synthwave", bpm=(100, 116), fam="chill", scales=["minor", "major"], kick=[0, 8], snare=[4, 12], clap=[], chat="8", ohat=[], perc="none", shaker=False, ride=False,
                      bass="run", blen=1.6, prog=[[0, 5, 2, 6], [5, 3, 0, 4]], sev=False, swing=0, arp=True, stab=False, sc=.3, kt=(130, 50, .3), bw="saw", lw="saw",
                      desc="koşan 8'lik bas, neon arpejler ve geniş pad; 80'ler gece sürüşü", ref="gece yolculuğu"),
}
MOODS: dict[str, dict] = {
    "enerjik": dict(name="Enerjik", scales=["minor", "dorian", "major"], bpm=.9, bright=.8, dens=.8, sev=False, energy=9),
    "coskulu": dict(name="Coşkulu", scales=["major", "dorian"], bpm=.7, bright=.95, dens=.7, sev=False, energy=9),
    "karanlik": dict(name="Karanlık", scales=["minor", "phrygian", "harmonic"], bpm=.6, bright=.25, dens=.6, sev=False, energy=8),
    "gizemli": dict(name="Gizemli", scales=["phrygian", "hicaz", "harmonic", "minor"], bpm=.4, bright=.4, dens=.5, sev=False, energy=6),
    "melankolik": dict(name="Melankolik", scales=["minor", "dorian"], bpm=.2, bright=.45, dens=.4, sev=True, energy=5),
    "sakin": dict(name="Sakin", scales=["dorian", "major", "minor"], bpm=.05, bright=.55, dens=.3, sev=True, energy=4),
}
ADJ = ["Gece", "Neon", "Cam", "Kızıl", "Sessiz", "Gümüş", "Derin", "Yanan", "Mavi", "Uzak", "Sahil", "Çöl", "Altın", "Kristal", "Midnight", "Velvet", "Lunar", "Electric"]
NOUN = ["Işıklar", "Dalga", "Ritim", "Rüya", "Şehir", "Yankı", "Gökyüzü", "Kıyı", "Nabız", "Orman", "Fener", "Pist", "Sis", "Ay", "Afterglow", "Pulse", "Horizon", "Mirage", "Voltage", "Echo"]
STORY = {"enerjik": "kalabalığı ilk dakikadan ayağa kaldıran, hiç düşmeyen bir pist anı", "coskulu": "kollar havada, herkesin aynı anda gülümsediği büyük bir doruk", "karanlik": "gece geç saatte, loş ışıkta ağır ağır büyüyen bir gerilim",
         "gizemli": "sisli bir yolda ilerlerken her köşede yeni bir iz çıkaran gizemli bir yolculuk", "melankolik": "bitmiş bir yazın ardından sahilde yürürken duyulan buruk bir hatıra", "sakin": "sabaha karşı, ışıklar sönerken sakinleşen bir pist"}


# ------------------------------------------------------------------ yardımcılar
def camelot(pc: int, scale: str) -> str:
    """Camelot çarkı: minör ailesi 'A', majör 'B' (8A = La minör, 8B = Do majör)."""
    if scale == "major":
        pc = (pc + 9) % 12
        return f"{(8 + ((pc - 9) * 7) % 12 - 1) % 12 + 1}B"
    return f"{(8 + ((pc - 9) * 7) % 12 - 1) % 12 + 1}A"


def camelot_compat(c: str) -> list[str]:
    n, l = int(c[:-1]), c[-1]
    return [c, f"{(n % 12) + 1}{l}", f"{(n - 2) % 12 + 1}{l}", f"{n}{'B' if l == 'A' else 'A'}"]


def camelot_to_key(c: str) -> tuple[int, str]:
    for pc in range(12):
        for sc in ("minor", "major"):
            if camelot(pc, sc) == c:
                return pc, sc
    raise ValueError(f"Camelot kodu geçersiz: {c}")


def _seed(seed) -> int:
    if seed in (None, ""):
        return int.from_bytes(os.urandom(4), "big") % 10**9
    if isinstance(seed, int):
        return abs(seed) % 10**9
    try:
        return abs(int(str(seed))) % 10**9
    except ValueError:
        return zlib.crc32(str(seed).encode()) % 10**9


def _parse_key(key) -> int | None:
    if key in (None, "", "auto"):
        return None
    if isinstance(key, int):
        return key % 12
    k = str(key).strip().upper().replace("♯", "#")
    if k.isdigit():
        return int(k) % 12
    if k in FLAT:
        return FLAT[k]
    if k in NOTE:
        return NOTE.index(k)
    raise ValueError(f"Ton anlaşılmadı: {key}")


def _chord(root: int, ivs: list[int], deg: int, sev: bool) -> dict:
    idx = [deg, deg + 2, deg + 4] + ([deg + 6] if sev else [])
    rel = []
    for i in idx:
        o, k = divmod(i, 7)
        rel.append(ivs[k] + 12 * o)
    base = rel[0]
    ints = [r - base for r in rel]
    pc = (root + base) % 12
    q = "m" if ints[1] == 3 else ""
    if ints[2] == 6:
        q = "dim"
    elif ints[2] == 8:
        q = "+"
    if sev:
        q += "maj7" if ints[3] == 11 else "7"
    return {"deg": deg, "pc": pc, "name": NOTE[pc] + q, "notes": [root + 48 + r for r in rel]}


def _voice(chords: list[dict]) -> None:
    """Pad için ses yönlendirme: akorları birbirine yakın tutar (en az hareket)."""
    prev = None
    for c in chords:
        n = sorted(c["notes"])
        cands = []
        for inv in range(len(n)):
            v = n[inv:] + [x + 12 for x in n[:inv]]
            for sh in (-12, 0, 12):
                cands.append([x + sh for x in v])
        target = prev if prev is not None else 62
        best = min(cands, key=lambda v: abs(sum(v) / len(v) - target) + (30 if max(v) > 79 or min(v) < 48 else 0))
        c["voiced"] = best
        prev = sum(best) / len(best)


def _bass_pat(style: str, kick: list[int], rng: random.Random) -> list:
    p: list = [None] * 16
    if style == "off":
        for s in (2, 6, 10, 14):
            p[s] = 0
    elif style == "roll":
        for s in range(16):
            if s not in kick:
                p[s] = 12 if (s in (3, 11) and rng.random() < .25) else 0
    elif style == "oct":
        for s in range(0, 16, 2):
            p[s] = 12 if (s // 2) % 2 else 0
    elif style == "sub":
        p[0] = 0
        if rng.random() < .7:
            p[10] = 0
    elif style == "reese":
        p[0] = 0; p[6] = 0; p[10] = 7 if rng.random() < .5 else 0; p[14] = 0 if rng.random() < .5 else None
    elif style == "808":
        p[0] = 0
        if rng.random() < .8:
            p[7] = 0
        p[10] = -5 if rng.random() < .5 else 0
    elif style == "lofi":
        p[0] = 0; p[6] = 0; p[10] = 7
    elif style == "run":
        for s in range(0, 16, 2):
            p[s] = 0
    return p


def _drums(g: dict, m: dict, rng: random.Random) -> dict:
    d = {k: [0.0] * 16 for k in ("kick", "snare", "clap", "chat", "ohat", "perc", "shaker", "ride")}
    for s in g["kick"]:
        d["kick"][s] = 1.0
    for s in g["snare"]:
        d["snare"][s] = 1.0
    for s in g["clap"]:
        d["clap"][s] = 1.0
    if g["chat"] == "8":
        for s in range(0, 16, 2):
            d["chat"][s] = .55 if s % 4 == 0 else .4
    elif g["chat"] == "16":
        for s in range(16):
            d["chat"][s] = (.6, .3, .45, .3)[s % 4]
        if g["name"].startswith("Trap"):
            for s in (12, 13, 14, 15):            # hızlanan roll
                d["chat"][s] = .5 + .1 * (s - 12)
    ghost = .08 + .2 * m["dens"]
    if g["chat"] != "none":
        for s in range(1, 16, 2):
            if d["chat"][s] == 0 and rng.random() < ghost * .5:
                d["chat"][s] = .18
    for s in g["ohat"]:
        d["ohat"][s] = .5
    if g["perc"] == "conga":
        for s in (3, 6, 10, 13):
            if rng.random() < .35 + .4 * m["dens"]:
                d["perc"][s] = .7
    elif g["perc"] == "oriental":
        for s, v in ((0, 1.0), (2, .5), (6, .5), (8, 1.0), (12, .5)):     # maqsum: düm-tek-_-tek-düm-_-tek
            d["perc"][s] = v
    elif g["perc"] == "rim":
        for s in (3, 7, 11, 14):
            if rng.random() < .3 + .4 * m["dens"]:
                d["perc"][s] = .6
    if g["shaker"]:
        for s in range(16):
            d["shaker"][s] = .35 if s % 2 else .2
    if g["ride"]:
        for s in range(0, 16, 2):
            d["ride"][s] = .35
    return d


def _lead(ivs: list[int], root: int, chords: list[dict], g: dict, m: dict, rng: random.Random) -> list[dict]:
    pool = sorted({root + 72 + o * 12 + iv for o in (-1, 0, 1) for iv in ivs})
    tonic = [i for i, x in enumerate(pool) if x % 12 == root % 12 and x >= root + 72][0]
    rhythms = {"sparse": [[(0, 6), (8, 4), (12, 4)], [(0, 8), (10, 6)], [(0, 4), (6, 2), (8, 8)]],
               "mid": [[(0, 3), (3, 3), (6, 2), (8, 4), (12, 2), (14, 2)], [(0, 2), (4, 2), (6, 2), (10, 3), (14, 2)]],
               "dense": [[(s, 2) for s in range(0, 16, 2)], [(0, 3), (3, 1), (4, 2), (6, 2), (8, 3), (11, 1), (12, 2), (14, 2)]]}
    kind = "sparse" if g["name"] in ("Trance", "Melodik Techno", "Progressive House") or m["dens"] < .45 else "dense" if m["dens"] > .75 and g["fam"] == "club" and g["name"] != "Deep House" else "mid"
    out, cur = [], tonic
    for bar in range(4):
        tones = {n % 12 for n in chords[bar % len(chords)]["notes"]}
        for s, l in rng.choice(rhythms[kind]):
            step = rng.choice((-2, -1, -1, 0, 1, 1, 2)) if out else 0
            cur = max(2, min(len(pool) - 3, cur + step))
            if s % 4 == 0:                       # güçlü vuruşta akor sesine yapış
                near = sorted(range(max(0, cur - 3), min(len(pool), cur + 4)), key=lambda i: abs(i - cur))
                cur = next((i for i in near if pool[i] % 12 in tones), cur)
            out.append({"s": bar * 16 + s, "n": pool[cur], "l": l})
    last = out[-1]
    last["n"] = pool[tonic] if rng.random() < .6 else pool[min(len(pool) - 1, tonic + 4)]
    last["l"] = max(last["l"], 4)
    return out


def _arp(rng: random.Random, n_tones: int, g: dict) -> list:
    style = rng.choice(["up", "updown", "skip"])
    seq = {"up": list(range(n_tones + 1)), "updown": list(range(n_tones + 1)) + list(range(n_tones - 1, 0, -1)), "skip": [0, 2, 1, 3, 2, 4][:n_tones + 2]}[style]
    pat = [seq[i % len(seq)] for i in range(16)]
    if g["name"] in ("Synthwave", "Oryantal House"):
        pat = [p if i % 2 == 0 else None for i, p in enumerate(pat)]
    return pat


def _sections(g: dict, m: dict, rng: random.Random) -> list[dict]:
    has = {"arp": g["arp"], "stab": g["stab"], "ride": g["ride"], "ohat": bool(g["ohat"]), "perc": g["perc"] != "none", "shaker": g["shaker"], "clap": bool(g["clap"]), "snare": bool(g["snare"])}
    drums_all = ["kick", "snare", "clap", "chat", "ohat", "perc", "shaker", "ride"]

    def L(*names):
        out = []
        for n in names:
            if n in has and not has[n]:
                continue
            out.append(n)
        return out
    full = L("kick", "snare", "clap", "chat", "ohat", "perc", "shaker", "ride", "bass", "pad", "stab", "lead", "arp", "fx")
    if g["fam"] == "club":
        tr = 2 if g["name"] in ("Trance", "Progressive House", "House") and m["name"] in ("Coşkulu", "Enerjik") and rng.random() < .5 else 0
        return [dict(name="Giriş", kind="intro", bars=8, energy=3, layers=L("kick", "snare", "chat", "perc", "shaker")),
                dict(name="Yapı", kind="build", bars=4, energy=6, layers=L("kick", "snare", "clap", "chat", "perc", "shaker", "pad", "arp", "fx")),
                dict(name="Drop 1", kind="drop", bars=16, energy=min(10, m["energy"] + 1), layers=full),
                dict(name="Mola", kind="break", bars=8, energy=3, layers=L("pad", "lead", "arp", "fx")),
                dict(name="Yapı 2", kind="build", bars=4, energy=7, layers=L("kick", "snare", "clap", "chat", "pad", "arp", "fx")),
                dict(name="Drop 2", kind="drop", bars=16, energy=10, layers=full, tr=tr),
                dict(name="Çıkış", kind="outro", bars=8, energy=3, layers=L("kick", "snare", "chat", "perc", "shaker", "bass"))]
    if g["fam"] == "hip":
        return [dict(name="Giriş", kind="intro", bars=4, energy=3, layers=L("pad", "lead")),
                dict(name="Kıta 1", kind="verse", bars=16, energy=6, layers=L("kick", "clap", "chat", "bass", "pad", "fx")),
                dict(name="Nakarat", kind="drop", bars=8, energy=9, layers=full),
                dict(name="Kıta 2", kind="verse", bars=16, energy=7, layers=L("kick", "clap", "chat", "perc", "bass", "pad", "lead", "fx")),
                dict(name="Nakarat 2", kind="drop", bars=8, energy=10, layers=full),
                dict(name="Çıkış", kind="outro", bars=4, energy=3, layers=L("pad", "lead", "chat"))]
    return [dict(name="Giriş", kind="intro", bars=4, energy=2, layers=L("pad", "chat")),
            dict(name="Döngü A", kind="verse", bars=16, energy=5, layers=L("kick", "snare", "chat", "bass", "pad", "stab", "arp")),
            dict(name="Döngü B", kind="drop", bars=16, energy=7, layers=full),
            dict(name="Mola", kind="break", bars=8, energy=3, layers=L("pad", "lead", "arp", "fx")),
            dict(name="Döngü A'", kind="drop", bars=16, energy=7, layers=full),
            dict(name="Çıkış", kind="outro", bars=4, energy=2, layers=L("pad", "chat", "bass"))]


def _fx_events(secs: list[dict]) -> list[dict]:
    ev, bar = [], 0
    for s in secs:
        if s["kind"] == "build":
            ev.append({"bar": bar, "kind": "riser", "bars": s["bars"]})
        if s["kind"] in ("drop",):
            ev.append({"bar": bar, "kind": "impact", "bars": 1})
        if s["kind"] == "break":
            ev.append({"bar": bar, "kind": "down", "bars": 2})
        bar += s["bars"]
    return ev


def _title(rng: random.Random) -> str:
    return f"{rng.choice(ADJ)} {rng.choice(NOUN)}"


# ------------------------------------------------------------------ besteci
def compose(genre: str = "house", mood: str = "enerjik", bpm=None, key=None, seed=None, scale: str | None = None, style: dict | None = None) -> dict:
    base = GENRES.get(genre)
    if not base:
        raise ValueError(f"Bilinmeyen tür: {genre}. Seçenekler: {', '.join(GENRES)}")
    m = MOODS.get(mood)
    if not m:
        raise ValueError(f"Bilinmeyen ruh hali: {mood}. Seçenekler: {', '.join(MOODS)}")
    seed = _seed(seed)
    rng = random.Random(seed)
    # v0.12 · tarz: şablonun üstüne tohuma bağlı (ya da verilen) tarz değişikliği. Her tohum farklı bir tarz verir.
    st = style if style and style.get("genre", genre) == genre else dj_styles.style_for_seed(seed, genre, base["name"])
    g = {**base, **st["over"]}
    lo, hi = g["bpm"]
    if bpm in (None, ""):
        bpm = round(lo + (hi - lo) * min(1.0, m["bpm"] * .7 + rng.random() * .3))
        bpm = max(lo, min(hi, bpm + st["bpm_shift"]))  # tarz tempoyu tür aralığında kaydırır, aralığı aşmaz
    else:
        try:
            bpm = int(float(bpm))
        except ValueError:
            raise ValueError("BPM sayı olmalı") from None
        if not 60 <= bpm <= 200:
            raise ValueError("BPM 60-200 arasında olmalı")
    if scale:
        if scale not in SCALES:
            raise ValueError(f"Bilinmeyen gam: {scale}. Seçenekler: {', '.join(SCALES)}")
    else:
        pool = [s for s in m["scales"] if s in g["scales"]] or g["scales"]
        scale = rng.choice(pool)
    root = _parse_key(key)
    root = rng.randrange(12) if root is None else root
    sname, ivs = SCALES[scale]
    sev = bool(g["sev"] or (m["sev"] and rng.random() < .7))
    degs = (rng.choice(g["prog"]) * 4)[:4]
    chords = [_chord(root, ivs, d, sev) for d in degs]
    _voice(chords)
    secs = _sections(g, m, rng)
    for sec in secs:  # tarz: giriş, mola ve çıkış uzunlukları değişir
        if sec["kind"] in ("intro", "break", "outro"):
            sec["bars"] = max(4, int(round(sec["bars"] * st["sec_scale"] / 4)) * 4)  # 4 barlık fraz düzeni korunur
    total = sum(s["bars"] for s in secs)
    drums = _drums(g, m, rng)
    bass = {"pat": _bass_pat(g["bass"], g["kick"], rng), "len": g["blen"], "style": g["bass"]}
    lead = _lead(ivs, root, chords, g, m, rng)
    arp = _arp(rng, len(chords[0]["notes"]), g)
    stab = sorted(rng.choice([[3, 6, 10], [2, 5, 8, 11, 14], [3, 7, 11], [6, 14], [0, 3, 6, 10, 12]]))
    bright = m["bright"]
    cam = camelot(root, "major" if scale == "major" else "minor")
    gain = {"kick": .95, "snare": .55, "clap": .6, "chat": .26, "ohat": .24, "perc": .34, "shaker": .2, "ride": .16, "bass": .66 if g["bass"] in ("808", "reese") else .58,
            "pad": .2 + (.06 if m["name"] in ("Sakin", "Melankolik") else 0), "stab": .28, "lead": .28, "arp": .22, "fx": .34}
    mix = {"gain": gain, "sc": g["sc"], "drive": round(.12 + .22 * m["dens"], 2), "rev": round(.18 + .22 * (1 - m["dens"]), 2), "delay": round(.18 + .14 * bright, 2), "lufs": -8 if g["fam"] == "club" else -12 if g["fam"] == "hip" else -14}
    mix["rev"] = round(min(.6, max(0.0, mix["rev"] + st["mix_add"]["rev"])), 2)
    mix["delay"] = round(min(.5, max(0.0, mix["delay"] + st["mix_add"]["delay"])), 2)
    timbre = {"kick": {"f0": g["kt"][0], "f1": g["kt"][1], "decay": g["kt"][2]}, "bass": {"wave": g["bw"], "cut": round(260 + 700 * bright)},
              "lead": {"wave": g["lw"], "cut": round(1400 + 6500 * bright), "detune": 14 if g["name"] == "Trance" else 8}, "pad": {"wave": "saw", "cut": round(700 + 3200 * bright)},
              "arp": {"wave": "triangle" if bright < .5 else "saw", "cut": round(1200 + 5000 * bright)}, "perc": g["perc"]}
    for part in ("bass", "lead", "pad", "arp"):  # tarz: filtre kesimleri
        timbre[part]["cut"] = round(timbre[part]["cut"] * st["cut_mul"])
    dur = total * 4 * 60 / bpm
    acc, cues = 0, []
    for s in secs:
        cues.append({"name": s["name"], "bar": acc, "kind": s["kind"]})
        acc += s["bars"]
    intro, outro = secs[0]["bars"], secs[-1]["bars"]
    energy = max(s["energy"] for s in secs)
    trans = {"club": "bas takası (bass swap) ile 16 bar uzun karışım", "hip": "echo-out ile kısa kesme geçişi", "chill": "uzun cross-fade, 16 bar blend"}[g["fam"]]
    if g["name"] == "Drum & Bass":
        trans = "8 bar kısa blend, drop'ta bas değişimi"
    dj = {"camelot": cam, "compat": camelot_compat(cam), "bpm": bpm, "pitch_range": [round(bpm * .94, 1), round(bpm * 1.06, 1)], "intro_bars": intro, "outro_bars": outro, "energy": energy,
          "cues": cues + [{"name": "Mix-out", "bar": total - outro, "kind": "mixout"}], "transition": trans, "venue": g["ref"]}
    return {"v": 1, "seed": seed, "title": _title(rng), "genre": genre, "genre_name": g["name"], "mood": mood, "mood_name": m["name"], "bpm": bpm, "root": root, "root_name": NOTE[root], "scale": scale, "scale_name": sname,
            "key_name": f"{NOTE[root]} {sname}", "camelot": cam, "swing": g["swing"], "sev": sev, "total_bars": total, "duration": round(dur, 1), "progression": chords, "drums": drums, "bass": bass,
            "lead": lead, "arp": arp, "stab": stab, "sections": secs, "fx_events": _fx_events(secs), "mix": mix, "timbre": timbre, "dj": dj, "story": STORY[mood], "desc": g["desc"], "style": {"id": st["id"], "name": st["name"]}}


# ------------------------------------------------------------------ 80 ajan
# (kısa anahtar, ad soyad, K/E, unvan, katman) · satır metni credits() içinde track'ten üretilir
_R = [
    # 0 · Yönetim & Konsept
    ("ar", "Deniz Aksoy", "K", "Yapımcı Başkan", 0), ("trend", "Kaan Mutlu", "E", "Tür ve Tempo Analisti", 0), ("hist", "Sibel Ergin", "K", "Tür Tarihçisi", 0), ("mood", "Oğuz Tezcan", "E", "Ruh Hali Tasarımcısı", 0),
    ("story", "Lale Bozkurt", "K", "Hikâye Yazarı", 0), ("name", "Tuna Aydoğan", "E", "Başlık Ajanı", 0), ("ref", "Nil Karahan", "K", "Referans Stil Ajanı", 0), ("curve", "Barkın Özkan", "E", "Enerji Planlayıcı", 0),
    ("aud", "Selma Gökçe", "K", "Kitle Analisti", 0), ("clock", "Ufuk Demirtaş", "E", "Süre ve Bütçe Ajanı", 0),
    # 1 · Ritim
    ("kick", "Cüneyt Kalkan", "E", "Kick Tasarımcısı", 1), ("snr", "Burcu Çınar", "K", "Snare / Clap Ajanı", 1), ("chat", "Ozan Kılınç", "E", "Kapalı Hi-hat Ajanı", 1), ("ohat", "Hülya Başaran", "K", "Açık Hi-hat Ajanı", 1),
    ("perc", "Tarık Erdem", "E", "Perküsyon Ajanı", 1), ("shk", "Yaren Koç", "K", "Shaker Ajanı", 1), ("ride", "Sinan Uysal", "E", "Ride / Zil Ajanı", 1), ("swing", "Gamze Aktaş", "K", "Groove ve Swing Ajanı", 1),
    ("fill", "Vedat Çetin", "E", "Fill (Geçiş Davulu) Ajanı", 1), ("dens", "Ceren Yücel", "K", "Davul Yoğunluk Ajanı", 1),
    # 2 · Bas & Armoni
    ("key", "Alper Güler", "E", "Ton Seçici", 2), ("scale", "Esra Kaya", "K", "Gam Ajanı", 2), ("prog", "Fatih Özer", "E", "Akor Dizisi Ajanı", 2), ("voice", "Meltem Aras", "K", "Akor Dizilimi (Voicing) Ajanı", 2),
    ("bass", "Koray Tekin", "E", "Bas Hattı Ajanı", 2), ("sub", "Derya Sevim", "K", "Sub Bas Ajanı", 2), ("boct", "İsmail Şen", "E", "Bas Oktav Ajanı", 2), ("pad", "Pelin Aydın", "K", "Pad Ajanı", 2),
    ("hr", "Rıza Koçak", "E", "Armonik Ritim Ajanı", 2), ("mod", "Tülin Eren", "K", "Modülasyon Ajanı", 2),
    # 3 · Melodi & Ses
    ("lead", "Batuhan Ay", "E", "Lead Melodi Ajanı", 3), ("arp", "Nazlı Cömert", "K", "Arpej Ajanı", 3), ("ctr", "Serkan Dinç", "E", "Karşı Melodi Ajanı", 3), ("pluck", "Özge Taş", "K", "Pluck Ses Ajanı", 3),
    ("stab", "Cem Tanrıverdi", "E", "Akor Vuruşu (Stab) Ajanı", 3), ("hook", "Beril Akgül", "K", "Kanca (Hook) Ajanı", 3), ("ldt", "Utku Balcı", "E", "Lead Ses Tasarımcısı", 3), ("pdt", "Sena Yaman", "K", "Pad Ses Tasarımcısı", 3),
    ("bdt", "Anıl Çakmak", "E", "Bas Ses Tasarımcısı", 3), ("var", "Merve Sönmez", "K", "Motif Çeşitleme Ajanı", 3),
    # 4 · Aranjman
    ("intro", "Taylan Kurt", "E", "Giriş Ajanı", 4), ("build", "Ebru Kandemir", "K", "Yapı (Build-up) Ajanı", 4), ("drop", "Gökhan Ateş", "E", "Drop Ajanı", 4), ("brk", "Hazal Yıldırım", "K", "Mola (Breakdown) Ajanı", 4),
    ("outro", "Yusuf Karaman", "E", "Çıkış Ajanı", 4), ("phr", "İrem Duman", "K", "Cümle (8/16 bar) Ajanı", 4), ("lay", "Selçuk Ayhan", "E", "Katman Ajanı", 4), ("tens", "Aslıhan Polat", "K", "Gerilim Ajanı", 4),
    ("trn", "Doğan Sarı", "E", "Bölüm Geçiş Ajanı", 4), ("loop", "Çiğdem Bulut", "K", "DJ Dostu Döngü Ajanı", 4),
    # 5 · FX & Geçiş
    ("riser", "Barış Keskin", "E", "Riser Ajanı", 5), ("down", "Elçin Tuncer", "K", "Downlifter Ajanı", 5), ("imp", "Ferhat Gür", "E", "Impact Ajanı", 5), ("roll", "Tuğba Okur", "K", "Snare Roll Ajanı", 5),
    ("sweep", "Rüzgar Aslan", "E", "Filtre Süpürme Ajanı", 5), ("rvb", "Sema Çolak", "K", "Reverb Kuyruğu Ajanı", 5), ("dly", "Emir Yaşar", "E", "Delay Ajanı", 5), ("nz", "Duygu Ünal", "K", "Gürültü Dokusu Ajanı", 5),
    ("rev", "Onat Işıklı", "E", "Ters Ses (Reverse) Ajanı", 5), ("gate", "Aysun Kaçar", "K", "Gate / Stutter Ajanı", 5),
    # 6 · Miks & Mastering
    ("lvl", "Murat Sarıkaya", "E", "Seviye Dengeleyici", 6), ("sc", "Nuray Erol", "K", "Sidechain Ajanı", 6), ("eql", "Erdem Bilgin", "E", "Alt Frekans EQ Ajanı", 6), ("eqh", "Songül Uçan", "K", "Üst Frekans EQ Ajanı", 6),
    ("wid", "Alp Çağlar", "E", "Stereo Genişlik Ajanı", 6), ("cmp", "Ahsen Tuna", "K", "Kompresör Ajanı", 6), ("sat", "Kıvanç Soylu", "E", "Saturasyon Ajanı", 6), ("lim", "Rana Yalın", "K", "Limiter Ajanı", 6),
    ("lufs", "Hasan Çınar", "E", "Loudness Hedef Ajanı", 6), ("chk", "Gül Işık", "K", "Master Kontrol Ajanı", 6),
    # 7 · DJ Seti & Yayın
    ("cam", "Ege Demirel", "E", "Camelot Uyum Ajanı", 7), ("min", "Sedef Aksu", "K", "Mix-in Cue Ajanı", 7), ("mout", "Burak Ongun", "E", "Mix-out Cue Ajanı", 7), ("bm", "Müge Özden", "K", "Beatmatch Ajanı", 7),
    ("ord", "Cihan Bayrak", "E", "Set Sıralama Ajanı", 7), ("tstyle", "Tuana Efe", "K", "Geçiş Stili Ajanı", 7), ("crowd", "Remzi Koral", "E", "Kalabalık Okuyucu", 7), ("lp", "Bahar Seçkin", "K", "Loop Noktası Ajanı", 7),
    ("hot", "Mazlum Tosun", "E", "Hot Cue Ajanı", 7), ("rel", "Yasemin Dağ", "K", "Yayın ve Etiket Ajanı", 7),
]
assert len(_R) == 80 and len({r[0] for r in _R}) == 80 and len({r[1] for r in _R}) == 80


def roster_info() -> dict:
    return {"layers": LAYERS, "agents": [{"key": f"dj.{k}", "id": k, "name": n, "gender": g, "role": r, "layer": LAYERS[l], "layer_id": l} for k, n, g, r, l in _R],
            "genres": [{"id": k, "name": v["name"], "bpm": list(v["bpm"]), "desc": v["desc"]} for k, v in GENRES.items()],
            "moods": [{"id": k, "name": v["name"]} for k, v in MOODS.items()], "keys": NOTE, "scales": [{"id": k, "name": v[0]} for k, v in SCALES.items()]}


def _st(pat: list) -> str:
    return ", ".join(str(i + 1) for i, v in enumerate(pat) if v) or "yok"


def _mmss(sec: float) -> str:
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def credits(T: dict) -> list[dict]:
    """80 ajanın bu parçaya gerçek katkısı (her satır parçadaki bir kararı yazar)."""
    g, m, d, mx, tb, dj = GENRES[T["genre"]], MOODS[T["mood"]], T["drums"], T["mix"], T["timbre"], T["dj"]
    S = {s["kind"]: s for s in T["sections"]}
    secs = T["sections"]
    chords = " – ".join(c["name"] for c in T["progression"])
    lo, hi = g["bpm"]
    pos = "alt" if T["bpm"] < lo + (hi - lo) / 3 else "üst" if T["bpm"] > hi - (hi - lo) / 3 else "orta"
    n_lead = len(T["lead"])
    drop = S.get("drop") or secs[1]
    build = S.get("build")
    brk = S.get("break")
    peak = [s for s in secs if s["kind"] == "drop"]
    tr = next((s.get("tr", 0) for s in secs if s.get("tr")), 0)
    bar_s = 4 * 60 / T["bpm"]
    nb = sum(v is not None for v in T["bass"]["pat"])
    swing_p = round(T["swing"] * 100)
    fills = [s["name"] for s in secs if s["kind"] in ("build", "drop")]
    pitch = dj["pitch_range"]
    cues = {c["name"]: c["bar"] + 1 for c in dj["cues"]}
    sc_names = {"club": "kulüp", "hip": "hip-hop", "chill": "chill"}
    L = {
        "ar": f"Parça «{T['title']}»: {g['name']}, {T['bpm']} BPM, {T['key_name']}, ruh hali {m['name'].lower()}. Toplam {T['total_bars']} bar, {_mmss(T['duration'])}.",
        "trend": f"{g['name']} için tempo aralığı {lo}-{hi} BPM; seçilen {T['bpm']} BPM bu aralığın {pos} kısmında" + ("" if lo <= T["bpm"] <= hi else " (aralık dışı, elle seçildi)") + ".",
        "hist": f"{g['name']} kimliği: {g['desc']}.",
        "mood": f"Ruh hali «{m['name']}»: gam {T['scale_name']}, parlaklık %{round(m['bright'] * 100)}, yoğunluk %{round(m['dens'] * 100)}, hedef enerji {m['energy']}/10.",
        "story": f"Hikâye: {T['story']}.",
        "name": f"Başlık «{T['title']}»; tohum {T['seed']} (aynı tohumla aynı parça yeniden üretilir).",
        "ref": f"Kullanım yeri: {dj['venue']}. Referans bir sanatçı değil, bir ortam; hiçbir hazır eser kopyalanmadı.",
        "curve": "Enerji eğrisi: " + " → ".join(f"{s['name']} {s['energy']}" for s in secs) + ".",
        "aud": f"Kitle: {sc_names[g['fam']]} dinleyicisi; en yüksek enerji {dj['energy']}/10, parça {len(peak)} doruk içeriyor.",
        "clock": f"Süre: {T['total_bars']} bar × {bar_s:.2f} sn = {_mmss(T['duration'])}; giriş {dj['intro_bars']} bar, çıkış {dj['outro_bars']} bar.",
        "kick": f"Kick adımları (16'lıkta): {_st(d['kick'])}; ses {tb['kick']['f0']}→{tb['kick']['f1']} Hz, {int(tb['kick']['decay'] * 1000)} ms.",
        "snr": ("Clap " + _st(d["clap"]) if any(d["clap"]) else "") + (" · " if any(d["clap"]) and any(d["snare"]) else "") + ("Snare " + _st(d["snare"]) if any(d["snare"]) else "") + " adımlarında.",
        "chat": "Kapalı hi-hat: " + ("yok" if not any(d["chat"]) else f"{sum(v > 0 for v in d['chat'])} vuruş/bar, adımlar {_st(d['chat'])}") + ".",
        "ohat": "Açık hi-hat: " + (f"{_st(d['ohat'])}. adımlarda, ofbit nefes alma" if any(d["ohat"]) else "bu türde kullanılmadı, alan boş bırakıldı") + ".",
        "perc": {"conga": f"Konga tarzı perküsyon, adımlar {_st(d['perc'])}.", "oriental": "Darbuka maqsum kalıbı: düm-tek-_-tek-düm-_-tek (adım 1,3,7,9,13).", "rim": f"Rim / tık perküsyonu, adımlar {_st(d['perc'])}.", "none": "Bu türde perküsyon katmanı yok, ritim sade bırakıldı."}[tb["perc"]],
        "shk": "Shaker: " + ("16'lık sürekli akış, tek adımlar vurgulu" if any(d["shaker"]) else "kullanılmadı") + ".",
        "ride": "Ride / zil: " + (f"sekizlikler, yalnız doruk bölümlerinde ({_st(d['ride'])})" if any(d["ride"]) else "bu türde yok") + ".",
        "swing": f"Swing %{swing_p}" + (": tek 16'lıklar geriye çekildi, groove gevşedi" if swing_p else ": düz ızgara, makine gibi sıkı") + ".",
        "fill": f"Fill: {', '.join(fills)} bölümlerinin son barında, build'lerde son 2 barda hızlanan snare/clap rolü.",
        "dens": f"Davul yoğunluğu: giriş {len(secs[0]['layers'])} katman, doruk {len(drop['layers'])} katman; yoğunluk %{round(m['dens'] * 100)}.",
        "key": f"Ton: {T['root_name']}; Camelot {T['camelot']}" + (" (hicaz için yaklaşık karşılık)" if T["scale"] == "hicaz" else "") + ".",
        "scale": f"Gam: {T['scale_name']} ({', '.join(NOTE[(T['root'] + i) % 12] for i in SCALES[T['scale']][1])}).",
        "prog": f"Akor dizisi (4 bar döngü): {chords}" + (" · 7'li akorlar" if T["sev"] else "") + ".",
        "voice": "Akorlar en az hareketle bağlandı: " + " → ".join(f"{c['name']} [{', '.join(NOTE[n % 12] for n in c['voiced'])}]" for c in T["progression"][:3]) + " …",
        "bass": f"Bas kalıbı «{T['bass']['style']}»: {nb} nota/bar, adımlar {_st(T['bass']['pat'])}.",
        "sub": f"Sub katmanı: ana basın altında sinüs, kök nota {T['progression'][0]['name']} ({NOTE[T['progression'][0]['pc']]}2).",
        "boct": "Bas oktavı: " + (f"{sum(v == 12 for v in T['bass']['pat'])} oktav zıplaması/bar" if any(v == 12 for v in T["bass"]["pat"]) else "oktav yok, bas kök notada kalır") + ".",
        "pad": f"Pad: her barda akor, {tb['pad']['wave']} dalga, kesim {tb['pad']['cut']} Hz; yavaş giriş.",
        "hr": f"Armonik ritim: her akor 1 bar, döngü {len(T['progression'])} bar; bölümler 4'ün katı.",
        "mod": (f"Modülasyon: Drop 2 {tr} yarım ses yukarı taşındı (taze his)." if tr else "Modülasyon yok: ton parça boyunca sabit, DJ karışımı kolay."),
        "lead": f"Lead melodi: 4 bar, {n_lead} nota; güçlü vuruşlar akor sesine yapışık, sonuncu nota ana ses ya da beşli.",
        "arp": ("Arpej: 16'lık, " + f"{sum(v is not None for v in T['arp'])} nota/bar, akor seslerinde dolaşır." if g["arp"] else "Bu türde arpej kullanılmadı."),
        "ctr": "Karşı melodi: bu sürümde lead'in boşluklarını pad ve arpej doldurur; ayrı hat eklenmedi.",
        "pluck": f"Pluck: arpej sesi {tb['arp']['wave']}, kesim {tb['arp']['cut']} Hz, kısa bozunum.",
        "stab": ("Akor vuruşları: adımlar " + ", ".join(str(s + 1) for s in T["stab"]) + "." if g["stab"] else "Akor vuruşu bu türde yok."),
        "hook": f"Kanca: lead 4 barlık cümleyi her döngüde tekrar eder; ilk nota {NOTE[T['lead'][0]['n'] % 12]}, bitiş notası {NOTE[T['lead'][-1]['n'] % 12]}.",
        "ldt": f"Lead sesi: {tb['lead']['wave']}, ±{tb['lead']['detune']} sent detune, kesim {tb['lead']['cut']} Hz.",
        "pdt": f"Pad sesi: üç katmanlı {tb['pad']['wave']}, geniş reverb gönderimi %{round(mx['rev'] * 100)}.",
        "bdt": f"Bas sesi: {tb['bass']['wave']} + sinüs alt katman, kesim {tb['bass']['cut']} Hz, hızlı filtre vuruşu.",
        "var": "Çeşitleme: Drop 2" + (f" {tr} yarım ses yukarıda" if tr else " aynı motifle ama daha çok katmanla") + "; her 4 barda akor değişir.",
        "intro": f"Giriş {secs[0]['bars']} bar: " + ", ".join(secs[0]["layers"]) + " (DJ'in karıştırması için bas ve melodi yok).",
        "build": ("Yapı: " + ", ".join(f"{s['name']} {s['bars']} bar" for s in secs if s["kind"] == "build") + "; kick sürer, pad ve arpej katılır, riser yükselir." if build else "Bu parçada ayrı yapı bölümü yok."),
        "drop": f"Drop: {', '.join(s['name'] + ' ' + str(s['bars']) + ' bar' for s in peak)}; tüm katmanlar ({len(drop['layers'])}) birlikte.",
        "brk": (f"Mola {brk['bars']} bar: kick ve bas çekildi, pad + lead kaldı; nefes payı." if brk else "Bu parçada mola yok."),
        "outro": f"Çıkış {secs[-1]['bars']} bar: ritim katmanları kalır, melodi çekilir; sonraki parçaya karışım alanı.",
        "phr": f"Cümleleme: tüm bölümler 4'ün katı ({', '.join(str(s['bars']) for s in secs)} bar), DJ'ler için 8/16 bar kuralı korundu.",
        "lay": "Katman sırası: " + " → ".join(f"{s['name']}[{len(s['layers'])}]" for s in secs) + ".",
        "tens": f"Gerilim: en yüksek enerji {dj['energy']}/10; mola sonrası yapı (enerji {secs[4]['energy'] if len(secs) > 4 else secs[-1]['energy']}) ikinci doruğa hazırlar.",
        "trn": f"{len(T['fx_events'])} FX olayı bölüm sınırlarına bağlandı: " + ", ".join(sorted({e['kind'] for e in T['fx_events']})) + ".",
        "loop": f"DJ dostu: {dj['intro_bars']} bar vokalsiz/melodisiz giriş ve {dj['outro_bars']} bar çıkış; döngüye alınabilir.",
        "riser": (f"Riser: {', '.join(str(e['bar'] + 1) + '. bardan ' + str(e['bars']) + ' bar' for e in T['fx_events'] if e['kind'] == 'riser')}." if any(e["kind"] == "riser" for e in T["fx_events"]) else "Bu parçada riser yok."),
        "down": ("Downlifter: " + ", ".join(f"{e['bar'] + 1}. barda" for e in T["fx_events"] if e["kind"] == "down") + " moladan önce düşüş." if any(e["kind"] == "down" for e in T["fx_events"]) else "Downlifter yok."),
        "imp": ("Impact: " + ", ".join(f"{e['bar'] + 1}" for e in T["fx_events"] if e["kind"] == "impact") + ". barlarda drop vuruşu (düşen sinüs + patlama)." if any(e["kind"] == "impact" for e in T["fx_events"]) else "Impact yok."),
        "roll": "Snare roll: build bölümlerinin son 2 barı; önce sekizlik, sonra 16'lık, hız ve ses artar.",
        "sweep": f"Filtre süpürme: riser bant geçiren filtre 300 → 9000 Hz; arpej kesimi enerjiye bağlı.",
        "rvb": f"Reverb: {round(1.8, 1)} sn kuyruk, gönderim %{round(mx['rev'] * 100)}; pad, lead ve clap'e.",
        "dly": f"Delay: noktalı sekizlik (3/16 = {round(60 / T['bpm'] * .75 * 1000)} ms), geri besleme %35, gönderim %{round(mx['delay'] * 100)}.",
        "nz": "Gürültü dokusu: hi-hat, shaker ve riser beyaz gürültüden sentezlenir; hazır örnek (sample) yok.",
        "rev": "Ters ses: bu sürümde riser, ters kuyruk işini görür; ayrı reverse örneği kullanılmadı.",
        "gate": ("Gate / stutter: " + ("Trance'te lead notaları kısa kesik" if T["genre"] == "trance" else "bu türde gate uygulanmadı") + "."),
        "lvl": "Seviyeler: " + ", ".join(f"{k} {round(v * 100)}" for k, v in list(mx["gain"].items())[:6]) + " … (kick en önde).",
        "sc": f"Sidechain: kick vurunca müzik yolu %{round(mx['sc'] * 100)} kısılır, 180 ms'de geri gelir" + (" (pompalama hissi)" if mx["sc"] >= .5 else " (hafif)") + ".",
        "eql": "Alt EQ: kick ve bas aynı bandı paylaşır; sidechain çakışmayı çözer, pad alt frekansı sınırlı.",
        "eqh": f"Üst EQ: hi-hat 7 kHz üstü, lead kesimi {tb['lead']['cut']} Hz; parlaklık %{round(m['bright'] * 100)}.",
        "wid": "Stereo: kick, bas ve ana lead merkezde; pad ve reverb kuyruğu geniş.",
        "cmp": "Kompresör: master'da eşik −12 dB, oran 3.5:1, hızlı bırakma (180 ms).",
        "sat": f"Saturasyon: master'da yumuşak tanh kırpma, sürüş %{round(mx['drive'] * 100)}.",
        "lim": "Limiter: pik koruması için kompresör sonrası yumuşak sınır; WAV'da tepe %95'e normalize edilir.",
        "lufs": f"Hedef yüksek ses: yaklaşık {mx['lufs']} LUFS ({sc_names[g['fam']]} standardı); ölçüm gerçek dosyada yapılmadı, hedeftir.",
        "chk": f"Kontrol: {len(secs)} bölüm, {T['total_bars']} bar, {len(T['progression'])} akor, 80/80 ajan katkısı; kırpma riski tanh sınırıyla önlenir.",
        "cam": f"Camelot {T['camelot']}; uyumlu geçişler: {', '.join(dj['compat'][1:])}.",
        "min": f"Mix-in: {cues.get('Giriş', 1)}. bar; ilk {dj['intro_bars']} bar yalnız ritim, sonraki parçanın çıkışıyla örtüşür.",
        "mout": f"Mix-out: {cues.get('Mix-out', T['total_bars'] - dj['outro_bars'] + 1)}. bar; son {dj['outro_bars']} bar ritim katmanları.",
        "bm": f"Beatmatch: {T['bpm']} BPM; pitch ±%6 ile {pitch[0]}–{pitch[1]} BPM arasında uyum.",
        "ord": f"Set konumu: enerji {dj['energy']}/10 → " + ("açılış/ısınma" if dj["energy"] <= 5 else "orta bölüm" if dj["energy"] <= 8 else "doruk (peak-time)") + " için uygun.",
        "tstyle": f"Geçiş stili: {dj['transition']}.",
        "crowd": f"Kalabalık: " + ("dans temposu, ayakta tutar" if T["bpm"] >= 120 else "yavaş tempo, sohbet ve dinlenme alanı") + f"; en güçlü an {cues.get(peak[0]['name'], 1)}. bar.",
        "lp": f"Loop noktaları: giriş (1–{dj['intro_bars']}. bar) ve çıkış ({cues.get('Mix-out', 1)}. bardan sonu) 8 bar döngüye uygun.",
        "hot": "Hot cue: " + ", ".join(f"{c['name']} {c['bar'] + 1}" for c in dj["cues"]) + ".",
        "rel": f"Dosya adı: {T['title'].replace(' ', '_')}_{T['bpm']}bpm_{T['camelot']}.wav · etiketler: {T['genre_name']}, {T['mood_name']}, {T['key_name']}.",
    }
    out = []
    for k, name, gdr, role, layer in _R:
        out.append({"key": f"dj.{k}", "id": k, "name": name, "gender": gdr, "role": role, "layer": LAYERS[layer], "layer_id": layer, "text": L[k].replace("  ", " ").strip()})
    return out


def make(genre="house", mood="enerjik", bpm=None, key=None, seed=None, scale=None) -> dict:
    T = compose(genre, mood, bpm, key, seed, scale)
    return {"track": T, "credits": credits(T), "layers": LAYERS}


# ------------------------------------------------------------------ DJ seti planı
ARC = {4: [5, 7, 9, 6], 5: [4, 6, 8, 9, 6], 6: [4, 5, 7, 9, 8, 5], 8: [3, 4, 6, 7, 9, 10, 8, 5]}
NEIGH = {"house": ["house", "deep", "tech", "progressive"], "deep": ["deep", "house", "afro"], "tech": ["tech", "house", "techno"], "techno": ["techno", "tech", "melodic"], "melodic": ["melodic", "techno", "progressive"],
         "trance": ["trance", "progressive"], "progressive": ["progressive", "house", "melodic", "trance"], "dnb": ["dnb"], "afro": ["afro", "deep", "oriental"], "oriental": ["oriental", "afro", "house"],
         "trap": ["trap"], "lofi": ["lofi", "synthwave"], "synthwave": ["synthwave", "lofi"]}


def _mood_for(energy: int) -> str:
    return "sakin" if energy <= 4 else "melankolik" if energy == 5 else "gizemli" if energy == 6 else "karanlik" if energy == 7 else "enerjik" if energy == 8 else "coskulu"


def plan_set(n: int = 6, genre: str = "house", mood: str | None = None, seed=None, bpm=None) -> dict:
    """Camelot çarkında uyumlu komşu tonlara geçen, enerjisi yükselip inen DJ seti. Her parça make() ile aynı tohumdan yeniden üretilir."""
    if genre not in GENRES:
        raise ValueError(f"Bilinmeyen tür: {genre}")
    if mood and mood not in MOODS:
        raise ValueError(f"Bilinmeyen ruh hali: {mood}")
    n = max(2, min(8, int(n)))
    arc = ARC.get(n) or [min(10, 4 + i) for i in range(n)]
    rng = random.Random(_seed(seed))
    first = compose(genre, mood or _mood_for(arc[0]), bpm, None, rng.randrange(10**9))
    cam, cur_bpm, items, prev = first["camelot"], first["bpm"], [], None
    for i in range(n):
        gid = genre if i == 0 or rng.random() < .65 else rng.choice([x for x in NEIGH[genre]])
        lo, hi = GENRES[gid]["bpm"]
        b = cur_bpm if i == 0 else max(lo, min(hi, cur_bpm + rng.choice((-2, -1, 0, 1, 2))))
        pc, sc = camelot_to_key(cam)
        md = mood or _mood_for(arc[i])
        T = compose(gid, md, b, pc, rng.randrange(10**9), sc)
        rel = ""
        if prev:
            pn, pl = int(prev["camelot"][:-1]), prev["camelot"][-1]
            n2, l2 = int(T["camelot"][:-1]), T["camelot"][-1]
            rel = ("aynı ton" if prev["camelot"] == T["camelot"] else "çarkta yan komşu (+1/−1), uyumlu" if pl == l2 else "majör/minör eş (aynı numara), uyumlu")
            rel = f"{prev['camelot']} → {T['camelot']}: {rel}; BPM {prev['bpm']} → {T['bpm']} (pitch ayarıyla eşlenir); {prev['dj']['transition']}"
        items.append({"i": i + 1, "seed": T["seed"], "genre": gid, "mood": md, "bpm": T["bpm"], "key": T["root"], "scale": T["scale"], "title": T["title"], "key_name": T["key_name"], "camelot": T["camelot"],
                      "energy": arc[i], "duration": T["duration"], "transition_in": rel})
        prev, cur_bpm = T, T["bpm"]
        cam = rng.choice(camelot_compat(T["camelot"])[1:] if rng.random() < .85 else camelot_compat(T["camelot"])[:1])
    return {"n": n, "items": items, "total": round(sum(x["duration"] for x in items), 1), "note": "Karışımlar planlıdır; uygulama parçaları ardışık çalar. Gerçek beatmatch için WAV'ları DJ yazılımına aktarın."}
