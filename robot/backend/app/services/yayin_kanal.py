"""YouTube'da yeni yayınlanan her video, açıklaması ve bağlantılarıyla herkese açık kanala bir kez gider (kullanıcı 30.12.2026'da istedi).

Kaynak: kanalın açık yayın akışı (anahtar gerekmez). TikTok'un böyle açık bir akışı yok, bu yüzden TikTok için profil bağlantısı yazılır."""
from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

from app.services import kanal_video, telegram_link as tl

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UCJWXG5iV33dwM-iH3Ziz8_Q"
TIKTOK = "https://www.tiktok.com/@crazzygoril"
APP = "global-ai-trading.onrender.com"            # kullanıcı istemiyor: uygulama bağlantısı kanala yazılmaz
START = 1798619400                  # 30.12.2026 11:30 TSİ: önceki videolar topluca dökülmez
# START'tan önce çıkıp kanala düşmeyenler: YouTube'da hâlâ duruyorsa gider. kimlik -> TikTok videosu
PAST = {"TFZ-2Y9q--M": "7724656248192371989", "n98vjqCJQ98": "7724710910576610568", "0PNpJPwzV8A": "7724834618771393812"}
# başlık -> video dosyası: bilinirse videonun kendisi, bilinmezse YouTube önizlemesi gider
FILES = {
    "NVIDIA %2,9 düştü, sonra ne oldu?": "2045270915865940569", "Yatırımcı neye bakar? 4 şey": "17813281838317490118", "Stop nedir? 🦍": "9676681109278886008",
    "Borsa saatleri: en hareketli 4 saat ⏰": "15919092851108579616", "Kaldıraç nedir? 🦍": "15854755739788579596", "Destek nedir, direnç nedir? 🦍": "9339718937124481025",
    "Trend nedir? 🦍": "2363109091148223801", "Kâr al nedir? 🦍": "7312237035918241159", "Makas nedir? 🦍": "16131504043509306799", "Enflasyon verisi nasıl okunur? 🦍": "14879345573681043885",
}
# TikTok'a planlı videolar: YouTube'a çıkmasa da saatinden 10 dk sonra gider. (TSİ saati, başlık, yazı, TikTok)
PLAN = tuple((datetime.fromisoformat(d + "+03:00").timestamp() + 600, t, x, k) for d, t, x, k in (
    ("2026-12-30T16:00:00", "Borsa saatleri: en hareketli 4 saat ⏰", "10.00 BIST, 16.30 ABD verileri, 17.30 ABD borsası, 22.00 Fed saati.\n\nSen en çok hangi saatte bakıyorsun?", f"{TIKTOK}/video/7725082016370984978"),
    ("2026-12-31T00:00:00", "Kaldıraç nedir? 🦍", "Az parayla büyük işlem açmaktır. Kazancı büyüttüğü kadar kaybı da büyütür.\n\nSen kullanır mısın?", TIKTOK),
    ("2027-01-01T00:00:00", "Destek nedir, direnç nedir? 🦍", "Fiyatın daha önce durduğu ve zorlandığı bölgeler. Ama duvar değil, kırılabilir!\n\nSen önce neye bakarsın?", TIKTOK),
    ("2027-01-02T00:00:00", "Trend nedir? 🦍", "Fiyatın genel gidişidir. Tepeler ve dipler yükseliyorsa yukarı, alçalıyorsa aşağı.\n\nSen hangi grafiğe bakıyorsun?", TIKTOK),
    ("2027-01-03T00:00:00", "Kâr al nedir? 🦍", "Fiyat hedefe gelince işlemi kapatan emirdir.\n\nSen kârı ne zaman alırsın?", TIKTOK),
    ("2027-01-04T00:00:00", "Makas nedir? 🦍", "Alış ve satış fiyatı arasındaki farktır. Çok işlem, çok masraf!\n\nSen günde kaç işlem yapıyorsun?", TIKTOK),
    ("2027-01-05T00:00:00", "Enflasyon verisi nasıl okunur? 🦍", "Önce beklentiye bakılır, asıl hareketi sürpriz yapar.\n\nSen veri gününde ne yaparsın?", TIKTOK),
))
EVERY = 180
END = "Bilgi amaçlıdır."
NS = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
ST: dict = {"son": None, "gorulen": 0, "giden": 0, "hata": None}
_AT = {"t": 0.0}


