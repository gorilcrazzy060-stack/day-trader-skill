"""Kullanıcı fiyat alarmları, 5 günlük yön modeli (Random Forest) ve SMA 20/50 geriye dönük test.
Gerçek emir yok; yalnız uyarı/araştırma. Sonuçlar deneyseldir, yatırım tavsiyesi değildir."""
from __future__ import annotations

import math
import time

import numpy as np

from app.services import market_feed as feed

RULE_KIND = "price_rule"


def _frame(market: str, symbol: str, tf: str = "1d", n: int = 1200):
    return feed.get_frame(market, symbol, tf, n)


def add_rule(store, market: str, symbol: str, kind: str, threshold: float) -> dict:
    if kind not in ("PRICE_ABOVE", "PRICE_BELOW") or not threshold or threshold <= 0:
        raise ValueError("Geçersiz alarm: tür PRICE_ABOVE/PRICE_BELOW, eşik > 0 olmalı")
    with store.lock:
        rid = store.next_id(RULE_KIND)
        r = {"id": rid, "market": market, "symbol": symbol, "kind": kind, "threshold": float(threshold), "enabled": True, "created": time.time(), "last_price": None, "fired": 0}
        store.put(RULE_KIND, str(rid), r)
    return r


def rules(store) -> list[dict]:
    return sorted(store.list(RULE_KIND, 500), key=lambda r: -r["id"])


def delete_rule(store, rid: int) -> bool:
    if not store.get(RULE_KIND, str(rid)):
        return False
    store.delete(RULE_KIND, str(rid))
    return True


def check_rules(terminal, price_fn=None) -> int:
    """Eşik KESİŞİMİNDE bir kez uyarır (her turda tekrar etmez)."""
    n = 0
    price_fn = price_fn or terminal.price_of
    for r in rules(terminal.store):
        if not r["enabled"]:
            continue
        px = price_fn(r["market"], r["symbol"])
        if px is None:
            continue
        prev, th = r.get("last_price"), r["threshold"]
        hit = prev is not None and ((r["kind"] == "PRICE_ABOVE" and prev < th <= px) or (r["kind"] == "PRICE_BELOW" and prev > th >= px))
        r["last_price"] = px
        if hit:
            r["fired"] = r.get("fired", 0) + 1
            word = "üstüne çıktı" if r["kind"] == "PRICE_ABOVE" else "altına indi"
            terminal.add_alert("signal", "price_rule", f"{r['symbol']} fiyatı {th:g} seviyesinin {word} (fiyat {px:g})", r["market"], r["symbol"], dedup=f"rule:{r['id']}:{int(time.time() // 60)}", ttl=60)
            n += 1
        terminal.store.put(RULE_KIND, str(r["id"]), r)
    return n


def _features(c: np.ndarray) -> tuple[np.ndarray, list[int]]:
    s = c.astype(float)
    def pc(k):
        o = np.full(len(s), np.nan); o[k:] = s[k:] / s[:-k] - 1; return o
    ret1 = pc(1)
    vol20 = np.full(len(s), np.nan)
    for i in range(20, len(s)):
        vol20[i] = np.nanstd(ret1[i - 19:i + 1])
    def gap(n):
        o = np.full(len(s), np.nan)
        for i in range(n - 1, len(s)):
            o[i] = s[i] / s[i - n + 1:i + 1].mean() - 1
        return o
    d = np.diff(s, prepend=s[0]); up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    au = np.zeros(len(s)); ad = np.zeros(len(s)); a = 1 / 14
    for i in range(1, len(s)):
        au[i] = au[i - 1] * (1 - a) + up[i] * a; ad[i] = ad[i - 1] * (1 - a) + dn[i] * a
    rsi = np.where(ad > 0, 100 - 100 / (1 + au / np.where(ad == 0, np.nan, ad)), 100.0) / 100
    X = np.column_stack([ret1, pc(5), pc(20), vol20, gap(20), gap(50), rsi])
    return X, list(range(len(s)))


