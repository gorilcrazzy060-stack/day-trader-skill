"""Day Trader modülü (SANAL HESAP). Açılış aralığı (ORB) taraması, giriş zamanlayıcı, stop/hedef planı,
bütçe boyutlandırma, risk kontrolü ve Time Machine (geçmiş seanslardan Monte Carlo + geçmiş tekrar).

Yöntem, github.com/Jakeschincariol/day-trader-skill (MIT, Jake Schincariol) paketindeki trader-scanner / -entry /
-exit / -budget / -risk / -timemachine becerilerinden esinlenmiştir; kod bu uygulamanın veri katmanına göre
yeniden yazılmıştır (mumlar market_feed'den gelir, dosya/ağ erişimi yoktur). EMİR GÖNDERMEZ: trader-broker
karşılığı bilerek yoktur. Yatırım tavsiyesi değildir; geçmiş sonuç gelecek için garanti vermez.
"""
from __future__ import annotations

import math
import random
import statistics
from collections import OrderedDict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.markets.registry import VENUES, get_instrument, get_market
from app.services import market_feed as feed

TF = "15m"
MIN_RISK_PCT = 0.05          # stop, girişten bu yüzdeden daha yakın olamaz (spread'e takılır)
COIN_FLIP, STRONG = 0.05, 0.15
LIMITS = {"max_loss": 50.0, "daily_loss": 150.0, "trades_per_day": 3, "min_rr": 1.0, "max_pos_pct": 50.0}


class DTError(ValueError):
    pass


def dp_for(price: float, equity: bool = False) -> int:
    """Fiyat hanesi. Hisse: kuruş/sent (2). Kripto/döviz: fiyat küçüldükçe daha çok hane (0,08 dolarlık bir coinde
    2 haneye yuvarlamak stopu ve hedefi bozar)."""
    if equity or price >= 100:
        return 2
    return 4 if price >= 1 else 6 if price >= 0.01 else 10


def _r(x: float) -> float:
    return round(x, 4) if abs(x) >= 1 else round(x, 10)


def _floor(x: float, dp: int) -> float:
    return math.floor(x * 10 ** dp + 1e-9) / 10 ** dp


# ------------------------------------------------------------------ mumlar ve seanslar

def _tz(market: str, symbol: str):
    v = VENUES[get_instrument(market, symbol).venue]
    return ZoneInfo(v.tz) if v.kind == "exchange" else timezone.utc


def sessions(market: str, symbol: str, limit: int = 1500):
    """-> (frame, OrderedDict[date -> [bar,...]]); bar = dict(t,o,h,l,c,v), yerel tarihe göre gruplu."""
    try:
        f = feed.get_frame(market, symbol, TF, limit)
    except feed.FeedError as exc:
        raise DTError(f"Gerçek fiyat verisi şu an alınamadı: {exc}") from exc
    tz = _tz(market, symbol)
    days: "OrderedDict" = OrderedDict()
    for i in range(len(f)):
        t = float(f.t[i])
        d = datetime.fromtimestamp(t, timezone.utc).astimezone(tz).date()
        days.setdefault(d, []).append({"t": t, "o": float(f.o[i]), "h": float(f.h[i]), "l": float(f.l[i]),
                                       "c": float(f.c[i]), "v": float(f.v[i])})
    return f, days


def _full(days):
    """Tam seanslar: en sık görülen mum sayısına sahip günler (kısmi günler elenir)."""
    if not days:
        return [], 0
    cnt = [len(b) for b in days.values()]
    typ = max(set(cnt), key=cnt.count)
    return [(d, b) for d, b in days.items() if len(b) == typ], typ


def _clock(t, tz):
    return datetime.fromtimestamp(t, timezone.utc).astimezone(tz).strftime("%H:%M")


# ------------------------------------------------------------------ tarayıcı + giriş zamanlayıcı

def orb_state(bars, n_range: int, tz=timezone.utc) -> dict:
    """Açılış aralığı n_range mum. İlk 'aralığın üstünde KAPANAN' mum = tetik (waiting / triggered / below)."""
    if len(bars) < n_range:
        return {"state": "forming", "msg": "Açılış aralığı daha oluşuyor"}
    rng = bars[:n_range]
    oh, ol = max(b["h"] for b in rng), min(b["l"] for b in rng)
    out = {"or_high": _r(oh), "or_low": _r(ol), "last": _r(bars[-1]["c"]), "bars": len(bars)}
    if len(bars) == n_range:
        out.update(state="waiting", msg="Aralık kapandı; ilk kapanış kırılımını bekliyor")
        return out
    for k in range(n_range, len(bars)):
        b = bars[k]
        if b["c"] > oh:
            out.update(state="triggered", entry=_r(b["c"]), at=_clock(b["t"], tz), bar_index=k,
                       pct_over=round((b["c"] / oh - 1) * 100, 2),
                       msg=f"{_clock(b['t'], tz)} mumu aralığın üstünde kapandı")
            return out
    below = bars[-1]["c"] < ol
    out.update(state="below" if below else "waiting",
               msg="Fiyat aralığın ALTINA indi; long kurulum geçersiz" if below else "Henüz kırılım yok")
    return out


