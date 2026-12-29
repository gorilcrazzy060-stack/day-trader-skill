"""İkinci bot ve kanal: ana kanala giden bilgi, klasik ve sade biçimde (kısa düz yazı, kendi resmi). Karakter, emoji ve goril videoları gitmez.

Ana bottan bağımsızdır: kendi anahtarı, kuyruğu ve işareti vardır; biri durursa öbürü yazmaya devam eder.
Anahtar yalnız sunucunun veritabanında durur, API cevabına girmez."""
from __future__ import annotations

import os
import re
import threading
import time

from app.services import telegram_link as tl
from app.services.trade_messages import FOOT as MAIN_FOOT, SIGN, _held, _hm, n, pct, price

KEY = "telegram_sade"
RETRY_S = (15, 30, 60, 120, 300, 600)
FOOT = "Sanal hesap. " + tl.NOTE
END = {"hedef": "TP", "Hedefe ulaştı": "TP", "stop": "SL", "stop-loss": "SL", "Stop çalıştı": "SL"}


def _doc() -> dict:
    return (tl._store.get("meta", KEY) if tl._store is not None else None) or {}


def _save(**kw) -> None:
    if tl._store is None:
        raise tl.TgError("Sunucu henüz hazır değil, birazdan tekrar dene")
    tl._store.put("meta", KEY, {**_doc(), **kw})


def own_chat() -> bool:
    """Botun kullanıcıyla özel sohbeti mi (kanal ve grup numarası eksiyle başlar)."""
    return bool(c := str(_doc().get("chat") or "")) and not c.startswith("-")


def kanal() -> str:
    """Botun kendi sohbetine ek olarak yazdığı gizli kanal; aynı mesajlar oraya da gider."""
    return str(_doc().get("kanal") or "") if own_chat() else ""


def linked() -> bool:
    d = _doc()
    return bool(d.get("token") and d.get("chat"))


def view() -> dict:
    d = _doc()
    return {"has_token": bool(d.get("token")), "bot": d.get("bot", ""), "chat": bool(d.get("chat")), "title": d.get("title") or "", "open": bool(d.get("open")), "error": d.get("error") or "",
            "own": own_chat(), "kanal": bool(kanal()), "kanal_ad": (d.get("kanal_ad") or "") if kanal() else "", "kanal_hata": d.get("kanal_hata") or ""}


def durum() -> dict:
    """Açık durum sayfası için: adım, son mesajın saati ve hata. Anahtar, bot ve kanal adı yazılmaz."""
    d = _doc()
    return {"adim": "bagli" if linked() else "kanal bekliyor" if d.get("token") else "bot yok", "giden": _N["sent"], "son": _N["last"], "sirada": len(_Q), "hata": d.get("error") or None, "kanal": {"bagli": bool(kanal()), "giden": _N["kanal"], "sirada": len(_K), "gecmis": {"giden": _HN["giden"], "sirada": len(_H)}, "hata": d.get("kanal_hata") or None} if own_chat() else None, "neden": None if linked() or not d.get("token") else _AUTO["why"]}


def connect(text: str) -> dict:
    m = tl.TOKEN_RE.search(text or "")
    if not m:
        raise tl.TgError("Bot anahtarı bulunamadı. BotFather'ın verdiği, 123456789:AA… diye giden satırı yapıştır.")
    if m.group(0) == tl.creds()[0]:
        raise tl.TgError("Bu bot zaten ana kanalda çalışıyor. BotFather'dan yeni bir bot aç.")
    me = tl.call("getMe", m.group(0))
    _save(token=m.group(0), bot=me.get("username", ""), chat=None, title=None, open=False, error="", kanal=None, kanal_ad=None, kanal_hata="")
    return view()


def chats() -> list[dict]:
    if not _doc().get("token"):
        raise tl.TgError("Önce bot anahtarını bağla")
    return tl.chats(_doc()["token"])


def choose(chat_id: str) -> dict:
    c = next((x for x in chats() if x["id"] == str(chat_id)), None)
    if not c:
        raise tl.TgError("Bu kanal artık listede yok, yeniden ara")
    if c["id"] == tl.creds()[1] and c["type"] != "private":        # özel sohbetin numarası her botta aynıdır
        raise tl.TgError("Bu kanala ana bot zaten yazıyor. Başka bir kanal seç.")
    if c["id"] == tl.public():
        raise tl.TgError("Bu senin ders kanalın, oraya BUY ve SELL gitmez. Başka bir kanal seç.")
    tl.call("sendMessage", _doc()["token"], chat_id=c["id"], text="Bağlandı. İşlemler ve piyasa bilgisi buradan paylaşılacak.")
    _save(chat=c["id"], title=c["title"], open=c["public"], ts=time.time(), error="")      # önceki işlemler topluca dökülmesin
    return view()


