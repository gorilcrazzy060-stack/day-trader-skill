"""Küresel veri → sinyal: makro göstergeler, korku/açgözlülük ve haber başlıklarından kural tabanlı piyasa yönü.
Hiçbir değer uydurulmaz; alınamayan kaynak 'missing' olarak raporlanır. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import time

from app.markets.registry import MACRO_REFS

POS = ("rally", "surge", "record", "beats", "gains", "rises", "jumps", "soars", "optimis", "yüksel", "rekor", "artış", "güçlü")
NEG = ("plunge", "crash", "falls", "slump", "fears", "war", "recession", "selloff", "sell-off", "cuts", "default", "düşüş", "çöküş", "savaş", "kriz", "resesyon")


def _z(f: dict, k: str) -> float | None:
    v = f.get(k) or {}
    z = v.get("z20")
    return float(z) if isinstance(z, (int, float)) and z == z else None


def rules(snap: dict) -> list[dict]:
    f = snap.get("factors") or {}
    out: list[dict] = []

    def add(id_, title, side, assets, strength, reason, src):
        out.append({"id": id_, "title": title, "side": side, "assets": assets, "strength": int(max(5, min(100, strength))), "reason": reason, "source": src})

    vix, dxy, y10, gold, oil, spx = (_z(f, k) for k in ("vix", "dxy", "us10y", "gold", "oil", "spx"))
    risk = snap.get("risk") or 0
    if vix is not None and (vix > 1 or risk < -0.3):
        add("riskoff", "Risk-off: korku yükseliyor", "SAT", ["Kripto", "ABD hisse", "BIST"], 40 + 25 * max(vix, 0) + 30 * max(-risk, 0),
            f"VIX 20g z={vix:+.1f}σ, makro risk skoru {risk:+.2f}: riskli varlıklarda baskı beklenir.", "VIX · makro rejim")
        add("riskoff-gold", "Güvenli liman talebi", "AL", ["Altın", "Tahvil"], 35 + 20 * max(vix, 0), "Korku endeksi yükselirken altın/tahvil genelde bid alır.", "VIX")
    elif risk > 0.3 and (vix is None or vix < 0.5):
        add("riskon", "Risk-on: iştah yüksek", "AL", ["Kripto", "ABD hisse", "BIST"], 40 + 40 * risk + (15 * spx if spx and spx > 0 else 0),
            f"Makro risk skoru {risk:+.2f}" + (f", S&P 20g z={spx:+.1f}σ" if spx is not None else "") + ": risk iştahı destekleyici.", "S&P · VIX")
    if dxy is not None and abs(dxy) > 1:
        up = dxy > 0
        add("dxy", "Dolar güçleniyor" if up else "Dolar zayıflıyor", "SAT" if up else "AL", ["Altın", "Kripto", "Gelişen piyasa FX"], 35 + 25 * abs(dxy),
            f"DXY 20g z={dxy:+.1f}σ: dolar " + ("güçlenmesi emtia/kripto için rüzgâr karşıtı." if up else "zayıflaması emtia/kripto için destekleyici."), "DXY")
    if y10 is not None and abs(y10) > 1:
        up = y10 > 0
        add("us10y", "Tahvil faizi yükseliyor" if up else "Tahvil faizi geriliyor", "SAT" if up else "AL", ["ABD teknoloji", "Kripto"], 35 + 25 * abs(y10),
            f"ABD 10Y z={y10:+.1f}σ: " + ("yüksek faiz büyüme varlıklarını baskılar." if up else "faiz düşüşü büyüme varlıklarını destekler."), "ABD 10Y")
    if gold is not None and abs(gold) > 1:
        add("gold", "Altın momentumu " + ("güçlü" if gold > 0 else "zayıf"), "AL" if gold > 0 else "SAT", ["Altın"], 35 + 25 * abs(gold), f"Altın 20g z={gold:+.1f}σ.", "Altın")
    if oil is not None and abs(oil) > 1:
        add("oil", "Petrol " + ("yükseliyor" if oil > 0 else "düşüyor"), "AL" if oil > 0 else "SAT", ["Petrol", "Enerji hisseleri"], 35 + 25 * abs(oil),
            f"WTI 20g z={oil:+.1f}σ" + (" — enflasyon baskısı riski." if oil > 0 else " — enflasyon baskısını azaltır."), "WTI")
    if not out:
        add("calm", "Belirgin küresel sinyal yok", "İZLE", ["Tümü"], 20, "Makro göstergeler normal aralıkta; yön için varlık bazlı analize bakın.", "makro")
    out.sort(key=lambda x: -x["strength"])
    return out


def tilt(title: str) -> int:
    t = title.lower()
    return sum(w in t for w in POS) - sum(w in t for w in NEG)


def build(terminal) -> dict:
    snap, refs = terminal.macro()
    rows = []
    for k, (ysym, venue, label) in MACRO_REFS.items():
        fr = refs.get(k)
        if fr is None or len(fr.c) < 2:
            rows.append({"key": k, "label": label, "price": None, "error": (snap.get("missing", {}).get(k) or {}).get("error", "veri yok")})
            continue
        last, prev = float(fr.c[-1]), float(fr.c[-2])
        spark = [round(float(x), 4) for x in fr.c[-30:]]
        rows.append({"key": k, "label": label, "price": last, "chg_pct": (last / prev - 1) * 100 if prev else None, "spark": spark,
                     "source": fr.source, "simulated": bool(fr.is_simulated), "delayed": bool(fr.delayed)})
    fg = None
    try:
        from app.services import crypto_ai
        fg = crypto_ai.fear_greed()
    except Exception:  # noqa: BLE001
        fg = None
    sigs = rules(snap)
    if fg and isinstance(fg.get("value"), (int, float)):
        v = fg["value"]
        if v <= 25:
            sigs.append({"id": "fg", "title": "Kripto aşırı korku", "side": "AL", "assets": ["Kripto"], "strength": int(40 + (25 - v)), "reason": f"Korku/Açgözlülük {v:.0f}: tarihsel olarak karşıt (contrarian) alım bölgesi, ama düşen bıçak riski var.", "source": "alternative.me"})
        elif v >= 75:
            sigs.append({"id": "fg", "title": "Kripto aşırı açgözlülük", "side": "SAT", "assets": ["Kripto"], "strength": int(40 + (v - 75)), "reason": f"Korku/Açgözlülük {v:.0f}: aşırı iyimserlik, geri çekilme riski artar.", "source": "alternative.me"})
        sigs.sort(key=lambda x: -x["strength"])
    news, bull, bear, src = [], 0, 0, set()
    try:
        from app.services import news_feed
        for it in news_feed.get_feed().snapshot(40)["items"]:
            tl = tilt(it["title"])
            bull += tl > 0
            bear += tl < 0
            src.add(it["source"])
            if len(news) < 8:
                news.append({"title": it["title"], "source": it["source"], "ts": it["ts"], "tilt": tl, "link": it.get("link")})
    except Exception:  # noqa: BLE001
        pass
    picks = []
    for (m, _persist), (ts, res) in list(terminal.__dict__.get("_scan_cache", {}).items()):
        if _persist or time.time() - ts > 600:
            continue
        for r in res:
            if r.get("action") in ("BUY", "SELL"):
                picks.append({"market": r["market"], "symbol": r["symbol"], "name": r.get("name"), "side": "AL" if r["action"] == "BUY" else "SAT", "confidence": r.get("confidence")})
    picks.sort(key=lambda x: -(x["confidence"] or 0))
    risk = snap.get("risk") or 0
    for p in picks:
        riskasset = p["market"] in ("crypto", "us_equities", "bist")
        wind = "nötr"
        if riskasset and abs(risk) > 0.15:
            wind = "uyumlu" if (risk > 0) == (p["side"] == "AL") else "ters"
        p["global_wind"] = wind
    return {"regime": snap.get("regime_label"), "risk": risk, "macro_ok": snap.get("sources_ok"), "macro_total": snap.get("sources_total"),
            "missing": snap.get("missing", {}), "data_source": snap.get("data_source"), "markets": rows, "fear_greed": fg, "signals": sigs,
            "news": news, "news_tilt": {"bull": bull, "bear": bear, "sources": sorted(src)}, "picks": picks[:12], "ts": time.time(),
            "note": "Kural tabanlı küresel yön özeti; yatırım tavsiyesi değildir. Veri alınamayan kaynaklar 'missing' altında listelenir."}