def _read() -> bytes:
    with urllib.request.urlopen(urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as r:  # noqa: S310 (sabit https adresi)
        return r.read(1_000_000)


def parse(raw: bytes) -> list[dict]:
    """Eskiden yeniye videolar."""
    out = []
    for e in ET.fromstring(raw).findall("a:entry", NS):  # noqa: S314 (sabit adres, boyut sınırlı)
        link = e.find("a:link", NS)
        out.append({"id": e.findtext("y:videoId", "", NS), "title": e.findtext("a:title", "", NS), "url": link.get("href") if link is not None else "",
                    "text": e.findtext("m:group/m:description", "", NS) or "", "ts": datetime.fromisoformat(e.findtext("a:published", "", NS)).timestamp()})
    return sorted((v for v in out if v["id"]), key=lambda v: v["ts"])


def _title(v: dict) -> str:
    return re.sub(r"\s*#\w+", "", v["title"]).strip()


def message(v: dict, limit: int = 2500) -> str:
    title, tiktok = _title(v), f"{TIKTOK}/video/{PAST[v['id']]}" if v["id"] in PAST else TIKTOK
    lines = [x.rstrip() for x in v["text"].split("\n") if not re.fullmatch(r"\s*(#\w+\s*)+", x) and not x.strip().startswith(END[:-1]) and APP not in x and not x.strip().startswith("TikTok:")]
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:limit]
    url = v["url"] or f"https://www.youtube.com/watch?v={v['id']}"
    return "\n\n".join(x for x in (f"🎬 {title}", body, f"▶️ YouTube: {url}\n🎵 TikTok: {tiktok}", END) if x)


def _plan(now: float) -> str | None:
    """Saati geçmiş (en çok altı saat) ve YouTube'dan henüz gelmemiş planlı video."""
    done = tl.marks().get("yayin") or []
    p = next((p for p in PLAN if p[0] <= now < p[0] + 21600 and p[1] not in done), None)
    if not p:
        return None
    t = f"🎬 {p[1]}\n\n{p[2]}\n\n🎵 TikTok: {p[3]}\n\n{END}"
    tl.mark(yayin=[*done, p[1]][-60:])
    try:
        kanal_video.send(FILES[p[1]], 1080, 1920, t)
    except (tl.TgError, OSError) as e:
        if isinstance(e, OSError) or e.code:
            tl.mark(yayin=done)
        ST["hata"] = str(e) if isinstance(e, tl.TgError) else "Video indirilemedi, birazdan tekrar denenecek"
        raise tl.TgError(ST["hata"]) from None
    ST["giden"] += 1
    return t


def tick(now: float) -> str | None:
    """Yeni video varsa birini yollar."""
    if now < _AT["t"] or not tl.public():
        return None
    _AT["t"] = now + EVERY
    if t := _plan(now):
        return t
    try:
        got = parse(_read())
    except (OSError, ET.ParseError, ValueError) as e:
        ST["hata"] = f"YouTube akışı okunamadı ({getattr(e, 'code', None) or type(e).__name__})"
        return None
    ST.update(son=round(now), gorulen=len(got), hata=None)
    done = tl.marks().get("yayin") or []
    planned = {p[1] for p in PLAN}
    new = [v for v in got if (v["ts"] > START or v["id"] in PAST) and v["id"] not in done and not (_title(v) in planned and _title(v) in done)]
    if not new:
        return None
    v = new[0]
    name = FILES.get(_title(v))
    t = message(v, 600 if name else 2500)              # video altı yazısı en çok 1024 karakter
    url = v["url"] or f"https://www.youtube.com/watch?v={v['id']}"
    tl.mark(yayin=[*done, v["id"], _title(v)][-60:])
    try:
        if name:
            kanal_video.send(name, 1080, 1920, t)
        else:
            tl.call("sendMessage", timeout=20, note=False, chat_id=tl.public(), text=t, link_preview_options=json.dumps({"url": url, "prefer_large_media": True, "show_above_text": True}))
    except (tl.TgError, OSError) as e:
        if isinstance(e, OSError) or e.code:        # kesin gitmedi: sonra yeniden denenir. Yanıt gelmediyse iki kez yollanmaz.
            tl.mark(yayin=done)
        e = e if isinstance(e, tl.TgError) else tl.TgError("Video indirilemedi, birazdan tekrar denenecek")
        ST["hata"] = str(e)
        raise e from None
    ST["giden"] += 1
    _AT["t"] = now + (30 if len(new) > 1 else EVERY)
    return t