def add_channel(chat_id: str) -> dict:
    """Kendi sohbetin yanına gizli bir kanal: bota gelen her mesaj oraya da gider."""
    if not own_chat():
        raise tl.TgError("Bu bot zaten bir kanala yazıyor")
    c = next((x for x in chats() if x["id"] == str(chat_id)), None)
    if not c or c["type"] == "private":
        raise tl.TgError("Bu kanal artık listede yok, yeniden ara")
    if c["id"] == tl.public():
        raise tl.TgError("Bu senin ders kanalın, oraya BUY ve SELL gitmez. Sinyaller için gizli bir kanal aç.")
    if c["id"] == tl.creds()[1]:
        raise tl.TgError("Bu kanala ana bot zaten yazıyor. Başka bir kanal seç.")
    if c["public"]:
        raise tl.TgError("Bu kanal herkese açık. BUY ve SELL için kanalın türünü Telegram'dan gizli yap.")
    tl.call("sendMessage", _doc()["token"], chat_id=c["id"], text="Bağlandı. Bota gelen işlemler, sinyaller ve piyasa bilgisi bu kanala da gelecek.")
    _save(kanal=c["id"], kanal_ad=c["title"], kanal_hata="", kanal_ts=time.time())
    return view()


def drop_channel() -> dict:
    _K.clear()
    _H.clear()
    _save(kanal=None, kanal_ad=None, kanal_hata="", kanal_yok=_doc().get("kanal") or _doc().get("kanal_yok"))      # ayrılan kanal kendiliğinden geri bağlanmaz
    return view()


def _auto_channel(now: float) -> bool:
    """Bot tek bir gizli kanala eklenmişse o kanal kendiliğinden bağlanır."""
    _AUTO["at"] = now + 30
    no = {tl.creds()[1], tl.public(), str(_doc().get("kanal_yok") or "")}
    try:
        got = [c for c in chats() if c["type"] == "channel" and not c["public"] and c["id"] not in no]
        if len(got) != 1:
            return False
        add_channel(got[0]["id"])
        return True
    except tl.TgError as e:
        _AUTO["at"] = now + max(60, e.wait)
        return False


_AUTO: dict = {"at": 0.0, "why": None}


def auto(now: float | None = None) -> bool:
    """Anahtar girilmiş ama yer seçilmemişse kendiliğinden bağlanır: botu başlatan tek kişi, o yoksa eklendiği tek kanal.
    Birden çok aday varsa seçim uygulamada kullanıcıya kalır."""
    now = now or time.time()
    if now < _AUTO["at"] or not _doc().get("token") or linked() and (not own_chat() or kanal()):
        return False
    if linked():
        return _auto_channel(now)
    _AUTO["at"] = now + 15
    taken = {x for x in (tl.creds()[1], tl.public()) if x and x.startswith("-")}      # özel sohbetin numarası her botta aynıdır
    try:
        all_ = chats()
        got = [c for c in all_ if c["id"] not in taken]
        own, rest = [c for c in got if c["type"] == "private"], [c for c in got if c["type"] != "private"]
        one = own if own else rest
        _AUTO["why"] = f"özel {len(own)}, kanal {len(rest)}, ana kanal {len(all_) - len(got)}"      # yalnız sayılar
        if len(one) != 1 or one[0]["public"]:                    # herkese açık kanal kendiliğinden seçilmez
            return False
        choose(one[0]["id"])
        return True
    except tl.TgError as e:
        _AUTO.update(at=now + max(60, e.wait), why=str(e))
        return False


def unlink() -> dict:
    if tl._store is None:
        raise tl.TgError("Sunucu henüz hazır değil, birazdan tekrar dene")
    tl._store.put("meta", KEY, {})
    return view()


# ---------------------------------------------------------------- işlemler
def _sim_ok() -> bool:
    return os.environ.get("NOTIFY_IN_SIMULATED", "").strip() == "1"


def _side(p: dict) -> str:
    return "BUY" if p["side"] in ("long", 1) else "SELL"


def _name(p: dict) -> str:
    return p["name"] if p.get("name") and p["name"] != p["symbol"] else ""


