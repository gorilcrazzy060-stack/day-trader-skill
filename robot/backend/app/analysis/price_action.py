"""Fiyat hareketi (price action) kalıpları — mum formasyonları + grafik formasyonları + piyasa yapısı.

Her fonksiyon yalnızca i. muma kadar olan veriyi okur (nedensel). Aynı kod canlı analizde ve backtest'te kullanılır.
Pivotlar k mum sonra doğrulanır; i anında yalnızca j <= i-k olanlar kullanılır.

Bu modül kalıp *tespiti* yapar; kalıpların tek başına kâr getirdiği iddia edilmez. Skora küçük bir ağırlıkla girer
ve maliyet sonrası değeri backtest ile ölçülmelidir.
"""
from __future__ import annotations

import bisect
import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

K = 3          # pivot doğrulama mumu
WARMUP = 60
WINDOW = 140   # formasyon aramasında geriye bakış


def _ok(*xs) -> bool:
    return all(x == x and x is not None for x in xs)


def prepare(ind: dict, f) -> None:
    """Pivotları bir kez hesapla ve ind içine koy (nedensel kullanım: j <= i-K)."""
    if "px_o" in ind:
        return
    ind["px_o"], ind["px_h"], ind["px_l"], ind["px_v"] = f.o, f.h, f.l, f.v
    ind["close"], ind["px_t"] = f.c, f.t
    h, l, n = f.h, f.l, len(f)
    ph, pl = [], []
    if n > 2 * K + 1:
        w = 2 * K + 1
        mx = sliding_window_view(h, w).max(axis=1)
        mn = sliding_window_view(l, w).min(axis=1)
        for j in range(K, n - K):
            if h[j] == mx[j - K] and h[j] > h[j - 1]:
                ph.append(j)
            if l[j] == mn[j - K] and l[j] < l[j - 1]:
                pl.append(j)
    ind["px_ph"], ind["px_pl"] = ph, pl
    ind["px_cache"] = {}


def _piv(ind: dict, i: int, which: str, n: int = 6) -> list[int]:
    arr = ind["px_ph" if which == "h" else "px_pl"]
    cut = bisect.bisect_right(arr, i - K)
    lo = bisect.bisect_left(arr, i - WINDOW)
    return arr[max(lo, cut - n):cut]


def _ev(key, name, kind, d, strength, status, note, i, target=None):
    e = {"key": key, "name": name, "kind": kind, "dir": d, "strength": round(float(max(0.0, min(0.95, strength))), 3),
         "status": status, "note": note, "bar": i}
    if target is not None:
        e["target"] = float(target)
    return e


