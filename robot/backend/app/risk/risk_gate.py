"""RISK GATE — the last checkpoint before ANY order (rules 1-7). Pure function: every check is returned with its reason."""
from __future__ import annotations

from app.core import runtime


def evaluate(*, bias: str, confidence: float, plan: dict | None, sizing: dict | None, audit: dict, data: dict,
             manip: dict, liq: dict, account: dict | None, kill: dict | None, shortable: bool,
             market: str, symbol: str, notional: float) -> dict:
    cfg = runtime.CFG
    checks: list[dict] = []

    def add(cid, label, ok, detail, blocking=True):
        checks.append({"id": cid, "label": label, "ok": bool(ok), "detail": detail, "blocking": blocking})

    add("directional", "Net yön var", bias in ("BUY", "SELL"), "Karar yönü: " + bias)
    add("data_fresh", "Veri güncel (Kural 1)", data.get("fresh", False), data.get("freshness_note", ""))
    add("data_enough", "Yeterli geçmiş (≥200 mum)", data.get("bars", 0) >= 200, f"{data.get('bars', 0)} mum")
    add("market_open", "Piyasa açık / seans içi", data.get("market_open", False),
        "Seans açık" if data.get("market_open") else "Piyasa kapalı — yeni işlem açılmaz")
    add("audit", "Bağımsız Denetçi engeli yok", audit["verdict"] != "block",
        "Denetçi: " + audit["verdict"] + ("" if audit["verdict"] != "block" else " — " + "; ".join(f["text"] for f in audit["findings"] if f["level"] == "block")[:300]))
    add("manipulation", "Manipülasyon alarmı yok", not manip.get("alarm"), "Alarm yok" if not manip.get("alarm") else "YÜKSEK alarm")
    add("liquidity", "Yeterli likidite (Kural 4)", liq.get("ok", False) and (sizing is None or sizing["notional"] <= liq["max_notional"] * 1.0001),
        liq.get("note", ""))
    add("confidence", f"Güven ≥ %{cfg.min_confidence * 100:.0f}", confidence >= cfg.min_confidence, f"Güven %{confidence * 100:.0f}")
    if plan:
        add("net_rr", f"Maliyet sonrası ödül/risk ≥ {cfg.min_net_reward_risk} (Kural 5)", plan["net_rr"] >= cfg.min_net_reward_risk,
            f"Brüt {plan['gross_rr']:.2f} → net {plan['net_rr']:.2f}; gidiş-dönüş maliyet {plan['costs']['round_trip_bps']:.1f} bp")
        add("stop", "Stop-loss tanımlı (Kural 6)", plan["stop"] > 0, f"Stop {plan['stop']:.5g}")
    else:
        add("net_rr", "Maliyet sonrası ödül/risk", False, "İşlem planı yok")
    add("sizing", "Pozisyon büyüklüğü hesaplanabildi", bool(sizing and sizing["qty"] > 0),
        f"Miktar {sizing['qty']:.6g}, risk %{sizing.get('risk_pct_of_equity', 0):.2f}, sınırlayıcı: {sizing['binding']}" if sizing else "Hesaplanamadı")
    if bias == "SELL":
        add("shortable", "Açığa satış mümkün", shortable, "Bu piyasada açığa satış yok: SAT sinyali yalnızca mevcut pozisyonu kapatır", blocking=False)
    if account is not None:
        eq = account["equity"]
        add("kill_switch", "Kill Switch kapalı (Kural 7)", not (kill or {}).get("active"),
            "Aktif değil" if not (kill or {}).get("active") else f"AKTİF: {(kill or {}).get('reason', '')}")
        add("daily_loss", f"Günlük zarar limiti (%{cfg.max_daily_loss_pct})", account["day_pnl_pct"] > -cfg.max_daily_loss_pct,
            f"Bugün %{account['day_pnl_pct']:+.2f}")
        add("drawdown", f"Toplam düşüş limiti (%{cfg.max_drawdown_pct})", account["drawdown_pct"] < cfg.max_drawdown_pct,
            f"Zirveden düşüş %{account['drawdown_pct']:.2f}")
        add("max_positions", f"Açık pozisyon ≤ {cfg.max_open_positions}", account["open_count"] < cfg.max_open_positions,
            f"{account['open_count']} açık pozisyon")
        mkt_exp = account["exposure_by_market"].get(market, 0.0)
        add("exposure", f"Piyasa yoğunlaşması ≤ %{cfg.max_market_exposure_pct}",
            (mkt_exp + notional) / eq * 100 <= cfg.max_market_exposure_pct if eq > 0 else False,
            f"{market} maruziyeti %{mkt_exp / eq * 100:.1f} → %{(mkt_exp + notional) / eq * 100:.1f}" if eq > 0 else "Özsermaye yok")
        dup = any(p["symbol"] == symbol and p["market"] == market for p in account["open_positions"])
        add("duplicate", "Aynı varlıkta açık pozisyon yok", not dup, "Mevcut pozisyon var" if dup else "Yok")
    add("mode", "Mod: yalnızca simülasyon / paper trading (Kural 10)", True, "Gerçek emir kodu bulunmuyor", blocking=False)
    blockers = [c for c in checks if c["blocking"] and not c["ok"]]
    return {"passed": not blockers, "checks": checks, "blockers": [c["label"] + ": " + c["detail"] for c in blockers]}