def _pct(p: dict, px: float) -> str:
    return pct((px / p["entry"] - 1) * 100 * (1 if _side(p) == "BUY" else -1))


def _result(p: dict) -> str:
    base = p["entry"] * p["qty"]
    return pct(p["pnl"] / base * 100) if base else n(p["pnl"])


def _status(p: dict) -> str:
    end = END.get(p.get("reason"))
    return f"{end} oldu" if end else "İşlem kapandı"


def _money(p: dict, v: float) -> str:
    cur = p.get("currency") or "USD"
    return f"{'+' if v > 0 else '-' if v < 0 else ''}{n(abs(v))} {'$' if cur == 'USD' else cur}"


def _ts(p: dict, what: str) -> float:
    return float(next((p[k] for k in (("opened_ts", "opened") if what == "open" else ("closed_ts", "ended", "closed")) if p.get(k)), 0))


def _when(ts: float) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return f"{datetime.fromtimestamp(ts, ZoneInfo(os.environ.get('REPORT_TZ', '').strip() or 'Europe/Istanbul')):%d.%m.%Y} {_hm(ts)}"


def _size(p: dict) -> str:
    if p.get("lot"):
        return f"Miktar: {n(p['lot'])} lot\n"
    return f"Tutar: {_money(p, p['entry'] * p['qty']).lstrip('+')}\n" if p.get("qty") else ""


def text(what: str, p: dict) -> str | None:
    """İşlemin kısa metni. Gerçek olmayan (simülasyon) fiyatlı işlem için None."""
    if (p.get("sim") or p.get("simulated")) and not _sim_ok():
        return None
    head = f"{_side(p)} {p['symbol']}" + (f" ({_name(p)})" if _name(p) else "")
    if what == "cancel":
        return f"{head}\nİşlem açılmadı\n\n{p['reason']}."
    lv = f"TP: {price(p['target'])}\nSL: {price(p['stop'])}"
    if what == "plan":
        return f"{head}\nPlan: Türkiye saatiyle {_hm(p['due'])}'de açılacak\n\nGiriş: yaklaşık {price(p['plan'])}\n{lv}\n\nYön bozulursa açılmaz.\n{FOOT}"
    o, q, d = _ts(p, "open"), p.get("qty") or 0, 1 if _side(p) == "BUY" else -1
    at = f"Açılış: {_when(o)} (Türkiye saati)\n" if o else ""
    if what == "step":
        return (f"{head}\nKârda, hedefe giden yolun %{p['step']} kadarı tamam\n\nŞu anki kâr: {_money(p, p['step_pnl'])}\n{_size(p)}{at}\n"
                f"Giriş: {price(p['entry'])}\nFiyat: {price(p['step_px'])} ({_pct(p, p['step_px'])})\nTP: {price(p['target'])}\n\n{FOOT}")
    if what == "open":
        win, loss = ((v - p["entry"]) * q * d for v in (p["target"], p["stop"]))
        usd = f"\nTP gelirse: {_money(p, win)}\nSL gelirse: {_money(p, loss)}\n" if q else ""
        return f"{head}\nİşlem açıldı\n\n{_size(p)}{at}\nGiriş: {price(p['entry'])}\n{lv}\n{usd}\n{FOOT}"
    c = _ts(p, "close")
    end = f"Kapanış: {_when(c)}\nSüre: {_held(c - o)}\n" if c and o else ""
    bal = f"Sanal bakiye: {_money(p, p['balance'])}\n".replace(": +", ": ") if p.get("balance") is not None else ""
    return (f"{head}\n{_status(p)}\n\nSonuç: {_money(p, p['pnl'])} ({_result(p)})\n{_size(p)}{at}{end}\n"
            f"Giriş: {price(p['entry'])}\nÇıkış: {price(p['exit'])}\n{lv}\n{bal}\n{FOOT}")


def _closes(p: dict, near: float) -> tuple[list[float] | None, bool]:
    """Son mum kapanışları, simülasyon mu. İşlem fiyatından kopuk seri çizilmez."""
    from app.services.lot_desk import ITEMS
    from app.services.market_feed import get_frame
    m, sym = (ITEMS[p["item"]]["market"], ITEMS[p["item"]]["symbol"]) if p.get("item") in ITEMS else (p.get("market"), p["symbol"])
    try:
        f = get_frame(m, sym, "15m", 96)
        c = [float(x) for x in f.c[-96:]]
    except Exception:  # noqa: BLE001 (veri yoksa resim yalnız seviyeleri gösterir)
        return None, False
    if len(c) < 20 or f.is_simulated and not _sim_ok() or abs(c[-1] / near - 1) > .03:
        return None, False
    return c, f.is_simulated


