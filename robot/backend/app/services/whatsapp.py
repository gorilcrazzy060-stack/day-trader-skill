"""Kullanıcının kendi WhatsApp'ına kısa yazı: açılan ve kapanan sanal işlemler, önemli haberler, özetler.
Aracı: callmebot.com (resmî değil, yalnız kişisel kullanım, yalnız yazı). Numara ve kodu kullanıcı uygulamadan kendisi girer;
ikisi de depoda kalır, ekrana ve kayda yazılmaz."""
from __future__ import annotations

import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app.services import sade_kanal as S, telegram_link as tl

KEY, GAP_S, LIMIT, KEEP_S = "whatsapp", 60, 900, 3 * 3600
RETRY_S = (60, 300, 900, 1800)
_Q: list[dict] = []
_L = threading.Lock()
_ST: dict = {"next": 0.0, "tries": 0, "sent": 0, "code": ""}


def _doc() -> dict:
    return (tl._store.get("meta", KEY) if tl._store is not None else None) or {}


def linked() -> bool:
    d = _doc()
    return bool(d.get("phone") and d.get("key"))


def view() -> dict:
    d = _doc()
    return {"on": linked(), "tail": str(d.get("phone") or "")[-2:], "error": d.get("error") or "", "sent": _ST["sent"], "code": _ST["code"]}


def _send(phone: str, key: str, text: str) -> None:
    base = os.environ.get("CALLMEBOT_API_BASE", "").strip() or "https://api.callmebot.com"
    q = urllib.parse.urlencode({"phone": phone, "text": text[:LIMIT], "apikey": key})
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{base}/whatsapp.php?{q}", headers={"User-Agent": "GlobalAITrading"}), timeout=30) as r:  # noqa: S310 (sabit https adresi)
            code, body = r.status, r.read(4000).decode("utf-8", "replace").lower()
    except urllib.error.HTTPError as e:
        code, body = e.code, ""
    except (OSError, ValueError):                     # adres numarayı ve kodu içerir: asıl hata metni dışarı verilmez
        raise tl.TgError("WhatsApp servisine ulaşılamadı, birazdan tekrar dene") from None
    hit = next((w for w in ("invalid", "not valid", "paused", "too many", "limit", "blocked", "not activated", "error") if w in body), "")
    _ST["code"] = f"{code} {hit}".strip()             # durum sayfası için: yalnız sayı ve bilinen kelime, numara ve metin değil
    if code in (403, 429) or hit in ("paused", "too many", "limit", "blocked"):
        raise tl.TgError("WhatsApp servisi şu an mesaj kabul etmiyor, robot kendiliğinden yeniden deneyecek")
    if code == 401 or hit in ("invalid", "not valid", "not activated"):
        raise tl.TgError("WhatsApp servisi numarayı ya da kodu kabul etmedi. Numarayı ülke koduyla yaz, kodu yeniden kopyala.")
    if code != 200 or hit:
        raise tl.TgError("WhatsApp servisi mesajı almadı, birazdan tekrar dene")


def connect(phone: str, key: str) -> dict:
    phone, key = re.sub(r"[\s().-]", "", phone or ""), (key or "").strip()
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
        raise tl.TgError("Numarayı ülke koduyla yaz, örnek: +90 5xx xxx xx xx")
    if not re.fullmatch(r"[A-Za-z0-9]{4,40}", key):
        raise tl.TgError("Kod, WhatsApp'tan gelen mesajdaki APIKEY yazısından sonraki sayıdır")
    if tl._store is None:
        raise tl.TgError("Sunucu henüz hazır değil, birazdan tekrar dene")
    _send(phone, key, "Bağlandı. İşlemler buraya yazılacak.")
    tl._store.put("meta", KEY, {"phone": phone, "key": key, "error": "", "ts": time.time()})
    _ST.update(next=time.time() + GAP_S, tries=0)
    return view()


def unlink() -> dict:
    if tl._store is not None:
        tl._store.delete("meta", KEY)
    with _L:
        _Q.clear()
    return view()


def post(text: str) -> None:
    """Haber ve özet: karakter adı ve emoji çıkar, alt satır yazılmaz (yalnız kullanıcı okur)."""
    t = S.plain(text).replace(S.FOOT, "").replace(tl.NOTE, "").strip() if linked() else ""
    if t:
        with _L:
            if not any(q.get("t") == t for q in _Q):       # ana kanalın yeniden denemesi ikinci kez yazılmaz
                _Q.append({"t": t, "at": time.time()})
                del _Q[:-30]


def add(d: dict, row) -> None:
    """Açılan ya da kapanan sanal işlem. row(d): kayıttaki işlem ya da None."""
    if d.get("what") in ("open", "close") and linked():
        with _L:
            _Q.append({"d": d, "row": row, "at": time.time()})
            del _Q[:-30]


def _text(q: dict) -> str:
    if "t" not in q:
        p = q["row"](q["d"])
        q["t"] = (S.text(q["d"]["what"], p) or "").replace(S.FOOT, "").strip() if p else ""
    return q["t"]


def flush() -> int:
    """Dakikada en çok bir mesaj: arada birikenler tek mesajda birleşir."""
    now = time.time()
    if not _Q or now < _ST["next"]:
        return 0
    if not linked():
        _Q.clear()
        return 0
    take, out = [], ""
    for q in list(_Q):
        try:
            t = _text(q) if now - q["at"] < KEEP_S else ""   # saatler sonra bayat işlem yazılmaz
        except Exception:  # noqa: BLE001 (bozuk kayıt sırayı tıkamaz)
            t = ""
        if t and out and len(out) + len(t) + 7 > LIMIT:
            break
        out += ("\n\n---\n\n" if out and t else "") + t
        take.append(q)
    d = _doc()
    try:
        if out:
            _send(d["phone"], d["key"], out)
            _ST.update(next=now + GAP_S, sent=_ST["sent"] + 1)
    except tl.TgError as e:
        if d.get("error") != str(e):
            tl._store.put("meta", KEY, {**d, "error": str(e)})
        _ST["next"] = now + RETRY_S[min(_ST["tries"], len(RETRY_S) - 1)]
        _ST["tries"] += 1
        if _ST["tries"] <= len(RETRY_S):
            return 0
    else:
        _ST["tries"] = 0
        if out and d.get("error"):
            tl._store.put("meta", KEY, {**d, "error": ""})
    with _L:
        for q in take:
            if q in _Q:
                _Q.remove(q)
    return 1 if out else 0