# ------------------------------------------------------------------ mum formasyonları
def _candles(ind: dict, i: int) -> list[dict]:
    o, h, l, c, v = ind["px_o"], ind["px_h"], ind["px_l"], ind["close"], ind["px_v"]
    a = ind["atr"][i]
    if not _ok(a) or a <= 0 or i < WARMUP:
        return []
    out: list[dict] = []
    rng = h[i] - l[i]
    if rng <= 0:
        return []
    body = abs(c[i] - o[i]); up = h[i] - max(o[i], c[i]); lo = min(o[i], c[i]) - l[i]
    bull, bear = c[i] > o[i], c[i] < o[i]
    pb = abs(c[i - 1] - o[i - 1]); pbull, pbear = c[i - 1] > o[i - 1], c[i - 1] < o[i - 1]
    prior = (c[i - 1] - c[i - 6]) / a            # önceki hareket (ATR)
    down, upm = prior < -1.2, prior > 1.2
    hi50, lo50 = h[i - 49:i + 1].max(), l[i - 49:i + 1].min()
    loc = (c[i] - lo50) / (hi50 - lo50) if hi50 > lo50 else 0.5
    vm = float(np.mean(v[i - 20:i])) if i >= 20 else 0.0
    vr = v[i] / vm if vm > 0 else 1.0
    vf = 1.15 if vr > 1.3 else 0.9 if vr < 0.7 else 1.0
    vtxt = f"hacim {vr:.1f}x" if vm > 0 else ""

    def rev(d: int, base: float) -> float:       # dönüş formasyonu bağlamı
        ctx = 0.6 + (0.4 if (down if d > 0 else upm) else 0.0) + (0.3 if (loc < 0.3 if d > 0 else loc > 0.7) else 0.0)
        return base * min(1.3, ctx) * vf

    big = rng >= 0.8 * a
    # çekiç / kayan yıldız (pin bar)
    if big and body > 0 and lo >= 2 * body and up <= 0.35 * rng and (min(o[i], c[i]) - l[i]) / rng >= 0.55:
        out.append(_ev("hammer", "Çekiç (alt iğne)", "candle", 1, rev(1, 0.7 if lo >= 3 * body else 0.6), "confirmed",
                       f"Uzun alt gölge, alıcılar geri itti; {vtxt}", i))
    if big and body > 0 and up >= 2 * body and lo <= 0.35 * rng and up / rng >= 0.55:
        out.append(_ev("star", "Kayan yıldız (üst iğne)", "candle", -1, rev(-1, 0.7 if up >= 3 * body else 0.6), "confirmed",
                       f"Uzun üst gölge, satıcılar geri itti; {vtxt}", i))
    # yutan
    if bull and pbear and o[i] <= c[i - 1] and c[i] >= o[i - 1] and body > pb and body >= 0.6 * a:
        out.append(_ev("bull_engulf", "Boğa yutan (bullish engulfing)", "candle", 1,
                       rev(1, 0.7 + (0.15 if body > 1.5 * pb else 0)), "confirmed", f"Önceki ayı mumu tamamen yutuldu; {vtxt}", i))
    if bear and pbull and o[i] >= c[i - 1] and c[i] <= o[i - 1] and body > pb and body >= 0.6 * a:
        out.append(_ev("bear_engulf", "Ayı yutan (bearish engulfing)", "candle", -1,
                       rev(-1, 0.7 + (0.15 if body > 1.5 * pb else 0)), "confirmed", f"Önceki boğa mumu tamamen yutuldu; {vtxt}", i))
    # harami
    if pb >= 0.8 * a and body < 0.5 * pb and max(o[i], c[i]) <= max(o[i - 1], c[i - 1]) and min(o[i], c[i]) >= min(o[i - 1], c[i - 1]):
        if pbear and bull:
            out.append(_ev("bull_harami", "Boğa harami", "candle", 1, rev(1, 0.35), "confirmed", "Düşüş momentumu yavaşladı", i))
        if pbull and bear:
            out.append(_ev("bear_harami", "Ayı harami", "candle", -1, rev(-1, 0.35), "confirmed", "Yükseliş momentumu yavaşladı", i))
    # sabah / akşam yıldızı
    if i >= 2:
        b2 = abs(c[i - 2] - o[i - 2])
        if b2 >= 0.8 * a and pb <= 0.3 * b2:
            if c[i - 2] < o[i - 2] and bull and c[i] > (o[i - 2] + c[i - 2]) / 2:
                out.append(_ev("morning", "Sabah yıldızı", "candle", 1, rev(1, 0.8), "confirmed", "3 mumluk dip dönüşü", i))
            if c[i - 2] > o[i - 2] and bear and c[i] < (o[i - 2] + c[i - 2]) / 2:
                out.append(_ev("evening", "Akşam yıldızı", "candle", -1, rev(-1, 0.8), "confirmed", "3 mumluk tepe dönüşü", i))
        # üç beyaz asker / üç kara karga
        bs = [abs(c[i - k] - o[i - k]) for k in (0, 1, 2)]
        if all(x >= 0.5 * a for x in bs):
            if all(c[i - k] > o[i - k] for k in (0, 1, 2)) and c[i] > c[i - 1] > c[i - 2] and o[i] > o[i - 1] > o[i - 2]:
                out.append(_ev("soldiers", "Üç beyaz asker", "candle", 1, 0.75 * (1.1 if not upm else 0.9) * vf, "confirmed", "Üst üste 3 güçlü yeşil mum", i))
            if all(c[i - k] < o[i - k] for k in (0, 1, 2)) and c[i] < c[i - 1] < c[i - 2] and o[i] < o[i - 1] < o[i - 2]:
                out.append(_ev("crows", "Üç kara karga", "candle", -1, 0.75 * (1.1 if not down else 0.9) * vf, "confirmed", "Üst üste 3 güçlü kırmızı mum", i))
    # cımbız
    if abs(h[i] - h[i - 1]) <= 0.05 * a and pbull and bear and upm:
        out.append(_ev("tweezer_top", "Cımbız tepe", "candle", -1, rev(-1, 0.45), "confirmed", "İki mum aynı tepede reddedildi", i))
    if abs(l[i] - l[i - 1]) <= 0.05 * a and pbear and bull and down:
        out.append(_ev("tweezer_bot", "Cımbız dip", "candle", 1, rev(1, 0.45), "confirmed", "İki mum aynı dipte tutundu", i))
    # marubozu (gölgesiz güçlü mum)
    if body >= 0.9 * rng and rng >= 1.2 * a:
        out.append(_ev("marubozu", "Marubozu " + ("(boğa)" if bull else "(ayı)"), "candle", 1 if bull else -1, 0.55 * vf, "confirmed",
                       "Gölgesiz güçlü mum: tek taraflı baskı; " + vtxt, i))
    # doji (kararsızlık): önceki hareketin tersi hafif ipucu
    if body <= 0.1 * rng and rng >= 0.5 * a and (down or upm):
        out.append(_ev("doji", "Doji (kararsızlık)", "candle", 1 if down else -1, 0.3 * vf, "confirmed", "Güçlü harekette kararsızlık", i))
    # inside bar
    if h[i] <= h[i - 1] and l[i] >= l[i - 1] and (h[i - 1] - l[i - 1]) >= 0.8 * a:
        out.append(_ev("inside", "İç mum (inside bar)", "candle", 0, 0.2, "confirmed", "Sıkışma: kırılım yönü bekleniyor", i))
    # boşluk
    gap = o[i] - c[i - 1]
    if abs(gap) >= 0.6 * a:
        out.append(_ev("gap", "Boşluk " + ("yukarı" if gap > 0 else "aşağı"), "candle", 1 if gap > 0 else -1, 0.3, "confirmed",
                       f"Açılış önceki kapanıştan {gap / a:+.1f} ATR uzak (boşluk dolabilir)", i))
    return out


