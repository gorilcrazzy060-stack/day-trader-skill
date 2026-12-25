"""Ajan Masası: tek bir enstrüman için 6 uzman 'ajan'ın sırayla çalıştığı karar hattı.
Yön → Güç → Filtre (Aroon) → Taban olasılık/avantaj (geçmiş benzer durumların GERÇEK sonuçları) → Kelly boyutu → Çıkış planı → Uygulayıcı.

SPOTTER  Aroon Up/Down ile yönü ve gücü bulur, filtreden geçirir.
PRIOR    Aynı Aroon durumunda geçmişte açılan işlemlerin kazanma oranı (Laplace düzeltmeli) ve örnek sayısı.
EDGE     Aynı geçmiş işlemlerin maliyet düşülmüş beklenen değeri (R cinsinden). Pozitif değilse işlem yok.
KELLY    Kazanma oranı ve ödül/risk oranından Kelly kesri; çeyrek Kelly, hesabın en çok %2 riski ile sınırlı.
CLOSER   Stop (1.5 ATR), hedef (3 ATR), zaman stopu ve Aroon dönüş çıkışı.
TAKER    Hepsi uyuşursa 'sanal hesapta uygulanabilir' der. Gerçek emir göndermez.

Geçmiş sonuçlar geleceği garanti etmez; örnek sayısı azsa sonuç güvenilmez sayılır. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import os
import numpy as np

from app.analysis import indicators as I
from app.markets.registry import get_instrument
from app.services import market_feed as feed

N_AROON = 25
STOP_ATR, TGT_ATR, MAX_BARS = 1.5, 3.0, 20
MIN_SAMPLES = 30
COST = 0.001     # gidiş-dönüş maliyet (oran)
RISK_CAP = 0.02  # tek işlemde hesabın en çok %2'si riske edilir


def aroon(h, l, n: int = N_AROON):
    h, l = np.asarray(h, float), np.asarray(l, float)
    up, dn = np.full(len(h), np.nan), np.full(len(h), np.nan)
    for i in range(n, len(h)):
        wh, wl = h[i - n:i + 1], l[i - n:i + 1]
        up[i] = 100.0 * (n - int(np.argmax(wh[::-1]))) / n
        dn[i] = 100.0 * (n - int(np.argmin(wl[::-1]))) / n
    return up, dn


def bucket(osc: float) -> int:
    return 0 if osc < -50 else 1 if osc < -20 else 2 if osc <= 20 else 3 if osc <= 50 else 4


BUCKET_NAME = ["güçlü düşüş", "zayıf düşüş", "yönsüz", "zayıf yükseliş", "güçlü yükseliş"]


def _trade_r(i: int, side: int, o, h, l, c, atr) -> float | None:
    """Sinyal mumu i: giriş i+1 açılışı. Stop/hedef aynı mumda ikisi de görülürse STOP. Sonuç R (maliyet düşülmüş)."""
    e = i + 1
    if e >= len(c) - 1 or not atr[i] == atr[i] or atr[i] <= 0:
        return None
    entry, risk = o[e], STOP_ATR * atr[i]
    stop, tgt = entry - side * risk, entry + side * TGT_ATR * atr[i]
    last = min(len(c) - 1, e + MAX_BARS)
    for k in range(e, last + 1):
        hit_s = l[k] <= stop if side > 0 else h[k] >= stop
        hit_t = h[k] >= tgt if side > 0 else l[k] <= tgt
        if hit_s:
            r = -1.0
            break
        if hit_t:
            r = TGT_ATR / STOP_ATR
            break
    else:
        r = side * (c[last] - entry) / risk
    return r - (COST * entry) / risk


def history_stats(f, up, dn, atr, state: int, side: int) -> dict:
    o, h, l, c = (np.asarray(x, float) for x in (f.o, f.h, f.l, f.c))
    rs = []
    for i in range(N_AROON, len(c) - MAX_BARS - 2):
        if up[i] != up[i]:
            continue
        if bucket(up[i] - dn[i]) != state:
            continue
        # ardışık aynı durumda her mumda işlem açılmasın: durum yeni başladığında say
        if i > N_AROON and up[i - 1] == up[i - 1] and bucket(up[i - 1] - dn[i - 1]) == state:
            continue
        r = _trade_r(i, side, o, h, l, c, atr)
        if r is not None:
            rs.append(r)
    n = len(rs)
    if n == 0:
        return {"n": 0, "win": None, "exp_r": None, "avg_win": None, "avg_loss": None}
    a = np.array(rs)
    wins, losses = a[a > 0], a[a <= 0]
    return {"n": n, "win": round(float((len(wins) + 1) / (n + 2)), 3),   # Laplace
            "exp_r": round(float(a.mean()), 3), "avg_win": round(float(wins.mean()), 2) if len(wins) else 0.0,
            "avg_loss": round(float(-losses.mean()), 2) if len(losses) else 1.0}


def kelly_fraction(p: float, avg_win: float, avg_loss: float) -> float:
    if avg_loss <= 0 or avg_win <= 0:
        return 0.0
    b = avg_win / avg_loss
    return max(0.0, p - (1 - p) / b)


def analyze(f, equity: float = 10000.0) -> dict:
    c, h, l, o = (np.asarray(x, float) for x in (f.c, f.h, f.l, f.o))
    if len(c) < N_AROON + 80:
        raise ValueError(f"Yeterli geçmiş yok ({len(c)} mum; en az {N_AROON + 80} gerekir)")
    up, dn = aroon(h, l)
    atr = np.asarray(I.atr(h, l, c, 14), float)
    rsi = np.asarray(I.rsi(c, 14), float)
    ua, da = float(up[-1]), float(dn[-1])
    osc = ua - da
    px, a_now = float(c[-1]), float(atr[-1])
    fresh_hi = int(sum(h[i] >= np.max(h[max(0, i - N_AROON):i]) for i in range(len(h) - N_AROON, len(h))))
    fresh_lo = int(sum(l[i] <= np.min(l[max(0, i - N_AROON):i]) for i in range(len(l) - N_AROON, len(l))))
    side = 1 if ua > da else -1 if da > ua else 0
    strength = abs(osc)
    state = bucket(osc)
    # --- SPOTTER
    reasons = []
    if side == 0:
        reasons.append("Aroon Up = Down: yön yok")
    if strength < 50:
        reasons.append(f"güç zayıf (|osilatör| {strength:.0f} < 50)")
    if side > 0 and rsi[-1] >= 75:
        reasons.append(f"RSI {rsi[-1]:.0f}: aşırı alım, kovalamayın")
    if side < 0 and rsi[-1] <= 25:
        reasons.append(f"RSI {rsi[-1]:.0f}: aşırı satım, kovalamayın")
    if a_now / px < 0.001:
        reasons.append("volatilite çok düşük")
    spot_ok = not reasons
    spotter = {"id": "spotter", "name": "SPOTTER", "role": "Yön → Güç → Filtre", "vote": ("LONG" if side > 0 else "SHORT" if side < 0 else "FLAT") if spot_ok else "PASS",
               "score": round(min(1.0, strength / 100), 2), "headline": f"Aroon Up {ua:.0f} · Down {da:.0f} · osilatör {osc:+.0f} ({BUCKET_NAME[state]})",
               "detail": ("Filtre geçti." if spot_ok else "Filtre: " + "; ".join(reasons)) + f" Son {N_AROON} mumda {fresh_hi} yeni zirve, {fresh_lo} yeni dip.",
               "metrics": {"aroon_up": round(ua, 1), "aroon_down": round(da, 1), "osc": round(osc, 1), "fresh_highs": fresh_hi, "fresh_lows": fresh_lo, "rsi": round(float(rsi[-1]), 1)}}
    # --- PRIOR + EDGE (aynı durumdaki geçmiş işlemler)
    hs = history_stats(f, up, dn, atr, state, side if side else 1) if side else {"n": 0, "win": None, "exp_r": None, "avg_win": None, "avg_loss": None}
    reliable = hs["n"] >= MIN_SAMPLES
    prior = {"id": "prior", "name": "PRIOR", "role": "Taban olasılık", "vote": "PASS", "score": 0.0,
             "headline": "yön yok" if not side else f"geçmişte {hs['n']} benzer durum · kazanma %{round(hs['win'] * 100) if hs['win'] is not None else '—'}",
             "detail": ("Örnek sayısı yetersiz: sonuç güvenilmez." if side and not reliable else "Benzer durumda açılan işlemlerin gerçek (maliyetli) sonuçlarına dayanır."), "metrics": hs}
    if side and hs["win"] is not None:
        prior["score"] = round(hs["win"], 2)
        prior["vote"] = ("LONG" if side > 0 else "SHORT") if (reliable and hs["win"] > 1 / 3 + 0.03) else "PASS"
    be = 1 / (1 + TGT_ATR / STOP_ATR)
    edge_r = hs["exp_r"]
    edge = {"id": "edge", "name": "EDGE", "role": "Avantaj (beklenen R)", "vote": "PASS", "score": 0.0,
            "headline": "—" if edge_r is None else f"beklenen {edge_r:+.2f} R / işlem (maliyet dahil)",
            "detail": f"Başa baş kazanma oranı ≈ %{be * 100:.0f} (ödül/risk {TGT_ATR / STOP_ATR:.0f}:1). " + ("Avantaj pozitif." if edge_r and edge_r > 0 else "Avantaj yok ya da ölçülemedi."),
            "metrics": {"exp_r": edge_r, "breakeven_win": round(be, 3)}}
    if edge_r is not None and edge_r > 0.05 and reliable:
        edge["vote"], edge["score"] = ("LONG" if side > 0 else "SHORT"), round(min(1.0, edge_r / 0.5), 2)
    # --- KELLY
    kf = kelly_fraction(hs["win"] or 0, hs["avg_win"] or 0, hs["avg_loss"] or 1) if (side and reliable) else 0.0   # örnek yetersizse Kelly önerilmez
    risk_pct = min(RISK_CAP, kf / 4) if (reliable and edge_r is not None and edge_r > 0.05) else 0.0   # kanıtsız/avantajsız durumda boyut önerilmez
    risk_amt = equity * risk_pct
    stop_dist = STOP_ATR * a_now
    qty = risk_amt / stop_dist if stop_dist > 0 else 0.0
    kelly = {"id": "kelly", "name": "KELLY", "role": "Pozisyon boyutu", "vote": "PASS", "score": round(min(1.0, risk_pct / RISK_CAP), 2),
             "headline": (f"Kelly %{kf * 100:.1f} → çeyrek Kelly, risk %{risk_pct * 100:.2f}" if (side and reliable) else "boyut önerilmez: örnek yetersiz" if side else "yön yok"),
             "detail": ("" if risk_pct > 0 else "Avantaj kanıtlanmadığı için risk önerilmez. ") + f"Hesap {equity:,.0f} için risk ≈ {risk_amt:,.2f}; stop mesafesi {stop_dist:.4g} → ≈ {qty:.4g} birim. Tavan: hesabın %{RISK_CAP * 100:.0f}'si.",
             "metrics": {"kelly": round(kf, 3), "risk_pct": round(risk_pct, 4), "risk_amount": round(risk_amt, 2), "qty": round(qty, 6)}}
    if risk_pct > 0 and side:
        kelly["vote"] = "LONG" if side > 0 else "SHORT"
    # --- CLOSER
    stop = px - side * stop_dist if side else None
    tgt = px + side * TGT_ATR * a_now if side else None
    closer = {"id": "closer", "name": "CLOSER", "role": "Çıkış planı", "vote": ("LONG" if side > 0 else "SHORT") if side and spot_ok else "PASS", "score": 0.5 if side else 0.0,
              "headline": "yön yok" if not side else f"stop {stop:.6g} · hedef {tgt:.6g}",
              "detail": f"Stop {STOP_ATR} ATR, hedef {TGT_ATR} ATR; {MAX_BARS} mumda sonuç yoksa zaman stopu; Aroon {'Down > Up' if side > 0 else 'Up > Down'} olursa erken çıkış.",
              "metrics": {"stop": stop, "target": tgt, "atr": a_now, "max_bars": MAX_BARS}}
    # --- TAKER
    votes = [a["vote"] for a in (spotter, prior, edge, kelly, closer)]
    want = "LONG" if side > 0 else "SHORT" if side < 0 else "FLAT"
    agree = sum(v == want for v in votes) if side else 0
    go = side != 0 and agree == 5
    blockers = [f"{a['name']}: {a['headline']}" for a in (spotter, prior, edge, kelly, closer) if a["vote"] != want][:4] if side else ["yön yok"]
    taker = {"id": "taker", "name": "TAKER", "role": "Uygulayıcı (sanal)", "vote": want if go else "PASS", "score": round(agree / 5, 2),
             "headline": (f"{'AL' if side > 0 else 'SAT'} · sanal hesapta uygulanabilir" if go else f"İŞLEM YOK · {agree}/5 ajan hemfikir"),
             "detail": "Hepsi uyuştu: sanal hesaba gönderilebilir (gerçek emir gönderilmez)." if go else "Engeller: " + ("; ".join(blockers) or "—"), "metrics": {"agree": agree, "of": 5}}
    agents = [taker, spotter, prior, edge, kelly, closer]
    yon = "yukarı" if side > 0 else "aşağı"
    say = {
        "spotter": (f"Aroon yukarı {ua:.0f}, aşağı {da:.0f}; osilatör {osc:+.0f}. " + (f"Yön {yon} ve güçlü, filtreyi geçti." if spot_ok else ("Yön net değil." if not side else "Filtre geçmedi: " + reasons[0] + "."))),
        "prior": ("Yön olmadığı için geçmişe bakmıyorum." if not side else f"Bu durumu geçmişte {hs['n']} kez gördüm, {round((hs['win'] or 0) * 100)} yüzde kazandım." + ("" if reliable else " Ama örnek az, buna güvenmem.")),
        "edge": ("Avantaj ölçemiyorum." if edge_r is None else f"İşlem başına beklenen {edge_r:+.2f} R" + (", avantaj var." if edge["vote"] != "PASS" else (", ama kanıtlanmadı." if edge_r > 0 else ", avantaj yok."))),
        "kelly": ("Boyut önermiyorum, avantaj kanıtlanmadı." if risk_pct <= 0 else f"Hesabın yüzde {risk_pct * 100:.1f}'ini riske atabilirim, yaklaşık {qty:.4g} birim."),
        "closer": ("Çıkış planı için yön lazım." if not side else f"Stop {stop:.6g}, hedef {tgt:.6g}. {MAX_BARS} mumda sonuç yoksa çıkarım."),
        "taker": (f"Beşimiz hemfikiriz: {'AL' if side > 0 else 'SAT'}! Sanal hesapta uygulanabilir." if go else f"İşlem yok. {agree} ajan hemfikir, bekliyorum."),
    }
    for a in agents:
        a["say"] = say[a["id"]]
    trace = [f"SPOTTER  Aroon {ua:.0f}/{da:.0f} osc {osc:+.0f} → {spotter['vote']}", f"PRIOR    n={hs['n']} kazanma={hs['win']} → {prior['vote']}",
             f"EDGE     {edge['headline']} → {edge['vote']}", f"KELLY    {kelly['headline']}", f"CLOSER   {closer['headline']}", f"TAKER    {taker['headline']}"]
    k = min(len(c), 120)
    ser = {"t": [float(x) for x in f.t[-k:]], "o": [float(x) for x in o[-k:]], "h": [float(x) for x in h[-k:]], "l": [float(x) for x in l[-k:]], "c": [float(x) for x in c[-k:]],
           "aroon_up": [None if x != x else round(float(x), 1) for x in up[-k:]], "aroon_down": [None if x != x else round(float(x), 1) for x in dn[-k:]]}
    return {"price": px, "side": "LONG" if side > 0 else "SHORT" if side < 0 else "FLAT", "go": bool(go), "agents": agents, "trace": trace, "series": ser,
            "state": BUCKET_NAME[state], "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed), "bars": int(len(c)),
            "warnings": ([f"Benzer durum örneği {hs['n']} < {MIN_SAMPLES}: istatistik güvenilmez."] if side and not reliable else []) + (["Veri SİMÜLASYON: gerçek piyasa sonucu değildir."] if f.is_simulated else []),
            "note": "Geçmiş sonuçlar geleceği garanti etmez. Yatırım tavsiyesi değildir; yalnız sanal hesap için tasarlanmıştır."}


def _with_live_price(f, market: str, symbol: str):
    """Canlı fiyat varsa son (oluşan) mumun kapanışını ona çeker; önbellekteki ortak çerçeveyi bozmamak için kopyalar."""
    try:
        import copy
        import time

        from app.services.ticker import get_ticker
        tk = get_ticker().ticks.get(f"{market}:{symbol}")
        if not tk or not tk[0] or time.time() - float(tk[2] or 0) > 60 or f.is_simulated:
            return f, None
        g = copy.copy(f)
        g.c, g.h, g.l = (np.array(x, float) for x in (f.c, f.h, f.l))
        px = float(tk[0])
        g.c[-1], g.h[-1], g.l[-1] = px, max(g.h[-1], px), min(g.l[-1], px)
        return g, px
    except Exception:  # noqa: BLE001 - canlı fiyat yoksa mum verisiyle devam
        return f, None


def run(market: str, symbol: str, tf: str = "1h", equity: float = 10000.0) -> dict:
    get_instrument(market, symbol)
    f = feed.get_frame(market, symbol, tf, 1500, allow_sim=os.environ.get("AGENT_SIM_FALLBACK", "1") != "0")
    f, live_px = _with_live_price(f, market, symbol)
    out = analyze(f, equity)
    out.update(market=market, symbol=symbol, tf=tf, live=live_px is not None, live_px=live_px)
    return out
