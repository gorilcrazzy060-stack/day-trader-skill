"""Küresel bağlam merkezi: FRED (makro), Finnhub (haber/takvim), GDELT (küresel haber), TCMB EVDS (TL kurları).

Hiçbir değer uydurulmaz: kaynak ayarlı değilse 'kapalı', erişilemezse 'hata' yazılır. Sonuçlar 10 dk önbelleğe alınır;
`cached()` ağa çıkmaz (karar yolunu bloklamaz), `refresh()` arka planda çağrılır. Başlıklar karar puanına girmez.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (compatible; GlobalAITrading/0.3; research)"
TTL = 600
_LOCK = threading.Lock()
_CACHE: dict = {"ts": 0.0, "data": None}
FRED_SERIES = {"FEDFUNDS": "Fed faiz oranı (%)", "DGS10": "ABD 10Y tahvil (%)", "T10Y2Y": "10Y-2Y getiri farkı", "VIXCLS": "VIX", "UNRATE": "ABD işsizlik (%)", "CPIAUCSL": "ABD TÜFE (yıllık %)"}


def _env(k: str) -> str:
    return os.getenv(k, "").strip()


def _get(url: str, headers: dict | None = None, timeout: float = 12.0):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read())


# ---------------------------------------------------------------- ayrıştırıcılar (ağsız test edilebilir)
def parse_fred(series_id: str, payload: dict) -> dict | None:
    obs = [(o["date"], float(o["value"])) for o in payload.get("observations", []) if o.get("value") not in (".", None, "")]
    if not obs:
        return None
    val = obs[0][1]
    if series_id == "CPIAUCSL" and len(obs) >= 13:
        val = (obs[0][1] / obs[12][1] - 1) * 100
    return {"id": series_id, "label": FRED_SERIES.get(series_id, series_id), "value": round(val, 2), "date": obs[0][0], "prev": round(obs[1][1], 2) if len(obs) > 1 and series_id != "CPIAUCSL" else None}


def risk_regime(m: dict) -> dict:
    """Basit, açıklanabilir kural: VIX ve getiri eğrisi. Eksik veri → 'bilinmiyor'."""
    vix, curve = (m.get("VIXCLS") or {}).get("value"), (m.get("T10Y2Y") or {}).get("value")
    if vix is None:
        return {"regime": "unknown", "label": "Bilinmiyor", "reasons": ["VIX verisi yok"]}
    why = [f"VIX {vix:.1f}"]
    if curve is not None:
        why.append(f"10Y-2Y {curve:+.2f}" + (" (ters eğri)" if curve < 0 else ""))
    if vix >= 30:
        return {"regime": "risk_off", "label": "Riskten kaçış", "reasons": why}
    if vix >= 22 or (curve is not None and curve < 0 and vix >= 18):
        return {"regime": "caution", "label": "Temkinli", "reasons": why}
    return {"regime": "risk_on", "label": "Risk iştahı", "reasons": why}


def parse_news_items(payload, src: str) -> list[dict]:
    out = []
    for a in (payload if isinstance(payload, list) else payload.get("articles", [])) [:12]:
        title = (a.get("headline") or a.get("title") or "").strip()
        if title:
            out.append({"title": title[:200], "source": a.get("source") or a.get("domain") or src, "url": a.get("url", ""), "via": src})
    return out


def parse_evds(payload: dict) -> dict:
    out = {}
    items = [i for i in payload.get("items", []) if any(k != "Tarih" and i[k] not in (None, "") for k in i)]
    if items:
        last = items[-1]
        for k, v in last.items():
            if k not in ("Tarih", "UNIXTIME") and v not in (None, ""):
                out[k] = {"value": round(float(v), 4), "date": last.get("Tarih")}
    return out


# ---------------------------------------------------------------- toplayıcı
def _safe(name: str, fn, errors: dict):
    try:
        return fn()
    except Exception as e:  # kaynak hatası diğerlerini durdurmaz
        errors[name] = f"{type(e).__name__}: {str(e)[:100]}"
        return None


def collect() -> dict:
    errors: dict = {}
    out = {"ts": time.time(), "fred": {}, "news": [], "tr": {}, "calendar": [], "sources": {}, "errors": errors}
    k = _env("FRED_API_KEY")
    if k:
        for sid in FRED_SERIES:
            r = _safe("fred:" + sid, lambda sid=sid: parse_fred(sid, _get("https://api.stlouisfed.org/fred/series/observations?" + urllib.parse.urlencode(
                {"series_id": sid, "api_key": k, "file_type": "json", "sort_order": "desc", "limit": 14}))), errors)
            if r:
                out["fred"][sid] = r
    out["sources"]["fred"] = "aktif" if k and out["fred"] else ("hata" if k else "kapalı")
    fk = _env("FINNHUB_API_KEY")
    if fk:
        n = _safe("finnhub:news", lambda: parse_news_items(_get(f"https://finnhub.io/api/v1/news?category=general&token={fk}"), "Finnhub"), errors)
        out["news"] += n or []
        d0, d1 = datetime.now(timezone.utc), datetime.now(timezone.utc) + timedelta(days=7)
        cal = _safe("finnhub:calendar", lambda: _get("https://finnhub.io/api/v1/calendar/economic?" + urllib.parse.urlencode({"from": d0.strftime("%Y-%m-%d"), "to": d1.strftime("%Y-%m-%d"), "token": fk})), errors)
        if isinstance(cal, dict):
            out["calendar"] = [{"event": e.get("event"), "country": e.get("country"), "time": e.get("time"), "impact": e.get("impact")} for e in (cal.get("economicCalendar") or [])
                               if e.get("impact") in ("high", "medium")][:15]
    out["sources"]["finnhub"] = "aktif" if fk and out["news"] else ("hata" if fk else "kapalı")
    if _env("GDELT") != "0":  # anahtar gerektirmez
        q = urllib.parse.urlencode({"query": '("Borsa Istanbul" OR BIST100 OR "Turkish lira" OR "Federal Reserve" OR "stock market")', "mode": "artlist", "maxrecords": 15, "format": "json", "sort": "datedesc", "timespan": "1d"})
        g = _safe("gdelt", lambda: parse_news_items(_get("https://api.gdeltproject.org/api/v2/doc/doc?" + q), "GDELT"), errors)
        out["news"] += g or []
        out["sources"]["gdelt"] = "aktif" if g else "hata"
    ek = _env("EVDS_API_KEY")
    if ek:
        end, start = datetime.now(), datetime.now() - timedelta(days=10)
        for code in ("TP.DK.USD.A", "TP.DK.EUR.A"):
            r = _safe("evds:" + code, lambda code=code: parse_evds(_get("https://evds2.tcmb.gov.tr/service/evds/" + urllib.parse.urlencode(
                {"series": code, "startDate": start.strftime("%d-%m-%Y"), "endDate": end.strftime("%d-%m-%Y"), "type": "json"}), {"key": ek})), errors)
            if r:
                out["tr"].update(r)
    out["sources"]["tcmb"] = "aktif" if ek and out["tr"] else ("hata" if ek else "kapalı")
    out["regime"] = risk_regime(out["fred"])
    return out


def refresh(force: bool = False) -> dict:
    with _LOCK:
        if not force and _CACHE["data"] and time.time() - _CACHE["ts"] < TTL:
            return _CACHE["data"]
    d = collect()
    with _LOCK:
        _CACHE.update(ts=time.time(), data=d)
    return d


def cached() -> dict | None:
    """Ağa çıkmaz. Süresi dolduysa arka planda yeniler."""
    with _LOCK:
        d, ts = _CACHE["data"], _CACHE["ts"]
    if d is None or time.time() - ts >= TTL:
        threading.Thread(target=refresh, daemon=True).start()
    return d
