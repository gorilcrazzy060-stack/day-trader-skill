"""Canlı haber akışı: halka açık RSS/Atom beslemelerini arka planda yoklar, YENİ haberleri olay yolu (SSE) ile anında yayınlar.

- Hiçbir haber uydurulmaz; kaynağa erişilemezse durum 'hata' olarak gösterilir.
- Başlıklar yalnızca gösterim içindir (doğrulanmamış); karar motoruna puan olarak GİRMEZ.
- Beslemeler NEWS_FEEDS ile değiştirilebilir:  ad|url;ad|url
"""
from __future__ import annotations

import os
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.services import events

DEFAULT_FEEDS = [
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("Bloomberg HT", "https://www.bloomberght.com/rss"),
    ("AA Ekonomi", "https://www.aa.com.tr/tr/rss/default?cat=ekonomi"),
    ("NTV Ekonomi", "https://www.ntv.com.tr/ekonomi.rss"),
    ("Dünya", "https://www.dunya.com/rss"),
    ("Investing", "https://www.investing.com/rss/news.rss"),
]
MAX_ITEMS = 300
_TAG = re.compile(r"<[^>]+>")


def feeds() -> list[tuple[str, str]]:
    raw = os.environ.get("NEWS_FEEDS", "").strip()
    if not raw:
        return DEFAULT_FEEDS
    out = []
    for part in raw.split(";"):
        if "|" in part:
            n, u = part.split("|", 1)
            if n.strip() and u.strip().startswith(("http://", "https://")):
                out.append((n.strip(), u.strip()))
    return out or DEFAULT_FEEDS


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ts(s: str | None) -> float:
    if not s:
        return time.time()
    try:
        return parsedate_to_datetime(s).timestamp()
    except Exception:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except Exception:
            return time.time()


def _safe_link(u: str) -> str:
    return u if urlparse(u).scheme in ("http", "https") else ""


def parse_feed(xml_bytes: bytes, source: str) -> list[dict]:
    """RSS 2.0 ve Atom ayrıştırır. Hatalı XML ValueError verir."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        raise ValueError(f"XML okunamadı: {e}") from e
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        d: dict[str, str] = {}
        for ch in el:
            k = _local(ch.tag)
            if k == "link":
                d["link"] = (ch.get("href") or ch.text or "").strip() if not d.get("link") else d["link"]
            elif k in ("title", "pubDate", "published", "updated", "description", "summary") and k not in d:
                d[k] = "".join(ch.itertext()).strip()
        title = _TAG.sub("", d.get("title", "")).strip()
        link = _safe_link(d.get("link", ""))
        if not title or not link:
            continue
        summ = _TAG.sub("", d.get("description") or d.get("summary") or "").strip()
        items.append({"id": link, "title": title[:240], "link": link, "source": source, "summary": summ[:300],
                      "ts": _ts(d.get("pubDate") or d.get("published") or d.get("updated"))})
    return items


class NewsFeed:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.items: dict[str, dict] = {}
        self.status: dict[str, dict] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.poll_sec = max(10, int(os.environ.get("NEWS_POLL_SEC", "20")))

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="news-feed", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _fetch(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (GlobalAITrading news reader)", "Accept": "application/rss+xml, application/xml, text/xml, */*"})
        with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310 (yalnızca http/https beslemeleri)
            return r.read(2_000_000)

    def ingest(self, source: str, items: list[dict], first: bool) -> int:
        """Yeni öğeleri kaydeder; ilk yüklemede olay yayınlamaz (sayfa açılışında sel olmasın), sonrakilerde yayınlar."""
        new = []
        with self._lock:
            for it in items:
                if it["id"] not in self.items:
                    self.items[it["id"]] = it
                    new.append(it)
            if len(self.items) > MAX_ITEMS:
                keep = sorted(self.items.values(), key=lambda x: -x["ts"])[:MAX_ITEMS]
                self.items = {x["id"]: x for x in keep}
        if not first:
            for it in sorted(new, key=lambda x: x["ts"]):
                events.publish("news", it)
        return len(new)

    def poll_one(self, name: str, url: str) -> None:
        first = name not in self.status or self.status[name].get("count", 0) == 0
        t0 = time.time()
        try:
            items = parse_feed(self._fetch(url), name)
            n = self.ingest(name, items, first)
            self.status[name] = {"ok": True, "count": len(items), "new": n, "last_ok": time.time(), "ms": int((time.time() - t0) * 1000), "error": None}
        except Exception as e:  # ağ/XML hatası: açıkça göster, uydurma veri yok
            prev = self.status.get(name, {})
            self.status[name] = {"ok": False, "count": prev.get("count", 0), "new": 0, "last_ok": prev.get("last_ok"), "ms": None, "error": str(e)[:160]}

    def _loop(self) -> None:
        while not self._stop.is_set():
            lst = feeds()
            threads = [threading.Thread(target=self.poll_one, args=f, daemon=True) for f in lst]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=15)
            self._stop.wait(self.poll_sec)

    def snapshot(self, limit: int = 100, source: str | None = None, q: str | None = None) -> dict:
        with self._lock:
            rows = list(self.items.values())
        if source:
            rows = [r for r in rows if r["source"] == source]
        if q:
            ql = q.lower()
            rows = [r for r in rows if ql in r["title"].lower() or ql in r["summary"].lower()]
        rows.sort(key=lambda x: -x["ts"])
        return {"items": rows[:limit], "sources": [{"name": n, **s} for n, s in self.status.items()], "poll_sec": self.poll_sec,
                "configured": [n for n, _ in feeds()]}


_FEED: NewsFeed | None = None


def get_feed() -> NewsFeed:
    global _FEED
    if _FEED is None:
        _FEED = NewsFeed()
    return _FEED
