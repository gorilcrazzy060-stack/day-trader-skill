"""Canlıya Hazırlık Karnesi: sistem GERÇEK para riskine uygun mu? — kanıta dayalı, ölçülebilir kapılar.
Bu uygulama gerçek emir GÖNDERMEZ; bu karne yalnız 'sanal sonuçlar gerçek denemeyi hak ediyor mu' sorusunu yanıtlar.
Eşikler bilinçli olarak katıdır: az işlem/kısa süre/simülasyon verisi ile 'hazır' denmez. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import time

from app.ai import prediction_tracker
from app.core import runtime
from app.risk import kill_switch
from app.services import robots

CRIT = {"min_days": 30, "min_trades": 100, "min_pf": 1.3, "max_dd_pct": 15.0, "max_loss_streak": 8, "min_pred": 50}


def _chk(i, title, ok, value, need, note=""):
    return {"id": i, "title": title, "status": "unknown" if ok is None else "pass" if ok else "fail", "value": value, "need": need, "note": note}


def build(terminal) -> dict:
    rep = robots.trades_report(terminal, "closed", "", "", "", 0)
    st, rows, acc = rep["stats"], [r for r in rep["rows"] if r["status"] == "closed"], rep["account"]
    n = st["closed"]
    pnls = [r["pnl"] for r in sorted(rows, key=lambda r: r.get("closed_ts") or 0)]
    start_eq = acc.get("initial") or 100000.0
    eq = peak = dd = 0.0
    streak = worst = 0
    for p in pnls:
        eq += p; peak = max(peak, eq); dd = max(dd, peak - eq)
        streak = streak + 1 if p < 0 else 0; worst = max(worst, streak)
    dd_pct = dd / start_eq * 100 if start_eq else 0.0
    first = min((r.get("ts") or time.time() for r in rows), default=None)
    days = (time.time() - first) / 86400 if first else 0.0
    expect = (sum(pnls) / n) if n else None
    pf = st.get("profit_factor")
    pt = prediction_tracker.stats(terminal.store)
    sim = runtime.CFG.data_mode == "simulated"
    wf = None
    try:
        from app.analysis import strategies as strat
        from app.services import market_feed as feed
        f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
        ev = strat.evaluate(f, 8760)
        top = ev["strategies"][0] if ev["strategies"] else None
        if top:
            wf = {"strategy": top["name"], "test_return_pct": top["test"]["return_pct"], "sharpe": top["test"]["sharpe"], "buy_hold_pct": ev["buy_hold_test"]["return_pct"], "overfit": top["overfit"], "reliable": top["reliable"], "beats_bh": top["beats_buy_hold"]}
    except Exception:  # noqa: BLE001
        wf = None
    ks = kill_switch.status(terminal.store).get("active")
    checks = [
        _chk("data", "Gerçek piyasa verisi (simülasyon değil)", not sim, "SİMÜLASYON" if sim else "gerçek", "gerçek veri", "Simülasyon sonuçları hiçbir şey kanıtlamaz."),
        _chk("days", "İleriye dönük kayıt süresi", days >= CRIT["min_days"] if n else False, f"{days:.0f} gün", f"≥ {CRIT['min_days']} gün", "Farklı piyasa rejimlerini görmek için en az bir ay."),
        _chk("n", "Kapanan sanal işlem sayısı", n >= CRIT["min_trades"], n, f"≥ {CRIT['min_trades']}", "Az işlemle başarı şans eseri olabilir."),
        _chk("exp", "İşlem başına beklenen değer (maliyetler dahil)", (expect > 0) if expect is not None else None, None if expect is None else round(expect, 2), "> 0"),
        _chk("pf", "Kâr faktörü (brüt kâr / brüt zarar)", (pf >= CRIT["min_pf"]) if pf is not None else None, None if pf is None else round(pf, 2), f"≥ {CRIT['min_pf']}"),
        _chk("dd", "Azami düşüş (başlangıç sermayesine göre)", (dd_pct <= CRIT["max_dd_pct"]) if n else None, round(dd_pct, 1) if n else None, f"≤ %{CRIT['max_dd_pct']:.0f}"),
        _chk("streak", "En uzun üst üste zarar serisi", (worst <= CRIT["max_loss_streak"]) if n else None, worst if n else None, f"≤ {CRIT['max_loss_streak']}", "Psikolojik ve sermaye dayanıklılığı testi."),
        _chk("pred", "Sinyal isabet takibi (gerçek veri)", (pt["closed"] >= CRIT["min_pred"] and (pt["avg_r"] or 0) > 0) if pt["closed"] else None, f"{pt['closed']} sonuç · ort. R {pt['avg_r']:.2f}" if pt["avg_r"] is not None else f"{pt['closed']} sonuç", f"≥ {CRIT['min_pred']} sonuç ve ort. R > 0"),
        _chk("oos", "Görülmemiş veride (out-of-sample) en iyi strateji al-tuttan iyi mi", None if not wf else bool(wf["beats_bh"] and not wf["overfit"] and wf["reliable"]), None if not wf else f"{wf['strategy']}: %{wf['test_return_pct']:.1f} vs al-tut %{wf['buy_hold_pct']:.1f}", "al-tutu yenmeli, aşırı uyumsuz olmamalı"),
        _chk("ks", "Acil durdurma (kill-switch) devrede değil / çalışır", not ks, "AKTİF (durdurulmuş)" if ks else "hazır", "hazır"),
    ]
    # ---- ilerleme çubukları ve "nasıl geçilir" ipuçları
    prog = {"data": 0.0 if sim else 1.0, "days": min(1.0, days / CRIT["min_days"]) if n else 0.0, "n": min(1.0, n / CRIT["min_trades"]),
            "exp": None if expect is None else (1.0 if expect > 0 else 0.0), "pf": None if pf is None else min(1.0, pf / CRIT["min_pf"]),
            "dd": None if not n else (1.0 if dd_pct <= CRIT["max_dd_pct"] else max(0.0, CRIT["max_dd_pct"] / dd_pct)),
            "streak": None if not n else (1.0 if worst <= CRIT["max_loss_streak"] else max(0.0, CRIT["max_loss_streak"] / worst)),
            "pred": min(1.0, pt["closed"] / CRIT["min_pred"]) if pt["closed"] else 0.0, "oos": None if not wf else (1.0 if wf["beats_bh"] and not wf["overfit"] and wf["reliable"] else 0.3), "ks": 0.0 if ks else 1.0}
    how = {"data": "Ayarlardan DATA_MODE=live/auto yapın ve internet erişimi olan bir makinede çalıştırın (Yahoo/Binance).",
           "days": "Robotu kesintisiz çalışır bırakın; sayaç ilk kapanan işlemden itibaren sayılır.", "n": "İzleyici açık kalsın; sinyaller sanal hesapta otomatik açılıp kapanır.",
           "exp": "Negatifse stratejiyi/eşikleri sıkılaştırın (daha yüksek güven eşiği, daha az işlem).", "pf": "Zarar kes seviyelerini ve güven eşiğini gözden geçirin; komisyon/kayma dahil ölçülür.",
           "dd": "İşlem başı riski düşürün; kill-switch ve günlük zarar limitini kullanın.", "streak": "Seri uzunsa korelasyonlu işlemleri azaltın (aynı anda aynı yönde çok pozisyon açmayın).",
           "pred": "Sinyal takibi otomatik çalışır; 50 kapanmış sonuç birikmesini bekleyin.", "oos": "Backtest sayfasında farklı stratejileri deneyin; al-tutu geçemeyen strateji kanıt sayılmaz.", "ks": "Kill-switch açıksa Risk sayfasından nedenini inceleyip kapatın."}
    for c in checks:
        c["progress"] = prog.get(c["id"])
        c["how"] = how.get(c["id"], "")
    # ---- öz sermaye eğrisi (kapanan işlemlerin kümülatif K/Z'si)
    curve, cum = [], 0.0
    for p_ in pnls:
        cum += p_
        curve.append(round(cum, 2))
    # ---- piyasa kırılımı
    by: dict = {}
    for r in rows:
        b = by.setdefault(r.get("market") or "?", {"n": 0, "pnl": 0.0, "wins": 0})
        b["n"] += 1; b["pnl"] += r["pnl"]; b["wins"] += r["pnl"] > 0
    breakdown = [{"market": k, "n": v["n"], "pnl": round(v["pnl"], 2), "win_rate": round(v["wins"] / v["n"] * 100, 1)} for k, v in sorted(by.items(), key=lambda kv: -kv[1]["n"])]
    # ---- sistem sağlığı
    health = []
    try:
        from app.services import llm_analyst, news_feed
        health.append({"name": "Yapay zekâ (LLM) analisti", "ok": bool(llm_analyst.status().get("enabled")), "note": "ANTHROPIC_API_KEY ile açılır"})
        nst = news_feed.get_feed().status
        health.append({"name": "Haber kaynakları", "ok": any(v.get("ok") for v in nst.values()), "note": f"{sum(1 for v in nst.values() if v.get('ok'))}/{len(nst)} kaynak çalışıyor" if nst else "henüz yoklanmadı"})
    except Exception:  # noqa: BLE001
        pass
    try:
        snap, _ = terminal.macro()
        health.append({"name": "Makro veri (Yahoo + Stooq yedek)", "ok": (snap.get("sources_ok") or 0) >= 5 and snap.get("data_source") != "simulated", "note": f"{snap.get('sources_ok')}/{snap.get('sources_total')} gösterge"})
    except Exception:  # noqa: BLE001
        pass
    health.append({"name": "Veri modu", "ok": not sim, "note": runtime.CFG.data_mode})
    health.append({"name": "Acil durdurma", "ok": not ks, "note": "aktif" if ks else "hazır"})
    gates_left = [c for c in checks if c["status"] != "pass" and c["id"] != "oos"]
    eta = None
    if n and days > 0:
        rate = n / days
        eta = {"trades_per_day": round(rate, 1), "days_to_n": round(max(0, (CRIT["min_trades"] - n) / rate), 1) if rate else None, "days_to_min": round(max(0, CRIT["min_days"] - days), 1)}
    req = [c for c in checks if c["id"] != "oos"]
    fails = [c for c in req if c["status"] == "fail"]
    unk = [c for c in req if c["status"] == "unknown"]
    if fails:
        verdict, vk = "HAZIR DEĞİL", "bad"
    elif unk:
        verdict, vk = "VERİ YETERSİZ", "warn"
    else:
        verdict, vk = "KÜÇÜK ÖLÇEKLİ GERÇEK DENEME İÇİN KRİTERLER KARŞILANDI", "ok"
    return {"verdict": verdict, "kind": vk, "checks": checks, "passed": sum(c["status"] == "pass" for c in checks), "total": len(checks), "walk_forward": wf, "equity_curve": curve[-300:], "breakdown": breakdown, "health": health, "eta": eta, "gates_left": [c["id"] for c in gates_left],
            "stats": {"closed": n, "days": round(days, 1), "pf": pf, "expectancy": expect, "max_dd_pct": round(dd_pct, 2), "loss_streak": worst, "win_rate": st.get("win_rate"), "realized": st.get("realized")},
            "plan": ["1) Önce sanal hesapta karnedeki tüm kapıları geçin (şu an: " + f"{sum(c['status'] == 'pass' for c in req)}/{len(req)}" + ").",
                     "2) Sonra borsanın TESTNET/demo hesabında aynı robotu haftalarca çalıştırıp sanal sonuçlarla karşılaştırın (kayma, komisyon, reddedilen emir farkı).",
                     "3) Gerçek paraya geçerseniz: yalnız kaybetmeyi göze alabileceğiniz küçük tutarla (örn. toplam sermayenin %1-2'si), işlem başına en fazla %0.25-0.5 risk, günlük zarar limiti ve kill-switch ile başlayın.",
                     "4) Borsada API anahtarına YALNIZ 'işlem' yetkisi verin, 'para çekme' yetkisini ASLA vermeyin; IP kısıtlaması ekleyin.",
                     "5) Hiçbir yazılım kâr garantisi vermez; kripto/hisse işlemlerinde tüm sermaye kaybedilebilir."],
            "note": "Bu uygulama gerçek emir göndermez ve gerçek hesaba bağlanmaz. Karne yatırım tavsiyesi değildir.", "ts": time.time()}
