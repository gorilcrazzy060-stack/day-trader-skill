"""v0.9 · DJ Üretim Hattı: yayın ajanları (Short kırpıcı, kapak, başlık, bölüm, etiket, telif, QC, dağıtım).

Bu modül saf Python'dır (ağ, tarayıcı, ffmpeg yok). Ses render'ı tools/dj_produce.py içinde,
mevcut tarayıcı ses motoru (static/dj.js → djWav) üzerinden yapılır. Hiçbir ses örneği (sample),
başka sanatçının eseri ya da dış servis kullanılmaz: her şey dj_studio.py'nin kurallarıyla sentezlenir.
"""
from __future__ import annotations

from app.services import dj_studio as dj

# (kısa anahtar, ad, unvan, katman) — 80 ajanın yanına eklenen 8 yayın ajanı.
YAYIN_AJANLAR = [
    ("kirpici", "Kerem", "Short kırpıcı", "Yayın & Video"),
    ("kapak", "Selin", "Kapak tasarımcısı", "Yayın & Video"),
    ("baslik", "Mert", "Başlık yazarı", "Yayın & Video"),
    ("bolum", "Derya", "Bölüm (chapter) editörü", "Yayın & Video"),
    ("etiket", "Lale", "Etiket & açıklama ajanı", "Yayın & Video"),
    ("telif", "Onur", "Telif & özgünlük denetçisi", "Yayın & Video"),
    ("qc", "Ali", "Kalite kontrol (QC)", "Yayın & Video"),
    ("dagitim", "Nil", "Dağıtım planlayıcı", "Yayın & Video"),
]

# Türe göre kapak rengi (dj.js'deki DJ_LCOL paletiyle uyumlu, sabit).
GENRE_HEX = {
    "house": "#f59e0b", "deep": "#06b6d4", "tech": "#22c55e", "techno": "#ef4444", "melodic": "#a855f7",
    "trance": "#3b82f6", "progressive": "#ec4899", "dnb": "#eab308", "afro": "#f97316", "oriental": "#d97706",
    "trap": "#dc2626", "lofi": "#94a3b8", "synthwave": "#e879f9",
}

SHORT_SEC = 45.0  # YouTube Shorts üst sınırı 60 sn; 45 sn güvenli, dikkat tutan uzunluk.


def mmss(sec: float) -> str:
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}"


def bar_sec(T: dict) -> float:
    return 4 * 60 / T["bpm"]


def sections_timed(T: dict) -> list[dict]:
    """Her bölümün başlangıç saniyesi (bar sayısından)."""
    out, acc = [], 0
    bs = bar_sec(T)
    for s in T["sections"]:
        out.append({"name": s["name"], "kind": s["kind"], "start": acc * bs, "bars": s["bars"]})
        acc += s["bars"]
    return out


def short_window(T: dict, length: float = SHORT_SEC) -> tuple[float, float]:
    """Kırpıcı ajan: ilk drop'un 2 bar öncesinden başlar (kick/gerilim dahil), en fazla `length` sn alır."""
    secs = sections_timed(T)
    drop = next((s for s in secs if s["kind"] == "drop"), secs[0])
    start = max(0.0, drop["start"] - 2 * bar_sec(T))
    total = T["total_bars"] * bar_sec(T)
    length = min(length, max(5.0, total - start))
    return start, length  # yuvarlama yok: bar hizalaması kaymasın; çıktı biçiminde yuvarlanır


def chapters(T: dict) -> list[tuple[str, str]]:
    """Bölüm editörü: YouTube açıklaması için (zaman, ad) listesi. YouTube ilk damganın 0:00 olmasını ister."""
    secs = sections_timed(T)
    out = [("0:00", secs[0]["name"])]
    for s in secs[1:]:
        out.append((mmss(s["start"]), s["name"]))
    return out


def tags(T: dict) -> list[str]:
    base = ["DJ", "techno" if T["genre"] in ("techno", "melodic", "tech") else "electronic", T["genre_name"].lower().replace(" ", ""),
            T["mood_name"].lower(), f"{T['bpm']}bpm", T["key_name"].lower().replace(" ", ""), "özgün", "sentez", "dj set", "beats"]
    seen, res = set(), []
    for t in base:
        if t and t not in seen:
            seen.add(t)
            res.append(t)
    return res[:15]


def titles(T: dict) -> dict:
    """Başlık ajanı: uzun (YouTube) ve kısa (Short) başlık. Kelime sayısı sınırlı tutulur."""
    yt = f"{T['title']} | {T['genre_name']} · {T['bpm']} BPM · {T['camelot']} ({T['mood_name']})"
    sh = f"{T['title']} — {T['genre_name']} {T['bpm']} BPM #shorts"
    return {"youtube": yt[:100], "short": sh[:100]}


