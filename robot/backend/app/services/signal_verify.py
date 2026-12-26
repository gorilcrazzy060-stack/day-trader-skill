"""Sinyal doğrulama: her AL/SAT sinyali yayınlanmadan önce bağımsız kontrollerden geçer.

Kontroller (hangisinin yapılamadığı dürüstçe '—' gösterilir): gerçek veri mi, taze mi, canlı tick fiyatı analiz fiyatıyla uyuşuyor mu
(ikinci kaynak), yeniden analizde aynı karar mı, bağımsız gösterge oyu, AI kurulu, üst zaman dilimi, risk kapısı.
Durum: VERIFIED / WARN / REJECTED (eski veri) / SIM (simülasyon verisi — gösterilir ama doğrulanmış sayılmaz).
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, wait
from app.core import runtime

_CACHE: dict[str, tuple[float, dict]] = {}
TTL = 45.0


def _vote(ind: dict, price: float, side: int) -> tuple[int, int, list[str]]:
    """Gösterge oyları: (uyuşan, toplam, açıklamalar). side: +1 AL, -1 SAT."""
    n = ok = 0
    notes = []

    def add(name, d):
        nonlocal n, ok
        if d is None:
            return
        n += 1
        if d == side:
            ok += 1
        notes.append(f"{name}: {'uyuşuyor' if d == side else 'çelişiyor' if d else 'nötr'}")
    e20, e50 = ind.get("ema20"), ind.get("ema50")
    if e20 and e50 and price:
        add("EMA20/50 dizilimi", 1 if price > e20 > e50 else -1 if price < e20 < e50 else 0)
    r = ind.get("rsi")
    if r is not None:
        add("RSI", 1 if 52 < r < 75 else -1 if 25 < r < 48 else 0)
    h = ind.get("macd_hist")
    if h is not None:
        add("MACD ivmesi", 1 if h > 0 else -1 if h < 0 else 0)
    c = ind.get("cmf")
    if c is not None:
        add("Para akışı (CMF)", 1 if c > 0.03 else -1 if c < -0.03 else 0)
    v = ind.get("vwap")
    if v and price:
        add("Fiyat/VWAP", 1 if price > v else -1)
    return ok, n, notes


def verify(terminal, market: str, symbol: str, side: str, tick: tuple | None = None) -> dict:
    """side: 'AL' | 'SAT'."""
    key = f"{market}:{symbol}:{side}"
    c = _CACHE.get(key)
    if c and time.time() - c[0] < TTL:
        return c[1]
    want = 1 if side == "AL" else -1
    r = terminal.analyze(market, symbol, None, persist=False)
    data = r.get("data") or {}
    price = r.get("price")
    checks: list[dict] = []

    def chk(cid, label, ok, detail):
        checks.append({"id": cid, "label": label, "ok": ok, "detail": detail})

    sim = bool(data.get("is_simulated"))
    chk("real", "Gerçek piyasa verisi", not sim, "SİMÜLASYON verisi — gerçek değil" if sim else f"kaynak: {data.get('source')}")
    age = data.get("age_seconds")
    fresh = data.get("fresh")
    chk("fresh", "Veri taze", bool(fresh) if fresh is not None else None, data.get("freshness_note") or (f"{round(age / 60)} dk önce" if age else "—"))
    if tick and time.time() - tick[2] <= 30 and price:
        dev = abs(tick[0] - price) / price * 100
        chk("cross", "İkinci kaynak (canlı tick) fiyatı", dev <= 1.0, f"analiz {price:.6g} · canlı {tick[0]:.6g} · fark %{dev:.2f}")
    else:
        chk("cross", "İkinci kaynak (canlı tick) fiyatı", None, "canlı tick şu an yok (seans kapalı veya akış bağlı değil)")
    act = r.get("action")
    chk("again", "Yeniden analizde aynı karar", (act == ("BUY" if want > 0 else "SELL")), f"şimdi: {r.get('action_label') or act}")
    ok, n, notes = _vote(r.get("indicators") or {}, price or 0, want)
    chk("votes", "Bağımsız gösterge oyu", (ok >= 3) if n >= 3 else None, f"{ok}/{n} gösterge aynı yönde")
    co = r.get("council") or {}
    b, s = co.get("buy_votes") or 0, co.get("sell_votes") or 0
    if b or s:
        chk("council", "AI kurulu", (b > s) if want > 0 else (s > b), f"{b} alış / {s} satış oyu")
    htf = [a.get("text", "") for a in (r.get("devil") or {}).get("arguments", []) if "üst zaman" in a.get("text", "").lower()]
    chk("htf", "Üst zaman dilimi ters değil", not htf, htf[0] if htf else "üst zaman dilimiyle çelişki yok")
    gate = r.get("gate") or {}
    chk("gate", "Risk kapısı", bool(gate.get("passed")), "geçti" if gate.get("passed") else "; ".join(r.get("blockers") or ["geçmedi"])[:120])

    det = [x for x in checks if x["ok"] is not None]
    passed = sum(1 for x in det if x["ok"])
    score = passed / len(det) if det else 0.0
    hard_fail = any(x["ok"] is False for x in checks if x["id"] in ("fresh", "cross", "again"))
    if sim:
        status = "SIM"
    elif not fresh and fresh is not None:
        status = "REJECTED"
    elif hard_fail or score < 0.6:
        status = "WARN"
    else:
        status = "VERIFIED"
    out = {"status": status, "score": round(score, 2), "passed": passed, "total": len(det), "checks": checks, "notes": notes, "ts": time.time()}
    _CACHE[key] = (time.time(), out)
    return out


def verify_many(terminal, items: list[dict], ticks: dict, budget_s: float = 8.0) -> dict[str, dict]:
    """items: [{market,symbol,side}] → {key: result}; süre bütçesini aşanlar boş kalır (sonraki turda gelir)."""
    out: dict[str, dict] = {}
    ex = ThreadPoolExecutor(max_workers=runtime.workers(6), thread_name_prefix="verify")
    futs = {}
    for it in items:
        k = f"{it['market']}:{it['symbol']}:{it['side']}"
        if k in futs.values():
            continue
        futs[ex.submit(verify, terminal, it["market"], it["symbol"], it["side"], ticks.get(f"{it['market']}:{it['symbol']}"))] = k
    done, _ = wait(futs, timeout=budget_s)
    ex.shutdown(wait=False, cancel_futures=True)
    for f in done:
        try:
            out[futs[f]] = f.result()
        except Exception:
            pass
    return out