# ------------------------------------------------------------------ yapı, tuzaklar, grafik formasyonları
def _structure_and_traps(ind: dict, i: int) -> list[dict]:
    o, h, l, c = ind["px_o"], ind["px_h"], ind["px_l"], ind["close"]
    a = ind["atr"][i]
    out: list[dict] = []
    if not _ok(a) or a <= 0 or i < WARMUP:
        return out
    dh, dl = ind["don_hi"][i], ind["don_lo"][i]
    # sahte kırılım (boğa/ayı tuzağı)
    if _ok(dh) and h[i] > dh and c[i] < dh and c[i] < o[i]:
        out.append(_ev("bull_trap", "Boğa tuzağı (sahte kırılım)", "pattern", -1, 0.65, "confirmed",
                       "20 mum zirvesi aşıldı ama mum altında kapandı", i))
    if _ok(dl) and l[i] < dl and c[i] > dl and c[i] > o[i]:
        out.append(_ev("bear_trap", "Ayı tuzağı (sahte kırılım)", "pattern", 1, 0.65, "confirmed",
                       "20 mum dibi kırıldı ama mum üstünde kapandı", i))
    ph, pl = _piv(ind, i, "h", 3), _piv(ind, i, "l", 3)
    if len(ph) >= 2 and len(pl) >= 2:
        hh, hl = h[ph[-1]] > h[ph[-2]], l[pl[-1]] > l[pl[-2]]
        lh, ll = h[ph[-1]] < h[ph[-2]], l[pl[-1]] < l[pl[-2]]
        if hh and hl:
            out.append(_ev("struct_up", "Yükselen tepe-dip yapısı", "structure", 1, 0.25, "state", "Son 2 tepe ve dip yükseliyor", i))
            if c[i] < l[pl[-1]] and c[i - 1] >= l[pl[-1]]:
                out.append(_ev("choch_dn", "Yapı bozuldu (CHoCH) ↓", "pattern", -1, 0.7, "confirmed",
                               "Yükselen yapıdaki son dip aşağı kırıldı", i))
        elif lh and ll:
            out.append(_ev("struct_dn", "Alçalan tepe-dip yapısı", "structure", -1, 0.25, "state", "Son 2 tepe ve dip alçalıyor", i))
            if c[i] > h[ph[-1]] and c[i - 1] <= h[ph[-1]]:
                out.append(_ev("choch_up", "Yapı bozuldu (CHoCH) ↑", "pattern", 1, 0.7, "confirmed",
                               "Alçalan yapıdaki son tepe yukarı kırıldı", i))
    return out


