"""Ek göstergeler (TradingView'ın standart gösterge listesindeki yaygın klasikler): hepsi uygulamanın KENDİ hesabıdır,
herkese ücretsizdir; TradingView'ın ücretli özelliklerini kullanmaz/kırmaz. Yalnız numpy. Yatırım tavsiyesi değildir.

more_items(o,h,l,c,v) -> [(id, grup, ad, değer, sinyal(+1/-1/0), not)]"""
from __future__ import annotations

import numpy as np

from app.analysis import indicators as I


def _ema(x, n):
    return I.ema(np.nan_to_num(np.asarray(x, float)), n)


def _sma(x, n):
    return I.sma(np.nan_to_num(np.asarray(x, float)), n)


def _wma(x, n):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    w = np.arange(1, n + 1)
    for i in range(n - 1, len(x)):
        out[i] = (x[i - n + 1:i + 1] * w).sum() / w.sum()
    return out


def _linreg(x, n):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    t = np.arange(n)
    for i in range(n - 1, len(x)):
        s, b = np.polyfit(t, x[i - n + 1:i + 1], 1)
        out[i] = s * (n - 1) + b
    return out


def _std(x, n):
    return I.rolling_std(np.asarray(x, float), n)


def _roc(x, n):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    out[n:] = (x[n:] / x[:-n] - 1) * 100
    return out


def _s(x, d=0.0):
    return 1 if x > d else -1 if x < -d else 0


