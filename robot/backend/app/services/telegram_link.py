"""Telegram'ı uygulamanın içinden bağlama: bot anahtarını yapıştır → botu kanala yönetici ekle → kanalı seç.
Anahtar yalnız sunucunun kendi veritabanında durur; API cevabına, kayda ve hesabın yedeğine girmez.
Ortam değişkeni (TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID) tanımlıysa o öncelikli kalır."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid

TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,60}")
WANT = {"trades": True, "agents": True, "econ": True, "summary": True, "signals": True, "piyasa": True, "video": True, "haber": True}
_L: dict = {}
_store = None


class TgError(ValueError):
    def __init__(self, msg: str, code: int = 0, wait: int = 0) -> None:
        super().__init__(msg)
        self.code, self.wait = code, wait


def load(store) -> None:
    global _store
    _store = store
    _L.clear()
    _L.update(store.get("meta", "telegram") or {})


def _save(**kw) -> None:
    if _store is None:
        raise TgError("Sunucu henüz hazır değil, birazdan tekrar dene")
    _L.update(kw)
    _store.put("meta", "telegram", dict(_L))


def from_env() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip())


def creds() -> tuple[str, str]:
    """(anahtar, sohbet). İkisi hep aynı kaynaktan gelir: bir botun anahtarı başka botun kanalıyla karışmaz."""
    if from_env():
        return os.environ["TELEGRAM_BOT_TOKEN"].strip(), os.environ["TELEGRAM_CHAT_ID"].strip()
    return _L.get("token", ""), str(_L.get("chat") or "")


def want() -> dict:
    return {**WANT, **{k: bool(v) for k, v in (_L.get("want") or {}).items() if k in WANT}}


def _why(code: int, desc: str) -> str:
    d = desc.lower()
    if code in (401, 404):
        return "Telegram bu bot anahtarını tanımadı. BotFather'dan yeniden kopyala."
    if code == 403 or "not enough rights" in d or "need administrator" in d or "chat not found" in d or "not a member" in d:
        return "Bot bu kanala yazamıyor. Kanalda botu yönetici yap ve mesaj gönderme iznini aç."
    if code == 409:
        return "Bu bot başka bir programda kullanılıyor. BotFather'dan yeni bir bot aç."
    if code == 429:
        return "Telegram biraz beklememizi istiyor."
    return "Telegram isteği kabul etmedi."


def _form(params: dict, file: tuple[str, str, str, bytes]) -> tuple[bytes, str]:
    b, (field, name, kind, data) = uuid.uuid4().hex, file
    head = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in params.items())
    head += f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'
    return head.encode() + data + f"\r\n--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


NOTE = "Genel bilgidir, yatırım danışmanlığı değildir."
_YON = re.compile(r"\b(BUY|SELL|AL|SAT|ALIŞ|SATIŞ)\b")


def noted(text: str, limit: int) -> str:
    """Yön söyleyen her paylaşımın altına kısa uyarı notu ekler; uzun metin nota yer kalacak kadar kısalır."""
    if NOTE in text or not _YON.search(text):
        return text
    return text[:limit - len(NOTE) - 1].rstrip() + "\n" + NOTE


def call(method: str, token: str | None = None, timeout: int = 12, file: tuple | None = None, note: bool = True, **params):
    """note=False: yalnız kullanıcının kendi özel sohbeti için, uyarı notu eklenmez."""
    base = os.environ.get("TELEGRAM_API_BASE", "").strip() or "https://api.telegram.org"
    for k, lim in (("text", 4096), ("caption", 1024)):
        if note and method.startswith("send") and params.get(k):
            params[k] = noted(str(params[k]), lim)
    body, kind = _form(params, file) if file else (urllib.parse.urlencode(params).encode(), "application/x-www-form-urlencoded")
    req = urllib.request.Request(f"{base}/bot{token or creds()[0]}/{method}", data=body, headers={"User-Agent": "GlobalAITrading", "Content-Type": kind})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (sabit https adresi)
            d = json.loads(r.read(4_000_000))
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read(5000))
        except ValueError:
            d = {}
        raise TgError(_why(e.code, str(d.get("description", ""))), e.code, int((d.get("parameters") or {}).get("retry_after") or 0)) from None
    except (OSError, ValueError):       # adres anahtarı içerir: asıl hata metni dışarı verilmez
        raise TgError("Telegram'a ulaşılamadı, birazdan tekrar dene") from None
    if not d.get("ok"):
        raise TgError("Telegram isteği kabul etmedi.")
    return d.get("result")


def connect(text: str) -> dict:
    """BotFather'ın tüm mesajı da yapıştırılabilir; anahtar içinden bulunur."""
    m = TOKEN_RE.search(text or "")
    if not m:
        raise TgError("Bot anahtarı bulunamadı. BotFather'ın verdiği, 123456789:AA… diye giden satırı yapıştır.")
    me = call("getMe", m.group(0))
    same = _L.get("token") == m.group(0)
    _save(token=m.group(0), bot=me.get("username", ""), chat=_L.get("chat") if same else None, title=_L.get("title") if same else None, pub=_L.get("pub") if same else None, pub_title=_L.get("pub_title") if same else None)
    return view()


