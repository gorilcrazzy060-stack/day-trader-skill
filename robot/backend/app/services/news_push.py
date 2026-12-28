"""Canlı ekonomi haberleri: Türkçe kaynakların yeni başlıkları, kaynağı ve bağlantısıyla botlara gider.
Başlık değiştirilmez ve yorum eklenmez; 15 dakikada en çok bir mesaj, aynı haber ikinci kez gitmez."""
from __future__ import annotations

import hashlib
import html
import re
import time

from app.services import telegram_link as tl
from app.services.trade_messages import _hm

SOURCES = {"Bloomberg HT", "AA Ekonomi", "NTV Ekonomi", "Dünya"}
GAP_S, MAX_N, FRESH_S, KEEP = 900, 5, 3 * 3600, 150
_KEY = re.compile(r"faiz|enflasyon|merkez bankas|\btcmb|\bfed\b|\becb\b|powell|altin(?!da\b|daki|a\b)|gümüş|petrol|brent|doğal ?gaz|\blng\b|dolar(?!lik)|\beuro\b|\bkur\b|döviz|\byen\b|sterlin|borsa|\bbist|hisse|endeks|nasdaq|s&p|"
                  r"wall street|nvidia|apple|tesla|çip|bitcoin|kripto|ethereum|coinbase|tahvil|büyüme|gsyh|işsizlik|istihdam|ihracat|ithalat|cari açik|gümrük vergi|yaptirim|opec|piyasa|\bspk\b|resesyon|bilanço|ekonomik güven|\btrump\b|\bbanka|kredi not|moody|fitch|hürmüz|vergi|yatirimci")
_JUNK = re.compile(r"ne kadar oldu|kaç tl|kaç lira|canli izle|burç|foto galeri|maaş|ikramiye|ne zaman yatacak|kimdir|ek hesap|kredi karti")


def _low(s: str) -> str:
    return s.replace("İ", "i").lower().replace("ı", "i")          # BIST, NVIDIA ve FAİZ aynı kuralla bulunur


def _words(s: str) -> set[str]:
    return {w[:6] for w in re.findall(r"\w{3,}", _low(s))}


def _id(link: str) -> str:
    return hashlib.sha1(link.encode()).hexdigest()[:10]


def wanted(title: str) -> bool:
    t = _low(title)
    return bool(_KEY.search(t)) and not _JUNK.search(t)


def pick(items: list[dict], mark: dict, now: float) -> tuple[list[dict], dict]:
    """Gidecek haberler ve yeni iz. İlk açılışta yalnız son 3 saatin haberleri gider, eskiler dökülmez."""
    seen, since = list(mark.get("seen") or []), max(now - FRESH_S, float(mark.get("start") or now - FRESH_S))
    old, out = [set(x) for x in mark.get("last") or []], []
    for it in sorted(items, key=lambda x: -x["ts"]):
        title = html.unescape(it["title"]).strip()
        if it["source"] not in SOURCES or not since <= it["ts"] <= now + 300 or _id(it["link"]) in seen or not wanted(title):
            continue
        w = _words(title)
        if any(len(w & o) >= .5 * max(1, min(len(w), len(o))) for o in old):       # aynı haberi başka kaynak da yazmış
            seen.append(_id(it["link"]))
            continue
        out.append({**it, "title": title})
        seen.append(_id(it["link"]))
        old.append(w)
        if len(out) == MAX_N:
            break
    return out, {"start": since if mark.get("start") is None else mark["start"], "at": now if out else mark.get("at", 0), "seen": seen[-KEEP:], "last": [sorted(x) for x in old[-40:]]}


def text(items: list[dict], now: float) -> str:
    return f"📰 Canlı haberler, {_hm(now)}\n\n" + "\n\n".join(f"{x['title']}\n{x['source']}: {x['link']}" for x in items)


def tick(items: list[dict], now: float | None = None) -> str | None:
    now, mark = now or time.time(), tl.marks().get("haberler") or {}
    if now - float(mark.get("at") or 0) < GAP_S:
        return None
    got, new = pick(items, mark, now)
    if new != mark and (got or len(new["seen"]) != len(mark.get("seen") or []) or not mark):
        tl.mark(haberler=new)
    return text(got, now) if got else None
