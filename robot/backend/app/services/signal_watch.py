"""AI nöbetçi (kural tabanlı): açık sinyallerin giriş/stop/hedef seviyelerini canlı fiyatla izler, durum değişince anında bildirir.

Bu bir dil modeli değil, deterministik bir izleyicidir: her tick'te her aktif AL/SAT sinyalinin durumunu hesaplar.
Güvenlik kontrolleri: tick eskiyse (>15 sn), piyasa kapalıysa veya veri simülasyonsa bildirim ÜRETMEZ; aynı durum için tekrar bildirim yok.
"""
from __future__ import annotations

import time

from app.markets.registry import MARKETS, venue_is_open

ZONE_ATR = 0.25  # giriş bölgesi = giriş ± 0.25 ATR
STATE_TEXT = {
    "ENTER": "GİRİŞ BÖLGESİNDE — şimdi girilebilir",
    "WAIT": "Fiyat girişin gerisinde — giriş bölgesine gelmesini bekle",
    "CHASE": "Giriş bölgesi geçildi — kovalama, yeni geri çekilmeyi bekle",
    "TARGET": "HEDEFE ULAŞTI — kâr al",
    "STOP": "STOP SEVİYESİNE ULAŞTI — sinyal geçersiz",
}


def plan_view(plan: dict) -> dict:
    z = ZONE_ATR * (plan.get("atr") or 0)
    e = plan["entry"]
    return {"side": plan["side"], "entry": e, "zone_lo": e - z, "zone_hi": e + z, "stop": plan["stop"], "target": plan["target"],
            "net_rr": plan.get("net_rr"), "gross_rr": plan.get("gross_rr")}


def state_of(plan: dict, px: float) -> str:
    v = plan_view(plan)
    long = v["side"] == "long"
    if (long and px <= v["stop"]) or (not long and px >= v["stop"]):
        return "STOP"
    if (long and px >= v["target"]) or (not long and px <= v["target"]):
        return "TARGET"
    if v["zone_lo"] <= px <= v["zone_hi"]:
        return "ENTER"
    below = px < v["zone_lo"]
    return "WAIT" if (below == long) else "CHASE"


def active_signals(store) -> list[dict]:
    out = []
    for mid, m in MARKETS.items():
        for ins in m.instruments:
            s = store.get("latest", f"{mid}:{ins.symbol}")
            if s and s.get("action") in ("BUY", "SELL") and s.get("plan"):
                out.append(s)
    return out


def live_price(ticks: dict, s: dict, max_age: float = 15.0) -> tuple[float | None, bool]:
    t = ticks.get(f"{s['market']}:{s['symbol']}")
    if t and time.time() - t[2] <= max_age:
        return t[0], True
    return s.get("price"), False


def check(terminal, ticks: dict, changed: dict) -> int:
    """Her tick döngüsünde çağrılır; yalnızca fiyatı değişen ürünlerin sinyallerine bakar."""
    n = 0
    for s in active_signals(terminal.store):
        key = f"{s['market']}:{s['symbol']}"
        if key not in changed or s.get("simulated"):
            continue
        ins = next((i for i in MARKETS[s["market"]].instruments if i.symbol == s["symbol"]), None)
        try:
            if ins and not venue_is_open(ins.venue):
                continue
        except Exception:
            continue
        px, fresh = live_price(ticks, s)
        if not fresh or px is None:
            continue
        st = state_of(s["plan"], px)
        if st not in ("ENTER", "TARGET", "STOP"):
            continue
        side = "AL" if s["plan"]["side"] == "long" else "SAT"
        v = plan_view(s["plan"])
        msg = {"ENTER": f"{s['symbol']} {side}: fiyat giriş bölgesinde ({px:.6g}) — giriş {v['zone_lo']:.6g}–{v['zone_hi']:.6g}, stop {v['stop']:.6g}, hedef {v['target']:.6g}",
               "TARGET": f"{s['symbol']} {side}: HEDEF {v['target']:.6g} görüldü (fiyat {px:.6g}) — kâr alma zamanı",
               "STOP": f"{s['symbol']} {side}: STOP {v['stop']:.6g} görüldü (fiyat {px:.6g}) — sinyal geçersiz"}[st]
        if terminal.add_alert("warn" if st == "STOP" else "signal", "watch", msg, s["market"], s["symbol"], dedup=f"watch:{key}:{s.get('id')}:{st}", ttl=6 * 3600):
            n += 1
    return n
