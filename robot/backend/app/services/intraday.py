"""Gün içi zamanlama: seans penceresi, açılış aralığı (ilk 30 dk) kırılımı ve VWAP. Bir ZAMANLAMA bağlamıdır, tek başına al/sat sinyali değildir.
Yatırım tavsiyesi değildir; kural tabanlıdır, geleceği garanti etmez."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

from app.markets.registry import VENUES, get_instrument, get_market, venue_is_open
from app.services import market_feed as feed

OR_MIN = 30


def _session_start(venue, last_ts: float) -> float:
    last = datetime.fromtimestamp(last_ts, timezone.utc)
    if venue.kind != "exchange":
        return datetime(last.year, last.month, last.day, tzinfo=timezone.utc).timestamp()
    loc = last.astimezone(ZoneInfo(venue.tz))
    oh, om = venue.sessions[0][0], venue.sessions[0][1]
    return loc.replace(hour=oh, minute=om, second=0, microsecond=0).timestamp()


def _window(venue, now: datetime) -> dict:
    """Seans penceresi etiketi (yerel saat / UTC saatine göre)."""
    if venue.kind == "exchange":
        loc = now.astimezone(ZoneInfo(venue.tz))
        if not venue_is_open(venue.id, now):
            return {"state": "closed", "label": "Seans kapalı", "advice": "Seans dışı: fiyatlar eski, yeni gün içi işlem planlamayın.", "ok": False}
        mins = loc.hour * 60 + loc.minute
        oh, om, ch, cm = next(s for s in venue.sessions if s[0] * 60 + s[1] <= mins < s[2] * 60 + s[3])
        since, left = mins - (oh * 60 + om), (ch * 60 + cm) - mins
        if since < 30:
            return {"state": "open_wave", "label": f"Açılış dalgası (ilk 30 dk, {since}. dk)", "advice": "Spread ve oynaklık yüksek, açılış aralığı oluşuyor. Acele etmeyin; aralık kapanınca kırılımı bekleyin.", "ok": False}
        if left <= 30:
            return {"state": "close", "label": f"Kapanışa {left} dk", "advice": "Yeni gün içi işlem açmayın; açık pozisyonları gözden geçirin.", "ok": False}
        if since < 120:
            return {"state": "prime", "label": f"Ana pencere ({since}. dk)", "advice": "Açılış aralığı kırılımları ve hacimli hareketler için en uygun pencere.", "ok": True}
        if since < 270:
            return {"state": "lunch", "label": "Öğle sakinliği", "advice": "Hacim düşer; kırılımların sahte çıkma olasılığı artar. Daha seçici olun.", "ok": False}
        return {"state": "late", "label": f"Öğleden sonra ({left} dk kaldı)", "advice": "Hacim yeniden artabilir; kapanışa yaklaştıkça risk azaltın.", "ok": True}
    h = now.hour
    if venue.kind == "fx" and not venue_is_open(venue.id, now):
        return {"state": "closed", "label": "Piyasa kapalı (hafta sonu)", "advice": "Forex hafta sonu kapalı.", "ok": False}
    if 13 <= h < 17:
        return {"state": "prime", "label": "Londra–New York örtüşmesi (13-17 UTC)", "advice": "Günün en likit penceresi; kırılımlar daha güvenilir.", "ok": True}
    if 7 <= h < 13:
        return {"state": "london", "label": "Londra seansı (07-13 UTC)", "advice": "Likit; trend başlangıçları sık görülür.", "ok": True}
    if 17 <= h < 21:
        return {"state": "ny", "label": "New York seansı (17-21 UTC)", "advice": "Haber akışı güçlü; oynaklık yüksek olabilir.", "ok": True}
    return {"state": "asia", "label": "Asya / gece saatleri (21-07 UTC)", "advice": "Genelde düşük hacim ve dar aralık; kırılımlar zayıf kalabilir.", "ok": False}


def timing(market: str, symbol: str, tf: str = "15m") -> dict:
    ins = get_instrument(market, symbol)
    mdef = get_market(market)
    venue = VENUES[ins.venue]
    f = feed.get_frame(market, symbol, tf, 600)
    t, o, h, l, c, v = (np.asarray(x, float) for x in (f.t, f.o, f.h, f.l, f.c, f.v))
    start = _session_start(venue, float(t[-1]))
    idx = np.where(t >= start)[0]
    if len(idx) < 3:
        raise ValueError("Bugünkü seans için yeterli mum yok")
    sl = slice(idx[0], None)
    st, so, sh, sl_, sc, sv = t[sl], o[sl], h[sl], l[sl], c[sl], v[sl]
    step = int(np.median(np.diff(t))) if len(t) > 2 else 900
    nor = max(1, OR_MIN * 60 // step)
    or_hi, or_lo = float(np.max(sh[:nor])), float(np.min(sl_[:nor]))
    or_done = len(sc) > nor
    tp = (sh + sl_ + sc) / 3
    has_vol = bool(np.nansum(sv) > 0)
    w = sv if has_vol else np.ones_like(tp)
    cw = np.cumsum(w)
    vwap = np.cumsum(tp * w) / cw
    sd = np.sqrt(np.maximum(np.cumsum(w * (tp - vwap) ** 2) / cw, 0))
    px = float(sc[-1])
    if not or_done:
        orst, orm = "forming", "Açılış aralığı oluşuyor"
    elif px > or_hi:
        orst, orm = "up", f"Aralığın ÜSTÜNDE kırıldı (+%{(px / or_hi - 1) * 100:.2f})"
    elif px < or_lo:
        orst, orm = "down", f"Aralığın ALTINDA kırıldı (%{(px / or_lo - 1) * 100:.2f})"
    else:
        orst, orm = "inside", "Aralığın içinde (kırılım yok)"
    side = "above" if px > vwap[-1] else "below"
    win = _window(venue, datetime.fromtimestamp(float(t[-1]), timezone.utc) if not venue_is_open(venue.id) else datetime.now(timezone.utc))
    bias, why = "NÖTR", []
    if orst == "up" and side == "above":
        bias = "AL eğilimi"
        why.append("Fiyat açılış aralığının üstünde ve VWAP üzerinde.")
    elif orst == "down" and side == "below":
        bias = "SAT eğilimi" if mdef.shortable else "KAÇIN (düşüş eğilimi)"
        why.append("Fiyat açılış aralığının altında ve VWAP altında.")
    elif orst == "inside":
        why.append("Aralık içinde kalındığı sürece yön net değil.")
    else:
        why.append("Aralık kırılımı ile VWAP tarafı çelişiyor; onay bekleyin.")
    if not has_vol:
        why.append("Hacim verisi yok: VWAP yerine eşit ağırlıklı ortalama (TWAP) kullanıldı.")
    if not win["ok"] and bias != "NÖTR":
        why.append("Zaman penceresi uygun değil: " + win["advice"])
    verdict = "UYGUN" if (win["ok"] and bias.startswith(("AL", "SAT"))) else "BEKLE" if win["state"] != "closed" else "KAPALI"
    n = len(sc)
    ser = lambda a: [round(float(x), 6) for x in a]  # noqa: E731
    return {"market": market, "symbol": symbol, "name": ins.name, "tf": tf, "venue": venue.id, "price": px, "window": win, "verdict": verdict, "bias": bias, "reasons": why,
            "opening_range": {"high": or_hi, "low": or_lo, "state": orst, "label": orm, "minutes": OR_MIN},
            "vwap": {"value": float(vwap[-1]), "upper": float(vwap[-1] + sd[-1]), "lower": float(vwap[-1] - sd[-1]), "side": side, "volume_based": has_vol, "dist_pct": round((px / vwap[-1] - 1) * 100, 2)},
            "bars": {"t": [float(x) for x in st], "o": ser(so), "h": ser(sh), "l": ser(sl_), "c": ser(sc), "vwap": ser(vwap), "up": ser(vwap + sd), "dn": ser(vwap - sd), "n": n},
            "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed),
            "note": "Zamanlama bağlamıdır, tek başına sinyal değildir. Ana analiz kararıyla birlikte değerlendirin. Yatırım tavsiyesi değildir."}
