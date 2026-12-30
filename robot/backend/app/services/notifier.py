"""Dış bildirim: işlemler, sinyaller ve canlı piyasa bilgisi telefona (Telegram / WhatsApp) gider.

Kanallar (env ile açılır; anahtarlar kodda yok, loglanmaz):
- Telegram: uygulamada Ayarlar → Bildirimler'den bağlanır (telegram_link) ya da TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
- CALLMEBOT_PHONE + CALLMEBOT_APIKEY                         → kişisel WhatsApp (callmebot.com; resmî değil)
- TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN + TWILIO_WHATSAPP_FROM + WHATSAPP_TO → resmî, ücretli (Twilio)
Dış haber başlıkları gönderilmez. Spam koruması: saatlik üst sınır, tekrar engeli.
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
from app.services import acik_islem, events, sade_kanal, telegram_link, trade_messages, whatsapp


def _env(k: str) -> str:
    return os.environ.get(k, "").strip()


def channels() -> list[str]:
    ch = []
    if all(telegram_link.creds()):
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
    telegram_link.call("sendMessage", chat_id=telegram_link.creds()[1], text=text[:4000], disable_web_page_preview="true")


def ready() -> bool:
    """Kanal bağlı ve veri gerçek (simülasyon verisi telefona gerçekmiş gibi gitmez)."""
    return bool(channels()) and (runtime.CFG.data_mode != "simulated" or _env("NOTIFY_IN_SIMULATED") == "1")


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
    body = part("chat_id", telegram_link.creds()[1]) + part("caption", telegram_link.noted(caption[:900], 1024)) + part("supports_streaming", "true")
    body += (f'--{b}\r\nContent-Disposition: form-data; name="video"; filename="video.mp4"\r\nContent-Type: video/mp4\r\n\r\n').encode() + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    r = urllib.request.Request(f"{base}/bot{telegram_link.creds()[0]}/sendVideo", data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}", "User-Agent": "GlobalAITrading"})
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


# veri kesintisi telefonu meşgul etmesin; kapanışlar zaten ayrıntılı işlem mesajı olarak gider
QUIET = {"stale", "no_data", "co_outage", "robot_close", "auto_close", "paper_exit"}
SUMMARY_HOURS = {9: "Sabah özeti", 15: "Öğleden sonra özeti", 21: "Akşam özeti"}
RETRY_S = (15, 30, 60, 120, 300, 600)


def format_event(kind: str, d: dict) -> str | None:
    if kind == "alert" and d.get("kind") not in QUIET and (d.get("level") in ("signal", "warn", "crit", "critical") or d.get("kind") == "watch"):
        icon = {"crit": "🚨", "critical": "🚨", "warn": "⚠️"}.get(d.get("level"), "📈")
        return f"{icon} {d.get('message', '')}"
    return None


class Notifier:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.status = {"running": False, "sent": 0, "skipped": 0, "errors": [], "last_ts": None}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._wait = 0
        self._hour: list[float] = []
        from app.services.market_pulse import Pulse
        self._pulse = Pulse()
        from app.services.public_channel import PublicDesk
        self._public = PublicDesk()
        self._hist = ""
        self._sade = sade_kanal.Desk(self._row)
        self._acik = acik_islem.Desk(self._row)
        self._seen: set[str] = set()
        self._queue: list[dict] = []        # işlem ve özetler: Telegram'a ulaşılamazsa sırayla yeniden denenir

    def settings(self) -> dict:
        w = telegram_link.want()
        return {"channels": channels(), "telegram": telegram_link.view(), "trades": w["trades"], "agents": w["agents"], "econ": w["econ"], "summary": w["summary"], "video": w["video"],
                "piyasa": w["piyasa"], "haber": w["haber"], "signals": w["signals"] and _env("NOTIFY_SIGNALS") != "0",
                "max_per_hour": int(_env("NOTIFY_MAX_PER_HOUR") or 20)}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._seq = events.last_seq()       # iş parçacığı açılırken olan işlem kaçmasın
        self._thread = threading.Thread(target=self._loop, name="notifier", daemon=True)
        self._thread.start()
        from app.services import econ_alert
        econ_alert.start()
        self.status["running"] = True

    def stop(self) -> None:
        self._stop.set()

    def handle(self, ev: dict) -> bool:
        cfg = self.settings()
        kind, d = ev["type"], ev["data"]
        if kind not in ("fill", "alert") or not channels():
            return False
        if runtime.CFG.data_mode == "simulated" and _env("NOTIFY_IN_SIMULATED") != "1":
            return False  # simülasyon verisi telefona gerçekmiş gibi gitmesin
        if kind == "fill":
            return cfg["agents" if d.get("agent") else "trades"] and self._fill(d)
        if not cfg["signals"]:
            return False
        text = format_event(kind, d)
        if not text:
            return False
        key = d.get("id") or d.get("link") or text
        if str(key) in self._seen:
            return False
        now = time.time()
        self._hour = [t for t in self._hour if now - t < 3600]
        if len(self._hour) >= cfg["max_per_hour"] and not (d.get("kind") == "watch" or d.get("level") in ("crit", "critical")):
            self.status["skipped"] += 1  # üst sınır aşılınca yalnız giriş bölgesi ve acil uyarılar geçer
            return False
        self._seen.add(str(key))
        if len(self._seen) > 2000:
            self._seen = set(list(self._seen)[-1000:])
        self._hour.append(now)
        self.deliver(text)
        k = str(d.get("kind") or "")
        if k == "manipulation" or k.startswith("co_") and k not in ("co_pred_change", "co_target", "co_approve", "co_report"):
            self._public.mirror(text)               # şirket haberi ve olağan dışı hareket; yön geçiyorsa clean eler
        return True

    # ---- işlemler ve özetler (sıralı, kaybolmadan)
    def _fill(self, d: dict) -> bool:
        key = f"fill:{'lot' if d.get('lot') else 'mum' if d.get('mum') else 'ajan' if d.get('agent') else ''}{d['id']}:{d['what']}{d.get('step') or ''}:{int(d['ts'])}"
        if key in self._seen:
            return False
        self._seen.add(key)
        # robotun adı işlem açıldıktan hemen sonra yazılır: mesaj 2 sn sonra, son hâliyle hazırlanır
        self._queue.append({"fill": d, "due": time.time() + 2, "tries": 0})
        return True

    def _row(self, d: dict) -> dict | None:
        """Olayın kayıttaki işlemi; hesap bu arada sıfırlanmış ya da durum değişmişse None."""
        from app.services.terminal import get_terminal
        store = get_terminal().store
        if d.get("agent"):
            from app.services import agent_trader
            return agent_trader.get_trader().find(d["id"], d["what"])
        if d.get("mum"):
            p = store.get("mum", str(d["id"]))
            return p if p and (p.get("opened") if d["what"] == "open" else p["status"] == {"close": "closed", "cancel": "cancel"}[d["what"]]) else None
        if d.get("lot"):
            p = store.get("lot", str(d["id"]))
            if not p or p.get("lesson") or d["what"] == "close" and p["status"] != "closed" or d["what"] == "step" and (p["status"] != "open" or p["step"] != d["step"]):   # daha ileri basamak kendi mesajıyla gelir
                return None
            return p
        p = store.get("position", str(d["id"]))
        return None if not p or d["what"] == "close" and p.get("status") != "closed" else p

    def _text(self, d: dict) -> str | None:
        M, p = trade_messages, self._row(d)
        if not p:
            return None
        if d.get("agent"):
            return {"open": M.agent_opened, "close": M.agent_closed}[d["what"]](p)
        if d.get("mum"):
            return {"open": M.candle_opened, "close": M.candle_closed, "cancel": M.candle_cancelled}[d["what"]](p)
        if d.get("lot"):
            return {"open": M.lot_opened, "step": M.lot_step, "close": M.lot_closed}[d["what"]](p)
        if d["what"] == "open":
            return M.opened(p)
        from app.execution import paper_trading
        from app.services.terminal import get_terminal
        acc = paper_trading.get_account(get_terminal().store)
        return M.closed(p, acc["initial"] + acc["realized_pnl"])

    def _catch_up(self) -> None:
        """Sunucu yeniden başlarken olan işlemler (son 6 saat) atlanmasın."""
        if sade_kanal.linked():
            for d in self._late(sade_kanal._doc().get("ts") or time.time()):
                self._sade.add(d)
        if telegram_link.public():
            for d in self._late(acik_islem.since()):
                self._acik.add(d)
        m = telegram_link.marks().get("fill_ts")
        if not m:
            return telegram_link.mark(fill_ts=time.time())
        for d in self._late(m):
            self.handle({"type": "fill", "data": d})

    def _late(self, m: float, day: bool = False) -> list[dict]:
        from app.services.terminal import get_terminal
        m, late = m if day else max(m, time.time() - 6 * 3600), []
        for p in get_terminal().store.list("position", 200):
            late += [{"what": w, "id": p["id"], "ts": p[k]} for w, k in (("open", "opened_ts"), ("close", "closed_ts")) if (p.get(k) or 0) > m]
        for p in get_terminal().store.list("lot", 200):
            late += [{"what": w, "id": p["id"], "ts": p[k], "lot": True} for w, k in (("open", "opened_ts"), ("close", "closed_ts")) if (p.get(k) or 0) > m]
        for p in get_terminal().store.list("mum", 200):
            late += [{"what": w, "id": p["id"], "ts": ts, "mum": True} for w, ts in (("open", p.get("opened")), ("cancel" if p["status"] == "cancel" else "close", p.get("ended"))) if (ts or 0) > m]
        led = get_terminal().store.get("agent_ledger", "main") or {}
        opens, shut = list((led.get("open") or {}).values()), led.get("closed") or []
        late += [{"what": "open", "id": p["id"], "ts": p["opened"], "agent": True} for p in opens if p["opened"] > m] + [{"what": "close", "id": p["id"], "ts": p["closed"], "agent": True} for p in shut if p["closed"] > m]
        return sorted(late, key=lambda x: x["ts"])

    def _history(self) -> None:
        """Bota yeni bağlanan gizli kanala, bağlanmadan önceki bugünün işlem ve sinyalleri bir kez, tek tek ve saatiyle gider."""
        to = sade_kanal.kanal()
        if not to or self._hist == to or not ready():
            return
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from app.services.terminal import get_terminal
        doc = sade_kanal._doc()
        h = doc.get("gecmis_sade") or {}
        if h.get("to") != to:
            t0 = datetime.now(ZoneInfo(_env("REPORT_TZ") or "Europe/Istanbul")).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            h = {"to": to, "ts": t0 - 0.001, "end": doc.get("kanal_ts") or time.time()}
            sade_kanal._save(gecmis_sade=h)

        def trade(d):
            p = self._row(d)
            t = sade_kanal.text(d["what"], p) if p else None
            return (t, sade_kanal._safe(sade_kanal.picture, d["what"], p)) if t else None
        got = [(d["ts"], lambda d=d: trade(d)) for d in self._late(h["ts"], day=True)]
        if self.settings()["signals"]:
            got += [(a["ts"], lambda t=t: (t, None)) for a in get_terminal().store.list("alert", 1000) if (t := format_event("alert", a))]
        sade_kanal.history(sorted((x for x in got if h["ts"] < x[0] <= h["end"]), key=lambda x: x[0]))
        self._hist = to

    def _flush(self) -> None:
        while self._queue and time.time() >= self._queue[0]["due"]:
            q = self._queue[0]
            text = q.get("text") or self._text(q["fill"])
            if text and q.get("fill", {}).get("agent") and q["fill"]["what"] == "open" and "png" not in q:
                q["png"] = self._agent_png(q["fill"]["id"])
            res = self.deliver(text, q.get("png"), q.get("quiet", False), sade="fill" not in q) if text and channels() else {}
            if res and all(v != "ok" for v in res.values()) and q["tries"] < len(RETRY_S):
                q["due"] = time.time() + max(RETRY_S[q["tries"]], self._wait)
                q["tries"] += 1
                return
            self._queue.pop(0)
            if q.get("fill"):
                telegram_link.mark(fill_ts=q["fill"]["ts"])
                if text and q["fill"]["what"] == "open" and not q["fill"].get("agent") and not q["fill"].get("mum"):
                    from app.services import goril_spiker
                    from app.services.terminal import get_terminal
                    goril_spiker.note(get_terminal().store.get("lot" if q["fill"].get("lot") else "position", str(q["fill"]["id"])))

    def _agent_png(self, pid: str) -> bytes | None:
        """Ajan Masası işleminin BUY/SELL resmi. Çizilemezse mesaj yazı olarak yine gider."""
        from app.services import agent_trader, market_card
        try:
            p = agent_trader.get_trader().find(pid, "open")
            return market_card.trade_png(p) if p else None
        except Exception as e:  # noqa: BLE001
            self.status["errors"] = (self.status["errors"] + [f"resim: {type(e).__name__}"])[-5:]
            return None

    def _maybe_pulse(self) -> None:
        """Canlı piyasa: saatte bir liste, sert harekette hemen haber."""
        if not ready() or not self.settings()["piyasa"]:
            return
        from app.services.ticker import get_ticker
        got, slot = self._pulse.tick(get_ticker().ticks, time.time(), telegram_link.marks().get("piyasa"), _env("REPORT_TZ") or "Europe/Istanbul")
        self._queue += [{"text": t, "quiet": q, "due": 0, "tries": 0} for t, q in got]
        for t, q in got[:-1] if slot else got:       # saatlik listeyi kanal kendi işaretiyle yollar
            self._public.mirror(t, q)
        if slot:
            telegram_link.mark(piyasa=slot)

    def _maybe_news(self) -> None:
        """Canlı haberler: 15 dakikada en çok bir mesaj, sessiz bildirimle."""
        if time.time() < getattr(self, "_news_at", 0) or not ready() or not self.settings()["haber"]:
            return
        self._news_at = time.time() + 20
        from app.services import news_feed, news_push
        t = news_push.tick(news_feed.get_feed().snapshot(300)["items"])
        if t:
            self._queue.append({"text": t, "quiet": True, "due": 0, "tries": 0})
            self._public.mirror(t, True)

    def _maybe_public(self) -> None:
        """Herkese açık kanal: ders, fiyat, haber ve takvim; yön bilgisi içermez."""
        if not ready():
            return
        from app.services.ticker import get_ticker
        now = time.time()
        try:
            got = self._public.tick(lambda: self._pulse.live(get_ticker().ticks, now), now, _env("REPORT_TZ") or "Europe/Istanbul", self.settings()["piyasa"])
        except telegram_link.TgError as e:
            self.status["errors"] = (self.status["errors"] + [f"telegram: Herkese açık kanal: {e}"])[-5:]
            return
        self.status["sent"] += len(got)
        self.sent = (self.sent + [{"ts": now, "text": t[:200], "result": {"telegram": "ok"}} for t in got])[-30:]

    def _maybe_summary(self) -> None:
        if not channels() or not self.settings()["summary"] or runtime.CFG.data_mode == "simulated" and _env("NOTIFY_IN_SIMULATED") != "1":
            return
        from datetime import datetime
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo(_env("REPORT_TZ") or "Europe/Istanbul"))
        slot = f"{now:%Y-%m-%d}/{now.hour}"
        if now.hour not in SUMMARY_HOURS or getattr(self, "_slot", None) == slot:
            return
        self._slot = slot
        if telegram_link.marks().get("summary") == slot:
            return
        text = self.summary_text(SUMMARY_HOURS[now.hour])
        telegram_link.mark(summary=slot)
        self._queue.append({"text": text, "due": 0, "tries": 0})

    def summary_text(self, label: str = "Şu anki durum") -> str:
        from app.execution import paper_trading
        from app.services import app_view
        from app.services.terminal import get_terminal
        t = get_terminal()
        return trade_messages.summary(t.account_view(), paper_trading.positions(t.store, "closed"), label, sum(bool(x["enabled"]) for x in app_view.robot_list(t)["robots"]))

    def deliver(self, text: str, png: bytes | None = None, quiet: bool = False, sade: bool = True) -> dict:
        """sade=False: işlem mesajı; sade kanal onu kendi yazısı ve resmiyle ayrıca yollar."""
        if sade:
            sade_kanal.post(text, quiet)
            if not quiet:                            # saatlik liste WhatsApp'ı doldurmasın
                whatsapp.post(text)
        res, self._wait = {}, 0
        for ch in channels():
            try:
                if png and ch == "telegram":
                    telegram_link.call("sendPhoto", timeout=40, file=("photo", "islem.png", "image/png", png), chat_id=telegram_link.creds()[1], caption=text[:1000])
                elif quiet and ch == "telegram":
                    telegram_link.call("sendMessage", chat_id=telegram_link.creds()[1], text=text[:4000], disable_web_page_preview="true", disable_notification="true")
                else:
                    SENDERS[ch](text)
                res[ch] = "ok"
                self.status["sent"] += 1
            except Exception as e:  # sağlayıcı hatası uygulamayı düşürmez; anahtarı sızdırmamak için yalnızca tür
                why = str(e) if isinstance(e, telegram_link.TgError) else type(e).__name__
                self._wait = getattr(e, "wait", 0)
                res[ch] = f"hata: {why}"
                self.status["errors"] = (self.status["errors"] + [f"{ch}: {why}"])[-5:]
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
        seq = self._seq
        try:
            self._catch_up()
            telegram_link.check_main()
        except Exception as e:
            self.status["errors"] = (self.status["errors"] + [f"başlangıç: {type(e).__name__}"])[-5:]
        while not self._stop.is_set():
            try:
                self._maybe_report()
                self._maybe_summary()
                self._maybe_pulse()
                self._maybe_public()
                self._maybe_news()
                self._flush()
            except Exception as e:
                self.status["errors"] = (self.status["errors"] + [f"rapor: {type(e).__name__}"])[-5:]
            try:                                    # sade kanal ayrı: ana kanaldaki hata onu, onunki ana kanalı durdurmaz
                sade_kanal.auto()
                self._history()
                self.status["sent"] += self._sade.flush()
            except Exception as e:
                self.status["errors"] = (self.status["errors"] + [f"işlem kanalı: {type(e).__name__}"])[-5:]
            try:
                self.status["sent"] += self._acik.flush()
            except Exception as e:
                self.status["errors"] = (self.status["errors"] + [f"açık kanal: {type(e).__name__}"])[-5:]
            try:
                whatsapp.flush()
            except Exception as e:
                self.status["errors"] = (self.status["errors"] + [f"whatsapp: {type(e).__name__}"])[-5:]
            for ev in events.since(seq):
                seq = ev["seq"]
                try:
                    if ev["type"] == "fill" and (runtime.CFG.data_mode != "simulated" or _env("NOTIFY_IN_SIMULATED") == "1"):
                        self._sade.add(ev["data"])
                        self._acik.add(ev["data"])
                        whatsapp.add(ev["data"], self._row)
                    self.handle(ev)
                except Exception as e:
                    self.status["errors"] = (self.status["errors"] + [str(type(e).__name__)])[-5:]
            self._stop.wait(1.0)

    def snapshot(self) -> dict:
        from app.services import goril_spiker, public_channel
        return {"ders": public_channel.view(), "sade": sade_kanal.view(), "wa": whatsapp.view(), **self.settings(), "status": self.status, "recent": self.sent[-10:], "goril": goril_spiker.view()}


_N: Notifier | None = None


def get_notifier() -> Notifier:
    global _N
    if _N is None:
        _N = Notifier()
    return _N