def picture(what: str, p: dict) -> bytes | None:
    if what in ("step", "cancel"):
        return None
    from app.services import sade_resim as R
    e = p["plan"] if what == "plan" else p["entry"]
    last = p["exit"] if what == "close" else e
    c, sim = _closes(p, last)
    if c:
        c = [*c, last]
    foot = "SİMÜLASYON: fiyatlar gerçek değil" if sim else "Sanal hesap"
    third = ("Çıkış", price(p["exit"]), R.INK) if what == "close" else ("SL", price(p["stop"]), R.DOWN)
    cells = [("Giriş", price(e), R.REF), ("TP", price(p["target"]), R.UP), third]
    tags = [("TP", p["target"], R.UP), ("Giriş", e, R.REF), ("SL", p["stop"], R.DOWN)]
    lot, t = f"{n(p['lot'])} lot" if p.get("lot") else "", _ts(p, what)
    st = {"open": "İşlem açıldı", "plan": "15 dakika sonra", "close": _status(p) if what == "close" else ""}[what]
    st = " · ".join(x for x in (st, lot, _hm(t) if t and what != "plan" else "") if x)
    big = (_result(p), R.UP if p["pnl"] > 0 else R.DOWN if p["pnl"] < 0 else R.MUTED) if what == "close" else None
    return R.trade(_side(p), p["symbol"], _name(p), st, cells, tags, c, foot, big)


def _yon(r: dict, L: dict | None) -> tuple[str, bool]:
    """(BUY / SELL, zayıf mı). Masa yön görmüyorsa son mumların Aroon farkı, o da eşitse fiyatın 20 mum ortalamasına yeri."""
    s = L["side"] if L else r["side"]
    if s != "FLAT":
        return "BUY" if s == "LONG" else "SELL", False
    q = r["series"]
    d = float((q.get("aroon_up") or [0])[-1] or 0) - float((q.get("aroon_down") or [0])[-1] or 0)
    c = q["c"][-20:]
    return "BUY" if (d or float(r["price"]) - sum(map(float, c)) / len(c)) >= 0 else "SELL", True


def card(r: dict, pos: dict | None) -> tuple[str, bytes | None] | None:
    """Uygulamadaki "Telegram'a gönder" düğmesi: piyasanın kararı."""
    from app.markets.registry import get_instrument
    from app.services import market_card as mc, sade_resim as R
    if r["simulated"] and not _sim_ok():
        return None
    L, ins = mc.levels(r, pos), get_instrument(r["market"], r["symbol"])
    side, weak = _yon(r, L)
    sym, nm = mc.label(r), ins.name if ins.name != r["symbol"] else ""
    agree = next((a["metrics"].get("agree") for a in r["agents"] if a["id"] == "taker"), None)
    st = "İşlem açık" if pos else "Şu anki yön" if r["go"] else "Zayıf yön, işlem açılmadı" if weak else "Şu anki yön, işlem açılmadı" + (f" ({agree}/5 onay)" if agree is not None else "")
    if own_chat() and not kanal() and not pos:                       # kullanıcı istedi: kendi sohbetinde onay satırı yok. "İşlem açık" kalır, kanalda satır hep yazar.
        st = ""
    foot = "SİMÜLASYON: fiyatlar gerçek değil" if r["simulated"] else mc.state(r)
    if not L:
        cells, tags, t = [("Fiyat", price(r["price"]), R.REF)], [("Fiyat", r["price"], R.REF)], f"Fiyat: {price(r['price'])}"
    else:
        cells = [("Giriş", price(L["entry"]), R.REF), ("TP", price(L["target"]), R.UP), ("SL", price(L["stop"]), R.DOWN)]
        tags, t = [("TP", L["target"], R.UP), ("Giriş", L["entry"], R.REF), ("SL", L["stop"], R.DOWN)], f"Giriş: {price(L['entry'])}\nTP: {price(L['target'])}\nSL: {price(L['stop'])}"
    closes = [*map(float, r["series"]["c"][-96:]), float(r["price"])]
    head = f"{side} {sym}" + (f" ({nm})" if nm else "")
    return f"{head}\n" + (f"{st}\n" if st else "") + f"\n{t}\n\n{FOOT}", R.trade(side, sym, nm, st, cells, tags, closes, foot)


