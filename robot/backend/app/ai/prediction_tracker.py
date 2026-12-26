"""Tahmin geçmişi + gerçek zamanlı sanal doğrulama: her AL/SAT kararı kayda geçer, hedef/stop görülünce sonuçlanır.
Motor bazında 'doğru çıkma' oranı → uzman liderlik tablosu (backtest değil, İLERİ doğrulama)."""
from __future__ import annotations

import time

EXPIRE_SEC = 7 * 86400


def record(store, rep: dict) -> None:
    if rep.get("action") not in ("BUY", "SELL") or not rep.get("plan") or not rep.get("id"):
        return
    pid = f"{rep['id']}"
    if store.get("prediction", pid):
        return
    p = rep["plan"]
    store.put("prediction", pid, {"id": rep["id"], "market": rep["market"], "symbol": rep["symbol"], "name": rep.get("name"),
                                  "side": p["side"], "entry": p["entry"], "stop": p["stop"], "target": p["target"], "created_ts": time.time(),
                                  "confidence": rep.get("confidence"), "simulated": bool((rep.get("data") or {}).get("is_simulated")),
                                  "engine_scores": {e["engine"]: e.get("score") for e in rep.get("engines", []) if e.get("directional", True) and not e.get("abstain")},
                                  "status": "open", "closed_ts": None, "exit": None, "r": None})


def _r(p: dict, px: float) -> float:
    risk = abs(p["entry"] - p["stop"]) or 1e-12
    return ((px - p["entry"]) if p["side"] == "long" else (p["entry"] - px)) / risk


def resolve(store, price_of) -> int:
    n = 0
    for p in store.list("prediction", 1000):
        if p["status"] != "open":
            continue
        px = price_of(p["market"], p["symbol"])
        if px is None:
            continue
        long = p["side"] == "long"
        st = None
        if (long and px <= p["stop"]) or (not long and px >= p["stop"]):
            st = "stop"
        elif (long and px >= p["target"]) or (not long and px <= p["target"]):
            st = "target"
        elif time.time() - p["created_ts"] > EXPIRE_SEC:
            st = "expired"
        if st:
            exit_px = p["stop"] if st == "stop" else p["target"] if st == "target" else px
            p.update({"status": st, "closed_ts": time.time(), "exit": exit_px, "r": round(_r(p, exit_px), 2)})
            store.put("prediction", str(p["id"]), p); n += 1
    return n


def stats(store, include_sim: bool = False) -> dict:
    allp = store.list("prediction", 1000)
    rows = [p for p in allp if include_sim or not p.get("simulated")]
    done = [p for p in rows if p["status"] != "open"]
    wins = [p for p in done if (p["r"] or 0) > 0]
    rs = [p["r"] for p in done if p["r"] is not None]
    eq, peak, mdd = 0.0, 0.0, 0.0
    for r in rs:
        eq += r; peak = max(peak, eq); mdd = max(mdd, peak - eq)
    eng: dict[str, dict] = {}
    for p in done:
        won = (p["r"] or 0) > 0
        for k, sc in (p.get("engine_scores") or {}).items():
            if sc is None or abs(sc) < 0.08:
                continue
            aligned = (sc > 0) == (p["side"] == "long")
            e = eng.setdefault(k, {"n": 0, "correct": 0})
            e["n"] += 1; e["correct"] += 1 if (aligned == won) else 0
    board = sorted(({"engine": k, "n": v["n"], "accuracy": v["correct"] / v["n"]} for k, v in eng.items()), key=lambda x: (-(x["n"] >= 5), -x["accuracy"]))
    return {"total": len(rows), "open": len(rows) - len(done), "closed": len(done), "win_rate": len(wins) / len(done) if done else None,
            "avg_r": sum(rs) / len(rs) if rs else None, "total_r": sum(rs), "max_dd_r": mdd, "excluded_simulated": len(allp) - len(rows),
            "leaderboard": board, "recent": sorted(rows, key=lambda p: -p["created_ts"])[:25]}