def _chart_patterns(ind: dict, i: int) -> list[dict]:
    h, l, c = ind["px_h"], ind["px_l"], ind["close"]
    a = ind["atr"][i]
    out: list[dict] = []
    if not _ok(a) or a <= 0 or i < WARMUP:
        return out
    ph, pl = _piv(ind, i, "h", 5), _piv(ind, i, "l", 5)
    # çift tepe / çift dip
    if len(ph) >= 2:
        i1, i2 = ph[-2], ph[-1]
        if i2 - i1 >= 8 and abs(h[i1] - h[i2]) <= 0.7 * a:
            neck = l[i1:i2 + 1].min()
            depth = min(h[i1], h[i2]) - neck
            if depth >= 1.5 * a:
                if c[i] < neck and c[i - 1] >= neck:
                    out.append(_ev("double_top", "Çift tepe (kırıldı)", "pattern", -1, 0.8, "confirmed",
                                   f"Boyun çizgisi {neck:.4g} aşağı kırıldı", i, target=neck - depth))
                elif c[i] > neck and i - i2 <= 8:
                    out.append(_ev("double_top_f", "Çift tepe oluşuyor", "pattern", -1, 0.3, "forming",
                                   f"Boyun çizgisi {neck:.4g}; altında kapanış onaylar", i, target=neck - depth))
    if len(pl) >= 2:
        i1, i2 = pl[-2], pl[-1]
        if i2 - i1 >= 8 and abs(l[i1] - l[i2]) <= 0.7 * a:
            neck = h[i1:i2 + 1].max()
            depth = neck - max(l[i1], l[i2])
            if depth >= 1.5 * a:
                if c[i] > neck and c[i - 1] <= neck:
                    out.append(_ev("double_bot", "Çift dip (kırıldı)", "pattern", 1, 0.8, "confirmed",
                                   f"Boyun çizgisi {neck:.4g} yukarı kırıldı", i, target=neck + depth))
                elif c[i] < neck and i - i2 <= 8:
                    out.append(_ev("double_bot_f", "Çift dip oluşuyor", "pattern", 1, 0.3, "forming",
                                   f"Boyun çizgisi {neck:.4g}; üstünde kapanış onaylar", i, target=neck + depth))
    # omuz-baş-omuz / ters
    if len(ph) >= 3:
        a1, a2, a3 = ph[-3], ph[-2], ph[-1]
        if a3 - a1 >= 12 and h[a2] - max(h[a1], h[a3]) >= 1.0 * a and abs(h[a1] - h[a3]) <= 1.0 * a:
            neck = min(l[a1:a2 + 1].min(), l[a2:a3 + 1].min())
            if c[i] < neck and c[i - 1] >= neck:
                out.append(_ev("hs", "Omuz-baş-omuz (kırıldı)", "pattern", -1, 0.85, "confirmed",
                               f"Boyun çizgisi {neck:.4g} aşağı kırıldı", i, target=neck - (h[a2] - neck)))
    if len(pl) >= 3:
        a1, a2, a3 = pl[-3], pl[-2], pl[-1]
        if a3 - a1 >= 12 and min(l[a1], l[a3]) - l[a2] >= 1.0 * a and abs(l[a1] - l[a3]) <= 1.0 * a:
            neck = max(h[a1:a2 + 1].max(), h[a2:a3 + 1].max())
            if c[i] > neck and c[i - 1] <= neck:
                out.append(_ev("ihs", "Ters omuz-baş-omuz (kırıldı)", "pattern", 1, 0.85, "confirmed",
                               f"Boyun çizgisi {neck:.4g} yukarı kırıldı", i, target=neck + (neck - l[a2])))
    # üçgenler
    if len(ph) >= 3 and len(pl) >= 3:
        xs_h, xs_l = np.array(ph[-3:], float), np.array(pl[-3:], float)
        if xs_h[-1] - xs_h[0] >= 15 and xs_l[-1] - xs_l[0] >= 15:
            sh, bh = np.polyfit(xs_h, h[ph[-3:]], 1)
            sl_, bl = np.polyfit(xs_l, l[pl[-3:]], 1)
            shn, sln = sh * 20 / a, sl_ * 20 / a
            up_i, lo_i = sh * i + bh, sl_ * i + bl
            up_p, lo_p = sh * (i - 1) + bh, sl_ * (i - 1) + bl
            if up_i - lo_i >= 0.5 * a:
                kind = None
                if abs(shn) < 0.4 and sln > 0.5:
                    kind = ("asc", "Yükselen üçgen", 1)
                elif abs(sln) < 0.4 and shn < -0.5:
                    kind = ("desc", "Alçalan üçgen", -1)
                elif shn < -0.4 and sln > 0.4:
                    kind = ("sym", "Simetrik üçgen", 0)
                if kind:
                    k, nm, d = kind
                    height = float(up_i - lo_i)
                    if c[i] > up_i + 0.1 * a and c[i - 1] <= up_p:
                        out.append(_ev("tri_" + k + "_up", nm + " yukarı kırıldı", "pattern", 1, 0.7, "confirmed",
                                       "Üst direnç çizgisi kırıldı", i, target=c[i] + height))
                    elif c[i] < lo_i - 0.1 * a and c[i - 1] >= lo_p:
                        out.append(_ev("tri_" + k + "_dn", nm + " aşağı kırıldı", "pattern", -1, 0.7, "confirmed",
                                       "Alt destek çizgisi kırıldı", i, target=c[i] - height))
                    elif lo_i < c[i] < up_i:
                        out.append(_ev("tri_" + k + "_f", nm + " oluşuyor", "pattern", d, 0.2 if d else 0.1, "forming",
                                       f"Sıkışma: direnç ~{up_i:.4g}, destek ~{lo_i:.4g}", i))
    return out


