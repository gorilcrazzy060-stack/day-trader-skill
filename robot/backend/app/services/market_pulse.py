"""Telegram'a anlık piyasa bilgisi: saatte bir canlı fiyat listesi, sert harekette hemen haber.

Yalnız açık piyasaların taze ve gerçek fiyatı yazılır; veri yoksa mesaj da yoktur.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.trade_messages import SIGN, n as num, pct, price

# (ad, piyasa, sembol, son bir saatte kaç % oynarsa haber verilir, para birimi)
WATCH = (
    ("Bitcoin", "crypto", "BTC/USDT", 1.5, "$"), ("Ethereum", "crypto", "ETH/USDT", 2.0, "$"), ("Solana", "crypto", "SOL/USDT", 2.5, "$"),
    ("Altın", "commodities", "GC=F", .7, "$"), ("Petrol", "commodities", "CL=F", 1.5, "$"),
    ("Dolar/TL", "forex", "USDTRY", .4, "TL"), ("Euro/Dolar", "forex", "EURUSD", .4, ""),
    ("BIST 100", "indices", "XU100", 1.0, ""), ("GARAN", "bist", "GARAN", 2.0, "TL"), ("AKBNK", "bist", "AKBNK", 2.0, "TL"),
    ("S&P 500", "indices", "^GSPC", .6, ""), ("Nasdaq", "indices", "^IXIC", .8, ""),
    ("NVDA", "us_equities", "NVDA", 2.0, "$"), ("TSLA", "us_equities", "TSLA", 2.5, "$"),
)
SPAN = 3600             # hareket bu süre içinde ölçülür
FRESH = 180             # bundan eski fiyat canlı sayılmaz
STEP = 30
QUIET_HOURS = range(0, 8)       # gece listesi sessiz gelir
SIDE = {"LONG": "BUY", "SHORT": "SELL"}


def _px(name: str, v: float, cur: str) -> str:
    s = num(v, 4) if name == "Euro/Dolar" else price(v)
    return f"{s} {cur}".rstrip()


def _goril(name: str, now: float) -> str:
    """Goril'in grafikte gördüğü yön; iki saatten eskiyse ya da yön yoksa yazılmaz."""
    from app.services import econ_alert
    at, side = econ_alert._yon.get(name, (0, ""))
    return SIDE.get(side, "") if now - at < 2 * 3600 else ""


class Pulse:
    def __init__(self) -> None:
        self.hist: dict[str, deque] = {}
        self._at = 0.0

    def live(self, ticks: dict, now: float) -> list[tuple]:
        out = []
        for name, m, sym, lim, cur in WATCH:
            t = ticks.get(f"{m}:{sym}")
            if t and t[0] and now - (t[2] or 0) <= FRESH:
                out.append((name, float(t[0]), t[1], lim, cur))
        return out

    def moves(self, ticks: dict, now: float) -> list[tuple]:
        """Son bir saatin en düşük ya da en yüksek fiyatından eşiği aşan hareketler. Haber verilen varlık baştan ölçülür."""
        got = []
        for name, px, _, lim, cur in self.live(ticks, now):
            h = self.hist.setdefault(name, deque())
            while h and now - h[0][0] > SPAN:
                h.popleft()
            ref = max(h, key=lambda x: abs(px / x[1] - 1), default=None)
            h.append((now, px))
            if ref and abs(ch := (px / ref[1] - 1) * 100) >= lim:
                got.append((name, px, ch, max(1, round((now - ref[0]) / 60)), cur))
                h.clear()
                h.append((now, px))
        return got

    def tick(self, ticks: dict, now: float, last_slot: str | None, tz: str) -> tuple[list[tuple[str, bool]], str | None]:
        """[(mesaj, sessiz mi)], yeni saat dilimi."""
        if now - self._at < STEP:
            return [], None
        self._at = now
        out = [(move_text(mv, now), False)] if (mv := self.moves(ticks, now)) else []
        d = datetime.fromtimestamp(now, ZoneInfo(tz))
        slot = f"{d:%Y-%m-%d}/{d.hour}"
        if slot != last_slot and (rows := self.live(ticks, now)):
            return [*out, (list_text(rows, d, now), d.hour in QUIET_HOURS)], slot
        return out, None


def move_text(mv: list[tuple], now: float) -> str:
    out = []
    for name, px, ch, mins, cur in mv:
        g = _goril(name, now)
        out += [f"{'🚀' if ch > 0 else '🔻'} {name} sert {'yükseliyor' if ch > 0 else 'düşüyor'}: {mins} dakikada {pct(ch)}",
                f"Fiyat: {_px(name, px, cur)}" + (f"\nGoril grafikte {g} yönü görüyor" if g else ""), ""]
    return "\n".join([*out, SIGN])


def list_text(rows: list[tuple], d: datetime, now: float) -> str:
    out = [f"📊 Piyasalar şu an, {d:%H:%M}", ""]
    for name, px, ch, _, cur in rows:
        g = _goril(name, now)
        icon = "⚪" if ch is None or abs(ch) < .005 else "🟢" if ch > 0 else "🔴"
        out.append(f"{icon} {name}: {_px(name, px, cur)}" + (f" ({pct(ch)})" if ch is not None else "") + (f", Goril: {g}" if g else ""))
    closed = len(rows) < 4
    return "\n".join([*out, "", "Yüzde, günlük değişimdir." + (" Öbür piyasalar şu an kapalı." if closed and all(r[0] in ("Bitcoin", "Ethereum", "Solana") for r in rows) else ""), "", SIGN])