def chats(token: str | None = None) -> list[dict]:
    """Botun eklendiği ya da bota yazılan sohbetler; son durum geçerlidir (çıkarıldıysa listelenmez)."""
    token = token or _L.get("token")
    if not token:
        raise TgError("Önce bot anahtarını bağla")
    found: dict[str, dict] = {}
    for u in call("getUpdates", token, offset=-100, limit=100, allowed_updates=json.dumps(["message", "channel_post", "my_chat_member"])) or []:
        mine = u.get("my_chat_member")
        c = (mine or u.get("message") or u.get("channel_post") or {}).get("chat") or {}
        if not c.get("id"):
            continue
        if mine and (mine.get("new_chat_member") or {}).get("status") in ("left", "kicked"):
            found.pop(str(c["id"]), None)
            continue
        name = c.get("title") or " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or c.get("username") or "Sohbet"
        found[str(c["id"])] = {"id": str(c["id"]), "title": name[:80], "type": c.get("type", ""), "public": bool(c.get("username")) and c.get("type") != "private"}
    return sorted(found.values(), key=lambda x: x["type"] != "channel")


def choose(chat_id: str) -> dict:
    c = next((x for x in chats() if x["id"] == str(chat_id)), None)      # yalnız botun gerçekten gördüğü sohbet
    if not c:
        raise TgError("Bu sohbet artık listede yok, yeniden ara")
    call("sendMessage", _L["token"], chat_id=c["id"], text="🦍 CRAZZYGORİLLA bağlandı.\nRobotların açtığı ve kapattığı işlemler, günlük özetler ve canlı piyasa bilgisi buraya gelecek.\nGoril sinyali · Tüm işlemler sanal parayla.")
    _save(chat=c["id"], title=c["title"], main_open=c["public"], **({"pub": None, "pub_title": None} if public() == c["id"] else {}))
    return view()


# ---- ikinci, herkese açık kanal: ders, fiyat, haber ve takvim (public_channel). BUY / SELL hep creds() kanalına gider.
def public() -> str:
    return "" if from_env() or not _L.get("chat") else str(_L.get("pub") or "")


def contact() -> str:
    return _L.get("contact") or ""


def _is_open(chat_id: str) -> bool:
    c = call("getChat", _L["token"], chat_id=chat_id) or {}
    return bool(c.get("username")) and c.get("type") != "private"


def check_main() -> None:
    """BUY / SELL kanalı herkese açık mı? Sunucu her açıldığında bir kez bakılır (kanal türü sonradan değişebilir)."""
    if not from_env() and _L.get("token") and _L.get("chat"):
        now = _is_open(str(_L["chat"]))
        if now != _L.get("main_open"):
            _save(main_open=now)


def choose_public(chat_id: str) -> dict:
    if from_env() or not _L.get("chat"):
        raise TgError("Önce BUY / SELL kanalını bağla")
    c = next((x for x in chats() if x["id"] == str(chat_id)), None)
    if not c or c["type"] == "private":
        raise TgError("Bu kanal artık listede yok, yeniden ara")
    if c["id"] == str(_L["chat"]):
        raise TgError("Bu kanala BUY / SELL gidiyor. Dersler için başka bir kanal seç.")
    if c["id"] == str((_store.get("meta", "telegram_sade") or {}).get("chat") or ""):
        raise TgError("Bu senin işlem kanalın, oraya BUY / SELL gidiyor. Dersler için başka bir kanal seç.")
    main_open = _is_open(str(_L["chat"]))
    call("sendMessage", _L["token"], chat_id=c["id"], text="🦍 CRAZZYGORİLLA eğitim kanalı\nCanlı fiyatlar, haberler, ekonomik takvim ve her pazar bir ders.\n" + NOTE)
    _save(pub=c["id"], pub_title=c["title"], main_open=main_open)
    return view()


def swap() -> dict:
    """İki kanalın görevini değiştirir: dersler öbürüne, BUY / SELL bu kanala."""
    if not public():
        raise TgError("Önce ikinci kanalı bağla")
    a, b = str(_L["chat"]), str(_L["pub"])
    is_open = _is_open(b)
    _save(chat=b, title=_L.get("pub_title"), pub=a, pub_title=_L.get("title"), main_open=is_open)
    return view()


def drop_public() -> dict:
    _save(pub=None, pub_title=None)
    return view()


def set_contact(name: str) -> dict:
    n = re.sub(r"^(https?://)?t\.me/|^@", "", (name or "").strip())
    if n and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", n):
        raise TgError("Kullanıcı adı en az 5 harf olmalı ve yalnız İngilizce harf, rakam ya da alt çizgi içermeli. Örnek: @gorilhoca")
    _save(contact=n)
    return view()


def set_want(d: dict) -> dict:
    _save(want={**want(), **{k: bool(v) for k, v in d.items() if k in WANT}})
    return view()


def unlink() -> dict:
    if _store is None:
        raise TgError("Sunucu henüz hazır değil, birazdan tekrar dene")
    keep = {k: _L[k] for k in ("want", "contact") if _L.get(k)}
    _L.clear()
    _save(**keep)
    return view()


def mark(**kw) -> None:
    """Son gönderilen işlem / özet: sunucu yeniden başlayınca ne tekrar yazılır ne atlanır."""
    if _store is not None:
        _store.put("meta", "telegram_mark", {**marks(), **kw})


def marks() -> dict:
    return (_store.get("meta", "telegram_mark") if _store is not None else None) or {}


def view() -> dict:
    env = from_env()
    return {"env": env, "bot": "" if env else _L.get("bot", ""), "has_token": env or bool(_L.get("token")), "chat": env or bool(_L.get("chat")), "title": "" if env else _L.get("title") or "", "want": want(),
            "chat_id": "" if env else str(_L.get("chat") or ""), "pub": bool(public()), "pub_title": (_L.get("pub_title") or "") if public() else "", "contact": contact(), "main_open": not env and bool(_L.get("main_open"))}
