"""Kripto Boğa / Ayı arenası (yalnız SANAL işlem): aynı analiz verisinden iki tarafın tezini, piyasa genişliğini ve
Korku/Açgözlülük endeksini birleştirir; tüm metinler Türkçe, kural tabanlıdır. Manuel AL/SAT yalnız paper hesapta çalışır."""
from __future__ import annotations

import time

from app.ai import bull_bear_ai

DEFAULT_COSTS = {"half_spread_bps": 2.0, "slippage_bps": 3.0, "commission_bps": 10.0}


def _verdict(power: float) -> tuple[str, str]:
    if power >= 0.62:
        return "BOĞA PİYASASI", "bull"
    if power <= 0.38:
        return "AYI PİYASASI", "bear"
    return "YATAY / KARARSIZ", "flat"


def arena(terminal, symbol: str, tf: str = "1h") -> dict:
    from app.services import crypto_ai
    rep = terminal.analyze("crypto", symbol, tf, persist=False)
    deb = bull_bear_ai.debate(rep)
    bot = crypto_ai.get_bot(terminal)
    rows = list(bot.rows.values())
    al = sum(1 for r in rows if r.get("signal") == "AL")
    sat = sum(1 for r in rows if r.get("signal") == "SAT")
    ok_rows = [r for r in rows if r.get("signal") in ("AL", "SAT", "BEKLE")]
    up24 = sum(1 for r in ok_rows if (r.get("change_24h") or 0) > 0)
    breadth = up24 / len(ok_rows) if ok_rows else None
    fng = None
    try:
        fng = (crypto_ai.global_overview().get("fear_greed") or {}).get("value")
    except Exception:  # noqa: BLE001
        pass
    parts, wsum = [], 0.0
    for val, w, name in ((deb["bull_power"], 0.45, "motor oylaması"), (breadth, 0.30, "yükselen coin oranı"), ((fng / 100) if fng is not None else None, 0.25, "korku/açgözlülük")):
        if val is not None:
            parts.append(val * w)
            wsum += w
    power = sum(parts) / wsum if wsum else 0.5
    verdict, vk = _verdict(power)
    pr = rep.get("price")
    bull_txt = [f"{x['label']}: {x['text']}" for x in deb["bull"]]
    bear_txt = [f"{x['label']}: {x['text']}" for x in deb["bear"]]
    say = [f"{symbol} için boğa gücü %{round(deb['bull_power'] * 100)}, ayı gücü %{round((1 - deb['bull_power']) * 100)}."]
    if breadth is not None:
        say.append(f"Takip edilen coinlerin %{round(breadth * 100)}'i son 24 saatte yükseldi; robot kararı: {al} AL, {sat} SAT.")
    if fng is not None:
        say.append("Korku/Açgözlülük endeksi " + str(fng) + (" (aşırı korku: dipte alıcı arayışı olabilir ama düşüş sürebilir)" if fng <= 25 else " (aşırı açgözlülük: düzeltme riski artar)" if fng >= 75 else " (dengeli bölge)") + ".")
    say.append({"bull": "Genel tablo boğa lehine; yine de stop kullanmadan işlem açılmamalı.", "bear": "Genel tablo ayı lehine; yükseliş denemeleri zayıf kalabilir, AL için ek teyit aranmalı.", "flat": "Güçler dengede; net bir yön yok, küçük pozisyon veya beklemek daha makul."}[vk])
    return {"symbol": symbol, "tf": tf, "price": pr, "simulated": bool((rep.get("data") or {}).get("is_simulated")),
            "power": round(power, 3), "verdict": verdict, "kind": vk, "bull": bull_txt, "bear": bear_txt, "devil": deb["devil_args"],
            "winner": deb["winner"], "action": rep.get("action_label") or rep.get("action"), "confidence": rep.get("confidence"),
            "fear_greed": fng, "breadth": breadth, "al": al, "sat": sat, "commentary": say, "ts": time.time(),
            "note": "Kural tabanlı özet; yatırım tavsiyesi değildir. İşlemler yalnız sanal (paper) hesapta."}


def _plan(rep: dict, px: float) -> dict:
    p = rep.get("plan")
    if p and p.get("side") == "long":
        return {"entry": px, "stop": p["stop"], "target": p["target"], "side": "long", "costs": p.get("costs") or DEFAULT_COSTS, "src": "analiz planı"}
    return {"entry": px, "stop": px * 0.98, "target": px * 1.04, "side": "long", "costs": DEFAULT_COSTS, "src": "varsayılan %2 stop / %4 hedef"}


def trade(terminal, user: str, symbol: str, side: str, usdt: float, market: str = "crypto") -> dict:
    from app.execution import paper_trading
    from app.risk import kill_switch
    store = terminal.store
    side = (side or "").upper()
    if side not in ("BUY", "SELL"):
        raise ValueError("Yön BUY veya SELL olmalı")
    if kill_switch.status(store).get("active"):
        raise PermissionError("Kill-switch aktif: işlem kapalı")
    rep = terminal.analyze(market, symbol, "1h", persist=False)
    px = rep.get("price") or terminal.price_of(market, symbol)
    if not px:
        raise LookupError("Güncel fiyat alınamadı")
    opens = [p for p in paper_trading.positions(store, "open") if p["market"] == market and p["symbol"] == symbol]
    sim = bool((rep.get("data") or {}).get("is_simulated"))
    if side == "SELL":
        if not opens:
            raise ValueError(f"{symbol} için açık sanal pozisyon yok (açığa satış desteklenmez)")
        c = paper_trading.close_position(store, opens[0]["id"], px, f"manuel SAT ({user})")
        return {"ok": True, "side": "SELL", "symbol": symbol, "pnl": c["pnl"], "price": px, "simulated": sim, "msg": f"{symbol} sanal pozisyon kapandı, K/Z {c['pnl']:+.2f}"}
    if opens:
        raise ValueError(f"{symbol} için zaten açık pozisyon var; önce SAT ile kapatın")
    usdt = float(usdt or 0)
    if usdt < 10 or usdt > 100000:
        raise ValueError("Tutar 10 – 100000 USDT arasında olmalı")
    plan = _plan(rep, px)
    dec = {"market": market, "symbol": symbol, "name": rep.get("name", ""), "plan": plan, "sizing": {"qty": usdt / px}, "confidence": rep.get("confidence"),
           "data": {"source": (rep.get("data") or {}).get("source", "?")}}
    pos = paper_trading.open_position(store, dec)
    with store.lock:
        pos["source"] = "crypto_manual" if market == "crypto" else "ai_manual"
        pos["approved_by"] = user
        store.put("position", str(pos["id"]), pos)
    warn = ""
    if rep.get("action") in ("SELL", "STRONG_SELL"):
        warn = "Dikkat: analiz şu an SAT yönünde, buna rağmen AL verdiniz."
    return {"ok": True, "side": "BUY", "symbol": symbol, "price": pos["entry"], "stop": pos["stop"], "target": pos["target"], "qty": pos["qty"], "plan_src": plan["src"],
            "simulated": sim, "warn": warn, "msg": f"{symbol} sanal AL: giriş {pos['entry']:.6g}, stop {pos['stop']:.6g}, hedef {pos['target']:.6g}"}
