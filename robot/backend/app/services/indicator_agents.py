"""İndikatör Ajanları: her indikatör kendi ajanıdır. Ajan = çizgi (son N mum) + AL/SAT/BEKLE oyu + gerekçe cümlesi.

Hepsi kural tabanlıdır (LLM değil); çizgiler ve rakamlar fiyat verisinden hesaplanır. Canlı fiyat (ticker) varsa son mum canlı fiyatla güncellenir,
böylece ajanlar saniyeler içinde tepki verir. Ajanlar birbirine konuşur: en kararlı AL ajanı ile en kararlı SAT ajanı itiraz eder, kurul özetler.
Sinyaller geçmiş fiyattan türetilen matematiksel kurallardır; yatırım tavsiyesi değildir.
"""
from __future__ import annotations

import time

import numpy as np

from app.analysis import indicators as I
from app.analysis import indicators_ext as X

NAN = np.nan
_VT = {1: "AL", -1: "SAT", 0: "BEKLE"}
_CACHE: dict = {}


def _sgn(a, b):
    """a>b → +1, a<b → -1, nan → 0."""
    with np.errstate(invalid="ignore"):
        return np.where(np.isnan(a) | np.isnan(b), 0, np.where(a > b, 1, -1))


def _thr(x, lo, hi):
    """Aşırı bölge (ortalamaya dönüş): x<lo → AL, x>hi → SAT."""
    with np.errstate(invalid="ignore"):
        return np.where(np.isnan(x), 0, np.where(x < lo, 1, np.where(x > hi, -1, 0)))


def _zero(x):
    with np.errstate(invalid="ignore"):
        return np.where(np.isnan(x), 0, np.where(x > 0, 1, np.where(x < 0, -1, 0)))


def _shift(x, k):
    out = np.full(len(x), NAN); out[k:] = x[:-k]; return out


def _slope(c, n=20, span=90):
    out = np.full(len(c), NAN); xs = np.arange(n)
    for i in range(max(n, len(c) - span), len(c)):
        w = c[i - n + 1:i + 1]; out[i] = np.polyfit(xs, w, 1)[0] / (abs(w.mean()) or 1) * 100
    return out