def scan(market: str, or_bars: int = 2, limit: int = 30) -> dict:
    mdef = get_market(market)
    rows, errs = [], 0
    for ins in list(mdef.instruments)[:limit]:
        try:
            f, days = sessions(market, ins.symbol, 700)
            if not days:
                continue
            d = list(days)[-1]
            tz = _tz(market, ins.symbol)
            s = orb_state(days[d], or_bars, tz)
            s.update(symbol=ins.symbol, name=ins.name, day=d.isoformat(), source=f.source, sim=bool(f.is_simulated))
            rows.append(s)
        except Exception:
            errs += 1
    order = {"triggered": 0, "waiting": 1, "forming": 2, "below": 3}
    rows.sort(key=lambda r: (order.get(r["state"], 9), -(r.get("pct_over") or 0)))
    return {"market": market, "or_bars": or_bars, "tf": TF, "rows": rows, "errors": errs,
            "note": "Kural tabanlı tarama; tavsiye değil. Sanal hesap."}


# ------------------------------------------------------------------ çıkış planı, bütçe, risk

def plan(entry: float, stop_rule: str = "or_mid", stop_param: float = 0.0, target_r: float = 1.0,
         or_high: float | None = None, or_low: float | None = None, dp: int = 2) -> dict:
    if entry <= 0:
        raise DTError("Giriş fiyatı 0'dan büyük olmalı")
    if stop_rule == "or_mid":
        if or_high is None or or_low is None or or_high <= or_low:
            raise DTError("or_mid stop için açılış aralığı (or_high > or_low) gerekli")
        raw, label = (or_high + or_low) / 2, "açılış aralığının ortası"
    elif stop_rule == "or_low":
        if or_low is None:
            raise DTError("or_low stop için or_low gerekli")
        raw, label = or_low, "açılış aralığının dibi"
    elif stop_rule == "pct":
        raw, label = entry * (1 - stop_param / 100), f"girişin %{stop_param:g} altı"
    elif stop_rule == "price":
        raw, label = stop_param, "senin fiyatın"
    else:
        raise DTError("Bilinmeyen stop kuralı")
    stop = _floor(raw, dp)
    if stop >= entry:
        raise DTError(f"Stop ({stop}) girişin ({entry}) altında olmalı")
    if stop <= 0:
        raise DTError("Stop 0'ın üstünde olmalı")
    risk = entry - stop
    if risk < entry * MIN_RISK_PCT / 100:
        raise DTError("Stop girişe çok yakın (%0,05'ten az): spread'e takılır, genişlet")
    if target_r <= 0:
        raise DTError("Hedef R sıfırdan büyük olmalı")
    target = round(entry + target_r * risk, dp)
    return {"entry": round(entry, dp), "stop": stop, "stop_label": label, "target": target, "target_r": target_r,
            "risk": _r(risk), "reward_risk": round((target - entry) / risk, 2),
            "or_high": or_high, "or_low": or_low}


