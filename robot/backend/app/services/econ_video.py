"""Ekonomik takvime göre anlık video senaryosu (Yayın Odası).

Veri: ForexFactory haftalık takvim JSON'u (anahtarsız). Her olay için beklenti (forecast), önceki (previous) ve açıklandıysa gerçekleşen (actual).
Yorum KURAL TABANLIDIR (LLM değil): beklentinin üstü/altı için genel kabul gören "ne olabilir" senaryoları anlatılır; tahmin veya vaat yoktur.
Rakamlar yalnız takvimden ve fiyat serisinden gelir. Takvim alınamazsa video üretilmez (ECON_DEMO=1 yalnız deneme: örnek olay, her yerde ÖRNEK etiketi).
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from datetime import datetime

from app.services import content_agents as ca
from app.services import daily_brief as db

TTL = float(os.environ.get("ECON_TTL", "600"))          # takvimi kaç sn önbellekte tut
PRE_H = float(os.environ.get("ECON_PRE_H", "8"))         # açıklamadan kaç saat önce "beklenti" videosu
POST_H = float(os.environ.get("ECON_POST_H", "4"))       # açıklamadan kaç saat sonra "sonuç" videosu
DEMO = os.environ.get("ECON_DEMO", "0") == "1"
ENABLED = os.environ.get("ECON_CAL", "1") != "0"
SOURCE = None   # test için: () -> list[dict] (ham olay listesi)

_LOCK = threading.Lock()
_CACHE: dict = {"t": 0.0, "events": [], "err": None}

# para birimi → fiyat grafiği adayları (piyasa, sembol, ad); ilk çalışan kullanılır
PAIR = {
    "USD": [("forex", "EURUSD", "Euro dolar"), ("indices", "^GSPC", "S&P 500")],
    "EUR": [("forex", "EURUSD", "Euro dolar")],
    "GBP": [("forex", "GBPUSD", "Sterlin dolar"), ("forex", "EURUSD", "Euro dolar")],
    "JPY": [("forex", "USDJPY", "Dolar yen"), ("forex", "EURUSD", "Euro dolar")],
    "TRY": [("forex", "USDTRY", "Dolar Türk lirası"), ("forex", "EURUSD", "Euro dolar")],
}
DEFAULT_PAIR = [("indices", "^GSPC", "S&P 500"), ("forex", "EURUSD", "Euro dolar")]

# kategori: (anahtar kelimeler, ters mi (yüksek = zayıf), tür)
CATS = [
    ("rate", ("rate decision", "interest rate", "fomc statement", "federal funds", "one-week repo", "main refinancing", "official bank rate", "cash rate", "policy rate"), False),
    ("inflation", ("cpi", "consumer price", "inflation", "ppi", "pce", "price index", "tüfe"), False),
    ("jobs_inv", ("unemployment", "jobless", "claimant"), True),
    ("jobs", ("non-farm", "nonfarm", "employment change", "adp", "payroll", "jolts", "average hourly"), False),
    ("growth", ("gdp", "pmi", "ism", "retail sales", "consumer confidence", "consumer sentiment", "industrial production", "durable goods", "housing", "trade balance", "gsyh"), False),
    ("oil_inv", ("crude oil inventories", "crude", "eia"), True),
    ("speech", ("speaks", "speech", "press conference", "testif", "minutes", "chair", "powell", "lagarde", "bailey", "ueda"), False),
]
CAT_TR = {"rate": "faiz kararı", "inflation": "enflasyon verisi", "jobs": "istihdam verisi", "jobs_inv": "işsizlik verisi", "growth": "büyüme/aktivite verisi", "oil_inv": "petrol stok verisi", "speech": "merkez bankası konuşması", "other": "ekonomik veri"}


def _num(x) -> float | None:
    """'0.3%', '215K', '-1.2M', '4.25|4.5' (ilk sayı), '2.1B' → float. Boş veya sayı olmayan → None."""
    if x is None:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(x).replace(" ", ""))
    if not m:
        return None
    v = float(m.group(0).replace(",", "."))
    s = str(x).upper()
    return v * (1e3 if s.rstrip("%").endswith("K") else 1e6 if s.rstrip("%").endswith("M") else 1e9 if s.rstrip("%").endswith("B") else 1.0)


def category(title: str) -> tuple[str, bool]:
    t = (title or "").lower()
    for name, keys, inv in CATS:
        if any(k in t for k in keys):
            return name, inv
    return "other", False


def _eid(ev: dict) -> str:
    return hashlib.md5(f"{int(ev['ts'])}|{ev['title']}|{ev['country']}".encode()).hexdigest()[:10]


def _demo_events(now: float) -> list[dict]:
    t = lambda h: datetime.fromtimestamp(now + h * 3600).astimezone()  # noqa: E731
    mk = lambda h, c, title, imp, f, p, a=None: {"title": title, "country": c, "impact": imp, "forecast": f, "previous": p, "actual": a or "", "date": t(h).isoformat(), "demo": True}  # noqa: E731
    return [mk(2.0, "USD", "CPI m/m", "High", "0.3%", "0.2%"), mk(5.0, "EUR", "ECB Main Refinancing Rate", "High", "2.15%", "2.15%"),
            mk(-1.0, "USD", "Non-Farm Employment Change", "High", "150K", "180K", "212K")]


def _raw() -> tuple[list[dict], str | None]:
    if SOURCE:
        return SOURCE(), None
    if DEMO:
        return _demo_events(time.time()), None
    ev, errs = [], []
    urls = list(db.CAL_URLS) + [u.replace("nfs.faireconomy.media", "cdn-nfs.faireconomy.media") for u in db.CAL_URLS]
    got = set()
    for u in urls:
        k = "next" if "nextweek" in u else "this"
        if k in got:
            continue
        for attempt in (0, 1):
            try:
                import json as _j, urllib.request as _u
                req = _u.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept": "application/json,text/plain,*/*", "Referer": "https://www.forexfactory.com/"})
                with _u.urlopen(req, timeout=8) as r:  # noqa: S310 - sabit https
                    ev += _j.loads(r.read().decode("utf-8", "replace"))
                got.add(k); break
            except Exception as exc:  # noqa: BLE001
                errs.append(f"{u.split('/')[2]}/{u.rsplit('/', 1)[1]}: {type(exc).__name__} {str(exc)[:60]}")
                if "429" in str(exc):
                    break
                time.sleep(0.5)
    if ev:
        _save_disk(ev)
        return ev, None
    old = _load_disk()
    if old:
        return old, "Canlı takvim alınamadı, son başarılı kayıt kullanılıyor (" + "; ".join(errs[-2:]) + ")"
    return [], "; ".join(errs[-3:]) or "kaynak yanıt vermedi"


def _disk_path():
    from pathlib import Path
    return Path(os.environ.get("ECON_CACHE", str(Path(__file__).resolve().parents[2] / "econ_calendar_cache.json")))


def _save_disk(ev):
    try:
        import json as _j
        _disk_path().write_text(_j.dumps({"t": time.time(), "ev": ev}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _load_disk():
    try:
        import json as _j
        d = _j.loads(_disk_path().read_text(encoding="utf-8"))
        return d["ev"] if time.time() - d["t"] < 7 * 86400 else []
    except Exception:  # noqa: BLE001
        return []


def events(force: bool = False) -> dict:
    """Haftanın Yüksek/Orta etkili olayları, zamana göre sıralı (önbellekli). Hata: events boş + error."""
    if not ENABLED:
        return {"events": [], "error": "ECON_CAL=0: takvim kapalı", "demo": False}
    with _LOCK:
        if not force and time.time() - _CACHE["t"] < (TTL if _CACHE["events"] else min(TTL, 300)) and _CACHE["t"]:
            return {"events": _CACHE["events"], "error": _CACHE["err"], "demo": DEMO}
    raw, err = _raw(); out = []
    for e in raw:
        try:
            dt = datetime.fromisoformat(e["date"]).astimezone()
        except Exception:  # noqa: BLE001
            continue
        imp = e.get("impact", "")
        if imp not in ("High", "Medium"):
            continue
        title = e.get("title") or ""; cur = e.get("country") or ""
        ev = {"ts": dt.timestamp(), "time": dt.strftime("%H:%M"), "date": dt.strftime("%d.%m"), "country": cur, "ctry": db.CTRY.get(cur, cur), "title": title, "impact": imp, "impact_tr": db.IMPACT_TR.get(imp, imp),
              "forecast": (e.get("forecast") or "").strip(), "previous": (e.get("previous") or "").strip(), "actual": (e.get("actual") or "").strip(), "why": db._why(title), "demo": bool(e.get("demo"))}
        ev["id"] = _eid(ev); out.append(ev)
    out.sort(key=lambda x: (x["ts"], 0 if x["impact"] == "High" else 1))
    with _LOCK:
        _CACHE.update(t=time.time(), events=out, err=err)
    return {"events": out, "error": err, "demo": DEMO}


def find(eid: str) -> dict | None:
    return next((e for e in events()["events"] if e["id"] == eid), None)


# ---------------- yorum (kural tabanlı)
def _rel(cur: str, cat: str, hot: bool) -> tuple[str, list[str]]:
    """hot=True: gerçekleşen beklentinin ÜSTÜNDE (ters kategorilerde 'güçlü' anlamı tersine döner → çağıran halleder). Dönen: (cümle, izlenecek varlıklar)."""
    c = db.CTRY.get(cur, cur)
    if cur == "USD":
        up = "dolar güçlenebilir; altın, hisse ve kripto baskı altında kalabilir" ; dn = "dolar zayıflayabilir; altın, hisse ve kripto nefes alabilir"
        w = ["EURUSD", "Altın", "S&P 500", "Bitcoin"]
    else:
        up = f"{c} para birimi güçlenebilir (dolar karşısında)"; dn = f"{c} para birimi zayıflayabilir (dolar karşısında)"
        w = [{"EUR": "EURUSD", "GBP": "GBPUSD", "JPY": "USDJPY", "TRY": "USDTRY"}.get(cur, "ilgili parite"), "yerel endeks"]
    return (up if hot else dn), w


def analyze(ev: dict) -> dict:
    """Olayın beklenti analizi: sayı karşılaştırması + senaryolar (+ açıklandıysa sürpriz). Tahmin değil, kural okumasıdır."""
    cat, inv = category(ev["title"]); f, p, a = _num(ev["forecast"]), _num(ev["previous"]), _num(ev["actual"]); cur = ev["country"]
    out = {"cat": cat, "cat_tr": CAT_TR.get(cat, "ekonomik veri"), "inverse": inv, "forecast": ev["forecast"], "previous": ev["previous"], "actual": ev["actual"], "numeric": f is not None}
    out["exp_vs_prev"] = None if f is None or p is None else ("yüksek" if f > p else "düşük" if f < p else "aynı")
    # "beklentinin üstü" para birimi için güçlü mü? ters kategorilerde (işsizlik, stok) üst = zayıf
    strong_up = not inv and cat != "other"
    hot_t, w = _rel(cur, cat, strong_up); cold_t, _ = _rel(cur, cat, not strong_up)
    out["watch"] = w
    out["if_above"] = f"Beklentinin üstünde gelirse: {hot_t}." if cat != "other" and f is not None else None
    out["if_below"] = f"Beklentinin altında gelirse: {cold_t}." if cat != "other" and f is not None else None
    if cat == "speech" or f is None:
        out["if_above"] = out["if_below"] = None
        out["tone"] = "Sayısal beklenti yok: asıl etki ton ve ifadelerden gelir. Sert (şahin) ton para birimini destekler, yumuşak (güvercin) ton riskli varlıklara nefes verir."
    if a is not None and f is not None:
        diff = a - f; base = abs(f) if f else 1.0; pct = diff / base * 100 if f else 0.0
        out["surprise"] = "paralel" if abs(diff) < 1e-9 or abs(pct) < 3 else ("üstünde" if diff > 0 else "altında"); out["surprise_pct"] = round(pct, 1)
        above = diff > 0; strong = (above and not inv) or (not above and inv)
        out["reading"] = None if out["surprise"] == "paralel" or cat == "other" else (_rel(cur, cat, strong)[0])
    return out


# ---------------- zamanlama
def due(done: set[str], now: float | None = None) -> tuple[dict, str] | None:
    """Şimdi video yapılması gereken olay: önce yeni açıklananlar ('post'), sonra yaklaşanlar ('pre'). done: işlenmiş anahtarlar. → (olay, mod) veya None."""
    now = now or time.time(); evs = events()["events"]
    post = [e for e in evs if e["actual"] and 0 <= now - e["ts"] <= POST_H * 3600 and f"{e['id']}:post" not in done]
    if post:
        return max(post, key=lambda e: (e["impact"] == "High", e["ts"])), "post"
    pre = [e for e in evs if not e["actual"] and 0 < e["ts"] - now <= PRE_H * 3600 and f"{e['id']}:pre" not in done]
    if pre:
        return min(pre, key=lambda e: (0 if e["impact"] == "High" else 1, e["ts"])), "pre"
    return None


def upcoming(limit: int = 14, now: float | None = None) -> dict:
    """Arayüz için: yaklaşan/yeni olaylar + analiz."""
    now = now or time.time(); r = events(); rows = []
    for e in r["events"]:
        if e["ts"] < now - POST_H * 3600:
            continue
        if len(rows) >= limit:
            break
        rows.append({**e, "an": analyze(e), "phase": "post" if e["actual"] else "pre", "mins": round((e["ts"] - now) / 60)})
    return {"events": rows, "error": r["error"], "demo": r["demo"], "now": now}


# ---------------- senaryo
def _series(ev: dict) -> tuple[list[float], str, str, str, bool]:
    from app.services import market_story as ms
    last = None
    for mk, sym, name in PAIR.get(ev["country"], DEFAULT_PAIR):
        try:
            c, _h, _l, sim = ms.get_ohlc(None, mk, sym, "1h"); s = [float(x) for x in c[-ms.N:]]
            return s, sym, name, mk, sim
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise ValueError(f"fiyat serisi alınamadı: {last}")


def _fmt(x: float) -> str:
    return f"{x:,.4f}" if abs(x) < 10 else f"{x:,.2f}"


def _when(ev: dict, now: float) -> str:
    m = (ev["ts"] - now) / 60
    if m <= 0:
        return "Az önce"
    if m < 90:
        return f"Yaklaşık {max(1, round(m))} dakika sonra"
    if m < 24 * 60 and datetime.fromtimestamp(ev["ts"]).date() == datetime.fromtimestamp(now).date():
        return "Bugün"
    return "Yarın" if m < 48 * 60 else f"{ev['date']} tarihinde"


def build_story(ev: dict, mode: str, now: float | None = None) -> dict:
    """Video senaryosu: market_story.build ile aynı şekil (sym, hook, series, lines, phases, chips, end_title...). mode: 'pre' (beklenti) | 'post' (sonuç)."""
    now = now or time.time(); an = analyze(ev); s, sym, pname, mk, sim = _series(ev); n = len(s) - 1
    sim = sim or ev.get("demo", False)
    ctry, title = ev["ctry"], ev["title"]; name = f"{ctry} {title}"
    chg24 = (s[-1] / s[max(0, n - 24)] - 1) * 100 if s[max(0, n - 24)] else 0.0; chg3 = (s[-1] / s[max(0, n - 3)] - 1) * 100 if s[max(0, n - 3)] else 0.0
    lines: list[tuple[str, str, str]] = []; ph: list[dict] = []
    end = {"i0": n, "i1": n, "pct": ""}

    def add(text, label, color, **kw):
        lines.append(("narrator", "", text)); ph.append({**end, "label": label, "color": color, **kw})
    add(f"{_when(ev, now) if mode == 'pre' else 'Az önce'} {ctry} için {title} {'açıklanıyor' if mode == 'pre' else 'açıklandı'}. Etki seviyesi {ev['impact_tr'].lower()}.", f"{ev['country']} · {ev['time']}", "#38bdf8")
    hot_c = "#22c55e"; cold_c = "#ef4444"
    if mode == "pre":
        if an["numeric"]:
            cmp_ = {"yüksek": "önceki değerden yüksek", "düşük": "önceki değerden düşük", "aynı": "önceki değerle aynı", None: "önceki değer yok"}[an["exp_vs_prev"]]
            add(f"Piyasa beklentisi {ev['forecast']}, önceki değer {ev['previous'] or 'yok'}. Yani beklenti {cmp_}.", "BEKLENTİ", "#38bdf8")
        else:
            add("Bu olayda sayısal bir beklenti yok. Piyasa ton ve açıklamalara bakacak.", "BEKLENTİ YOK", "#f59e0b")
        add(ev["why"] or f"Bu bir {an['cat_tr']}; beklentiden sapma fiyatı hareketlendirebilir.", "NEDEN ÖNEMLİ", "#a78bfa")
        if an.get("if_above"):
            add(an["if_above"], "ÜSTÜNDE", hot_c); add(an["if_below"], "ALTINDA", cold_c)
        elif an.get("tone"):
            add(an["tone"], "TON", "#f59e0b")
        add(f"Grafikte {pname}: şu an {_fmt(s[-1])}, son yirmi dört saatte yüzde {chg24:+.2f}. Veri saatinde fiyat sıçrayabilir.", "FİYAT", "#38bdf8", i0=max(0, n - 24), i1=n, pct=f"%{chg24:+.2f}")
        add(f"İzlenecekler: {', '.join(an['watch'])}. Asıl önemli olan rakamın kendisi değil, beklentiye göre sürpriz. Veri saatinde spread açılabilir.", "İZLE", "#a78bfa")
        hook = f"{ctry} {title} geliyor: beklenti {ev['forecast'] or 'belirsiz'}. Piyasa ne bekliyor?"
        chips = [(f"BEKLENTİ {ev['forecast'] or '—'}", "#38bdf8"), (f"ÖNCEKİ {ev['previous'] or '—'}", "#94a3b8")]; end_t = f"BEKLENTİ: {ev['forecast'] or '—'}"; side = 0
        end_sub = f"Önceki {ev['previous'] or '—'}. Kural okuması; yatırım tavsiyesi değildir."
    else:
        add(f"Gerçekleşen {ev['actual']}, beklenti {ev['forecast'] or 'yok'}, önceki {ev['previous'] or 'yok'}.", "GERÇEKLEŞEN", "#38bdf8")
        sp = an.get("surprise")
        if sp:
            txt = {"paralel": "Veri beklentiyle paralel geldi; sürpriz küçük.", "üstünde": f"Veri beklentinin yüzde {abs(an['surprise_pct']):.0f} üstünde geldi.", "altında": f"Veri beklentinin yüzde {abs(an['surprise_pct']):.0f} altında geldi."}[sp]
            add(txt, "SÜRPRİZ: " + sp.upper(), "#f59e0b" if sp == "paralel" else hot_c if sp == "üstünde" else cold_c)
            if an.get("reading"):
                add(f"Genel kural: {an['reading']}. Bu bir okuma; fiyat başka etkilerle farklı davranabilir.", "OKUMA", "#a78bfa")
        else:
            add("Sayısal beklenti olmadığı için sürpriz hesaplanamadı.", "SÜRPRİZ YOK", "#f59e0b")
        add(f"Grafikte {pname}: şu an {_fmt(s[-1])}; son üç saatte yüzde {chg3:+.2f}. Tek veri trend değildir.", "FİYAT TEPKİSİ", "#38bdf8", i0=max(0, n - 3), i1=n, pct=f"%{chg3:+.2f}")
        add(f"İzlenecekler: {', '.join(an['watch'])}. Birazdan gelen açıklamalar ve konuşmalar tonu değiştirebilir.", "İZLE", "#a78bfa")
        hook = f"{ctry} {title} açıklandı: {ev['actual']}. Beklenti {ev['forecast'] or 'yoktu'}."
        up = sp == "üstünde"; side = 0 if sp in (None, "paralel") else (1 if (up and not an["inverse"]) or (not up and an["inverse"]) else -1)
        chips = [(f"GERÇEK {ev['actual']}", "#38bdf8"), (f"BEKLENTİ {ev['forecast'] or '—'}", "#94a3b8")] + ([(f"SÜRPRİZ: {sp.upper()}", "#f59e0b")] if sp else []); end_t = f"GERÇEKLEŞEN: {ev['actual']}"
        end_sub = f"Beklenti {ev['forecast'] or '—'}, önceki {ev['previous'] or '—'}. Yatırım tavsiyesi değildir."
    add("Yatırım tavsiyesi değildir.", "TAVSİYE DEĞİL", "#94a3b8")
    if sim:
        end_sub += " Örnek veri." if ev.get("demo") else " Fiyat grafiği SİMÜLASYON."
    flagged = [m for _a, _n, t in lines for m in ca._check(t)] + ca._check(hook)
    return {"sym": sym, "name": name, "hook": hook, "series": s, "side": side, "lines": lines, "phases": ph, "levels": {}, "chips": chips, "end_title": end_t, "end_sub": end_sub, "sim": sim,
            "mode": mode, "event": ev["id"], "analysis": an, "flagged": flagged, "market": mk}


def frame(st: dict, host: dict) -> tuple[list, list]:
    """Sunucu selamı ve vedası ekler (olay temalı). Grafik ve fazlar hizalı kalır; uyarı satırı sonda."""
    from app.services import personas
    lines = list(st["lines"]); ph = list(st["phases"]); n = len(st["series"]) - 1
    lines.insert(0, ("narrator", "", f"Selam, ben {host['first']}! Ekonomi takvimine birlikte bakıyoruz: {st['name']}."))
    ph.insert(0, {"i0": 0, "i1": n, "pct": "", "label": "EKONOMİ TAKVİMİ", "color": "#38bdf8"})
    if len(lines) > 2:
        lines.insert(len(lines) - 1, ("narrator", "", personas.farewell(host))); ph.insert(len(ph) - 1, {**ph[-1], "label": "GÖRÜŞÜRÜZ", "color": "#38bdf8"})
    return lines, ph


def status(done: set[str] | None = None) -> dict:
    """Neden video çıkmıyor? Panelde gösterilen tanı bilgisi."""
    r = events(); now = time.time(); evs = r["events"]
    nxt = next((e for e in evs if e["ts"] > now), None)
    return {"enabled": ENABLED, "count": len(evs), "error": r["error"], "demo": r["demo"], "fetched": _CACHE["t"] or None, "pre_h": PRE_H, "post_h": POST_H,
            "next": {"title": f"{nxt['ctry']} {nxt['title']}", "in_min": round((nxt["ts"] - now) / 60), "id": nxt["id"]} if nxt else None,
            "due": bool(due(done or set(), now))}
