"""Günlük Sunum: ekonomik takvim + Fed/faiz + ABD / BİST / Kripto için "ne oldu, neden önemli" slaytları.

Veri: ForexFactory haftalık takvim JSON'u (anahtarsız), makro referanslar (S&P, VIX, DXY, ABD10Y, altın, petrol, BIST100, USDTRY),
haber akışı (RSS), yatay-onaylı sinyaller. Yorumlar KURAL TABANLIDIR (eşik/anahtar kelime); uzman görüşü veya tahmin değildir.
Her slayt hangi kaynaktan beslendiğini ve veri yoksa bunu açıkça söyler.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

CAL_URLS = ["https://nfs.faireconomy.media/ff_calendar_thisweek.json", "https://nfs.faireconomy.media/ff_calendar_nextweek.json"]
UA = "Mozilla/5.0 (CrazzyGorilla-Brief)"
TZ_NOTE = "Saatler yerel (sunucu) saatiyle"

# olay türü → "neden önemli" (kural tabanlı açıklama)
WHY = [
    (("fomc", "federal funds", "fed interest rate", "rate decision"), "Faiz kararı: politika faizi tüm varlıkların iskonto oranını belirler; sürpriz, dolar/tahvil/hisse/kripto'da sert hareket yaratır."),
    (("fed chair", "powell", "fomc member", "fomc minutes", "fomc press"), "Fed konuşması/tutanağı: faiz patikası beklentisini değiştirir; ton 'şahin' ise dolar ve tahvil faizi yükselir, riskli varlıklar baskılanır."),
    (("cpi", "consumer price", "inflation", "ppi", "pce", "tüfe"), "Enflasyon verisi: beklentinin üstü → faiz indirimi uzar (dolar↑, hisse/kripto↓); altı → tersi."),
    (("non-farm", "nonfarm", "employment change", "unemployment", "jobless", "adp", "payroll"), "İstihdam verisi: güçlü istihdam faiz indirimini geciktirir; zayıf veri resesyon korkusu doğurabilir."),
    (("gdp", "gsyh"), "Büyüme verisi: ekonominin ivmesini gösterir; beklenti sapması faiz ve para birimi beklentisini kaydırır."),
    (("pmi", "ism"), "Öncü aktivite endeksi: 50 üstü genişleme; ekonomik yönün erken göstergesi."),
    (("retail sales", "consumer confidence", "consumer sentiment"), "Tüketici verisi: ABD büyümesinin ana motoru; enflasyon/faiz beklentisini etkiler."),
    (("ecb", "boe", "boj", "central bank", "mpc", "tcmb", "cbrt", "one-week repo"), "Merkez bankası kararı: ilgili para biriminde ve küresel risk iştahında dalgalanma kaynağı."),
    (("oil", "crude", "eia"), "Petrol stoku: enerji fiyatı → enflasyon beklentisi ve enerji hisseleri."),
    (("treasury", "bond auction", "note auction"), "Tahvil ihalesi: talep zayıfsa faizler yükselir, hisse ve kripto baskılanabilir."),
]
IMPACT_TR = {"High": "Yüksek", "Medium": "Orta", "Low": "Düşük", "Holiday": "Tatil"}
CTRY = {"USD": "ABD", "EUR": "Euro Bölgesi", "GBP": "İngiltere", "JPY": "Japonya", "TRY": "Türkiye", "CNY": "Çin", "CAD": "Kanada", "AUD": "Avustralya", "CHF": "İsviçre", "NZD": "Y. Zelanda"}

KW = {
    "fed": ("fed ", "fomc", "powell", "federal reserve", "rate cut", "rate hike", "interest rate", "treasury yield", "faiz kararı"),
    "us": ("wall street", "s&p", "nasdaq", "dow jones", "nvidia", "apple", "microsoft", "tesla", "amazon", "earnings", "u.s. stocks", "us stocks", "trump", "treasury"),
    "bist": ("borsa istanbul", "bist", "tcmb", "merkez bankası", "türk lirası", "dolar/tl", "enflasyon", "bankacılık", "sabancı", "koç", "thy", "erdoğan", "şimşek", "turkey", "turkish", "lira"),
    "crypto": ("bitcoin", "btc", "ethereum", "ether", "crypto", "kripto", "solana", "xrp", "binance", "stablecoin", "etf inflow", "coinbase", "sec "),
}
POS = ("surge", "rally", "gain", "record", "beat", "jump", "rise", "yüksel", "artış", "rekor")
NEG = ("plunge", "slump", "fall", "drop", "crash", "miss", "slide", "düş", "geriled", "sert satış", "çök")

_LOCK = threading.Lock()


def _get(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - sabit https
        return json.loads(r.read().decode("utf-8", "replace"))


def _why(title: str) -> str | None:
    t = title.lower()
    for keys, text in WHY:
        if any(k in t for k in keys):
            return text
    return None


def fetch_calendar(day: datetime) -> dict:
    """Bugün + yarın olaylarını (Yüksek/Orta etki) döndürür. Hata → boş liste + error."""
    ev, err = [], None
    for u in CAL_URLS:
        try:
            ev += _get(u)
        except Exception as exc:
            err = err or f"{type(exc).__name__}: {exc}"
    out = []
    d0 = day.astimezone().date()
    for e in ev:
        try:
            dt = datetime.fromisoformat(e["date"]).astimezone()
        except Exception:
            continue
        if dt.date() not in (d0, d0 + timedelta(days=1)):
            continue
        imp = e.get("impact", "")
        if imp not in ("High", "Medium"):
            continue
        out.append({"ts": dt.timestamp(), "time": dt.strftime("%H:%M"), "day": "Bugün" if dt.date() == d0 else "Yarın", "country": e.get("country"), "ctry": CTRY.get(e.get("country"), e.get("country")),
                    "title": e.get("title"), "impact": imp, "impact_tr": IMPACT_TR.get(imp, imp), "forecast": e.get("forecast") or "—", "previous": e.get("previous") or "—", "why": _why(e.get("title", ""))})
    out.sort(key=lambda x: (x["ts"], 0 if x["impact"] == "High" else 1))
    return {"events": out, "error": err if not out else None}


def _macro_rows(terminal) -> tuple[dict, str]:
    rows, src = {}, "yok"
    try:
        snap, refs = terminal.macro()
        src = snap.get("data_source", "yok")
        for k, f in refs.items():
            if len(f.c) >= 2 and f.c[-2]:
                rows[k] = {"last": float(f.c[-1]), "chg": (float(f.c[-1]) / float(f.c[-2]) - 1) * 100, "sim": bool(f.is_simulated)}
    except Exception:
        pass
    return rows, src


def _tone(m: dict) -> tuple[str, list[str]]:
    """Risk tonu: VIX, S&P, DXY, ABD10Y değişimlerinden kural tabanlı."""
    pts, why = 0, []
    if "vix" in m:
        c = m["vix"]["chg"]
        if c > 5: pts -= 2; why.append(f"VIX {c:+.1f}%: korku endeksi yükseliyor → risk iştahı düşük")
        elif c < -5: pts += 1; why.append(f"VIX {c:+.1f}%: korku azalıyor → risk iştahı iyileşiyor")
    if "spx" in m:
        c = m["spx"]["chg"]
        pts += 1 if c > 0.4 else -1 if c < -0.4 else 0
        why.append(f"S&P 500 {c:+.2f}%")
    if "dxy" in m:
        c = m["dxy"]["chg"]
        if abs(c) > 0.3:
            pts += -1 if c > 0 else 1; why.append(f"Dolar endeksi {c:+.2f}%: {'güçlü dolar riskli varlıkları baskılar' if c > 0 else 'zayıf dolar riskli varlıklara nefes verir'}")
    if "us10y" in m:
        c = m["us10y"]["chg"]
        if abs(c) > 1.0:
            pts += -1 if c > 0 else 1; why.append(f"ABD 10Y faizi {c:+.1f}%: {'yükselen faiz hisse/kripto değerlemelerini baskılar' if c > 0 else 'düşen faiz değerlemeleri destekler'}")
    return ("RİSK İŞTAHI YÜKSEK" if pts >= 2 else "TEMKİNLİ-POZİTİF" if pts == 1 else "NÖTR" if pts == 0 else "TEMKİNLİ-NEGATİF" if pts == -1 else "RİSKTEN KAÇIŞ"), why


def _news_for(group: str, hours: float = 24) -> list[dict]:
    from app.services import news_feed
    now = time.time()
    out = []
    try:
        for n in news_feed.get_feed().snapshot(250)["items"]:
            if now - n["ts"] > hours * 3600:
                continue
            t = (n["title"] + " " + n.get("summary", "")).lower() + " "
            if any(k in t for k in KW[group]):
                pos, neg = sum(k in t for k in POS), sum(k in t for k in NEG)
                out.append({"title": n["title"], "source": n["source"], "link": n.get("link"), "ts": n["ts"], "tone": "olumlu" if pos > neg else "olumsuz" if neg > pos else "nötr"})
    except Exception:
        pass
    out.sort(key=lambda x: -x["ts"])
    return out[:6]


def _signals(markets: tuple[str, ...], n: int = 4) -> list[dict]:
    try:
        from app.services import horizon
        rows = []
        for r in horizon.get_scanner().snapshot()["rows"]:
            if r["market"] not in markets:
                continue
            best = None
            for tf, h in r["h"].items():
                if h.get("tier") == "confirmed" and h.get("bias") in ("BUY", "SELL") and (best is None or h["conf"] > best[1]["conf"]):
                    best = (tf, h)
            if best:
                c = best[1]["conf"]
                rows.append({"symbol": r["symbol"], "name": r.get("name"), "side": "AL" if best[1]["bias"] == "BUY" else "SAT", "tf": best[0], "conf": round(c * 100 if c <= 1 else c), "chg": r.get("chg")})
        rows.sort(key=lambda x: -x["conf"])
        return rows[:n]
    except Exception:
        return []


def _movers(terminal, market: str, n: int = 3) -> dict:
    try:
        rows = [r for r in terminal.scan_market(market) if r.get("change_pct") is not None]
        rows.sort(key=lambda r: r["change_pct"])
        pick = lambda r: {"symbol": r["symbol"], "chg": r["change_pct"], "price": r.get("price")}
        return {"up": [pick(r) for r in rows[-n:][::-1] if r["change_pct"] > 0], "down": [pick(r) for r in rows[:n] if r["change_pct"] < 0], "sim": any(r.get("simulated") for r in rows)}
    except Exception:
        return {"up": [], "down": [], "sim": False}


def _mk(m, k, label, fmt="{:,.2f}"):
    return ({"label": label, "value": fmt.format(m[k]["last"]), "chg": round(m[k]["chg"], 2)}) if k in m else None


def build(terminal, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    cal = fetch_calendar(now)
    m, msrc = _macro_rows(terminal)
    tone, tone_why = _tone(m)
    ev = cal["events"]
    high = [e for e in ev if e["impact"] == "High"]
    fed_ev = [e for e in ev if e["country"] == "USD" and any(k in e["title"].lower() for k in ("fomc", "fed", "powell", "interest rate", "federal funds"))]
    slides = []

    # 1 özet
    bl = [{"text": f"Piyasa tonu: {tone}", "why": "; ".join(tone_why) or "Makro referans verisi alınamadı — ton hesaplanamadı."}]
    if high:
        bl.append({"text": f"{len(high)} yüksek etkili veri/olay var: " + ", ".join(f"{e['time']} {e['ctry']} {e['title']}" for e in high[:4]), "why": "Yüksek etkili veriler anlık volatiliteyi artırır; açıklama saatlerinde işlem açmak risklidir."})
    else:
        bl.append({"text": "Bugün/yarın için yüksek etkili veri listede görünmüyor (veya takvim alınamadı).", "why": cal["error"] or "Takvim kaynağı: ForexFactory haftalık JSON."})
    slides.append({"id": "ozet", "icon": "🧭", "title": "Günün Özeti", "headline": tone, "metrics": [x for x in (_mk(m, "spx", "S&P 500"), _mk(m, "vix", "VIX"), _mk(m, "dxy", "DXY"), _mk(m, "us10y", "ABD 10Y %"), _mk(m, "gold", "Altın"), _mk(m, "oil", "Petrol")) if x], "bullets": bl, "src": f"makro: {msrc}"})

    # 2 takvim
    slides.append({"id": "takvim", "icon": "📅", "title": "Ekonomik Takvim", "headline": f"{len(ev)} önemli olay (bugün+yarın)", "events": ev[:14],
                   "bullets": [{"text": "Saatler sunucunun yerel saatidir; kaynak ForexFactory.", "why": "Beklenti (forecast) ile gerçekleşen sapması fiyat hareketini belirler; yalnız açıklanması değil, sürprizi önemlidir."}] if ev else [{"text": "Takvim alınamadı veya önemli olay yok.", "why": cal["error"] or "İnternet/kaynak erişimi kontrol edin."}], "src": "ForexFactory"})

    # 3 Fed
    fn = _news_for("fed")
    fb = []
    if "us10y" in m:
        c = m["us10y"]["chg"]; fb.append({"text": f"ABD 10 yıllık tahvil faizi %{m['us10y']['last']:.2f} ({c:+.1f}%)", "why": "Tahvil faizi piyasanın Fed beklentisini yansıtır; yükseliş = daha uzun süre yüksek faiz beklentisi."})
    if "dxy" in m:
        c = m["dxy"]["chg"]; fb.append({"text": f"Dolar endeksi {m['dxy']['last']:.2f} ({c:+.2f}%)", "why": "Faiz beklentisi yükselince dolar güçlenir; BIST ve kripto için genelde olumsuz."})
    for e in fed_ev[:3]:
        fb.append({"text": f"{e['day']} {e['time']} · {e['title']} (beklenti {e['forecast']}, önceki {e['previous']})", "why": e["why"] or "Fed ile ilgili takvim olayı."})
    if not fed_ev:
        fb.append({"text": "Takvimde bugün/yarın doğrudan Fed olayı görünmüyor.", "why": "Fed olmasa da CPI/istihdam gibi veriler faiz beklentisini değiştirir."})
    slides.append({"id": "fed", "icon": "🏦", "title": "Fed & Faiz", "headline": "Faiz beklentisi ve dolar", "bullets": fb, "news": fn, "src": "makro + takvim + RSS"})

    # 4 ABD
    mv = _movers(terminal, "us_equities")
    ub = []
    if "spx" in m:
        ub.append({"text": f"S&P 500 {m['spx']['last']:,.0f} ({m['spx']['chg']:+.2f}%)", "why": "Endeks yönü, bireysel hisse sinyallerinin ana arka planıdır."})
    if mv["up"]:
        ub.append({"text": "Yükselenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mv["up"]), "why": "Günün en güçlü hisseleri; haber/bilanço katalizörü olup olmadığına bakın."})
    if mv["down"]:
        ub.append({"text": "Düşenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mv["down"]), "why": "Zayıflık satıcı baskısına işaret eder; haber yoksa teknik bozulma olabilir."})
    slides.append({"id": "abd", "icon": "🇺🇸", "title": "ABD Piyasası", "headline": "Wall Street gündemi", "bullets": ub or [{"text": "ABD hisse verisi alınamadı.", "why": "Veri kaynağı bağlantısını kontrol edin."}], "news": _news_for("us"), "signals": _signals(("us_equities",)), "sim": mv["sim"], "src": "tarama + RSS"})

    # 5 BIST
    mb = _movers(terminal, "bist")
    bb = []
    if "xu100" in m:
        bb.append({"text": f"BIST 100 {m['xu100']['last']:,.0f} ({m['xu100']['chg']:+.2f}%)", "why": "Endeks yönü; küresel risk iştahı ve TL'deki hareketle birlikte okunmalı."})
    if "usdtry" in m:
        bb.append({"text": f"Dolar/TL {m['usdtry']['last']:.2f} ({m['usdtry']['chg']:+.2f}%)", "why": "TL'deki zayıflama ihracatçı/döviz gelirli hisseleri destekler, bankalar ve borçlu şirketleri baskılar."})
    if mb["up"]:
        bb.append({"text": "Yükselenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mb["up"]), "why": "Günün öncü hisseleri."})
    if mb["down"]:
        bb.append({"text": "Düşenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mb["down"]), "why": "Satış baskısı olan hisseler."})
    tr_ev = [e for e in ev if e["country"] == "TRY"]
    for e in tr_ev[:2]:
        bb.append({"text": f"{e['day']} {e['time']} · {e['title']}", "why": e["why"] or "Türkiye gündemi."})
    slides.append({"id": "bist", "icon": "🇹🇷", "title": "BİST", "headline": "Borsa İstanbul gündemi", "bullets": bb or [{"text": "BİST verisi alınamadı.", "why": "Veri kaynağı bağlantısını kontrol edin."}], "news": _news_for("bist"), "signals": _signals(("bist",)), "sim": mb["sim"], "src": "tarama + RSS"})

    # 6 Kripto
    mc = _movers(terminal, "crypto")
    cb = []
    if mc["up"]:
        cb.append({"text": "Yükselenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mc["up"]), "why": "Kripto 7/24 işlem görür; hareketler çoğunlukla dolar/faiz ve ETF akışı haberleriyle ilişkilidir."})
    if mc["down"]:
        cb.append({"text": "Düşenler: " + ", ".join(f"{x['symbol']} {x['chg']:+.1f}%" for x in mc["down"]), "why": "Zayıflık BTC dominansı veya genel risk-off ile birlikte geliyorsa piyasa geneli kaynaklıdır."})
    if "dxy" in m:
        cb.append({"text": f"DXY {m['dxy']['chg']:+.2f}% / VIX {m.get('vix', {}).get('chg', 0):+.1f}%", "why": "Güçlü dolar ve yüksek VIX kriptoyu tarihsel olarak baskılar (kesin kural değil)."})
    slides.append({"id": "kripto", "icon": "₿", "title": "Kripto", "headline": "Kripto piyasası", "bullets": cb or [{"text": "Kripto verisi alınamadı.", "why": "Veri kaynağı bağlantısını kontrol edin."}], "news": _news_for("crypto"), "signals": _signals(("crypto",)), "sim": mc["sim"], "src": "tarama + RSS"})

    # 7 riskler
    rb = [{"text": f"{e['day']} {e['time']} {e['ctry']} · {e['title']}", "why": e["why"] or "Yüksek etkili olay."} for e in high[:5]]
    rb.append({"text": "Açıklama saatlerinde spread genişler, fiyat boşluk bırakabilir.", "why": "Robotlar ve sinyaller bu pencerelerde daha yanıltıcı olabilir; paper hesapta bile pozisyon boyutunu küçük tutun."})
    rb.append({"text": "Bu sunum kural tabanlıdır: eşik ve anahtar kelimelerle üretilir.", "why": "Uzman/AI yorumu değildir; yatırım tavsiyesi değildir. Tüm işlemler sanal (paper)."})
    slides.append({"id": "risk", "icon": "🛡", "title": "Riskler & İzlenecekler", "headline": "Bugün dikkat", "bullets": rb, "src": "takvim"})

    sim = any(m_.get("sim") for m_ in m.values()) or msrc == "simulated"
    return {"date": now.astimezone().strftime("%Y-%m-%d"), "generated": now.timestamp(), "tone": tone, "slides": slides, "simulated": sim,
            "warnings": (["Makro/fiyat verisi SİMÜLASYON — sunumdaki fiyat yorumları gerçek değildir."] if sim else []) + ([f"Takvim alınamadı: {cal['error']}"] if cal["error"] else [])}


def get(terminal, date: str | None = None, refresh: bool = False) -> dict:
    """Günlük sunumu verir; bugünküsü 30 dk önbelleklenir ve gün boyu arşive yazılır (son 30 gün)."""
    store = terminal.store
    today = datetime.now().strftime("%Y-%m-%d")
    if date and date != today:
        d = store.get("brief", date)
        if not d:
            raise ValueError("Bu tarih için kayıtlı sunum yok")
        return d
    with _LOCK:
        d = store.get("brief", today)
        if refresh or not d or time.time() - d["generated"] > 1800:
            d = build(terminal)
            store.put("brief", today, d)
            idx = store.get("brief", "_index") or {"dates": []}
            idx["dates"] = sorted(set(idx["dates"] + [today]), reverse=True)[:30]
            store.put("brief", "_index", idx)
    return d


def dates(store) -> list[str]:
    return (store.get("brief", "_index") or {"dates": []})["dates"]


class Daily:
    """Arka plan: sunumu her gün otomatik hazırlar (uygulama açıkken 30 dk'da bir tazeler)."""

    def __init__(self, terminal):
        self.t = terminal
        self._th = None

    def start(self):
        if self._th:
            return
        self._th = threading.Thread(target=self._run, daemon=True, name="daily-brief")
        self._th.start()

    def _run(self):
        time.sleep(20)
        while True:
            try:
                get(self.t)
            except Exception:
                pass
            time.sleep(1800)
