"""Terminal Masası yardımcıları: sektör/piyasa haritası (tarayıcı verisinden) ve kripto vadeli işlem fonlama oranları (Binance, anahtarsız)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from app.markets.registry import MARKETS
from app.services import screener

_F: dict = {"ts": 0.0, "data": None}


def sectors() -> dict:
    screener.ensure()
    with screener._LOCK:
        rows = list(screener._ST["rows"].values())
        scanning = screener._ST["scanning"]
    out = []
    for mid, md in MARKETS.items():
        rs = [r for r in rows if r["market"] == mid]
        if not rs:
            continue
        avg = sum(r["chg"] for r in rs) / len(rs)
        up = sum(r["chg"] > 0 for r in rs)
        best = max(rs, key=lambda r: r["chg"])
        worst = min(rs, key=lambda r: r["chg"])
        out.append({"market": mid, "name": md.short, "n": len(rs), "avg_chg": round(avg, 2), "up": up, "down": len(rs) - up,
                    "best": {"symbol": best["symbol"], "chg": round(best["chg"], 2)}, "worst": {"symbol": worst["symbol"], "chg": round(worst["chg"], 2)}})
    movers = sorted(rows, key=lambda r: -abs(r["chg"]))[:8]
    return {"sectors": out, "movers": [{"market": r["market"], "symbol": r["symbol"], "chg": round(r["chg"], 2), "price": r["price"]} for r in movers],
            "scanned": len(rows), "scanning": scanning, "simulated": any(r["simulated"] for r in rows)}


def funding(symbols: list[str]) -> dict:
    """Binance USDT-M vadeli işlem fonlama oranı + işaret fiyatı. Erişilemezse hata mesajı döner; veri uydurulmaz."""
    want = {s.replace("/", "") for s in symbols}
    if _F["data"] and time.time() - _F["ts"] < 60:
        data = _F["data"]
    else:
        try:
            req = urllib.request.Request("https://fapi.binance.com/fapi/v1/premiumIndex", headers={"User-Agent": "GlobalAITrading"})
            with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310 - sabit https
                data = json.loads(r.read(3_000_000).decode())
            _F.update(ts=time.time(), data=data)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            return {"ok": False, "error": f"Binance vadeli erişilemedi ({type(e).__name__})", "rows": []}
    rows = []
    for d in data:
        if d.get("symbol") in want:
            fr = float(d.get("lastFundingRate") or 0)
            mark, idx = float(d.get("markPrice") or 0), float(d.get("indexPrice") or 0)
            rows.append({"symbol": d["symbol"][:-4] + "/USDT", "funding_pct": round(fr * 100, 4), "ann_pct": round(fr * 100 * 3 * 365, 1), "mark": mark,
                         "basis_pct": round((mark / idx - 1) * 100, 3) if idx else None, "next_ts": (d.get("nextFundingTime") or 0) / 1000})
    rows.sort(key=lambda r: -abs(r["funding_pct"]))
    return {"ok": True, "rows": rows, "note": "Pozitif fonlama: uzunlar kısalara öder (aşırı iyimserlik); negatif: tersi."}