# ---------------------------------------------------------------- öbür bilgiler: ana kanalın metni sadeleşir
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+ ?")
_WORDS = ((", Goril: ", ", yön: "), ("Goril grafikte ", "Grafikte "), (" yönü görüyor", " yönü var"), ("Goril grafiklerde şu an ne görüyor:", "Grafiklerde şu an:"), ("buraya yazacağım", "burada paylaşılacak"))
_ROW = re.compile(r"^(.+?): (.+?) \(([+-]?%[\d.,]+)\)(?:, yön: (?:BUY|SELL))?$")


def plain(t: str) -> str:
    """Emoji, imza ve karakter adı çıkar; sayılar ve anlam aynı kalır."""
    acc = MAIN_FOOT in t
    for a, b in ((MAIN_FOOT, ""), (tl.NOTE, ""), *_WORDS):
        t = t.replace(a, b)
    out = []
    for x in _EMOJI.sub("", t).split("\n"):
        x = x.rstrip()
        if x.strip() == SIGN:
            continue
        x = re.sub(r"\b(?:crazzy)?gor[iİı]l+a?(?:'\w+)?[ :]*", "", x, flags=re.I)
        if x or out and out[-1]:
            out.append(x)
    return "\n".join(out).strip() + (f"\n\n{FOOT}" if acc else "")


def _table(t: str) -> bytes | None:
    ls = t.split("\n")
    if not ls[0].startswith("Piyasalar şu an"):
        return None
    from app.services import sade_resim as R
    rows = [m.groups()[:3] for x in ls[1:] if (m := _ROW.match(x))]
    return R.table(ls[0], rows) if len(rows) > 1 else None


# ---------------------------------------------------------------- sıra
_Q: list[dict] = []
_K: list[dict] = []                            # gizli kanala gidecek kopyalar: orası kapalıysa bota gelen mesajlar beklemez
_H: list[dict] = []                            # bugünün eski mesajları, tek tek
_HN: dict = {"due": 0.0, "giden": 0}
GAP_S = 3.5                                    # Telegram bir kanala dakikada en çok 20 mesaj kabul eder
_N: dict = {"sent": 0, "last": None, "kanal": 0}          # sunucu açıldığından beri
_LOCK = threading.Lock()
_LAST: dict[str, float] = {}


def _put(make, due: float = 0.0, quiet: bool = False, d: dict | None = None) -> None:
    with _LOCK:
        _Q.append({"make": make, "due": due, "quiet": quiet, "tries": 0, "d": d, "at": time.time()})
        del _Q[:-60]


def post(t: str, quiet: bool = False) -> None:
    """Ana kanala giden yazının sade hâli. Ana kanal yeniden denerse aynı yazı burada ikinci kez çıkmaz."""
    if not linked() or not (s := plain(t)):
        return
    now = time.time()
    for k in [k for k, v in _LAST.items() if now - v > 1800]:
        del _LAST[k]
    if s in _LAST:
        return
    _LAST[s] = now
    _put(lambda: (s, _table(s)), quiet=quiet)


def history(rows: list[tuple]) -> int:
    """[(zaman, üretici)] bugünün mesajları: her biri ayrı mesaj olarak, eskiden yeniye yalnız gizli kanala gider. üretici() -> (metin, resim) ya da None."""
    _H[:] = [{"ts": ts, "make": make, "tries": 0} for ts, make in rows]
    _HN["due"] = 0.0
    return len(_H)


def post_card(r: dict, pos: dict | None) -> None:
    if linked():
        _put(lambda: card(r, pos))


def post_plan(p: dict) -> None:
    if linked():
        _put(lambda: (text("plan", p), _safe(picture, "plan", p)) if text("plan", p) else None)


def _safe(f, *a) -> bytes | None:
    try:
        return f(*a)
    except Exception:  # noqa: BLE001 (resim çizilemezse yazı yine gider)
        return None


def _deliver(doc: dict, t: str, png: bytes | None, quiet: bool) -> None:
    kw = {"disable_notification": "true"} if quiet else {}
    if not str(doc["chat"]).startswith("-") or doc["chat"] == kanal():         # kendi sohbeti ve kullanıcının gizli kanalı: alt satır yazılmaz (kullanıcı istedi)
        t, kw["note"] = t.replace(FOOT, "").replace(tl.NOTE, "").rstrip(), False
    if png:
        tl.call("sendPhoto", doc["token"], timeout=40, file=("photo", "islem.png", "image/png", png), chat_id=doc["chat"], caption=t[:1000], **kw)
    else:
        tl.call("sendMessage", doc["token"], chat_id=doc["chat"], text=t[:4000], disable_web_page_preview="true", **kw)


