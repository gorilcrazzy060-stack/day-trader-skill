"""Yayınlanmış videoları herkese açık kanala birer kez yollar (yalnız tl.public(); BUY / SELL kanalına gitmez).

Her turda en çok bir video gider ve gönderilen işaretlenir. Yanıt gelmezse (belki ulaştı) ikinci kez yollanmaz.
Yazı ya da bağlantı burada değişirse kanaldaki açıklama da düzeltilir (YouTube bağlantısı sonradan gelebilir)."""
from __future__ import annotations

import urllib.request

from app.services import telegram_link as tl

BASE = "https://static.metricool.com/planner/202612/7732853-file-"
TILL = 1798750800                   # 1 Ocak 2027 00:00 TSİ: sonra bağlanan kanala eski video gitmez
END = "\n\nBilgi amaçlıdır."
TT, YT = "https://www.tiktok.com/@crazzygoril/video/", "https://www.youtube.com/"
# kimlik, dosya, genişlik, yükseklik, yazı, TikTok, YouTube (eskiden yeniye)
VIDEOS = (
    ("btc-2912-2", "16350783149084944469", 1080, 1920, "💥 Bitcoin: alıcı mı, satıcı mı kazandı?\n\nEn çok neyi merak ediyorsun, beklentin ne?", TT + "7724689182056041748", YT + "shorts/agNZWBMqSew"),
    ("altin-2912", "2495479634722473251", 1080, 1920, "💥 Altın 2026'da %17 düştü! Şimdi ne olur?\n\nSenin piyasa beklentin ne?", TT + "7724805145250237714", YT + "shorts/cNVMD4vKypk"),
    ("altin-uzun-2912", "3827083770672263417", 1920, 1080, "💥 Altın 2027'de ne olur? Kısa vade mi, uzun vade mi?\n\nSen hangisisin?", "", YT + "watch?v=gJWIi4S9i-U"),
    ("sabah-3012", "8549363367395113943", 1080, 1920, "💥 İşsizlik %9,3'e çıktı! Bugün 2 veri daha var\n\n17.45 ABD Chicago PMI, 22.00 Fed tutanakları. Sence piyasayı hangisi oynatır?", TT + "7724994036565691649", YT + "shorts/BHs1W2lO5B8"),
    ("kirmizi-goril-3012", "https://drive.google.com/uc?export=download&id=15bXjbG6txdY_wc6exZKngA_gPjHg6X1U", 720, 1280, "🦍 Goril robotu nasıl çalışır?\n\n60 piyasayı tarar, beş ajan onaylarsa sanal işlem açılır ve bildirim gelir.", "", ""),
    ("kirmizi-goril-2-3012", "https://drive.google.com/uc?export=download&id=1dKLS9H_FjHeW7UsIdJxlbvs6Ji8VC3Ue", 720, 1280,
     "🦍 Dur, kaydırma! 10 uygulama mı açıyorsun?\n\nFiyatlar piyasalardan, haberler kaynağından. Hareket olunca bildirim gelir, robot sanal parayla dener.\n\n"
     "📱 Uygulama: https://global-ai-trading.onrender.com/app/\n📣 Telegram: https://t.me/CRZGRLA\n▶️ YouTube: https://www.youtube.com/channel/UCJWXG5iV33dwM-iH3Ziz8_Q\n🎵 TikTok: https://www.tiktok.com/@crazzygoril", "", ""),
    ("sabah-3012-2", "8549363367395113943", 1080, 1920, "💥 İşsizlik %9,3'e çıktı! Bugün 2 veri daha var\n\nİşsizlik kasımda bir ayda 0,9 puan arttı. Sırada 17.45'te ABD Chicago PMI, 22.00'de Fed tutanakları var (Türkiye saati).\n\nGoril robotu içeride işlem açınca bildirim telefona ve Telegram'a düşer 🔔\n\nSence bugün piyasayı hangisi oynatır?", TT + "7724994036565691649", YT + "shorts/BHs1W2lO5B8"),
    ("fed-3012", "1337066724518443392", 1280, 720, "💥 Fed bu akşam ne diyecek? Dolar, altın, borsa ve Bitcoin\n\nTutanaklar saat 22.00'de açıklanıyor (Türkiye saati). Tutanak ne demek, Fed faizi neden artırıyor, kim nasıl etkilenir, tutanakta nereye bakmalı? Hepsi bu videoda.\n\nSence mesaj sert mi olur, yumuşak mı?", "", YT + "watch?v=g4VVi7YVXDI"),
)
ST: dict = {"giden": 0, "duzelen": 0, "kanal": None, "hata": None}


