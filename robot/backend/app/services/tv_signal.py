"""TradingView sembolünü uygulamanın enstrümanına eşler ve ona AL/SAT yönü + güç derecesi (0-100) verir.
Yön ve güç, uygulamanın kendi analiz motorundan gelir (TradingView'ın göstergesi değil); yatırım tavsiyesi değildir."""
from __future__ import annotations

from app.markets.registry import get_instrument
from app.services import signal_verify

_SPECIAL = {"SP:SPX": ("indices", "^GSPC"), "NASDAQ:NDX": ("indices", "^IXIC"), "TVC:USOIL": ("commodities", "CL=F"), "TVC:DXY": None,
            "OANDA:XAUUSD": ("forex", "XAUUSD"), "BIST:XU100": ("indices", "XU100")}


def map_symbol(tv: str) -> tuple[str, str] | None:
    if tv in _SPECIAL:
        return _SPECIAL[tv]
    ex, _, sym = tv.partition(":")
    cands: list[tuple[str, str]] = []
    if ex in ("BINANCE", "BYBIT", "COINBASE") and sym.endswith("USDT"):
        cands.append(("crypto", sym[:-4] + "/USDT"))
    if ex == "BIST":
        cands.append(("bist", sym))
    if ex in ("NASDAQ", "NYSE", "AMEX"):
        cands += [("us_equities", sym), ("etf", sym)]
    if ex in ("FX", "FX_IDC", "OANDA", "FOREXCOM"):
        cands.append(("forex", sym))
    for m, s in cands:
        try:
            get_instrument(m, s)
            return m, s
        except KeyError:
            continue
    return None


def _label(p: float) -> str:
    return "ÇOK GÜÇLÜ" if p >= 75 else "GÜÇLÜ" if p >= 55 else "ORTA" if p >= 35 else "ZAYIF"


def signal(terminal, tv: str, tf: str = "1h") -> dict:
    mp = map_symbol(tv)
    if not mp:
        raise LookupError(f"{tv} uygulamanın analiz listesinde yok; yalnız TradingView grafiği/göstergesi görüntülenir.")
    market, symbol = mp
    rep = terminal.analyze(market, symbol, tf, persist=False)
    score = float(rep.get("score") or 0)
    conf = float(rep.get("confidence") or 0)
    agree = float(rep.get("agreement") or 0)
    power = round(100 * (0.5 * min(1.0, abs(score) / 0.6) + 0.3 * conf + 0.2 * agree))
    side = "AL" if score >= 0.1 else "SAT" if score <= -0.1 else "BEKLE"
    ver = None
    if side in ("AL", "SAT"):
        try:
            v = signal_verify.verify(terminal, market, symbol, side)
            ver = {"status": v.get("status"), "note": v.get("note") or v.get("summary")}
        except Exception:  # noqa: BLE001
            ver = None
    plan = rep.get("plan") or {}
    gated = rep.get("action") in ("NO_TRADE", None)
    if side == "BEKLE":
        say = "Yön net değil: alıcı ve satıcı dengede. Beklemek daha makul."
    elif gated:
        say = f"Yön {side}, güç {power}/100 ({_label(power)}). Ancak risk kapısı işlemi onaylamıyor; bu bir bilgi sinyalidir, işlem önerisi değil."
    else:
        say = f"{side} sinyali onaylandı: güç {power}/100 ({_label(power)}). Stop'suz işlem açılmamalı."
    return {"tv": tv, "market": market, "symbol": symbol, "tf": tf, "price": rep.get("price"), "side": side, "power": power, "degree": "NÖTR" if side == "BEKLE" else _label(power),
            "score": round(score, 3), "confidence": round(conf, 3), "agreement": round(agree, 3), "actionable": (not gated) and side != "BEKLE",
            "action": rep.get("action_label") or rep.get("action"), "blockers": (rep.get("blockers") or [])[:4], "reasons": (rep.get("reasons") or [])[:5],
            "plan": {k: plan.get(k) for k in ("entry", "stop", "target", "net_rr")} if plan else None, "verify": ver,
            "simulated": bool((rep.get("data") or {}).get("is_simulated")),
            "note": "Yön ve güç uygulamanın kendi motorundan gelir, TradingView göstergesinden bağımsızdır. Yatırım tavsiyesi değildir; yalnız sanal işlem."}