class Desk:
    """Bildirim döngüsünden çağrılır. row(d): olayın kayıttaki işlemi ya da None."""

    def __init__(self, row) -> None:
        self._row, self._seen = row, set()

    def add(self, d: dict) -> bool:
        key = (bool(d.get("lot")), bool(d.get("mum")), bool(d.get("agent")), str(d["id"]), d["what"], d.get("step"))
        if d["what"] not in ("open", "close", "step", "cancel") or key in self._seen or not linked():
            return False
        self._seen.add(key)

        def make():
            p = self._row(d)
            t = text(d["what"], p) if p else None
            return (t, _safe(picture, d["what"], p)) if t else None
        _put(make, time.time() + 2, d=d)
        return True

    def flush(self) -> int:
        try:
            return self._flush_bot()
        finally:
            self._flush_channel()
            self._flush_history()

    @staticmethod
    def _flush_channel() -> None:
        while _K and time.time() >= _K[0]["due"]:
            q, doc, to = _K[0], _doc(), kanal()
            if not to:
                _K.clear()
                return
            try:
                _deliver({**doc, "chat": to}, *q["got"], q["quiet"])
                _N["kanal"] += 1
                if doc.get("kanal_hata"):
                    _save(kanal_hata="")
            except tl.TgError as e:
                if doc.get("kanal_hata") != str(e):
                    _save(kanal_hata=str(e))
                if q["tries"] < len(RETRY_S):
                    q["due"] = time.time() + max(RETRY_S[q["tries"]], e.wait)
                    q["tries"] += 1
                    return
            _K.pop(0)

    @staticmethod
    def _flush_history() -> None:
        """Eski mesajlardan bir tane. Yeni sinyal bekliyorsa önce o gider; kalınan yer saklanır, yeniden başlayınca baştan atmaz."""
        if not _H or _K or time.time() < _HN["due"]:
            return
        q, doc, to = _H[0], _doc(), kanal()
        if not to:
            _H.clear()
            return
        try:
            if "got" not in q:
                q["got"] = q["make"]()
            if q["got"]:
                _HN["due"] = time.time() + GAP_S
                t, png = q["got"]
                _deliver({**doc, "chat": to}, f"Bugün saat {_hm(q['ts'])}\n\n" + plain(t.replace(FOOT, "")).replace(FOOT, "").strip(), png, True)
                _HN["giden"] += 1
        except tl.TgError as e:
            if q["tries"] < len(RETRY_S):
                _HN["due"] = time.time() + max(RETRY_S[q["tries"]], e.wait)
                q["tries"] += 1
                return
        except Exception:
            _H.pop(0)                                # bozuk kayıt sırayı tıkamaz
            raise
        _H.pop(0)
        _save(gecmis_sade={**(doc.get("gecmis_sade") or {}), "ts": q["ts"]})

    def _flush_bot(self) -> int:
        sent = 0
        while _Q and time.time() >= _Q[0]["due"]:
            q, doc = _Q[0], _doc()
            if not linked():
                _Q.clear()
                break
            try:
                if "got" not in q:                   # yeniden denemede resim baştan çizilmez
                    q["got"] = q["make"]()
                if q["got"]:
                    _deliver(doc, *q["got"], q["quiet"])
                    sent += 1
                    _N.update(sent=_N["sent"] + 1, last=round(time.time()))
                    if kanal():
                        _K.append({"got": q["got"], "quiet": q["quiet"], "due": 0.0, "tries": 0})
                        del _K[:-60]
            except tl.TgError as e:
                if doc.get("error") != str(e):
                    _save(error=str(e))
                if q["tries"] < len(RETRY_S):
                    q["due"] = time.time() + max(RETRY_S[q["tries"]], e.wait)
                    q["tries"] += 1
                    break
            except Exception:
                self._drop(q)                        # bozuk kayıt sırayı tıkamaz
                raise
            else:
                if q["d"]:
                    _save(ts=max(doc.get("ts") or 0, q["d"]["ts"]))
                if q["got"] and doc.get("error"):
                    _save(error="")
            self._drop(q)
        return sent

    @staticmethod
    def _drop(q: dict) -> None:
        with _LOCK:
            if q in _Q:
                _Q.remove(q)
