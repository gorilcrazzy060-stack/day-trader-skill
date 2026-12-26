"""Operasyon Planı: Ajan Masası çıktısındaki SİNYALDEN seçenekler ve adımlar üretir.

Girdi: agent_desk.analyze/run çıktısı (SPOTTER, PRIOR, EDGE, KELLY, CLOSER, TAKER). Yeni veri/tahmin uydurmaz;
yalnız mevcut ajan çıktılarını "ne yapılabilir, hangi sırayla" biçimine çevirir.

Seçenekler (her sinyal durumunda ilgili olanlar gelir):
  uygula   TAKER 5/5 uyuştuysa: sanal hesapta uygulama adımları (giriş, boyut, stop, hedef, zaman stopu, erken çıkış).
  bekle    Yön var ama bazı ajanlar PASS: hangi koşul gerçekleşirse "uygula"ya geçilir (engel → koşul).
  izle     İşlem yok: hangi eşikler izlenir, ne zaman yeniden bakılır.
  acik     Zaten açık sanal pozisyon varsa: sinyale göre tut / küçült / kapat.
Ordu özeti (army): 6 piyasanın her biri için önerilen seçenek + ilk adım + toplam açık risk.

Gerçek emir gönderilmez. Yatırım tavsiyesi değildir; yalnız sanal hesap içindir.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.core import runtime
from app.services import agent_desk as ad

TOTAL_RISK_CAP = 0.05   # aynı anda açılacak sanal işlemlerin toplam riski için ÖNERİLEN üst sınır (hesabın %5'i)

# Ajan Ordusu'ndaki 6 piyasa (swarm.js SW_MK ile aynı)
ARMY = [
    ("Kripto", "crypto", "BTC/USDT"), ("Forex", "forex", "EURUSD"), ("Hisse", "us_equities", "NVDA"),
    ("Endeksler", "indices", "^GSPC"), ("Emtia", "commodities", "GC=F"), ("Vadeli", "commodities", "CL=F"),
]

NOTE = "Sanal hesap için seçenek ve adım önerisidir; gerçek emir gönderilmez. Geçmiş sonuçlar geleceği garanti etmez. Yatırım tavsiyesi değildir."


def _fmt(v, nd: int = 6) -> str:
    if v is None:
        return "—"
    return f"{v:.{nd}g}"


def blockers(r: dict) -> list[dict]:
    """PASS veren her ajan için: neden + hangi koşulda geçer. kind: 'bekle' (kısa vadede değişebilir) | 'yapisal' (geçmiş veriye bağlı, hızlı değişmez)."""
    ag = {a["id"]: a for a in r["agents"]}
    side = r["side"]
    out: list[dict] = []
    if side == "FLAT":
        m = ag["spotter"]["metrics"]
        out.append({"agent": "SPOTTER", "kind": "bekle", "why": f"Aroon Up {m['aroon_up']:.0f} = Down {m['aroon_down']:.0f}: yön yok",
                    "until": "Aroon Up ile Down ayrışmalı ve |osilatör| ≥ 50 olmalı"})
        return out
    sp, pr, ed, ke = ag["spotter"], ag["prior"], ag["edge"], ag["kelly"]
    if sp["vote"] == "PASS":
        m = sp["metrics"]
        osc, rsi = m["osc"], m["rsi"]
        atr, px = ag["closer"]["metrics"].get("atr") or 0.0, r["price"] or 0.0
        if abs(osc) < 50:
            out.append({"agent": "SPOTTER", "kind": "bekle", "why": f"güç zayıf (|osilatör| {abs(osc):.0f} < 50)", "until": f"|osilatör| 50'nin üstüne çıkmalı (şimdi {osc:+.0f})"})
        if side == "LONG" and rsi >= 75:
            out.append({"agent": "SPOTTER", "kind": "bekle", "why": f"RSI {rsi:.0f}: aşırı alım, kovalamamak gerekir", "until": "RSI 75'in altına inmeli (geri çekilme)"})
        if side == "SHORT" and rsi <= 25:
            out.append({"agent": "SPOTTER", "kind": "bekle", "why": f"RSI {rsi:.0f}: aşırı satım, kovalamamak gerekir", "until": "RSI 25'in üstüne çıkmalı (tepki yükselişi)"})
        if px and atr / px < 0.001:
            out.append({"agent": "SPOTTER", "kind": "bekle", "why": "volatilite çok düşük", "until": "ATR/fiyat oranı %0,1'in üstüne çıkmalı"})
    if pr["vote"] == "PASS":
        n = pr["metrics"].get("n", 0)
        if n < ad.MIN_SAMPLES:
            out.append({"agent": "PRIOR", "kind": "yapisal", "why": f"geçmişte yalnız {n} benzer durum (en az {ad.MIN_SAMPLES} gerekir): istatistik güvenilmez", "until": "Daha fazla geçmiş örnek birikmeli ya da farklı zaman dilimi seçilmeli"})
        else:
            w = pr["metrics"].get("win")
            out.append({"agent": "PRIOR", "kind": "yapisal", "why": f"geçmiş kazanma oranı %{round((w or 0) * 100)} eşiğin altında", "until": "Aroon durumu değişip daha iyi geçmişe sahip bir duruma geçmeli"})
    if ed["vote"] == "PASS":
        e = ed["metrics"].get("exp_r")
        out.append({"agent": "EDGE", "kind": "yapisal", "why": "avantaj ölçülemedi" if e is None else f"geçmiş beklenen değer {e:+.2f} R (maliyet dahil)", "until": "Beklenen değer +0,05 R'nin üstüne çıkmalı (ve örnek sayısı yeterli olmalı)"})
    if ke["vote"] == "PASS" and ke["metrics"]["risk_pct"] <= 0:
        out.append({"agent": "KELLY", "kind": "yapisal", "why": "Kelly kesri 0: boyut verilmiyor", "until": "Kazanma oranı ve ödül/risk, pozitif Kelly verecek hâle gelmeli"})
    return out


def _apply_steps(r: dict, equity: float) -> list[str]:
    ag = {a["id"]: a for a in r["agents"]}
    k, cl = ag["kelly"]["metrics"], ag["closer"]["metrics"]
    al = "AL (LONG)" if r["side"] == "LONG" else "SAT (SHORT)"
    ters = "Aroon Down > Up" if r["side"] == "LONG" else "Aroon Up > Down"
    return [
        f"Yön: {r['symbol']} için {al}, referans fiyat {_fmt(r['price'])}.",
        f"Boyut: hesap {equity:,.0f} için risk %{k['risk_pct'] * 100:.2f} ≈ {k['risk_amount']:,.2f}; yaklaşık {_fmt(k['qty'], 4)} birim (çeyrek Kelly, tavan %{ad.RISK_CAP * 100:.0f}).",
        f"Stop: {_fmt(cl['stop'])} ({ad.STOP_ATR} ATR). Stop konmadan işlem açılmaz.",
        f"Hedef: {_fmt(cl['target'])} ({ad.TGT_ATR} ATR; ödül/risk {ad.TGT_ATR / ad.STOP_ATR:.0f}:1).",
        f"Zaman stopu: {cl['max_bars']} mumda ({r['tf']}) hedef ya da stop gelmezse kapat.",
        f"Erken çıkış: {ters} olursa kalan plana bakmadan kapat.",
        "Sanal hesaba gönder ve sonucu \"Açık işlemler\" sayfasından izle; 30 sn'de bir ajan kararını yeniden oku.",
    ]


def build(r: dict, equity: float = 10000.0) -> dict:
    """agent_desk çıktısı → sinyale göre seçenekler ve adımlar."""
    ag = {a["id"]: a for a in r["agents"]}
    tk = ag["taker"]
    agree = int(tk["metrics"]["agree"])
    side, go = r["side"], bool(r["go"])
    sim = bool(r.get("simulated"))
    bl = blockers(r)
    short_wait = any(b["kind"] == "bekle" for b in bl)   # kısa vadede değişebilecek engel var mı
    al = "AL" if side == "LONG" else "SAT" if side == "SHORT" else "—"
    sp = ag["spotter"]["metrics"]
    options: list[dict] = []

    if go:
        title = f"{al} planını sanal hesapta uygula"
        steps = _apply_steps(r, equity)
        if sim:
            steps.insert(0, "Veri SİMÜLASYON: bu yalnız bir prova; gerçek piyasa sonucu değildir.")
        rp = float(ag["kelly"]["metrics"]["risk_pct"])
        options.append({"id": "uygula", "title": title, "available": True, "steps": steps, "risk_pct": rp,
                        "risk": f"Açık risk: hesabın %{rp * 100:.2f}'si (stop tetiklenirse)."})
    else:
        options.append({"id": "uygula", "title": "Sanal hesapta uygula", "available": False,
                        "steps": [], "risk": f"Şimdilik kapalı: {agree}/5 ajan hemfikir, TAKER yalnız 5/5'te açar."})

    if side != "FLAT" and not go:
        waits = [f"{b['agent']}: {b['until']}" for b in bl if b["kind"] == "bekle"]
        struct = [f"{b['agent']}: {b['why']}" for b in bl if b["kind"] == "yapisal"]
        steps = [f"Şu an {agree}/5 ajan {al} yönünde hemfikir; işlem açma."]
        steps += [f"Koşul — {w}" for w in waits] or ["Kısa vadede değişebilecek bir engel yok; engeller geçmiş veriye bağlı."]
        if struct:
            steps += [f"Kalıcı engel — {s}" for s in struct]
            steps.append("Kalıcı engeller kısa sürede değişmez: bu sinyali beklemek yerine başka piyasaya/zaman dilimine bakmak daha verimli olabilir.")
        steps.append(f"Her {r['tf']} mum kapanışında Ajan Masası'nı yeniden oku; TAKER 5/5 olunca \"uygula\" adımlarına geç.")
        options.append({"id": "bekle", "title": f"{al} yönü için onay bekle" if short_wait else f"{al} yönü için onay bekle (düşük olasılık)", "available": True, "steps": steps,
                        "risk": "Beklerken fiyat kaçabilir; kovalamak yerine yeni giriş koşulunu bekleyin."})

    if side == "FLAT" or not go:
        watch = []
        if side == "FLAT":
            watch.append(f"Aroon Up {sp['aroon_up']:.0f} / Down {sp['aroon_down']:.0f}: biri diğerinin üstüne çıkıp |osilatör| ≥ 50 olunca yön oluşur.")
        else:
            watch.append(f"Aroon osilatörü {sp['osc']:+.0f}; ±50 eşiği ve RSI {sp['rsi']:.0f} izlenir.")
        if side != "FLAT":
            watch += [f"Kalıcı engel — {b['agent']}: {b['why']}" for b in bl if b["kind"] == "yapisal"]
        watch += [f"Son {ad.N_AROON} mumda {sp['fresh_highs']} yeni zirve, {sp['fresh_lows']} yeni dip: yeni zirve/dip sayısı artarsa trend güçleniyor demektir.",
                  f"Sonraki kontrol: bir sonraki {r['tf']} mum kapanışı.", "Bu arada sanal hesapta yeni işlem açılmaz."]
        options.append({"id": "izle", "title": "İşlem yok: izle", "available": True, "steps": watch,
                        "risk": "Risk yok: pozisyon açılmıyor."})

    # Zaten açık sanal pozisyon varsa
    if go:
        acik = [f"Açık pozisyon {al} yönündeyse: planı koru, stop'u {_fmt(ag['closer']['metrics']['stop'])} seviyesinden uzaklaştırma.",
                f"Aynı yönde ikinci pozisyon ekleme: toplam risk önerilen %{TOTAL_RISK_CAP * 100:.0f} sınırını aşabilir.",
                f"Açık pozisyon ters yöndeyse: önce onu kapat; yeni {al} planına yalnız kapanıştan sonra geç."]
    elif side == "FLAT":
        acik = ["Yön yok: açık pozisyonun stop ve hedefi aynen kalsın.", "Yeni pozisyon ekleme; zaman stopu dolunca kapat."]
    else:
        acik = [f"Açık pozisyon {al} yönündeyse: sinyal tam onaylı değil, boyutu artırma; stop'u koru.",
                f"Açık pozisyon ters yöndeyse: Aroon dönüşü {al} lehine; CLOSER'ın erken çıkış kuralı gereği kapatmayı değerlendir."]
    options.append({"id": "acik", "title": "Açık sanal pozisyonum var", "available": True, "steps": acik, "risk": "Mevcut pozisyonu sinyale göre yönetmek içindir."})

    rec = "uygula" if go else "bekle" if (side != "FLAT" and short_wait) else "izle"
    return {"market": r.get("market"), "symbol": r.get("symbol"), "tf": r.get("tf"), "price": r["price"], "side": side, "go": go, "agree": agree,
            "simulated": sim, "state": r["state"], "recommended": rec,
            "agents": [{"id": a["id"], "name": a["name"], "role": a.get("role", ""), "vote": a["vote"], "score": a.get("score", 0.0), "headline": a.get("headline", ""),
                        **({"metrics": a["metrics"]} if a["id"] == "taker" else {})} for a in r["agents"]], "options": options, "blockers": bl, "warnings": r.get("warnings", []), "note": NOTE}


def run(market: str, symbol: str, tf: str = "1h", equity: float = 10000.0) -> dict:
    return build(ad.run(market, symbol, tf, equity), equity)


def army(equity: float = 10000.0, tf: str = "1h") -> dict:
    """6 piyasanın operasyon planını toplar; hata veren piyasa tabloda 'veri yok' olarak kalır (uydurma yok)."""
    def one(item):
        name, m, s = item
        try:
            return name, m, s, run(m, s, tf, equity), None
        except Exception as exc:  # noqa: BLE001 - tek piyasa ordunun geri kalanını durdurmasın
            return name, m, s, None, f"{type(exc).__name__}: {str(exc)[:80]}"
    with ThreadPoolExecutor(max_workers=runtime.workers(6), thread_name_prefix="army") as ex:
        res = list(ex.map(one, ARMY))
    rows, go_risk = [], 0.0
    for name, m, s, pb, err in res:
        if pb is None:
            rows.append({"name": name, "market": m, "symbol": s, "ok": False, "error": err})
            continue
        rec = next(o for o in pb["options"] if o["id"] == pb["recommended"])
        risk = 0.0
        if pb["go"]:
            risk = float(next(o for o in pb["options"] if o["id"] == "uygula").get("risk_pct", 0.0))
            go_risk += risk
        rows.append({"name": name, "market": m, "symbol": s, "ok": True, "side": pb["side"], "go": pb["go"], "agree": pb["agree"], "price": pb["price"],
                     "recommended": pb["recommended"], "title": rec["title"], "first_step": next((x for x in rec["steps"] if not x.startswith("Veri SİMÜLASYON")), ""),
                     "top_blocker": pb["blockers"][0] if pb["blockers"] else None, "risk_pct": round(risk, 4), "simulated": pb["simulated"], "playbook": pb})
    ok = [r for r in rows if r["ok"]]
    go_rows = [r for r in ok if r["go"]]
    wait_rows = [r for r in ok if not r["go"] and r["recommended"] == "bekle"]
    watch_rows = [r for r in ok if not r["go"] and r["side"] != "FLAT" and r["recommended"] == "izle"]
    flat_rows = [r for r in ok if r["side"] == "FLAT"]
    steps = []
    if go_rows:
        steps.append("Uygulanabilir: " + ", ".join(f"{r['name']} ({'AL' if r['side'] == 'LONG' else 'SAT'})" for r in go_rows) + ". Her biri için kendi stop/hedef planını uygula.")
        steps.append(f"Toplam açık risk ≈ %{go_risk * 100:.2f} (önerilen üst sınır %{TOTAL_RISK_CAP * 100:.0f}). " + ("Sınır aşılıyor: en düşük skorlu işlemi atla ya da boyutları küçült." if go_risk > TOTAL_RISK_CAP else "Sınır içinde."))
    else:
        steps.append("Şu an hiçbir piyasada 5/5 uyuşma yok: sanal hesapta yeni işlem açılmaz.")
    if wait_rows:
        steps.append("Onay bekleyen: " + ", ".join(f"{r['name']} ({r['agree']}/5)" for r in sorted(wait_rows, key=lambda x: -x["agree"])) + ". En yüksek uyuşmadan başlayıp engellerini izle.")
    if watch_rows:
        steps.append("Yön var ama kalıcı engel (geçmiş veri) var: " + ", ".join(f"{r['name']} ({r['agree']}/5)" for r in watch_rows) + ". Beklemek yerine yalnız izle; başka piyasaya ya da zaman dilimine bak.")
    if flat_rows:
        steps.append("Yönsüz: " + ", ".join(r["name"] for r in flat_rows) + ". Yön oluşana kadar izle.")
    bad = [r for r in rows if not r["ok"]]
    if bad:
        steps.append("Veri alınamadı: " + ", ".join(r["name"] for r in bad) + ". Bu piyasalar için karar üretilmedi.")
    return {"rows": rows, "summary": {"go": len(go_rows), "wait": len(wait_rows), "watch": len(watch_rows), "flat": len(flat_rows), "failed": len(bad), "total_risk_pct": round(go_risk, 4), "risk_cap_pct": TOTAL_RISK_CAP},
            "steps": steps, "note": NOTE}