def hashtags(T: dict) -> str:
    g = T["genre_name"].replace(" / ", "").replace(" ", "").replace("&", "")
    return f"#DJ #{g} #{T['bpm']}BPM #shorts"


def publish_pack(T: dict, cfg: dict | None = None) -> dict:
    """Tüm yayın ajanlarını çalıştırır; her ajanın satırı parçadaki gerçek bir karardan yazılır."""
    cfg = cfg or {}
    start, length = short_window(T, cfg.get("short_sec", SHORT_SEC))
    secs = sections_timed(T)
    drop = next((s for s in secs if s["kind"] == "drop"), secs[0])
    ch = chapters(T)
    tt = titles(T)
    hx = GENRE_HEX.get(T["genre"], "#38bdf8")
    desc_lines = [
        f"{T['title']} — {T['genre_name']} ({T['mood_name']}), {T['bpm']} BPM, {T['key_name']} (Camelot {T['camelot']}).",
        f"{T['desc'][:1].upper()}{T['desc'][1:]}.",
        "",
        "Bölümler:",
        *[f"{t} {n}" for t, n in ch],
        "",
        "Üretim notu: Bu parça özgün olarak sentezlenmiştir. Hazır örnek (sample), başka sanatçının eseri veya telifli ses kullanılmadı. "
        "Müzik kural tabanlı bir besteci ve tarayıcıda ses sentezi ile üretildi (yapay zekâ müzik modeli değildir, vokal yoktur).",
        f"Karışım notu: {T['dj']['transition']}. Mekân: {T['dj']['venue']}.",
        "",
        hashtags(T),
    ]
    rights_ok = True  # sentez: sample/telif yok; üretim hattı harici ses dosyası kabul etmez.
    agents = {
        "kirpici": f"Short: {mmss(start)}–{mmss(start + length)} arası ({length:.0f} sn), «{drop['name']}» girişinden 2 bar önce başlıyor.",
        "kapak": f"Kapak: {T['genre_name']} rengi {hx}, başlık «{T['title']}», {T['bpm']} BPM ve {T['camelot']} etiketi.",
        "baslik": f"YouTube başlığı ({len(tt['youtube'])} karakter): «{tt['youtube']}».",
        "bolum": f"{len(ch)} bölüm damgası üretildi; ilk damga 0:00, son bölüm {ch[-1][0]} ({ch[-1][1]}).",
        "etiket": f"{len(tags(T))} etiket ve {len(hashtags(T).split())} hashtag; tür, ruh hali ve tempo etiketleri.",
        "telif": ("Özgün sentez: örnek/sample yok, dış ses yok. Telif riski görünmüyor." if rights_ok else "Telif kontrolü başarısız."),
        "qc": "Render sonrası kontrol: süre, ses kanalı ve çözünürlük ffprobe ile ölçülecek.",
        "dagitim": "Önerilen sıra: önce Short, 24 saat sonra tam YouTube videosu (Short kanala çekim sağlar).",
    }
    return {
        "titles": tt,
        "description": "\n".join(desc_lines),
        "chapters": [{"time": t, "name": n} for t, n in ch],
        "tags": tags(T),
        "hashtags": hashtags(T),
        "short": {"start": start, "length": length, "drop": drop["name"], "caption": f"{T['title']} · {T['genre_name']} {T['bpm']} BPM #shorts"},
        "color": hx,
        "agents": [{"key": k, "name": n, "role": r, "line": agents[k]} for k, n, r, _ in YAYIN_AJANLAR],
    }


def roster() -> dict:
    """Yayın ekibi kadrosu (arayüz için)."""
    return {"agents": [{"key": k, "name": n, "role": r, "layer": ly} for k, n, r, ly in YAYIN_AJANLAR]}


def publish(genre: str = "house", mood: str = "enerjik", bpm=None, key=None, seed=None, scale=None, short_sec: float = SHORT_SEC) -> dict:
    """Bir parçayı besteler ve yayın paketini (ses render'ı olmadan) döndürür."""
    if not isinstance(short_sec, (int, float)) or not 5 <= short_sec <= 60:
        raise ValueError("Short süresi 5-60 sn arasında olmalı")
    T = dj.compose(genre, mood, bpm, key, seed, scale)
    return {"track": T, "publish": publish_pack(T, {"short_sec": float(short_sec)}), "roster": roster()["agents"]}
