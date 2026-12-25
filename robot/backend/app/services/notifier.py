"""Dış bildirim: sinyal uyarıları ve filtrelenmiş haberler telefona (Telegram / WhatsApp) gider.

Kanallar (env ile açılır; anahtarlar kodda yok, loglanmaz):
- TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID                      → en kolay ve ücretsiz (önerilen)
- CALLMEBOT_PHONE + CALLMEBOT_APIKEY                         → kişisel WhatsApp (callmebot.com; resmî değil)
- TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN + TWILIO_WHATSAPP_FROM + WHATSAPP_TO → resmî, ücretli (Twilio)
Spam koruması: haberlerde anahtar kelime filtresi, saatlik üst sınır, tekrar engeli.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
import urllib.parse
import urllib.request

from app.core import runtime
from app.services import events

DEFAULT_KW = "fed,fomc,faiz,enflasyon,cpi,bitcoin,btc,ethereum,etf,sec,halving,borsa istanbul,bist,tcmb,merkez bankası,savaş,ateşkes,rate cut,rate hike,tariff,gümrük vergisi,hack,iflas"


def _env(k: str) -> str:
    return os.environ.get(k, "").strip()


def channels() -> list[str]:
    ch = []
    if _env("TELEGRAM_BOT_TOKEN") and _env("TELEGRAM_CHAT_ID"):
        ch.append("telegram")
    if _env("CALLMEBOT_PHONE") and _env("CALLMEBOT_APIKEY"):
        ch.append("whatsapp_callmebot")
    if all(_env(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM", "WHATSAPP_TO")):
        ch.append("whatsapp_twilio")
    return ch


def _req(url: str, data: bytes | None = None, headers: dict | None = None) -> str:
    r = urllib.request.Request(url, data=data, headers={"User-Agent": "GlobalAITrading", **(headers or {})})
    with urllib.request.urlopen(r, timeout=10) as resp:  # noqa: S310 (sabit https sağlayıcı adresleri)
        return resp.read(2000).decode("utf-8", "replace")


def send_telegram(text: str) -> None:
    base = _env("TELEGRAM_API_BASE") or "https://api.telegram.org"
    body = urllib.parse.urlencode({"chat_id": _env("TELEGRAM_CHAT_ID"), "text": text, "disable_web_page_preview": "true"}).encode()
    _req(f"{base}/bot{_env('TELEGRAM_BOT_TOKEN')}/sendMessage", body)


def send_telegram_video(path: str, caption: str = "") -> None:
    """Videoyu Telegram'a gönderir (en çok 50 MB). Token yalnızca ortam değişkeninden okunur."""
    import os as _os, uuid
    lim = int(float(_env("TELEGRAM_MAX_MB") or 50) * 1024 * 1024) - 200_000     # Telegram bot sınırı 50 MB
    tmp = None
    if _os.path.getsize(path) > lim:            # büyükse ffmpeg ile küçült, sonra gönder
        import subprocess, tempfile
        from app.services.video_render import ffmpeg_exe
        tmp = tempfile.mktemp(suffix=".mp4")
        subprocess.run([ffmpeg_exe(), "-v", "error", "-y", "-i", path, "-vf", "scale=-2:960", "-c:v", "libx264", "-crf", "30", "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", tmp], check=True, timeout=600)
        path = tmp
        if _os.path.getsize(path) > lim:
            _os.remove(tmp); raise ValueError("video küçültülse de 50 MB'tan büyük")
    base = _env("TELEGRAM_API_BASE") or "https://api.telegram.org"; b = uuid.uuid4().hex
    def part(n, v): return (f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n').encode()
    body = part("chat_id", _env("TELEGRAM_CHAT_ID")) + part("caption", caption[:900]) + part("supports_streaming", "true")
    body += (f'--{b}\r\nContent-Disposition: form-data; name="video"; filename="video.mp4"\r\nContent-Type: video/mp4\r\n\r\n').encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    r = urllib.request.Request(f"{base}/bot{_env('TELEGRAM_BOT_TOKEN')}/sendVideo", data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}", "User-Agent": "GlobalAITrading"})
    try:
        urllib.request.urlopen(r, timeout=300).read(500)  # noqa: S310
    finally:
        if tmp and _os.path.exists(tmp):
            _os.remove(tmp)


def telegram_chat_id() -> str:
    """Bota /start yazdıktan sonra sohbet numarasını bulur (getUpdates)."""
    import json as _j
    base = _env("TELEGRAM_API_BASE") or "https://api.telegram.org"
    d = _j.loads(_req(f"{base}/bot{_env('TELEGRAM_BOT_TOKEN')}/getUpdates"))
    for u in reversed(d.get("result", [])):
        m = u.get("message") or u.get("channel_post") or {}
        if m.get("chat", {}).get("id"):
            return str(m["chat"]["id"])
    return ""


def send_callmebot(text: str) -> None:
    base = _env("CALLMEBOT_API_BASE") or "https://api.callmebot.com"
    q = urllib.parse.urlencode({"phone": _env("CALLMEBOT_PHONE"), "text": text[:900], "apikey": _env("CALLMEBOT_APIKEY")})
    _req(f"{base}/whatsapp.php?{q}")


def send_twilio(text: str) -> None:
    sid = _env("TWILIO_ACCOUNT_SID")
    base = _env("TWILIO_API_BASE") or "https://api.twilio.com"
    auth = base64.b64encode(f"{sid}:{_env('TWILIO_AUTH_TOKEN')}".encode()).decode()
    body = urllib.parse.urlencode({"From": "whatsapp:" + _env("TWILIO_WHATSAPP_FROM").removeprefix("whatsapp:"),
                                   "To": "whatsapp:" + _env("WHATSAPP_TO").removeprefix("whatsapp:"), "Body": text[:1500]}).encode()
    _req(f"{base}/2010-04-01/Accounts/{sid}/Messages.json", body, {"Authorization": "Basic " + auth})


SENDERS = {"telegram": send_telegram, "whatsapp_callmebot": send_callmebot, "whatsapp_twilio": send_twilio}


def format_event(kind: str, d: dict) -> str | None:
    if kind == "alert" and (d.get("level") in ("signal", "warn", "crit") or d.get("kind") == "watch"):
        icon = {"crit": "🚨", "warn": "⚠️"}.get(d.get("level"), "📈")
        return f"{icon} {d.get('message', '')}"
    if kind == "news":
        return f"📰 {d.get('source', '')}: {d.get('title', '')}\n{d.get('link', '')}"
    return None


def news_matches(d: dict, kws: list[str]) -> bool:
    t = (d.get("title", "") + " " + d.get("summary", "")).lower()
    return any(k in t for k in kws)


class Notifier:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.status = {"running": False, "sent": 0, "skipped": 0, "errors": [], "last_ts": None}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hour: list[float] = []
        self._seen: set[str] = set()

    def settings(self) -> dict:
        return {"channels": channels(), "news": _env("NOTIFY_NEWS") != "0", "signals": _env("NOTIFY_SIGNALS") != "0",
                "keywords": [k.strip().lower() for k in (_env("NOTIFY_NEWS_KEYWORDS") or DEFAULT_KW).split(",") if k.strip()],
                "max_per_hour": int(_env("NOTIFY_MAX_PER_HOUR") or 20)}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="notifier", daemon=True)
        self._thread.start()
        self.status["running"] = True

    def stop(self) -> None:
        self._stop.set()

    def handle(self, ev: dict) -> bool:
        cfg = self.settings()
        kind, d = ev["type"], ev["data"]
        if runtime.CFG.data_mode == "simulated" and _env("NOTIFY_IN_SIMULATED") != "1":
            return False  # simülasyon verisi telefona gerçekmiş gibi gitmesin
        if kind == "news" and (not cfg["news"] or not news_matches(d, cfg["keywords"])):
            return False
        if kind == "alert" and not cfg["signals"]:
            return False
        text = format_event(kind, d)
        if not text:
            return False
        key = d.get("id") or d.get("link") or text
        if str(key) in self._seen:
            return False
        now = time.time()
        self._hour = [t for t in self._hour if now - t < 3600]
        is_signal = kind == "alert"
        if len(self._hour) >= cfg["max_per_hour"] and not (is_signal and (d.get("kind") == "watch" or d.get("level") == "crit")):
            self.status["skipped"] += 1  # haber seli: üst sınır aşılınca haberleri atla, sinyalleri atlama
            return False
        self._seen.add(str(key))
        if len(self._seen) > 2000:
            self._seen = set(list(self._seen)[-1000:])
        self._hour.append(now)
        self.deliver(text)
        return True

    def deliver(self, text: str) -> dict:
        res = {}
        for ch in channels():
            try:
                SENDERS[ch](text)
                res[ch] = "ok"
                self.status["sent"] += 1
            except Exception as e:  # sağlayıcı hatası uygulamayı düşürmez; anahtarı sızdırmamak için yalnızca tür
                res[ch] = f"hata: {type(e).__name__}"
                self.status["errors"] = (self.status["errors"] + [f"{ch}: {type(e).__name__}"])[-5:]
        self.status["last_ts"] = time.time()
        self.sent = (self.sent + [{"ts": time.time(), "text": text[:200], "result": res}])[-30:]
        return res

    def _maybe_report(self) -> None:
        """REPORT_HOUR (0-23, REPORT_TZ saatiyle) ayarlıysa günlük raporu günde bir kez gönderir."""
        h = _env("REPORT_HOUR")
        if not h.isdigit() or runtime.CFG.data_mode == "simulated" and _env("NOTIFY_IN_SIMULATED") != "1":
            return
        from datetime import datetime
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo(_env("REPORT_TZ") or "Europe/Istanbul"))
        day = now.strftime("%Y-%m-%d")
        if now.hour == int(h) and getattr(self, "_report_day", None) != day:
            self._report_day = day
            from app.ai import daily_report
            from app.services import news_feed, ticker
            from app.services.terminal import get_terminal
            r = daily_report.build(get_terminal(), ticker.get_ticker().ticks, news_feed.get_feed().snapshot(8)["items"])
            self.deliver(daily_report.to_text(r)[:3500])

    def _loop(self) -> None:
        seq = events.last_seq()
        while not self._stop.is_set():
            try:
                self._maybe_report()
            except Exception as e:
                self.status["errors"] = (self.status["errors"] + [f"rapor: {type(e).__name__}"])[-5:]
            for ev in events.since(seq):
                seq = ev["seq"]
                try:
                    self.handle(ev)
                except Exception as e:
                    self.status["errors"] = (self.status["errors"] + [str(type(e).__name__)])[-5:]
            self._stop.wait(1.0)

    def snapshot(self) -> dict:
        return {**self.settings(), "status": self.status, "recent": self.sent[-10:]}


_N: Notifier | None = None


def get_notifier() -> Notifier:
    global _N
    if _N is None:
        _N = Notifier()
    return _N
