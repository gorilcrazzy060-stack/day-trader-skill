"""Yön Olasılığı ("yukarı mı, aşağı mı?"): seçilen vadede kapanışın şimdikinden yüksek olma olasılığı.
Yöntem: Aroon osilatör kovası × son 3 mum yönü = 10 durum. Her durum için geçmişte sonraki H mumun yukarı kapanma sıklığı sayılır;
az örnekli durumlar genel taban orana çekilir (shrinkage). Güvenilirlik 'walk-forward' ölçülür: her mumda YALNIZCA o ana kadar sonucu bilinen
geçmişle tahmin edilir (ileriye bakma yok). Brier skoru ve gerçekleşen isabet gösterilir. Avantaj, ölçülmedikçe 'kanıtlanmadı' denir.
Polymarket vb. bir piyasaya bağlı DEĞİLDİR; 'piyasa fiyatı' alanını siz girersiniz. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import math

import numpy as np

from app.markets.registry import get_instrument
from app.services import agent_desk as ad
from app.services import market_feed as feed

K_SHRINK = 20       # taban orana çekme gücü (sanal örnek sayısı)
MIN_STATE_N = 30
RISK_CAP = 0.02
STATES = [f"{a} · {m}" for a in ad.BUCKET_NAME for m in ("son 3 mum düştü", "son 3 mum yükseldi")]


def _state(osc: float, mom: float) -> int:
    return ad.bucket(osc) * 2 + (1 if mom > 0 else 0)


def analyze(f, horizon: int = 1, market_price: float = 0.5) -> dict:
    c, h, l = (np.asarray(x, float) for x in (f.c, f.h, f.l))
    n = len(c)
    if n < ad.N_AROON + 120 + horizon:
        raise ValueError(f"Yeterli geçmiş yok ({n} mum)")
    if not 0.01 <= market_price <= 0.99:
        raise ValueError("piyasa fiyatı 0.01–0.99 arasında olmalı")
    up, dn = ad.aroon(h, l)
    st = np.full(n, -1)
    for i in range(max(ad.N_AROON, 3), n):
        if up[i] == up[i]:
            st[i] = _state(up[i] - dn[i], c[i] - c[i - 3])
    y = np.full(n, -1)
    y[:n - horizon] = (c[horizon:] > c[:n - horizon]).astype(int)
    # --- walk-forward: i anında yalnız j + H <= i olan j'lerin sonucu bilinir
    cnt = np.zeros((10, 2))
    ub, un = 0.0, 0.0                       # genel taban (yukarı sayısı, toplam)
    preds = []
    for i in range(ad.N_AROON + 3, n - horizon):
        j = i - horizon                      # sonucu artık bilinen mum
        if j >= ad.N_AROON + 3 and st[j] >= 0 and y[j] >= 0:
            cnt[st[j], y[j]] += 1
            ub += y[j]
            un += 1
        if st[i] < 0 or un < 60:
            continue
        base = ub / un
        s = st[i]
        tot = cnt[s].sum()
        p = (cnt[s, 1] + K_SHRINK * base) / (tot + K_SHRINK)
        preds.append((i, p, y[i], base))
    if len(preds) < 60:
        raise ValueError("Doğrulama için yeterli örnek yok")
    P = np.array([(p, yy, b) for _, p, yy, b in preds])
    p_, y_, b_ = P[:, 0], P[:, 1], P[:, 2]
    brier, brier_base = float(np.mean((p_ - y_) ** 2)), float(np.mean((b_ - y_) ** 2))
    side_up = p_ >= 0.5
    hit = float(np.mean((side_up == (y_ == 1))))
    strong = np.abs(p_ - 0.5) >= 0.03
    nstrong = int(strong.sum())
    hit_strong = float(np.mean((side_up == (y_ == 1))[strong])) if nstrong else None
    se = math.sqrt(0.25 / nstrong) if nstrong else None
    buckets = []
    for lo, hi, name in ((0.0, 0.47, "Aşağı güçlü (<%47)"), (0.47, 0.53, "Kararsız (%47–53)"), (0.53, 1.01, "Yukarı güçlü (>%53)")):
        m = (p_ >= lo) & (p_ < hi)
        buckets.append({"name": name, "n": int(m.sum()), "up_rate": round(float(y_[m].mean()), 3) if m.sum() else None, "avg_p": round(float(p_[m].mean()), 3) if m.sum() else None})
    # --- güncel tahmin (tüm bilinen geçmişle)
    cnt2 = np.zeros((10, 2)); u2 = n2 = 0
    for j in range(ad.N_AROON + 3, n - horizon):
        if st[j] >= 0 and y[j] >= 0:
            cnt2[st[j], y[j]] += 1; u2 += y[j]; n2 += 1
    base_now = u2 / n2
    s_now = st[-1]
    tot = float(cnt2[s_now].sum())
    p_up = float((cnt2[s_now, 1] + K_SHRINK * base_now) / (tot + K_SHRINK))
    raw = float(cnt2[s_now, 1] / tot) if tot else None
    proven = bool(hit_strong is not None and se is not None and hit_strong > 0.5 + 2 * se and brier < brier_base and tot >= MIN_STATE_N)
    side = "YUKARI" if p_up >= 0.5 else "AŞAĞI"
    p_side = p_up if side == "YUKARI" else 1 - p_up
    q = market_price if side == "YUKARI" else 1 - market_price      # seçilen yönün piyasa fiyatı
    edge = p_side - q
    kelly = max(0.0, (p_side - q) / (1 - q)) if q < 1 else 0.0
    risk = min(RISK_CAP, kelly / 4) if proven else 0.0
    if proven and edge > 0.02:
        verdict, vtxt = "AVANTAJ VAR", f"Yöntem walk-forward'da isabetli ve Brier'i tabandan iyi; {side} için fiyat ucuz."
    elif proven:
        verdict, vtxt = "FİYAT PAHALI", f"Yöntem ölçülebilir ama {side} için piyasa fiyatı (%{q * 100:.0f}) olasılığa (%{p_side * 100:.0f}) göre ucuz değil."
    else:
        verdict, vtxt = "KANITLANMADI", "Bu varlık/vade/durumda yöntemin avantajı istatistiksel olarak kanıtlanmadı; işlem önerilmez."
    k = min(n, 80)
    return {"horizon": horizon, "p_up": round(p_up, 4), "p_down": round(1 - p_up, 4), "side": side, "state": STATES[s_now], "state_n": int(tot),
            "state_raw_up": None if raw is None else round(raw, 3), "base_rate": round(base_now, 3), "price": float(c[-1]),
            "market_price": market_price, "edge": round(edge, 4), "kelly": round(kelly, 3), "risk_pct": round(risk, 4), "verdict": verdict, "verdict_text": vtxt, "proven": proven,
            "walk_forward": {"n": len(preds), "hit": round(hit, 4), "hit_strong": None if hit_strong is None else round(hit_strong, 4), "n_strong": nstrong,
                             "se": None if se is None else round(se, 4), "brier": round(brier, 5), "brier_base": round(brier_base, 5), "buckets": buckets},
            "series": {"c": [float(x) for x in c[-k:]], "t": [float(x) for x in f.t[-k:]]}, "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed),
            "warnings": (["Veri SİMÜLASYON: gerçek piyasa sonucu değildir."] if f.is_simulated else []) + ([f"Bu durumda yalnız {int(tot)} örnek var (< {MIN_STATE_N})."] if tot < MIN_STATE_N else []),
            "note": "Olasılık geçmiş sıklıklardan gelir; geleceği garanti etmez. Piyasa fiyatını siz girersiniz (Polymarket'e bağlı değil). Yatırım tavsiyesi değildir."}


def run(market: str, symbol: str, tf: str = "1h", horizon: int = 1, market_price: float = 0.5) -> dict:
    get_instrument(market, symbol)
    horizon = max(1, min(int(horizon), 12))
    f = feed.get_frame(market, symbol, tf, 1500)
    out = analyze(f, horizon, market_price)
    out.update(market=market, symbol=symbol, tf=tf)
    return out