def _url(name: str) -> str:
    return name if name.startswith("https://") else f"{BASE}{name}.mp4"


def _get(name: str) -> bytes:
    with urllib.request.urlopen(_url(name), timeout=60) as r:  # noqa: S310 (sabit https adresi)
        data = r.read(49_000_001)
    if len(data) > 49_000_000 or data[4:8] != b"ftyp":
        raise OSError("video dosyası okunamadı")
    return data


def send(name: str, w: int, h: int, text: str):
    """Telegram dosyayı kendisi indirir (bildirim döngüsü beklemez); alamazsa sunucu indirip yükler."""
    p = {"chat_id": tl.public(), "caption": text, "width": w, "height": h, "supports_streaming": "true", "note": False}
    try:
        return tl.call("sendVideo", timeout=60, video=_url(name), **p)
    except tl.TgError as e:
        if e.code != 400:
            raise
        return tl.call("sendVideo", timeout=120, file=("video", "video.mp4", "video/mp4", _get(name)), **p)


def caption(v: tuple) -> str:
    links = [f"{n}: {u}" for n, u in (("🎵 TikTok", v[5]), ("▶️ YouTube", v[6])) if u]
    return "\n\n".join([v[4], *(["\n".join(links)] if links else [])]) + END


def _fix(now: float) -> None:
    """Gitmiş videonun açıklaması değiştiyse kanalda düzeltir; her turda en çok bir tane."""
    sent = tl.marks().get("kanal_video_msg") or {}
    for v in VIDEOS:
        m, cap = sent.get(v[0]), caption(v)
        if m and m["cap"] != cap and now < TILL:
            try:
                tl.call("editMessageCaption", chat_id=m["chat"], message_id=m["id"], caption=cap)
            except tl.TgError as e:
                if e.code != 400:                    # 400: mesaj kanaldan silinmiş, düzeltilecek bir şey yok
                    raise
            tl.mark(kanal_video_msg={**sent, v[0]: {**m, "cap": cap}})
            ST["duzelen"] += 1
            return


def tick(now: float) -> str | None:
    """Sıradaki videoyu yollar; yollanacak bir şey yoksa None."""
    done = tl.marks().get("kanal_video") or []
    v = next((v for v in VIDEOS if v[0] not in done), None)
    if not v or now >= TILL or not tl.public():
        if tl.public():
            _fix(now)
        return None
    key, name, w, h, text, *_ = v
    tl.mark(kanal_video=[*done, key])
    try:
        got = send(name, w, h, caption(v))
    except (tl.TgError, OSError) as e:
        if isinstance(e, OSError) or e.code:        # kesin gitmedi: işaret geri alınır, sonra yeniden denenir
            tl.mark(kanal_video=done)
        e = e if isinstance(e, tl.TgError) else tl.TgError("Video indirilemedi, birazdan tekrar denenecek")
        ST["hata"] = f"{key}: {e}"
        raise e from None
    if isinstance(got, dict) and got.get("message_id"):
        ST["kanal"] = (got.get("chat") or {}).get("username")      # herkese açık kanalın herkese açık adı
        tl.mark(kanal_video_msg={**(tl.marks().get("kanal_video_msg") or {}), key: {"id": got["message_id"], "chat": tl.public(), "cap": caption(v)}})
    ST.update(giden=ST["giden"] + 1, hata=None)
    return text
