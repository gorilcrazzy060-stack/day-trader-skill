"""Günlük piyasa raporu (kural tabanlı, dil modeli değil): mevcut analizlerin özetini ekrana ve telefona hazırlar."""
from __future__ import annotations

from datetime import datetime, timezone

from app.ai import opportunity_scanner, prediction_tracker
from app.markets.registry import MARKETS, market_status


def build(terminal, ticks: dict | None = None, news: list | None = None) -> dict:
    ov = terminal.overview()
    opp = opportunity_scanner.scan(terminal.store, ticks, 5)
    acc = ov["account"]
    st = prediction_tracker.stats(terminal.store)
    mk = [{"name": m["name"], "open": m["open"], "buy": m["buy"], "sell": m["sell"], "analyzed": m["analyzed"]} for m in ov["markets"]]
    macro = ov.get("macro") or {}
    return {"ts": datetime.now(timezone.utc).timestamp(), "macro": macro.get("regime_label") or macro.get("regime"), "markets": mk, "opportunities": opp,
            "account": {"equity": acc["equity"], "day_pnl": acc["day_pnl"], "open_count": acc["open_count"], "drawdown_pct": acc["drawdown_pct"]},
            "predictions": {"closed": st["closed"], "win_rate": st["win_rate"], "avg_r": st["avg_r"]},
            "news": [{"source": n["source"], "title": n["title"], "link": n["link"]} for n in (news or [])[:6]],
            "data_mode": ov["data_mode"], "kill_switch": ov["kill_switch"].get("active") if isinstance(ov["kill_switch"], dict) else None}


def to_text(r: dict) -> str:
    lines = [f"📊 Günlük Rapor · {datetime.fromtimestamp(r['ts']).strftime('%d.%m.%Y %H:%M')}"]
    if r.get("macro"):
        lines.append(f"Makro rejim: {r['macro']}")
    lines.append("Açık piyasalar: " + (", ".join(m["name"] for m in r["markets"] if m["open"]) or "yok"))
    if r["opportunities"]:
        lines.append("\nEn iyi fırsatlar:")
        for o in r["opportunities"][:5]:
            p = o.get("plan") or {}
            side = "AL" if (p.get("side") == "long" or o["bias"] == "BUY") else "SAT"
            lv = f" giriş {p['entry']:.6g} stop {p['stop']:.6g} hedef {p['target']:.6g}" if p else ""
            lines.append(f"• {o['symbol']} {side} · puan {o['score']:.0f}{lv}")
    else:
        lines.append("\nŞu an kurallardan geçen fırsat yok (normal: robot çoğu zaman bekler).")
    a = r["account"]
    lines.append(f"\nPaper hesap: özsermaye {a['equity']:.0f}, bugün {a['day_pnl']:+.0f}, açık pozisyon {a['open_count']}")
    if r["predictions"]["closed"]:
        pr = r["predictions"]
        lines.append(f"Tahmin karnesi: {pr['closed']} sonuçlanmış, isabet %{(pr['win_rate'] or 0) * 100:.0f}, ort. {pr['avg_r']:+.2f}R")
    if r["news"]:
        lines.append("\nHaberler:")
        lines += [f"• {n['source']}: {n['title']}" for n in r["news"][:4]]
    if r["data_mode"] == "simulated":
        lines.append("\n⚠ Veri SİMÜLASYON; yatırım kararı için kullanma.")
    lines.append("Yatırım tavsiyesi değildir.")
    return "\n".join(lines)