def more_items(o, h, l, c, v):
    o, h, l, c, v = (np.asarray(a, float) for a in (o, h, l, c, v))
    n = len(c)
    px = float(c[-1])
    out: list[tuple] = []
    has_v = float(v.sum()) > 0

    def add(i, g, name, val, sig, note=""):
        try:
            val = float(val)
        except (TypeError, ValueError):
            return
        if np.isnan(val) or np.isinf(val):
            return
        out.append((i, g, name, val, int(sig), note))

    def lv(x, k=1):
        return float(x[-k]) if len(x) >= k else float("nan")

    def run(fn):
        try:
            fn()
        except Exception:  # noqa: BLE001 - tek gösterge hatası kataloğu bozmasın
            pass

    # ---- hareketli ortalamalar
    def ma_block():
        e = _ema(c, 21); ee = _ema(e, 21); eee = _ema(ee, 21)
        dema = 2 * e - ee; tema = 3 * e - 3 * ee + eee
        add("dema21", "ma", "DEMA 21", lv(dema), 1 if px > lv(dema) else -1)
        add("tema21", "ma", "TEMA 21", lv(tema), 1 if px > lv(tema) else -1)
        w = _wma(c, 20); add("wma20", "ma", "Ağırlıklı MA 20", lv(w), 1 if px > lv(w) else -1)
        sm = I.ema(c, 2 * 20 - 1); add("smma20", "ma", "Düzleştirilmiş MA 20", lv(sm), 1 if px > lv(sm) else -1)
        lr = _linreg(c, 25); add("lsma25", "ma", "En küçük kareler MA 25", lv(lr), 1 if px > lv(lr) else -1)
        med = np.array([np.median(c[max(0, i - 8):i + 1]) for i in range(n)]); add("median9", "ma", "Medyan (9)", lv(med), 1 if px > lv(med) else -1)
        # Kaufman uyarlanabilir
        er_n = 10; fast, slow = 2 / 3, 2 / 31; k = c.copy()
        for i in range(er_n, n):
            ch = abs(c[i] - c[i - er_n]); vol = np.abs(np.diff(c[i - er_n:i + 1])).sum(); er = ch / vol if vol else 0
            sc = (er * (fast - slow) + slow) ** 2; k[i] = k[i - 1] + sc * (c[i] - k[i - 1])
        add("kama", "ma", "Kaufman uyarlanabilir MA", lv(k), 1 if px > lv(k) else -1)
        # McGinley
        m = c.copy(); 
        for i in range(1, n):
            m[i] = m[i - 1] + (c[i] - m[i - 1]) / (14 * (c[i] / m[i - 1]) ** 4 if m[i - 1] else 1)
        add("mcginley", "ma", "McGinley Dynamic (14)", lv(m), 1 if px > lv(m) else -1)
        # ALMA
        N, off, sg = 9, 0.85, 6.0; idx = np.arange(N); wts = np.exp(-((idx - off * (N - 1)) ** 2) / (2 * (N / sg) ** 2)); wts /= wts.sum()
        al = np.full(n, np.nan)
        for i in range(N - 1, n):
            al[i] = (c[i - N + 1:i + 1] * wts).sum()
        add("alma", "ma", "Arnaud Legoux MA (9)", lv(al), 1 if px > lv(al) else -1)
        # zarf
        s20 = _sma(c, 20); add("envelope", "ma", "Zarf (SMA20 ±%2.5)", px, 1 if px < lv(s20) * 0.975 else -1 if px > lv(s20) * 1.025 else 0, f"alt {lv(s20) * .975:.6g} · üst {lv(s20) * 1.025:.6g}")
        # şerit: 8 EMA hizası
        es = [lv(_ema(c, k)) for k in range(20, 61, 5)]
        up = all(es[i] > es[i + 1] for i in range(len(es) - 1)); dn = all(es[i] < es[i + 1] for i in range(len(es) - 1))
        add("maribbon", "ma", "MA şeridi (EMA 20-60)", 1 if up else -1 if dn else 0, 1 if up else -1 if dn else 0, "EMA'lar sıralı hizalıysa güçlü trend")
        s10, s30 = _sma(c, 10), _sma(c, 30); add("macross", "ma", "MA çaprazı (10/30)", lv(s10) - lv(s30), _s(lv(s10) - lv(s30)))
    run(ma_block)

    # ---- trend
    def trend_block():
        pdi_ndi_adx = I.adx(h, l, c, 14)
        if isinstance(pdi_ndi_adx, tuple) and len(pdi_ndi_adx) >= 3:
            a, p, m = pdi_ndi_adx[0], pdi_ndi_adx[1], pdi_ndi_adx[2]
            if float(np.nanmax(a[-3:])) < 100 and lv(a) < 100:
                pass
            add("adx2", "trend", "ADX / DMI (14)", lv(a), (1 if lv(p) > lv(m) else -1) if lv(a) > 25 else 0, f"+DI {lv(p):.1f} · −DI {lv(m):.1f}; ADX>25 trend var")
        # Vortex
        vmp = np.abs(h[1:] - l[:-1]); vmm = np.abs(l[1:] - h[:-1]); tr = I.true_range(h, l, c)[1:]
        k = 14; vip = vmp[-k:].sum() / tr[-k:].sum(); vim = vmm[-k:].sum() / tr[-k:].sum()
        add("vortex", "trend", "Vortex (14)", vip - vim, _s(vip - vim, 0.05), f"VI+ {vip:.2f} · VI− {vim:.2f}")
        # choppiness
        k = 14; atrs = I.true_range(h, l, c)[-k:].sum(); rng = h[-k:].max() - l[-k:].min()
        ci = 100 * np.log10(atrs / rng) / np.log10(k) if rng > 0 else np.nan
        add("chop", "trend", "Choppiness (14)", ci, 0, ">61.8 yatay/testere, <38.2 güçlü trend")
        # lineer regresyon kanalı
        t = np.arange(50); sl, b = np.polyfit(t, c[-50:], 1); fit = sl * 49 + b; sd = np.std(c[-50:] - (sl * t + b))
        add("linregch", "trend", "Lineer regresyon kanalı (50)", (px - fit) / sd if sd else 0, 1 if sl > 0 and px < fit else -1 if sl < 0 and px > fit else _s(sl), f"eğim {'yukarı' if sl > 0 else 'aşağı'}; fiyat kanal merkezinden {(px - fit) / sd if sd else 0:+.1f}σ")
        # trend strength index (fiyat-zaman korelasyonu)
        tsi = np.corrcoef(np.arange(30), c[-30:])[0, 1]; add("trendstr", "trend", "Trend gücü (30, korelasyon)", tsi, _s(tsi, 0.5), "+1 mükemmel yükseliş, −1 mükemmel düşüş")
        # Spearman rank corr
        from_rank = np.argsort(np.argsort(c[-12:])); rci = 1 - 6 * ((from_rank - np.arange(12)) ** 2).sum() / (12 * (12 ** 2 - 1)); add("rci", "trend", "Sıra korelasyon endeksi (12)", rci, _s(rci, 0.5))
        # Chandelier + Chande Kroll + Volatility stop
        at = I.atr(h, l, c, 22); ce_l = h[-22:].max() - 3 * lv(at); ce_s = l[-22:].min() + 3 * lv(at)
        add("chandelier", "trend", "Chandelier Exit (22,3)", ce_l, 1 if px > ce_l else -1 if px < ce_s else 0, f"uzun stop {ce_l:.6g} · kısa stop {ce_s:.6g}")
        a10 = lv(I.atr(h, l, c, 10)); hp = np.max([h[i - 9:i + 1].max() - 1.0 * a10 for i in range(n - 9, n)]); lp = np.min([l[i - 9:i + 1].min() + 1.0 * a10 for i in range(n - 9, n)])
        add("ckstop", "trend", "Chande Kroll Stop (10,1,9)", hp, 1 if px > hp else -1 if px < lp else 0, f"uzun {hp:.6g} · kısa {lp:.6g}")
        vs = lv(_sma(c, 1)) - 2 * lv(I.atr(h, l, c, 20)); vs2 = px + 2 * lv(I.atr(h, l, c, 20)); add("volstop", "trend", "Volatility Stop (20,2)", vs, 1 if px > _sma(c, 20)[-1] else -1, f"alt {vs:.6g} · üst {vs2:.6g}")
        # Elder bull/bear power
        e13 = _ema(c, 13); bu, be = lv(h) - lv(e13), lv(l) - lv(e13); add("bullbear", "trend", "Boğa/Ayı gücü (13)", bu + be, 1 if (lv(e13) > _ema(c, 13)[-2] and be < 0 and be > np.nanmin([l[-2] - _ema(c, 13)[-2], be])) else _s(bu + be), f"boğa {bu:.4g} · ayı {be:.4g}")
        # pivot high/low (son salınım)
        k = 5; ph = max((h[i] for i in range(n - 60, n - k) if h[i] == h[i - k:i + k + 1].max()), default=np.nan); pl = min((l[i] for i in range(n - 60, n - k) if l[i] == l[i - k:i + k + 1].min()), default=np.nan)
        add("pivothl", "trend", "Pivot tepe/dip (5)", px, 1 if px > ph else -1 if px < pl else 0, f"son tepe {ph:.6g} · son dip {pl:.6g}")
    run(trend_block)

    # ---- osilatörler
    def osc_block():
        e12, e26 = _ema(c, 12), _ema(c, 26); ppo = (e12 - e26) / e26 * 100; add("ppo", "osc", "Fiyat osilatörü PPO (12,26)", lv(ppo), _s(lv(ppo)))
        d = np.diff(c, prepend=c[0]); ab = np.abs(d)
        tsi = 100 * _ema(_ema(d, 25), 13) / np.where(_ema(_ema(ab, 25), 13) == 0, np.nan, _ema(_ema(ab, 25), 13)); sg = _ema(np.nan_to_num(tsi), 7)
        add("tsi", "osc", "True Strength Index (25,13)", lv(tsi), 1 if lv(tsi) > lv(sg) and lv(tsi) < 0 else -1 if lv(tsi) < lv(sg) and lv(tsi) > 0 else _s(lv(tsi) - lv(sg)), f"sinyal {lv(sg):.2f}")
        smi = 100 * _ema(_ema(c - (h[-1] * 0 + _sma((h + l) / 2, 10)), 3), 3) / np.where(_ema(_ema(h - l, 3), 3) == 0, np.nan, _ema(_ema(h - l, 3), 3)); add("smi", "osc", "SMI ergodik osilatör", lv(smi), 1 if lv(smi) < -40 else -1 if lv(smi) > 40 else 0)
        ct = np.arctanh(np.clip(0.0, -0.99, 0.99)) if False else None
        mid = (h + l) / 2; k = 10; hh = np.array([h[max(0, i - k + 1):i + 1].max() for i in range(n)]); ll = np.array([l[max(0, i - k + 1):i + 1].min() for i in range(n)])
        x = np.zeros(n); fi = np.zeros(n)
        for i in range(1, n):
            raw = (mid[i] - ll[i]) / (hh[i] - ll[i]) - 0.5 if hh[i] != ll[i] else 0
            x[i] = 0.66 * 2 * raw + 0.67 * x[i - 1]; x[i] = np.clip(x[i], -0.999, 0.999)
            fi[i] = 0.5 * np.log((1 + x[i]) / (1 - x[i])) + 0.5 * fi[i - 1]
        add("fisher", "osc", "Fisher dönüşümü (10)", fi[-1], 1 if fi[-1] > fi[-2] and fi[-1] < -1 else -1 if fi[-1] < fi[-2] and fi[-1] > 1 else 0, "±1.5 aşırı bölgeler")
        # Connors RSI
        rs3 = I.rsi(c, 3); st = np.zeros(n)
        for i in range(1, n):
            st[i] = (st[i - 1] + 1 if st[i - 1] > 0 else 1) if c[i] > c[i - 1] else (st[i - 1] - 1 if st[i - 1] < 0 else -1) if c[i] < c[i - 1] else 0
        rsst = I.rsi(st, 2); pr = np.full(n, np.nan); r1 = _roc(c, 1)
        for i in range(100, n):
            pr[i] = (r1[i - 100:i] < r1[i]).mean() * 100
        crsi = (rs3 + rsst + pr) / 3; add("connors", "osc", "Connors RSI (3,2,100)", lv(crsi), 1 if lv(crsi) < 10 else -1 if lv(crsi) > 90 else 0, "<10 aşırı satım, >90 aşırı alım")
        rv = ((c - o) + 2 * (np.r_[c[0], c[:-1]] - np.r_[o[0], o[:-1]]) + 2 * (np.r_[c[0], c[0], c[:-2]] - np.r_[o[0], o[0], o[:-2]])) / 6
        rg = ((h - l) + 2 * (np.r_[h[0], h[:-1]] - np.r_[l[0], l[:-1]]) + 2 * (np.r_[h[0], h[0], h[:-2]] - np.r_[l[0], l[0], l[:-2]])) / 6
        rvi = _sma(rv, 10) / np.where(_sma(rg, 10) == 0, np.nan, _sma(rg, 10)); rs_ = (rvi + 2 * np.r_[rvi[0], rvi[:-1]] + 2 * np.r_[rvi[0], rvi[0], rvi[:-2]] + np.r_[rvi[0], rvi[0], rvi[0], rvi[:-3]]) / 6
        add("rvgi", "osc", "Göreli güç (RVI Vigor, 10)", lv(rvi), 1 if lv(rvi) > lv(rs_) else -1, f"sinyal {lv(rs_):.3f}")
        kst = _sma(_roc(c, 10), 10) + 2 * _sma(_roc(c, 15), 10) + 3 * _sma(_roc(c, 20), 10) + 4 * _sma(_roc(c, 30), 15); ks = _sma(kst, 9)
        add("kst", "osc", "Know Sure Thing (KST)", lv(kst), 1 if lv(kst) > lv(ks) else -1, f"sinyal {lv(ks):.3f}")
        cop = _wma(_roc(c, 14) + _roc(c, 11), 10); add("coppock", "osc", "Coppock eğrisi", lv(cop), 1 if lv(cop) > cop[-2] and lv(cop) < 0 else -1 if lv(cop) < cop[-2] and lv(cop) > 0 else 0)
        bop = np.where(h - l == 0, 0, (c - o) / np.where(h - l == 0, 1, h - l)); bp = _sma(bop, 14); add("bop", "osc", "Güç dengesi (BOP 14)", lv(bp), _s(lv(bp), 0.1))
        dpo = c - np.r_[[np.nan] * 11, _sma(c, 20)[:-11]][:n]; add("dpo", "osc", "Trendden arındırılmış DPO (20)", lv(dpo), _s(lv(dpo)))
        pmo = _ema(10 * _ema(_roc(c, 1), 35), 20); ps = _ema(pmo, 10); add("pmo", "osc", "Fiyat momentumu PMO", lv(pmo), 1 if lv(pmo) > lv(ps) else -1)
        rvol = _std(c, 10); up = np.where(np.r_[0, np.diff(c)] > 0, rvol, 0); dn = np.where(np.r_[0, np.diff(c)] < 0, rvol, 0)
        ru = I.ema(up, 14); rd = I.ema(dn, 14); rviv = 100 * ru / np.where(ru + rd == 0, np.nan, ru + rd); add("rvi2", "osc", "Göreli oynaklık RVI (14)", lv(rviv), _s(50 - lv(rviv), 10) * -1 if False else (1 if lv(rviv) > 60 else -1 if lv(rviv) < 40 else 0), ">60 yükseliş eğilimli oynaklık")
        add("perf", "osc", "Performans (20 mum %)", (px / c[-21] - 1) * 100 if n > 21 else np.nan, 0, f"60 mum: %{(px / c[-61] - 1) * 100:.2f}" if n > 61 else "")
    run(osc_block)

    # ---- volatilite
    def vol_block():
        m, up, lo = I.bollinger(c, 20, 2.0)[:3]; bw = (lv(up) - lv(lo)) / lv(m) * 100; pb = (px - lv(lo)) / (lv(up) - lv(lo)) if lv(up) != lv(lo) else np.nan
        add("bbpb", "vol", "Bollinger %b (20,2)", pb, 1 if pb < 0.05 else -1 if pb > 0.95 else 0, "<0 alt bandın dışı, >1 üst bandın dışı")
        add("bbbw", "vol", "Bollinger bant genişliği", bw, 0, "düşük değer sıkışma (kırılım öncesi), yüksek değer genişleme")
        ma = _ema(c, 20); at = I.atr(h, l, c, 10); add("keltpos", "vol", "Keltner konumu (20,10,2)", (px - lv(ma)) / (2 * lv(at)) if lv(at) else np.nan, -1 if px > lv(ma) + 2 * lv(at) else 1 if px < lv(ma) - 2 * lv(at) else 0, "±1 kanal sınırı")
        add("atrp", "vol", "ATR % (14)", lv(I.atr(h, l, c, 14)) / px * 100, 0, "fiyatın yüzdesi olarak ortalama aralık")
        add("adr", "vol", "Ortalama günlük aralık (14 mum)", float(np.mean(h[-14:] - l[-14:])) / px * 100, 0, "mum aralığı / fiyat %")
        dd = np.maximum.accumulate(c[-14:]); ul = float(np.sqrt(np.mean(((c[-14:] - dd) / dd * 100) ** 2))); add("ulcer", "vol", "Ulcer endeksi (14)", ul, 0, "düşüş derinliği/süresi riski")
        hi, lo9 = h[-25:].max(), l[-25:].min(); add("mass", "vol", "Mass Index (25)", float(np.sum((_ema(h - l, 9) / _ema(_ema(h - l, 9), 9))[-25:])), 0, ">27 sonra <26.5 → trend dönüşü uyarısı")
        hv = float(np.std(np.diff(np.log(c[-21:]))) * np.sqrt(365) * 100); add("hv365", "vol", "Tarihsel oynaklık (yıllık %, 20)", hv, 0)
    run(vol_block)

    # ---- hacim
    def vol2_block():
        if not has_v:
            return
        sgn = np.sign(np.diff(c, prepend=c[0])); nv = sgn * v; add("netvol", "volume", "Net hacim (10 mum)", nv[-10:].sum(), _s(nv[-10:].sum()), "alıcı − satıcı hacmi yaklaşık")
        pvt = np.cumsum(np.r_[0, np.diff(c) / c[:-1]] * v); add("pvt", "volume", "Fiyat-hacim trendi (PVT)", pvt[-1], _s(pvt[-1] - pvt[-21]) if n > 21 else 0, "20 mum eğimi")
        ch = np.where(np.r_[0, np.diff(c)] != 0, np.r_[0, np.diff(c)], 0); pvi = np.cumsum(np.where(np.r_[0, np.diff(v)] > 0, 0, np.r_[0, np.diff(c) / c[:-1]])); nvi = np.cumsum(np.where(np.r_[0, np.diff(v)] < 0, np.r_[0, np.diff(c) / c[:-1]], 0))
        add("pvi", "volume", "Negatif hacim endeksi (NVI)", nvi[-1] * 100, _s(nvi[-1] - _ema(nvi, 20)[-1]), "NVI > ortalama: akıllı para alımı eğilimi")
        add("pvi2", "volume", "Pozitif hacim endeksi (PVI)", pvi[-1] * 100, _s(pvi[-1] - _ema(pvi, 20)[-1]))
        adl = ((2 * c - l - h) / np.where(h - l == 0, np.nan, h - l)) * v; adl = np.nan_to_num(adl)
        cko = _ema(np.cumsum(adl), 3) - _ema(np.cumsum(adl), 10); add("chaikinosc", "volume", "Chaikin osilatörü (3,10)", lv(cko), _s(lv(cko)))
        hlc = h + l + c; dm = np.r_[0, np.where(hlc[1:] > hlc[:-1], 1, -1)]; kvo = _ema(v * dm * 100, 34) - _ema(v * dm * 100, 55); ks = _ema(kvo, 13); add("klinger", "volume", "Klinger osilatörü", lv(kvo), 1 if lv(kvo) > lv(ks) else -1, f"sinyal {lv(ks):.4g}")
        pvo = (_ema(v, 12) - _ema(v, 26)) / _ema(v, 26) * 100; add("pvo", "volume", "Hacim osilatörü PVO (12,26)", lv(pvo), 0, "pozitif: hacim artıyor")
        eom = ((h + l) / 2 - np.r_[(h[0] + l[0]) / 2, (h[:-1] + l[:-1]) / 2]) / np.where(h - l == 0, np.nan, (v / 1e4) / (h - l)); em = _sma(np.nan_to_num(eom), 14); add("eom", "volume", "Hareket kolaylığı (14)", lv(em), _s(lv(em)))
        efi = _ema(np.r_[0, np.diff(c)] * v, 13); add("elder_fi", "volume", "Elder Force Index (13)", lv(efi), _s(lv(efi)))
        cvd = np.cumsum(np.where(h - l == 0, 0, (c - o) / np.where(h - l == 0, 1, h - l)) * v); add("cvd", "volume", "Kümülatif hacim deltası (tahmini)", cvd[-1], _s(cvd[-1] - cvd[-21]) if n > 21 else 0, "mum gövdesinden TAHMİN edilir; gerçek emir akışı değildir")
        add("vwapa", "volume", "VWAP (tüm veri penceresi)", float((((h + l + c) / 3) * v).sum() / v.sum()), 1 if px > (((h + l + c) / 3) * v).sum() / v.sum() else -1)
        add("vwapmax", "volume", "Hacim ağırlıklı MA (VWMA 50)", lv(I.sma(c * v, 50) / np.where(I.sma(v, 50) == 0, np.nan, I.sma(v, 50))), 1 if px > lv(I.sma(c * v, 50) / np.where(I.sma(v, 50) == 0, np.nan, I.sma(v, 50))) else -1)
    run(vol2_block)
    return out