def ml_forecast(market: str, symbol: str) -> dict:
    """5 işlem günü sonra yön (yukarı mı?) için deneysel Random Forest. Zaman sıralı %80/%20 ayrım; ham olasılık, KALİBRE DEĞİL."""
    f = _frame(market, symbol)
    if getattr(f, "is_simulated", False):
        return {"available": False, "reason": "SİMÜLASYON verisi: model eğitilmez (gerçek piyasayı yansıtmaz)."}
    c = np.asarray(f.c, float)
    if len(c) < 260:
        return {"available": False, "reason": f"Yetersiz geçmiş ({len(c)} gün; en az 260 gerekir)."}
    try:
        from sklearn.ensemble import RandomForestClassifier
    except Exception:
        return {"available": False, "reason": "scikit-learn kurulu değil (pip install scikit-learn)."}
    X, _ = _features(c)
    y = np.full(len(c), np.nan); y[:-5] = (c[5:] / c[:-5] - 1 > 0).astype(float)
    ok = ~np.isnan(X).any(axis=1) & ~np.isnan(y)
    Xv, yv = X[ok], y[ok]
    split = int(len(Xv) * 0.8)
    if split < 100 or len(Xv) - split < 20:
        return {"available": False, "reason": "Eğitim/test ayrımı için veri yetersiz."}
    m = RandomForestClassifier(n_estimators=250, max_depth=5, min_samples_leaf=5, class_weight="balanced", random_state=42).fit(Xv[:split], yv[:split])
    acc = float((m.predict(Xv[split:]) == yv[split:]).mean())
    base = float(max(yv[split:].mean(), 1 - yv[split:].mean()))
    last = X[-1:]
    if np.isnan(last).any():
        return {"available": False, "reason": "Son gün özellikleri hesaplanamadı."}
    p = float(m.predict_proba(last)[0][list(m.classes_).index(1.0)]) if 1.0 in m.classes_ else 0.0
    return {"available": True, "symbol": symbol, "probability_up_5d": round(p, 3), "holdout_accuracy": round(acc, 3), "naive_baseline": round(base, 3),
            "test_samples": int(len(Xv) - split), "beats_baseline": acc > base,
            "interpretation": "Deneysel geçmiş-veri sınıflandırıcısı; kalibre olasılık veya garanti değildir. Test isabeti 'her zaman çoğunluk sınıfı' tabanını geçmiyorsa model faydasızdır."}


def backtest_sma(market: str, symbol: str, days: int = 500) -> dict:
    """SMA20/50 kesişim tabanı; ertesi gün uygulama varsayımı; komisyon/kayma dahil DEĞİL."""
    f = _frame(market, symbol)
    c = np.asarray(f.c, float)[-days:]
    if len(c) < 80:
        return {"available": False, "reason": "Yetersiz veri."}
    sma = lambda n: np.array([np.nan] * (n - 1) + [c[i - n + 1:i + 1].mean() for i in range(n - 1, len(c))])
    sig = (sma(20) > sma(50)).astype(float)
    ret = np.diff(c) / c[:-1]
    strat = sig[:-1] * ret  # ertesi gün: dünkü sinyal bugünkü getiriye uygulanır
    eq = np.cumprod(1 + strat); bh = np.cumprod(1 + ret)
    dd = float((eq / np.maximum.accumulate(eq) - 1).min() * 100)
    return {"available": True, "symbol": symbol, "simulated": bool(getattr(f, "is_simulated", False)), "days": len(c), "strategy_return_pct": round((eq[-1] - 1) * 100, 2),
            "buy_hold_return_pct": round((bh[-1] - 1) * 100, 2), "max_drawdown_pct": round(dd, 2), "trade_changes": int(np.abs(np.diff(np.nan_to_num(sig))).sum()),
            "note": "Basit 20/50 SMA tabanı; komisyon, kayma, vergi dahil değil. Geçmiş performans geleceği göstermez." + (" SİMÜLASYON verisi." if getattr(f, "is_simulated", False) else "")}