def _heikin(o, h, l, c):
    hc = (o + h + l + c) / 4.0; ho = np.empty(len(c)); ho[0] = (o[0] + c[0]) / 2
    for i in range(1, len(c)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return hc - ho


def build_agents(f) -> list[dict]:
    """f: Frame. Dönen: [{id, group, name, line(np), vote(np int), overlay(bool), levels, why(callable)}]. NaN'lı (hesaplanamayan) ajanlar atlanır."""
    o, h, l, c, v = (np.asarray(x, float) for x in (f.o, f.h, f.l, f.c, f.v)); n = len(c); out: list[dict] = []
    px = lambda: float(c[-1])  # noqa: E731

    def add(aid, group, name, line, vote, why, overlay=False, levels=None):
        line = np.asarray(line, float)
        if len(line) != n or np.isnan(line[-1]):
            return
        out.append({"id": aid, "group": group, "name": name, "line": line, "vote": np.asarray(vote, int), "why": why, "overlay": overlay, "levels": levels or []})

    # --- hareketli ortalamalar (çizgi = ortalama, fiyatla birlikte çizilir)
    for k in (10, 20, 50, 200):
        m = I.sma(c, k); add(f"sma{k}", "Ortalama", f"SMA {k}", m, _sgn(c, m), lambda m=m, k=k: f"Fiyat {X_f(px())} SMA{k}'in ({X_f(m[-1])}) {'üstünde' if px() > m[-1] else 'altında'}", True)
    for k in (9, 21, 50, 200):
        m = I.ema(c, k); add(f"ema{k}", "Ortalama", f"EMA {k}", m, _sgn(c, m), lambda m=m, k=k: f"Fiyat EMA{k}'in ({X_f(m[-1])}) {'üstünde, yükseliş eğilimi' if px() > m[-1] else 'altında, düşüş eğilimi'}", True)
    hm = X.hma(c, 21); add("hma21", "Ortalama", "Hull MA 21", hm, _sgn(c, hm), lambda: f"Hull ortalaması {X_f(hm[-1])}; fiyat {'üstünde' if px() > hm[-1] else 'altında'}", True)
    if v.sum() > 0:
        vm = X.vwma(c, v, 20); add("vwma20", "Ortalama", "VWMA 20", vm, _sgn(c, vm), lambda: f"Hacim ağırlıklı ortalama {X_f(vm[-1])}; fiyat {'üstünde' if px() > vm[-1] else 'altında'}", True)
        vw = I.vwap_rolling(h, l, c, v, 20); add("vwap", "Ortalama", "VWAP (20)", vw, _sgn(c, vw), lambda: f"VWAP {X_f(vw[-1])}; fiyat {'üstünde: alıcılar baskın' if px() > vw[-1] else 'altında: satıcılar baskın'}", True)
    e9, e21 = I.ema(c, 9), I.ema(c, 21); add("x921", "Ortalama", "EMA 9/21 çaprazı", e9 - e21, _sgn(e9, e21), lambda: f"EMA9 EMA21'in {'üstünde: kısa vade yukarı' if e9[-1] > e21[-1] else 'altında: kısa vade aşağı'}")
    s50, s200 = I.sma(c, 50), I.sma(c, 200); add("golden", "Ortalama", "SMA 50/200 (altın/ölüm)", s50 - s200, _sgn(s50, s200), lambda: f"SMA50 SMA200'ün {'üstünde: altın çapraz yapısı' if s50[-1] > s200[-1] else 'altında: ölüm çaprazı yapısı'}")
    e200 = I.ema(c, 200); sl = _sgn(e200, _shift(e200, 10)); add("ema200slope", "Ortalama", "EMA 200 eğimi", e200 - _shift(e200, 10), sl, lambda: f"EMA200 son 10 mumda {'yükseliyor' if sl[-1] > 0 else 'düşüyor'}")
    # --- osilatörler (aşırı bölge)
    r = I.rsi(c, 14); add("rsi", "Osilatör", "RSI (14)", r, _thr(r, 30, 70), lambda: f"RSI {r[-1]:.1f}: " + ("aşırı satım, tepki gelebilir" if r[-1] < 30 else "aşırı alım, geri çekilme gelebilir" if r[-1] > 70 else "nötr bölge"), levels=[30, 70])
    k_, d_ = I.stoch(h, l, c, 14, 3); add("stoch", "Osilatör", "Stokastik %K", k_, np.where(np.isnan(k_) | np.isnan(d_), 0, np.where((k_ < 20) & (k_ > d_), 1, np.where((k_ > 80) & (k_ < d_), -1, 0))), lambda: f"%K {k_[-1]:.1f}, %D {d_[-1]:.1f}: " + ("dipten dönüş" if k_[-1] < 20 and k_[-1] > d_[-1] else "tepeden dönüş" if k_[-1] > 80 and k_[-1] < d_[-1] else "net dönüş yok"), levels=[20, 80])
    sk, _sd = X.stoch_rsi(c); add("stochrsi", "Osilatör", "Stokastik RSI", sk, _thr(sk, 20, 80), lambda: f"StochRSI {sk[-1]:.1f}: " + ("aşırı satım" if sk[-1] < 20 else "aşırı alım" if sk[-1] > 80 else "nötr"), levels=[20, 80])
    cc = X.cci(h, l, c, 20); add("cci", "Osilatör", "CCI (20)", cc, _thr(cc, -100, 100), lambda: f"CCI {cc[-1]:.0f}: " + ("-100 altı, aşırı satım" if cc[-1] < -100 else "+100 üstü, aşırı alım" if cc[-1] > 100 else "normal aralık"), levels=[-100, 100])
    wr = X.williams_r(h, l, c, 14); add("willr", "Osilatör", "Williams %R", wr, _thr(wr, -80, -20), lambda: f"%R {wr[-1]:.0f}: " + ("aşırı satım" if wr[-1] < -80 else "aşırı alım" if wr[-1] > -20 else "orta bölge"), levels=[-80, -20])
    if v.sum() > 0:
        mf = X.mfi(h, l, c, v, 14); add("mfi", "Osilatör", "MFI (para akışı)", mf, _thr(mf, 20, 80), lambda: f"MFI {mf[-1]:.0f}: " + ("para çıkışı aşırı, dip yakın olabilir" if mf[-1] < 20 else "para girişi aşırı, tepe yakın olabilir" if mf[-1] > 80 else "dengeli akış"), levels=[20, 80])
    ul = X.ultimate(h, l, c); add("ultimate", "Osilatör", "Ultimate Osilatör", ul, _thr(ul, 30, 70), lambda: f"Ultimate {ul[-1]:.0f}: " + ("aşırı satım" if ul[-1] < 30 else "aşırı alım" if ul[-1] > 70 else "nötr"), levels=[30, 70])
    z = (c - I.sma(c, 20)) / np.where(I.rolling_std(c, 20) > 0, I.rolling_std(c, 20), NAN); add("zscore", "Osilatör", "Z-skoru (20)", z, _thr(z, -2, 2), lambda: f"Fiyat 20 mum ortalamasından {z[-1]:+.1f} standart sapma uzakta: " + ("aşırı düşük" if z[-1] < -2 else "aşırı yüksek" if z[-1] > 2 else "olağan"), levels=[-2, 2])
    # --- momentum (sıfır çizgisi)
    ro = X.roc(c, 12); add("roc", "Momentum", "ROC (12)", ro, _zero(ro), lambda: f"12 mumluk değişim %{ro[-1]:+.2f}: momentum {'pozitif' if ro[-1] > 0 else 'negatif'}", levels=[0])
    tx = X.trix(c, 15); add("trix", "Momentum", "TRIX (15)", tx, _zero(tx), lambda: f"TRIX {tx[-1]:+.3f}: üçlü yumuşatılmış momentum {'yukarı' if tx[-1] > 0 else 'aşağı'}", levels=[0])
    ao = X.awesome(h, l); add("awesome", "Momentum", "Awesome Osilatör", ao, _zero(ao), lambda: f"AO {ao[-1]:+.2f}: {'alıcı' if ao[-1] > 0 else 'satıcı'} momentumu", levels=[0])
    mo = c - _shift(c, 10); add("mom10", "Momentum", "Momentum (10)", mo, _zero(mo), lambda: f"10 mum önceye göre fark {mo[-1]:+.4g}: {'yukarı' if mo[-1] > 0 else 'aşağı'}", levels=[0])
    if v.sum() > 0:
        fi = X.force_index(c, v, 13); add("force", "Momentum", "Force Index (13)", fi, _zero(fi), lambda: f"Force {'pozitif: alım gücü' if fi[-1] > 0 else 'negatif: satış gücü'}", levels=[0])
        cm = I.cmf(h, l, c, v, 20); add("cmf", "Hacim", "Chaikin Para Akışı", cm, _zero(cm), lambda: f"CMF {cm[-1]:+.2f}: para {'giriyor' if cm[-1] > 0 else 'çıkıyor'}", levels=[0])
        ob = I.obv(c, v); om = I.sma(ob, 20); add("obv", "Hacim", "OBV", ob, _sgn(ob, om), lambda: f"OBV kendi ortalamasının {'üstünde: hacim yükselişi destekliyor' if ob[-1] > om[-1] else 'altında: hacim düşüşü destekliyor'}")
        ad = X.ad_line(h, l, c, v); am = I.sma(ad, 20); add("adl", "Hacim", "Birikim/Dağıtım", ad, _sgn(ad, am), lambda: f"A/D çizgisi ortalamasının {'üstünde: birikim' if ad[-1] > am[-1] else 'altında: dağıtım'}")
    # --- trend
    ml, ms, mh = I.macd(c); add("macd", "Trend", "MACD (12,26,9)", mh, _zero(mh), lambda: f"MACD histogramı {mh[-1]:+.4g}: " + ("çizgi sinyalin üstünde, yukarı ivme" if mh[-1] > 0 else "çizgi sinyalin altında, aşağı ivme"), levels=[0])
    ax, pdi, mdi = I.adx(h, l, c, 14); add("adx", "Trend", "ADX / DMI", pdi - mdi, np.where(np.isnan(ax), 0, np.where(ax > 20, np.sign(pdi - mdi), 0)).astype(int), lambda: f"ADX {ax[-1]:.0f}: " + ("trend zayıf, yön vermiyorum" if ax[-1] <= 20 else f"trend güçlü, {'+DI baskın (yukarı)' if pdi[-1] > mdi[-1] else '-DI baskın (aşağı)'}"), levels=[0])
    au, ad_ = X.aroon(h, l, 25); ar = au - ad_; add("aroon", "Trend", "Aroon (25)", ar, np.where(np.isnan(ar), 0, np.where(ar > 50, 1, np.where(ar < -50, -1, 0))), lambda: f"Aroon farkı {ar[-1]:+.0f}: " + ("yeni zirveler, yukarı trend" if ar[-1] > 50 else "yeni dipler, aşağı trend" if ar[-1] < -50 else "trend belirsiz"), levels=[-50, 50])
    st, dr = X.supertrend(h, l, c); add("supertrend", "Trend", "Supertrend", st, dr, lambda: f"Supertrend {X_f(st[-1])} {'altında destek, yön yukarı' if dr[-1] > 0 else 'üstünde direnç, yön aşağı'}", True)
    ps = X.psar(h, l); add("psar", "Trend", "Parabolik SAR", ps, _sgn(c, ps), lambda: f"SAR noktası fiyatın {'altında: yükseliş' if px() > ps[-1] else 'üstünde: düşüş'}", True)
    hk = _heikin(o, h, l, c); add("heikin", "Trend", "Heikin-Ashi", hk, _zero(hk), lambda: f"Heikin-Ashi mumu {'yeşil: yükseliş devam' if hk[-1] > 0 else 'kırmızı: düşüş devam'}", levels=[0])
    ls = _slope(c, 20); add("linreg", "Trend", "Doğrusal regresyon eğimi", ls, np.where(np.isnan(ls), 0, np.where(ls > 0.02, 1, np.where(ls < -0.02, -1, 0))), lambda: f"20 mumluk regresyon eğimi %{ls[-1]:+.3f}/mum: {'yukarı' if ls[-1] > 0.02 else 'aşağı' if ls[-1] < -0.02 else 'yatay'}", levels=[0])
    # --- volatilite / kanal
    mid, up, lo, pb, _bw = I.bollinger(c, 20, 2.0); add("bb", "Volatilite", "Bollinger %B", pb, _thr(pb, 0.05, 0.95), lambda: f"%B {pb[-1]:.2f}: " + ("alt banda değdi, tepki gelebilir" if pb[-1] < 0.05 else "üst banda değdi, geri çekilme gelebilir" if pb[-1] > 0.95 else "bant içinde"), levels=[0.05, 0.95])
    km, ku, kl = X.keltner(h, l, c); add("keltner", "Volatilite", "Keltner kanalı", (c - km) / np.where(ku - km != 0, ku - km, NAN), np.where(c > ku, 1, np.where(c < kl, -1, 0)), lambda: "Fiyat " + ("kanalı yukarı kırdı" if px() > ku[-1] else "kanalı aşağı kırdı" if px() < kl[-1] else "kanalın içinde"), levels=[-1, 1])
    dh, dl = I.donchian_prev(h, l, 20); add("donchian", "Volatilite", "Donchian (20)", c - (dh + dl) / 2, np.where(np.isnan(dh), 0, np.where(c > dh, 1, np.where(c < dl, -1, 0))), lambda: "Fiyat " + ("20 mumluk zirveyi geçti" if px() > dh[-1] else "20 mumluk dibi kırdı" if px() < dl[-1] else "kanal içinde"), levels=[0])
    at = I.atr(h, l, c, 14); am50 = I.sma(at, 50); add("atr", "Volatilite", "ATR (14)", at, np.zeros(n, int), lambda: f"ATR {X_f(at[-1])} = fiyatın %{at[-1] / px() * 100:.2f}'i; dalgalanma ortalamaya göre " + ("yüksek" if (not np.isnan(am50[-1]) and at[-1] > am50[-1] * 1.2) else "düşük" if (not np.isnan(am50[-1]) and at[-1] < am50[-1] * 0.8) else "normal") + ". Yön vermem.")
    return out


def X_f(x: float) -> str:
    x = float(x)
    return f"{x:,.2f}" if abs(x) >= 10 else f"{x:,.4f}"


def _live_frame(f, market: str, symbol: str):
    """Canlı fiyat varsa son mumu günceller (kopya)."""
    try:
        from app.services import ticker
        tk = ticker.get_ticker().ticks.get(f"{market}:{symbol}")
    except Exception:  # noqa: BLE001
        tk = None
    if not tk or time.time() - tk[2] > 90 or not tk[0]:
        return f, None
    from dataclasses import replace
    c = np.array(f.c, float); h = np.array(f.h, float); l = np.array(f.l, float); px = float(tk[0])
    c[-1] = px; h[-1] = max(h[-1], px); l[-1] = min(l[-1], px)
    try:
        return replace(f, c=c, h=h, l=l), px
    except Exception:  # noqa: BLE001
        return f, None


def snapshot(f, market: str, symbol: str, n: int = 60) -> dict:
    f2, live_px = _live_frame(f, market, symbol)
    ag = build_agents(f2); rows = []
    for a in ag:
        vt = a["vote"]; cur = int(vt[-1]); streak = 1
        while streak < len(vt) and int(vt[-1 - streak]) == cur:
            streak += 1
        line = [None if x != x else round(float(x), 6) for x in a["line"][-n:]]
        rows.append({"id": a["id"], "group": a["group"], "name": a["name"], "vote": _VT[cur], "v": cur, "streak": min(streak, 999), "flip": bool(len(vt) > 1 and int(vt[-2]) != cur), "value": line[-1], "say": a["why"](),
                     "line": line, "overlay": a["overlay"], "levels": a["levels"]})
    buy = sum(1 for r in rows if r["v"] > 0); sell = sum(1 for r in rows if r["v"] < 0); hold = len(rows) - buy - sell
    score = (buy - sell) / max(1, len(rows)); verdict = "GÜÇLÜ AL" if score >= 0.5 else "AL" if score >= 0.2 else "GÜÇLÜ SAT" if score <= -0.5 else "SAT" if score <= -0.2 else "NÖTR"
    c = np.asarray(f2.c, float)
    return {"market": market, "symbol": symbol, "tf": f2.timeframe, "source": f2.source, "simulated": bool(f2.is_simulated), "delayed": bool(f2.delayed), "live_px": live_px, "price": float(c[-1]), "price_line": [round(float(x), 6) for x in c[-n:]],
            "agents": rows, "tally": {"buy": buy, "sell": sell, "hold": hold, "total": len(rows), "score": round(score, 3), "verdict": verdict}, "talk": talk(rows, verdict, buy, sell, hold), "ts": time.time(),
            "note": "Ajanlar kural tabanlıdır (LLM değil); çizgiler fiyattan hesaplanır. Yatırım tavsiyesi değildir."}


def talk(rows: list[dict], verdict: str, buy: int, sell: int, hold: int, now: float | None = None) -> list[dict]:
    """Ajanların birbirine konuşması: en kararlı AL ve SAT ajanları itiraz eder, yeni dönenler duyurur, kurul özetler. Durum değişince konuşma değişir."""
    now = now or time.time(); out: list[dict] = []; b = sorted([r for r in rows if r["v"] > 0], key=lambda r: -r["streak"]); s = sorted([r for r in rows if r["v"] < 0], key=lambda r: -r["streak"])
    flips = [r for r in rows if r["flip"]]
    for r in flips[:3]:
        out.append({"agent": r["name"], "vote": r["vote"], "text": f"Az önce {r['vote']}'a döndüm. {r['say']}."})
    k = int(now // 6)
    if b and s:
        i, j = k % min(3, len(b)), k % min(3, len(s)); x, y = b[i], s[j]
        out += [{"agent": x["name"], "vote": "AL", "text": f"AL diyorum ({x['streak']} mumdur). {x['say']}."}, {"agent": y["name"], "vote": "SAT", "text": f"Ben katılmıyorum, SAT ({y['streak']} mumdur). {y['say']}."},
                {"agent": x["name"], "vote": "AL", "text": f"{y['name']}, senin gerekçen kısa vadeli olabilir; {len(b)} ajan benimle aynı yönde."}, {"agent": y["name"], "vote": "SAT", "text": f"Ama {len(s)} ajan benimle. Kurul karar versin."}]
    elif b or s:
        x = (b or s)[k % min(3, len(b or s))]; out.append({"agent": x["name"], "vote": x["vote"], "text": f"Karşı çıkan yok: {x['say']}."})
    for r in [r for r in rows if r["v"] == 0][:1]:
        out.append({"agent": r["name"], "vote": "BEKLE", "text": f"Ben tarafsızım. {r['say']}."})
    out.append({"agent": "KURUL", "vote": verdict, "text": f"{len(rows)} ajandan {buy} AL, {sell} SAT, {hold} BEKLE. Kurul okuması: {verdict}. Kural tabanlı okuma, yatırım tavsiyesi değildir."})
    return out


def get(f, market: str, symbol: str, tf: str, n: int = 60) -> dict:
    key = (market, symbol, tf, n); hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < 1.5:
        return hit[1]
    r = snapshot(f, market, symbol, n); _CACHE[key] = (time.time(), r)
    if len(_CACHE) > 60:
        for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:20]:
            _CACHE.pop(k, None)
    return r
