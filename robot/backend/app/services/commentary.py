"""Canlı yorum akışı: dakikada 1 yeni yorum.

Üç tür, HEPSİ ETİKETLİ ve kaynaklı:
  - yatırımcı: StockTwits herkese açık akışı ve Reddit herkese açık gönderileri (gerçek kullanıcı paylaşımı, yazar + bağlantı)
  - uzman/analist: analiz RSS kaynakları (FXStreet, Investing teknik, Seeking Alpha vb.) — yayıncı adıyla
  - sistem: uygulamanın kendi sinyal/doğrulama + topluluk-duyarlılığı karşılaştırması (kural tabanlı)
Hiçbir yorum uydurulmaz: kaynaklara erişilemezse yalnız sistem yorumları akar ve kaynak durumu açıkça gösterilir.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from collections import deque

UA = "Mozilla/5.0 (CrazzyGorilla-Commentary)"
ST_SYMS = ["BTC.X", "ETH.X", "SOL.X", "SPY", "QQQ", "NVDA", "AMD", "TSLA", "AAPL"]
REDDIT = ["wallstreetbets", "stocks", "investing", "CryptoCurrency", "Bitcoin", "BorsaIstanbul"]
ANALYST_RSS = [("FXStreet Analiz", "https://www.fxstreet.com/rss/analysis"), ("Investing Teknik", "https://www.investing.com/rss/market_overview_Technical.rss"),
               ("Seeking Alpha", "https://seekingalpha.com/market_currents.xml"), ("DailyFX", "https://www.dailyfx.com/feeds/market-news")]
_TAG = re.compile(r"<[^>]+>")
EMIT_EVERY = 60.0


def _get(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - sabit https kaynaklar
        return r.read(2_000_000)


def _clean(t: str, n: int = 280) -> str:
    t = _TAG.sub("", t or "").replace("\n", " ").strip()
    return (t[: n - 1] + "…") if len(t) > n else t


def fetch_stocktwits() -> tuple[list[dict], dict]:
    posts, crowd = [], {}
    for s in ST_SYMS:
        d = json.loads(_get(f"https://api.stocktwits.com/api/2/streams/symbol/{s}.json"))
        bull = bear = 0
        for m in d.get("messages", [])[:30]:
            sent = ((m.get("entities") or {}).get("sentiment") or {}).get("basic")
            bull += sent == "Bullish"; bear += sent == "Bearish"
            body = _clean(m.get("body", ""))
            if len(body) < 40 or "http" in body[:12]:
                continue
            u = m.get("user") or {}
            posts.append({"id": f"st{m['id']}", "kind": "investor", "author": "@" + u.get("username", "?"), "source": "StockTwits", "symbol": s.replace(".X", ""), "text": body,
                          "sentiment": {"Bullish": "yükseliş", "Bearish": "düşüş"}.get(sent, "nötr"), "ts": _iso(m.get("created_at")), "link": f"https://stocktwits.com/{u.get('username', '')}/message/{m['id']}"})
        if bull + bear >= 5:
            crowd[s.replace(".X", "")] = {"bull": bull, "bear": bear}
    return posts, crowd


def _iso(s: str | None) -> float:
    try:
        from datetime import datetime
        return datetime.fromisoformat((s or "").replace("Z", "+00:00")).timestamp()
    except Exception:
        return time.time()


def fetch_reddit() -> list[dict]:
    out = []
    for sub in REDDIT:
        try:
            d = json.loads(_get(f"https://www.reddit.com/r/{sub}/hot.json?limit=12"))
        except Exception:
            continue
        for c in d["data"]["children"]:
            p = c["data"]
            if p.get("stickied") or p.get("over_18"):
                continue
            out.append({"id": "rd" + p["id"], "kind": "investor", "author": "u/" + p.get("author", "?"), "source": f"Reddit r/{sub}", "symbol": None,
                        "text": _clean(p.get("title", "") + (" — " + p["selftext"] if p.get("selftext") else "")), "sentiment": "nötr", "ts": p.get("created_utc", time.time()),
                        "link": "https://www.reddit.com" + p.get("permalink", "")})
    if not out:
        raise OSError("Reddit erişilemedi")
    return out


def fetch_analysts() -> list[dict]:
    from app.services.news_feed import parse_feed
    out = []
    for name, url in ANALYST_RSS:
        try:
            for it in parse_feed(_get(url), name)[:8]:
                out.append({"id": "an" + it["id"], "kind": "expert", "author": name, "source": name, "symbol": None, "text": _clean(it["title"] + (" — " + it["summary"] if it["summary"] else "")),
                            "sentiment": "nötr", "ts": it["ts"] or time.time(), "link": it["link"]})
        except Exception:
            continue
    if not out:
        raise OSError("Analist kaynakları erişilemedi")
    return out


def system_comments(terminal, crowd: dict) -> list[dict]:
    """Uygulamanın kendi yorumu: onaylı sinyal + doğrulama + (varsa) topluluk duyarlılığıyla karşılaştırma."""
    from app.services import horizon, signal_verify
    out = []
    try:
        rows = horizon.get_scanner().snapshot()["rows"]
    except Exception:
        return out
    cand = []
    for r in rows:
        best = None
        for tf, h in r["h"].items():
            if h.get("tier") == "confirmed" and h.get("bias") in ("BUY", "SELL") and (best is None or h["conf"] > best[1]["conf"]):
                best = (tf, h)
        if best:
            cand.append((r, best))
    cand.sort(key=lambda x: -x[1][1]["conf"])
    for r, (tf, h) in cand[:8]:
        side = "AL" if h["bias"] == "BUY" else "SAT"
        try:
            v = signal_verify.verify(terminal, r["market"], r["symbol"], side)
        except Exception:
            continue
        c = h["conf"] * 100 if h["conf"] <= 1 else h["conf"]
        base = r["symbol"].split("/")[0]
        txt = f"{r['symbol']} için {tf} {side} sinyali, güven %{round(c)}; doğrulama {v['passed']}/{v['total']} ({v['status']})."
        cr = crowd.get(base)
        if cr:
            tot = cr["bull"] + cr["bear"]; bp = round(cr["bull"] / tot * 100)
            agree = (bp >= 55 and side == "AL") or (bp <= 45 and side == "SAT")
            txt += f" Topluluk (StockTwits, {tot} etiketli paylaşım) %{bp} yükseliş yönlü → sinyal ile {'UYUMLU' if agree else 'ÇELİŞKİLİ' if (bp >= 55 or bp <= 45) else 'belirsiz'}."
        if v["status"] == "SIM":
            txt = "[SİMÜLASYON verisi] " + txt
        out.append({"id": f"sy{r['symbol']}{side}{int(time.time() // 900)}", "kind": "system", "author": "Sistem", "source": "CRAZZYGORİLLA analiz", "symbol": base, "text": txt,
                    "sentiment": "yükseliş" if side == "AL" else "düşüş", "ts": time.time(), "link": f"#/market/{r['market']}/{r['symbol']}"})
    return out


_TR_CACHE: dict[str, str | None] = {}


def to_turkish(text: str) -> str | None:
    """Metni Türkçeye çevirir (anahtarsız Google gtx ucu). Zaten Türkçeyse aynen döner; çeviri alınamazsa None (İngilizce gösterilmez)."""
    if text in _TR_CACHE:
        return _TR_CACHE[text]
    import urllib.parse
    import json as _j
    try:
        url = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=tr&dt=t&q=" + urllib.parse.quote(text[:500])
        d = _j.loads(_get(url, timeout=8).decode("utf-8", "replace"))
        out = "".join(seg[0] for seg in d[0] if seg and seg[0]).strip()
        res = text if (len(d) > 2 and d[2] == "tr") else (out or None)
    except Exception:  # noqa: BLE001
        res = None
    if len(_TR_CACHE) > 500:
        _TR_CACHE.clear()
    _TR_CACHE[text] = res
    return res


class Commentary:
    def __init__(self, terminal):
        self.t = terminal
        self.items: deque = deque(maxlen=80)     # yayınlananlar (en yeni solda)
        self.pool: list[dict] = []               # henüz yayınlanmamış gerçek paylaşımlar
        self.seen: set[str] = set()
        self.crowd: dict = {}
        self.sources: dict[str, dict] = {}
        self._fetched = 0.0
        self._n = 0
        self._th = None
        self._lock = threading.Lock()

    def refresh(self):
        def run(name, fn):
            try:
                r = fn()
                posts = r[0] if isinstance(r, tuple) else r
                if isinstance(r, tuple):
                    self.crowd = r[1]
                self.sources[name] = {"ok": True, "n": len(posts), "ts": time.time()}
                return posts
            except Exception as e:
                self.sources[name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:90]}", "ts": time.time()}
                return []
        got = run("StockTwits", fetch_stocktwits) + run("Reddit", fetch_reddit) + run("Analist RSS", fetch_analysts)
        tr_ok = 0
        out = []
        for p in sorted(got, key=lambda x: -x["ts"])[:60]:      # çeviri yükünü sınırla: en yeni 60
            if p["id"] in self.seen:
                continue
            t = to_turkish(p["text"])
            if t:
                out.append(dict(p, text=t, orig=p["text"], translated=True))
                tr_ok += 1
        self.sources["Türkçe çeviri"] = {"ok": tr_ok > 0 or not got, "n": tr_ok, "ts": time.time(), **({} if tr_ok or not got else {"error": "çeviri servisi yanıt vermedi; İngilizce yorumlar gösterilmiyor"})}
        got = out
        with self._lock:
            have = {p["id"] for p in self.pool}
            for p in sorted(got, key=lambda x: x["ts"]):
                if p["id"] not in self.seen and p["id"] not in have:
                    self.pool.append(p)
            self.pool = self.pool[-200:]
        self._fetched = time.time()

    def emit_one(self) -> dict | None:
        """Sıradaki yorumu yayınlar: sırayla gerçek paylaşım (yeniden eskiye), her 3. yorum sistem yorumu."""
        item = None
        with self._lock:
            self._n += 1
            want_sys = self._n % 3 == 0 or not self.pool
            if not want_sys and self.pool:
                self.pool.sort(key=lambda x: x["ts"])
                item = self.pool.pop()   # en yeni gerçek paylaşım
        if item is None:
            try:
                for c in system_comments(self.t, self.crowd):
                    if c["id"] not in self.seen:
                        item = c
                        break
            except Exception:
                item = None
            if item is None:
                with self._lock:
                    if self.pool:
                        self.pool.sort(key=lambda x: x["ts"])
                        item = self.pool.pop()
        if item is None:
            return None
        item = dict(item, shown_ts=time.time())
        self.seen.add(item["id"])
        with self._lock:
            self.items.appendleft(item)
        try:
            from app.services import events
            events.publish("comment", item)
        except Exception:
            pass
        return item

    def snapshot(self, n: int = 40) -> dict:
        with self._lock:
            items = list(self.items)[:n]
        return {"items": items, "sources": self.sources, "every_s": EMIT_EVERY,
                "note": "Yatırımcı ve uzman paylaşımları kaynağından alıntıdır (makine çevirisiyle Türkçe, bağlantılı); 'Sistem' satırları uygulamanın kural tabanlı yorumudur. Yatırım tavsiyesi değildir."}

    def start(self):
        if self._th:
            return
        self._th = threading.Thread(target=self._run, daemon=True, name="commentary")
        self._th.start()

    def _run(self):
        time.sleep(8)
        try:
            self.refresh()
        except Exception:
            pass
        for _ in range(3):           # ilk açılışta akış boş görünmesin
            try:
                self.emit_one()
            except Exception:
                pass
            time.sleep(1)
        while True:
            time.sleep(EMIT_EVERY)
            try:
                if time.time() - self._fetched > 300:
                    self.refresh()
                self.emit_one()
            except Exception:
                pass


_INST: Commentary | None = None


def get(terminal) -> Commentary:
    global _INST
    if _INST is None:
        _INST = Commentary(terminal)
    return _INST
