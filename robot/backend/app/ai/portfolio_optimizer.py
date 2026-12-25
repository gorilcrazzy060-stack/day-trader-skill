"""Portföy optimizasyonu (yalnızca uzun yönlü ağırlık önerisi, paper): risk paritesi ve minimum varyans; korelasyon kümesi uyarısı."""
from __future__ import annotations

import numpy as np


def risk_parity(cov: np.ndarray, iters: int = 500) -> np.ndarray:
    n = len(cov); w = np.ones(n) / n
    for _ in range(iters):
        mrc = cov @ w; rc = w * mrc
        w = w * (rc.mean() / (rc + 1e-18)) ** 0.5
        w /= w.sum()
    return w


def min_variance(cov: np.ndarray, cap: float = 0.3, iters: int = 4000) -> np.ndarray:
    n = len(cov); w = np.ones(n) / n; lr = 0.5 / (np.trace(cov) / n + 1e-12)
    for _ in range(iters):
        w = w - lr * (cov @ w) * 0.1
        w = np.clip(w, 0, cap)
        s = w.sum()
        w = w / s if s > 0 else np.ones(n) / n
        w = np.clip(w, 0, cap); w /= w.sum()
    return w


def optimize(names: list[str], rets: np.ndarray, cap: float = 0.3) -> dict:
    """rets: gün × varlık günlük getiri. Çıktı: iki yöntemin ağırlıkları, beklenen yıllık oynaklık, çeşitlendirme oranı, yüksek korelasyonlu çiftler."""
    n = len(names)
    if n < 2 or len(rets) < 30:
        return {"ok": False, "error": "En az 2 varlık ve 30 ortak gün gerekir"}
    cov = np.cov(rets, rowvar=False) * 252
    vol = np.sqrt(np.diag(cov))
    corr = cov / np.outer(vol, vol)
    out = {"ok": True, "names": names, "vol": np.round(vol, 3).tolist(), "methods": {}}
    for key, label, w in (("risk_parity", "Risk paritesi", np.minimum(risk_parity(cov), 1)), ("min_var", "Minimum varyans (üst sınır %" + str(int(cap * 100)) + ")", min_variance(cov, cap)),
                          ("equal", "Eşit ağırlık", np.ones(n) / n)):
        pv = float(np.sqrt(w @ cov @ w))
        out["methods"][key] = {"label": label, "weights": np.round(w, 4).tolist(), "port_vol": round(pv, 4), "div_ratio": round(float((w * vol).sum() / pv), 2)}
    hi = [{"a": names[i], "b": names[j], "corr": round(float(corr[i, j]), 2)} for i in range(n) for j in range(i + 1, n) if corr[i, j] >= 0.8]
    out["high_corr"] = sorted(hi, key=lambda p: -p["corr"])[:8]
    out["note"] = "Geçmiş veriden hesaplanan öneridir; gelecek korelasyonları değişebilir. Paper hesapta uygulanmaz, bilgi amaçlıdır."
    return out