def size(account: float, max_loss: float, p: dict, cash: float | None = None, fractional: bool = False) -> dict:
    if account <= 0 or max_loss <= 0:
        raise DTError("Hesap ve en çok kayıp 0'dan büyük olmalı")
    cash = account if cash is None else cash
    if fractional:   # kripto: kesirli adet (6 hane, aşağı yuvarla)
        by_risk, by_cash = math.floor(max_loss / p["risk"] * 1e6) / 1e6, math.floor(cash / p["entry"] * 1e6) / 1e6
    else:
        by_risk, by_cash = int(max_loss // p["risk"]), int(cash // p["entry"])
    qty = max(0, min(by_risk, by_cash))
    return {"qty": qty, "cost": round(qty * p["entry"], 2), "loss_at_stop": round(qty * p["risk"], 2),
            "gain_at_target": round(qty * (p["target"] - p["entry"]), 2),
            "bound_by": "risk" if by_risk <= by_cash else "nakit", "pct_of_account": round(qty * p["entry"] / account * 100, 1)}


def risk_check(p: dict, s: dict, account: float, limits: dict | None = None, today_loss: float = 0.0,
               trades_today: int = 0) -> dict:
    L = {**LIMITS, **(limits or {})}
    fails, passes = [], []

    def chk(ok, good, bad):
        (passes if ok else fails).append(good if ok else bad)
    chk(s["qty"] > 0, "Pozisyon büyüklüğü > 0", "Bütçeye göre 0 adet çıkıyor")
    chk(s["loss_at_stop"] <= L["max_loss"] + 1e-9, f"Stop kaybı ≤ {L['max_loss']:g}", f"Stop kaybı {s['loss_at_stop']} > limit {L['max_loss']:g}")
    chk(today_loss + s["loss_at_stop"] <= L["daily_loss"], "Günlük kayıp sınırı içinde", "Günlük kayıp sınırını aşar")
    chk(trades_today < L["trades_per_day"], "Günlük işlem sayısı uygun", "Günlük işlem sayısı doldu")
    chk(p["reward_risk"] >= L["min_rr"], f"Ödül/risk ≥ {L['min_rr']:g}", f"Ödül/risk {p['reward_risk']} < {L['min_rr']:g}")
    chk(s["pct_of_account"] <= L["max_pos_pct"], f"Pozisyon ≤ hesabın %{L['max_pos_pct']:g}'i", f"Pozisyon hesabın %{s['pct_of_account']}'i (limit %{L['max_pos_pct']:g})")
    return {"verdict": "GEÇTİ" if not fails else "ENGEL", "fails": fails, "passes": passes, "limits": L}


# ------------------------------------------------------------------ Time Machine

def _pool(full):
    n = len(full[0][1]) if full else 0
    pool = [[] for _ in range(n)]
    for _, D in full:
        for i in range(1, n):
            pc = D[i - 1]["c"] or 1.0
            pool[i].append((D[i]["h"] / pc, D[i]["l"] / pc, D[i]["c"] / pc))
    return pool, n


def _pctl(a, q):
    return a[min(len(a) - 1, int(q * len(a)))]


def _simulate(pool, n, entry, stop, target, k, replays, seed, window=1):
    risk = entry - stop
    r_t = (target - entry) / risk
    rng = random.Random(seed)
    outs, closes, paths = [], [], []
    for rep in range(replays):
        p, oc = entry, None
        keep = rep < 2000
        path = [entry]
        for i in range(k + 1, n):
            j = min(n - 1, max(1, i + rng.randint(-window, window)))
            h, l, c = rng.choice(pool[j])
            if oc is None:
                if p * l <= stop:
                    oc = "stop"
                elif p * h >= target:
                    oc = "target"
            p = p * c
            if keep:
                path.append(p)
        if keep:
            paths.append(path)
        outs.append(oc or "close")
        closes.append(p)
    cnt = {x: outs.count(x) for x in ("target", "stop", "close")}
    Rs = [r_t if o == "target" else -1.0 if o == "stop" else (c - entry) / risk for o, c in zip(outs, closes)]
    srt = sorted(closes)
    bands = []
    for j in range(n - k):
        col = sorted(q[j] for q in paths)
        bands.append([_r(_pctl(col, x)) for x in (0.05, 0.25, 0.5, 0.75, 0.95)])
    return {"bands": bands, "band_start": k, "replays": replays, "seed": seed, "bars_left": n - 1 - k,
            "p_target": round(cnt["target"] / replays, 4), "p_stop": round(cnt["stop"] / replays, 4),
            "p_neither": round(cnt["close"] / replays, 4), "avg_R": round(statistics.mean(Rs), 3),
            "median_close": round(_pctl(srt, 0.5), dp_for(entry)), "p5_close": round(_pctl(srt, 0.05), dp_for(entry)),
            "p95_close": round(_pctl(srt, 0.95), dp_for(entry)), "r_at_target": round(r_t, 3)}


def _verdict(mc):
    pt, ps = mc["p_target"], mc["p_stop"]
    if pt + ps <= 0:
        return "Hedefe de stopa da ulaşan senaryo yok: günün kapanışı belirler."
    share, even = pt / (pt + ps), 1 / (1 + mc["r_at_target"])
    d = share - even
    head = ("Yazı-tura'ya yakın" if abs(d) < COIN_FLIP else
            ("Hedefe doğru eğilimli" if d > 0 else "Stopa doğru eğilimli") if abs(d) < STRONG else
            ("Hedefe belirgin eğilimli" if d > 0 else "Stopa belirgin eğilimli"))
    return f"{head}: önce hedef %{100 * pt:.1f}, önce stop %{100 * ps:.1f}."


def _history(full, n_range, stop_rule, target_r):
    trades = []
    for d, D in full:
        n = len(D)
        oh, ol = max(b["h"] for b in D[:n_range]), min(b["l"] for b in D[:n_range])
        kk = next((i for i in range(n_range, n) if D[i]["c"] > oh), None)
        if kk is None:
            continue
        e = D[kk]["c"]
        s = _floor((oh + ol) / 2 if stop_rule == "or_mid" else ol, dp_for(e))
        risk = e - s
        if risk <= 0:
            continue
        t = e + target_r * risk
        oc = None
        for b in D[kk + 1:]:
            if b["l"] <= s:
                oc = "stop"
                break
            if b["h"] >= t:
                oc = "target"
                break
        R = target_r if oc == "target" else -1.0 if oc == "stop" else (D[-1]["c"] - e) / risk
        trades.append({"date": d.isoformat(), "entry": round(e, dp_for(e)), "outcome": oc or "close", "R": round(R, 2)})
    return {"sessions": len(full), "triggered": len(trades),
            "target": sum(t["outcome"] == "target" for t in trades), "stop": sum(t["outcome"] == "stop" for t in trades),
            "close": sum(t["outcome"] == "close" for t in trades),
            "avg_R": round(statistics.mean(t["R"] for t in trades), 3) if trades else None, "trades": trades[-12:]}


def time_machine(market: str, symbol: str, p: dict, or_bars: int = 2, entry_bar: int | None = None,
                 replays: int = 10000, seed: int = 19, stop_rule: str = "or_mid") -> dict:
    f, days = sessions(market, symbol, 1500)
    full, n = _full(days)
    past = [(d, b) for d, b in full][:-1] if len(full) > 3 else full
    if len(past) < 5:
        raise DTError("Time Machine için en az 5 tam geçmiş seans gerekli (veri yetersiz)")
    pool, n = _pool(past)
    k = entry_bar if entry_bar is not None else or_bars
    k = max(1, min(n - 2, k))
    mc = _simulate(pool, n, p["entry"], p["stop"], p["target"], k, max(1000, min(replays, 20000)), seed)
    hist = _history(past, or_bars, stop_rule, p["target_r"])
    notes = []
    if mc["p_neither"] > 0.40:
        notes.append(f"Senaryoların %{100 * mc['p_neither']:.0f}'i ne hedefe ne stopa değdi; kapanış fiyatı belirler.")
    return {"market": market, "symbol": symbol, "source": f.source, "sim": bool(f.is_simulated), "tf": TF,
            "past_sessions": len(past), "mc": mc, "history": hist, "verdict": _verdict(mc), "notes": notes,
            "warn": ("Veri SİMÜLASYON: sonuçlar yalnızca mekanik denemedir." if f.is_simulated else ""),
            "disclaimer": "Geçmiş mumlardan türetilen olasılıktır; gelecek için garanti değildir. Yatırım tavsiyesi değildir."}


# ------------------------------------------------------------------ tek çağrıda uçtan uca

def full_run(market: str, symbol: str, account: float = 5000.0, max_loss: float = 50.0, or_bars: int = 2,
             stop_rule: str = "or_mid", target_r: float = 1.0, replays: int = 10000, limits: dict | None = None) -> dict:
    f, days = sessions(market, symbol, 700)
    if not days:
        raise DTError("Bu sembol için mum verisi yok")
    d = list(days)[-1]
    tz = _tz(market, symbol)
    st = orb_state(days[d], or_bars, tz)
    out = {"market": market, "symbol": symbol, "day": d.isoformat(), "state": st, "source": f.source, "sim": bool(f.is_simulated),
           "or_bars": or_bars, "bars": [{"t": _clock(b["t"], tz), "o": _r(b["o"]), "h": _r(b["h"]), "l": _r(b["l"]), "c": _r(b["c"])} for b in days[d]]}
    if st["state"] != "triggered":
        out["next"] = "Tetik yok: giriş planı kırılım gelince hesaplanır."
        return out
    p = plan(st["entry"], stop_rule, 0.0, target_r, st["or_high"], st["or_low"],
             dp_for(st["entry"], get_market(market).asset_class == "equity"))
    s = size(account, max_loss, p, fractional=get_market(market).asset_class in ("crypto", "fx"))
    out.update(plan=p, size=s, risk=risk_check(p, s, account, {**(limits or {}), "max_loss": max_loss}))
    try:
        out["time_machine"] = time_machine(market, symbol, p, or_bars, st["bar_index"], replays, 19, stop_rule)
    except DTError as e:
        out["time_machine"] = {"error": str(e)}
    out["levels"] = {"stop": p["stop"], "target": p["target"], "flat_by": "kapanıştan 5 dk önce"}
    return out
