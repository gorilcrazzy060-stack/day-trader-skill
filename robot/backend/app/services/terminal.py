"""Terminal orchestrator: runs ALL engines for an instrument and produces one auditable decision report."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

import numpy as np

from app.analysis import analyst_engine, data_quality, fundamental_analysis, indicators as I, market_regime
from app.analysis import technical_analysis as ta
from app.services import events
from app.core import runtime
from app.core.types import EngineSignal, clean
from app.ai import multi_agent, prediction_tracker, smart_money
from app.decision import decision_engine, devil_advocate, independent_auditor, scenario_engine, trade_plan
from app.execution import paper_trading
from app.analysis import price_action as PA
from app.intelligence import cross_market, liquidity_intelligence, macro_intelligence, manipulation_detection
from app.intelligence import news_engine, order_flow, sentiment_intelligence
from app.markets.registry import MACRO_REFS, MARKETS, get_instrument, get_market, market_status, venue_is_open
from app.risk import kill_switch, position_sizing, risk_engine, risk_gate
from app.services import market_feed as feed
from app.storage.docstore import DocStore, get_store
from app.storage.sources import BaseSources

ACTION_LABEL = {"BUY": "AL", "SELL": "SAT", "HOLD": "BEKLE", "NO_TRADE": "İŞLEM YOK", "EXIT": "ÇIKIŞ"}
ENGINE_ORDER = ["news", "chart", "fundamental", "macro", "flow", "sentiment", "analyst", "risk"]


class Terminal:
    def __init__(self, store: DocStore | None = None, sources: BaseSources | None = None) -> None:
        self.store = store or get_store()
        self.sources = sources or BaseSources(self.store)
        self._macro: tuple[float, dict, dict] | None = None
        self._mlock = threading.Lock()

    # ------------------------------------------------------------------ helpers
    def price_of(self, market: str, symbol: str) -> float | None:
        try:
            f = feed.get_frame(market, symbol, get_market(market).default_tf, 5)
            return float(f.c[-1])
        except Exception:
            return None

    def account_view(self) -> dict:
        return paper_trading.view(self.store, self.price_of)

    def macro(self) -> tuple[dict, dict]:
        with self._mlock:
            if self._macro and time.time() - self._macro[0] < 300:
                return self._macro[1], self._macro[2]
        refs, missing = {}, {}
        for k, ref in MACRO_REFS.items():
            try:
                refs[k] = feed.macro_frame(k, "1d", 300)
            except Exception as exc:
                missing[k] = {"label": ref[2], "error": str(exc)[:160]}
        try:
            snap = macro_intelligence.snapshot(refs)
        except Exception as exc:   # kısmi/boş veri: sistem hatası yerine açıklayıcı boş görünüm
            snap = {"regime": "unknown", "regime_label": "Veri bekleniyor", "risk": 0, "factors": {}, "notes": [f"Makro hesaplanamadı: {str(exc)[:120]}"]}
        snap["missing"] = missing
        snap["sources_ok"] = len(refs)
        snap["sources_total"] = len(MACRO_REFS)
        snap["data_source"] = "simulated" if any(f.is_simulated for f in refs.values()) else "live" if refs else "none"
        with self._mlock:
            self._macro = (time.time() - (240 if missing else 0), snap, refs)   # eksik varsa 60 sn sonra yeniden dene
        return snap, refs

    # ------------------------------------------------------------------ main
    def analyze(self, market: str, symbol: str, timeframe: str | None = None, persist: bool = True) -> dict:
        cfg = runtime.CFG
        mdef = get_market(market)
        ins = get_instrument(market, symbol)
        tf = timeframe or mdef.default_tf
        now = datetime.now(timezone.utc)
        base = {"market": market, "symbol": symbol, "name": ins.name, "timeframe": tf, "venue": ins.venue,
                "created_ts": now.timestamp(), "currency": mdef.currency, "asset_class": mdef.asset_class}
        try:
            f = feed.get_frame(market, symbol, tf, 600)
        except Exception as exc:
            rep = {**base, "ok": False, "action": "NO_TRADE", "action_label": ACTION_LABEL["NO_TRADE"], "bias": "HOLD",
                   "error": f"Veri alınamadı: {exc}", "blockers": [f"Veri alınamadı (Kural 1): {exc}"], "engines": [], "confidence": 0.0,
                   "data": {"source": "none", "fresh": False}}
            return self._persist(rep) if persist else rep
        daily = None
        if tf != "1d":
            try:
                daily = feed.get_frame(market, symbol, "1d", 400)
            except Exception:
                daily = None
        price = float(f.c[-1])
        fr = data_quality.freshness(f, ins.venue, now)
        integ = data_quality.integrity(f, continuous=(mdef.asset_class == "crypto"))
        ind = I.compute_all(f)
        atr = float(ind["atr"][-1]) if ind["atr"][-1] == ind["atr"][-1] else 0.0
        regime = market_regime.detect(f, ind)
        liq = liquidity_intelligence.assess(f, mdef.asset_class)
        manip = manipulation_detection.detect(f, ind)
        levels = ta.levels_summary(f, ind)
        snap, refs = self.macro()
        daily_for_corr = f if tf == "1d" else daily
        cross = cross_market.correlations(daily_for_corr, refs)

        aliases = list(ins.aliases) + [symbol]
        articles = self.sources.news_articles(aliases, now.timestamp() - 72 * 3600)
        fund = self.sources.fundamentals(symbol)
        forecasts = self.sources.analyst_forecasts(symbol)
        news_sig = news_engine.analyze(articles, f, atr, now.timestamp())
        chart_sig = ta.analyze_chart(f, ind, daily, regime["label"])
        flow_sig = order_flow.analyze(f, ind)
        sent_sig = sentiment_intelligence.analyze(f, ind, regime["vol_percentile"], news_sig)
        fund_sig = fundamental_analysis.analyze(mdef.asset_class, fund, now.timestamp())
        macro_sig = macro_intelligence.analyze(market, symbol, mdef.asset_class, snap)
        analyst_sig = analyst_engine.analyze(forecasts, self.sources.analyst_stats(), price, now.timestamp())
        account = self.account_view()
        risk_sig = risk_engine.analyze(regime, liq, manip, regime["vol_percentile"], atr / price if price else 0, account)
        by_name = {s.engine: s for s in (news_sig, chart_sig, fund_sig, macro_sig, flow_sig, sent_sig, analyst_sig, risk_sig)}
        signals: list[EngineSignal] = [by_name[k] for k in ENGINE_ORDER]
        demo_in = []
        if any(a.get("demo") for a in articles):
            demo_in.append(news_sig.label)
        if fund and fund.get("demo"):
            demo_in.append(fund_sig.label)
        if any(x.get("demo") for x in forecasts):
            demo_in.append(analyst_sig.label)

        fusion = decision_engine.fuse(signals, regime["id"])
        bias = fusion["bias"]
        cost_p = {"commission_bps": mdef.commission_bps, "base_slippage_bps": mdef.base_slippage_bps}
        fractional = mdef.asset_class in ("crypto", "fx")
        plan = sizing = None
        if bias in ("BUY", "SELL"):
            plan = trade_plan.build(bias, price, atr, regime["id"], levels["sr"], cost_p, liq["spread_bps"], 0.0)
            if plan:
                sizing = position_sizing.size(account["equity"], cfg.risk_per_trade_pct, plan["entry"], plan["stop"],
                                              cfg.max_position_pct, liq["max_notional"], fractional)
                if liq.get("adv_bar"):
                    part = sizing["notional"] / liq["adv_bar"]
                    plan = trade_plan.build(bias, price, atr, regime["id"], levels["sr"], cost_p, liq["spread_bps"], part)
                    sizing["participation"] = part
        flow_vz = flow_sig.metrics.get("vol_z") if not flow_sig.abstain else None
        devil = devil_advocate.build(bias, fusion["raw"], signals, regime, ta.indicator_snapshot(ind), levels, plan, flow_vz,
                                     snap.get("regime", "neutral"), news_sig, price, atr, chart_sig.metrics.get("mtf", 0.0) if not chart_sig.abstain else 0.0)
        data = {"source": f.source, "is_simulated": f.is_simulated, "delayed": f.delayed, "bars": len(f), "fresh": fr["fresh"],
                "market_open": fr["market_open"], "freshness_note": fr["note"], "age_seconds": fr["age_seconds"],
                "last_candle_ts": float(f.t[-1]), "note": f.note, "has_volume": f.has_volume}
        audit = independent_auditor.audit(signals, fusion, data, integ, manip, cross, demo_in)
        conf = fusion["confidence"] * (1 - 0.5 * devil["counter_score"])
        conf = float(min(conf, audit["confidence_cap"]))
        scen = scenario_engine.analyze(f.c, ind["ret"], tf, fusion["raw"], conf, plan, symbol, float(f.t[-1]))
        kill = kill_switch.status(self.store)
        existing = next((p for p in account["open_positions"] if p["symbol"] == symbol and p["market"] == market), None)
        gate = risk_gate.evaluate(bias=bias, confidence=conf, plan=plan, sizing=sizing, audit=audit, data=data, manip=manip, liq=liq,
                                  account=account, kill=kill, shortable=mdef.shortable, market=market, symbol=symbol,
                                  notional=sizing["notional"] if sizing else 0.0)
        if existing and ((existing["side"] == "long" and bias == "SELL") or (existing["side"] == "short" and bias == "BUY")) and conf >= 0.4 and data["fresh"]:
            action = "EXIT"
        elif bias == "HOLD":
            action = "HOLD"
        elif gate["passed"]:
            action = bias
        else:
            action = "NO_TRADE"
        reasons = [f"{c['label']}: {c['contribution']:+.2f} katkı (skor {c['score']:+.2f}, güven %{c['confidence'] * 100:.0f})" for c in fusion["contributions"][:4]]
        rep = {
            **base, "ok": True, "price": price, "bias": bias, "bias_label": ACTION_LABEL[bias], "action": action, "action_label": ACTION_LABEL[action],
            "score": fusion["raw"], "confidence": conf, "raw_confidence": fusion["confidence"], "agreement": fusion["agreement"], "coverage": fusion["coverage"],
            "regime": regime, "engines": [s.to_dict() for s in signals], "contributions": fusion["contributions"],
            "audit": audit, "devil": devil, "scenarios": scen, "plan": plan, "sizing": sizing, "gate": gate, "blockers": gate["blockers"],
            "reasons": reasons, "levels": levels, "indicators": ta.indicator_snapshot(ind), "manipulation": manip, "liquidity": liq,
            "cross_market": cross, "price_action": PA.report(ind), "smart_money": smart_money.analyze(f), "data": data, "position_advice": {"has_position": bool(existing), "side": existing["side"] if existing else None},
            "macro": {"regime": snap.get("regime"), "label": snap.get("regime_label"), "source": snap.get("data_source")},
            "inputs": {"last_candles": f.candles(5), "news_used": [{"title": a["title"], "domain": a["domain"], "status": a["verification_status"], "demo": a.get("demo", False)} for a in articles[:10]],
                       "fundamentals_used": bool(fund), "forecasts_used": len(forecasts), "limits": {"risk_per_trade_pct": cfg.risk_per_trade_pct, "min_confidence": cfg.min_confidence,
                                                                                                       "min_net_rr": cfg.min_net_reward_risk, "max_daily_loss_pct": cfg.max_daily_loss_pct, "max_drawdown_pct": cfg.max_drawdown_pct}},
            "mode": "paper", "live_trading": False,
        }
        if daily is not None and len(daily) > 1:
            rep["change_pct"] = float((daily.c[-1] / daily.c[-2] - 1) * 100)
        rep["council"] = multi_agent.council(rep)
        rep = clean(rep)
        return self._persist(rep) if persist else rep

    def _persist(self, rep: dict) -> dict:
        """Rule 8: every persisted decision keeps its reasons, engine outputs and the data it used."""
        did = self.store.next_id("decision")
        rep["id"] = did
        self.store.put("decision", str(did), rep)
        self.store.put("latest", f"{rep['market']}:{rep['symbol']}", self.summary(rep))
        try:
            prediction_tracker.record(self.store, rep)
        except Exception:  # kayıt hatası kararı bozmasın
            pass
        return rep

    @staticmethod
    def summary(rep: dict) -> dict:
        eng = {e["engine"]: e for e in rep.get("engines", [])}
        return {"id": rep.get("id"), "market": rep["market"], "symbol": rep["symbol"], "name": rep.get("name"), "timeframe": rep.get("timeframe"),
                "price": rep.get("price"), "change_pct": rep.get("change_pct"), "bias": rep.get("bias"), "action": rep.get("action"),
                "action_label": rep.get("action_label"), "score": rep.get("score"), "confidence": rep.get("confidence"),
                "regime": (rep.get("regime") or {}).get("label"), "regime_id": (rep.get("regime") or {}).get("id"),
                "risk_label": (eng.get("risk") or {}).get("metrics", {}).get("risk_label"),
                "audit": (rep.get("audit") or {}).get("verdict"), "simulated": (rep.get("data") or {}).get("is_simulated"),
                "market_open": (rep.get("data") or {}).get("market_open"), "fresh": (rep.get("data") or {}).get("fresh"),
                "manipulation": (rep.get("manipulation") or {}).get("level"), "blockers": (rep.get("blockers") or [])[:3],
                "created_ts": rep.get("created_ts"), "error": rep.get("error"),
                "plan": ({k: rep["plan"].get(k) for k in ("side", "entry", "stop", "target", "atr", "net_rr", "gross_rr")} if rep.get("plan") and rep.get("action") in ("BUY", "SELL") else None),
                "engine_scores": {k: (v["score"] if not v["abstain"] else None) for k, v in eng.items() if v["directional"]}}

    # ------------------------------------------------------------------ scans
    def scan_market(self, market: str, persist: bool = False, budget_s: float = 22.0) -> list[dict]:
        """Paralel tarama (8 iş parçacığı). Süre bütçesi dolarsa biten sonuçlar döner; yavaş semboller sonraki turda gelir."""
        import time as _t
        from concurrent.futures import ThreadPoolExecutor, wait
        cache = self.__dict__.setdefault("_scan_cache", {})
        c = cache.get((market, persist))
        if c and _t.time() - c[0] < (60 if runtime.light() else 15):   # hafif kipte tarama pahalı; fiyatlar zaten ayrı akıştan gelir
            return c[1]
        inst = list(get_market(market).instruments)

        def one(ins):
            try:
                return self.summary(self.analyze(market, ins.symbol, None, persist=persist))
            except Exception as exc:  # one broken symbol must never break the whole scan
                return {"market": market, "symbol": ins.symbol, "name": ins.name, "action": "NO_TRADE", "action_label": ACTION_LABEL["NO_TRADE"],
                        "error": f"{type(exc).__name__}: {exc}", "blockers": [str(exc)]}
        ex = ThreadPoolExecutor(max_workers=runtime.workers(8), thread_name_prefix="scan")
        futs = {ex.submit(one, i): k for k, i in enumerate(inst)}
        done, pending = wait(futs, timeout=budget_s)
        ex.shutdown(wait=False, cancel_futures=True)
        out = [None] * len(inst)
        for f in done:
            out[futs[f]] = f.result()
        rows = [r for r in out if r is not None]
        if not pending:
            cache[(market, persist)] = (_t.time(), rows)
        return rows

    def overview(self) -> dict:
        snap, _ = self.macro()
        acc = self.account_view()
        kill = kill_switch.status(self.store)
        markets = []
        top = []
        for mid, m in MARKETS.items():
            st = market_status(mid)
            sums = [self.store.get("latest", f"{mid}:{i.symbol}") for i in m.instruments]
            sums = [s for s in sums if s]
            markets.append({"id": mid, "name": m.name, "short": m.short, "open": st["open"], "venues": st["venues"], "count": len(m.instruments),
                            "analyzed": len(sums), "buy": sum(1 for s in sums if s["action"] == "BUY"), "sell": sum(1 for s in sums if s["action"] == "SELL")})
            top += [s for s in sums if s["action"] in ("BUY", "SELL", "EXIT")]
        top.sort(key=lambda s: -(s.get("confidence") or 0))
        return {"macro": clean(snap), "account": clean({k: v for k, v in acc.items() if k != "open_positions"}), "kill_switch": kill, "markets": markets,
                "top_signals": top[:10], "mode": "paper", "data_mode": runtime.CFG.data_mode, "feed_errors": feed.feed_errors(),
                "alerts": self.store.list("alert", 12)}

    # ------------------------------------------------------------------ alerts
    def add_alert(self, level: str, kind: str, message: str, market: str = "", symbol: str = "", dedup: str | None = None, ttl: int = 6 * 3600) -> bool:
        with self.store.lock:
            if dedup:
                last = self.store.get("alert_dedup", dedup)
                if last and time.time() - last["ts"] < ttl:
                    return False
                self.store.put("alert_dedup", dedup, {"ts": time.time()})
            aid = self.store.next_id("alert")
            alert = {"id": aid, "ts": time.time(), "level": level, "kind": kind, "message": message, "market": market, "symbol": symbol}
            self.store.put("alert", str(aid), alert)
        events.publish("alert", alert)
        return True

    # ------------------------------------------------------------------ paper actions
    def approve_paper(self, decision_id: int, user: str) -> dict:
        dec = self.store.get("decision", str(decision_id))
        if not dec:
            raise LookupError("Karar bulunamadı")
        acc = self.account_view()
        if dec["action"] == "EXIT":
            pos = next((p for p in acc["open_positions"] if p["symbol"] == dec["symbol"] and p["market"] == dec["market"]), None)
            if not pos:
                raise ValueError("Kapatılacak açık pozisyon yok")
            px = self.price_of(dec["market"], dec["symbol"]) or dec["price"]
            closed = paper_trading.close_position(self.store, pos["id"], px, f"karar #{decision_id} çıkış (onay: {user})")
            self.add_alert("info", "paper_close", f"{dec['symbol']} paper pozisyonu kapatıldı, K/Z {closed['pnl']:+.2f}", dec["market"], dec["symbol"])
            return {"closed": closed}
        if dec["action"] not in ("BUY", "SELL"):
            raise ValueError(f"Bu karar işlem önermiyor ({dec['action_label']}); onaylanamaz")
        # Re-validate against the CURRENT state: kill switch / limits may have changed since the report was made.
        kill = kill_switch.status(self.store)
        if kill["active"]:
            raise ValueError("Kill Switch aktif: yeni pozisyon açılamaz")
        if not dec["data"]["fresh"] or not dec["data"]["market_open"]:
            raise ValueError("Veri güncel değil veya piyasa kapalı")
        if time.time() - dec["created_ts"] > 15 * 60:
            raise ValueError("Karar 15 dakikadan eski; analizi yenileyip tekrar onaylayın")
        if dec["action"] == "SELL" and not get_market(dec["market"]).shortable:
            raise ValueError("Bu piyasada açığa satış yok; SAT yalnızca açık pozisyonu kapatır")
        if any(p["symbol"] == dec["symbol"] and p["market"] == dec["market"] for p in acc["open_positions"]):
            raise ValueError("Bu varlıkta zaten açık pozisyon var")
        cur = self.analyze(dec["market"], dec["symbol"], dec["timeframe"], persist=False)
        if cur["action"] != dec["action"]:
            raise ValueError(f"Güncel analiz farklı sonuç veriyor ({cur['action_label']}); işlem açılmadı")
        pos = paper_trading.open_position(self.store, dec)
        self.add_alert("info", "paper_open", f"{dec['symbol']} {pos['side']} paper pozisyonu açıldı ({pos['qty']:.6g} @ {pos['entry']:.5g})", dec["market"], dec["symbol"])
        return {"opened": pos}

    def housekeeping(self) -> dict:
        """Paper exits + kill-switch evaluation. Called by the monitor on every loop."""
        def fn(market, symbol):
            try:
                return feed.get_frame(market, symbol, get_market(market).default_tf, 60)
            except Exception:
                return None
        closed = paper_trading.check_exits(self.store, fn)
        for c in closed:
            self.add_alert("warn" if c["pnl"] < 0 else "info", "paper_exit", f"{c['symbol']} {c['reason']} ile kapandı, K/Z {c['pnl']:+.2f}", c["market"], c["symbol"])
        acc = self.account_view()
        tripped = kill_switch.evaluate(self.store, acc)
        if tripped:
            self.add_alert("critical", "kill_switch", "KILL SWITCH devrede: " + tripped["reason"], dedup=f"kill:{int(tripped['tripped_ts'])}")
        return {"closed": len(closed), "kill_tripped": bool(tripped)}


_T: Terminal | None = None


def get_terminal() -> Terminal:
    global _T
    if _T is None:
        _T = Terminal()
    return _T


def set_terminal(t: Terminal | None) -> None:
    global _T
    _T = t