def events_at(ind: dict, i: int) -> list[dict]:
    cache = ind["px_cache"]
    if i in cache:
        return cache[i]
    ev = _candles(ind, i) + _structure_and_traps(ind, i) + _chart_patterns(ind, i)
    cache[i] = ev
    return ev


def score_at(ind: dict, i: int) -> tuple[float, int]:
    """Son 3 mumdaki olayların bozunumlu toplamı → [-1,1] skor, olay sayısı."""
    s, n = 0.0, 0
    for back, w in ((0, 1.0), (1, 0.6), (2, 0.3)):
        j = i - back
        if j < WARMUP:
            continue
        for e in events_at(ind, j):
            if e["dir"] == 0:
                continue
            k = {"confirmed": 1.0, "forming": 0.4, "state": 0.5}[e["status"]]
            if e["status"] == "state" and back > 0:
                continue
            s += e["dir"] * e["strength"] * w * k
            n += 1
    return math.tanh(s), n


def report(ind: dict, n_bars: int = 30) -> dict:
    """Ekran için: son n_bars mumdaki olaylar + şu anki yapı/oluşan formasyonlar."""
    n = len(ind["close"])
    last = n - 1
    rows = []
    for j in range(max(WARMUP, last - n_bars + 1), n):
        for e in events_at(ind, j):
            if e["status"] == "state" and j != last:
                continue
            if e["status"] == "forming" and j != last:
                continue
            rows.append({**e, "bars_ago": last - j, "t": float(ind["px_t"][j])})
    rows.sort(key=lambda r: (r["bars_ago"], -r["strength"]))
    cur, sc_n = score_at(ind, last)
    return {"events": rows[:24], "score": round(cur, 3), "active": sc_n,
            "note": "Kalıplar olasılık ipucudur, kesin sinyal değildir; etkisi backtest ile ölçülmelidir."}


def markers(ind: dict, n_bars: int = 80, min_strength: float = 0.55) -> list[dict]:
    n = len(ind["close"])
    out = []
    for j in range(max(WARMUP, n - n_bars), n):
        for e in events_at(ind, j):
            if e["status"] == "confirmed" and e["dir"] != 0 and e["strength"] >= min_strength:
                out.append({"i": j - max(0, n - n_bars), "dir": e["dir"], "name": e["name"]})
                break
    return out
