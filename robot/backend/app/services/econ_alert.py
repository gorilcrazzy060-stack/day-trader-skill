"""Fed faizi ve önemli ekonomik veriler: Telegram'a önceden haber, açıklanınca sonuç.
Saat, beklenti ve önceki değer ekonomik takvimden gelir; takvim açıklanan değeri vermez. Sonuç bu yüzden yalnız resmî kaynaktan okunur:
Fed kararı federalreserve.gov, Türkiye kararı ve toplantı günleri tcmb.gov.tr, Türkiye enflasyonu TÜİK, ABD enflasyon ve istihdam ABD istatistik kurumu (BLS). Kaynağı okunamayan sonuç yazılmaz, tahmin edilmez."""
from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from app.services import econ_video as ev
from app.services.trade_messages import SIGN, n as tr

LEAD, DAY = 3600, 86400                       # 1 saat önce; Fed için bir de 1 gün önce
RESULT_WAIT = 45 * 60                          # sonuç bu süre içinde gelmezse aranmaz
FED = "https://www.federalreserve.gov"
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_TRIES = (20, 60, 120, 240, 420, 720, 1200, 1800, 2500)   # BLS günde 25 istek verir: açıklamadan sonraki saniyeler
FLAG = {"USD": "🇺🇸", "EUR": "🇪🇺", "GBP": "🇬🇧", "JPY": "🇯🇵", "TRY": "🇹🇷"}
TCMB = "https://www.tcmb.gov.tr"
PPK = TCMB + "/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/PPK/"
DUY = TCMB + "/wps/wcm/connect/tr/tcmb+tr/main+menu/duyurular/basin/{}/duy{}"
AYLAR = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık")
PPK_2027 = ((1, 21), (3, 18), (4, 22), (6, 10), (7, 22), (9, 16), (10, 21), (12, 16))     # resmî takvim; karar saat 14.00'te yayımlanır
TUIK = "https://veriportali.tuik.gov.tr"
FED_NAMES = ("federal funds rate", "fomc statement")
NAMES = [("federal funds rate", "Fed faiz kararı"), ("fomc statement", "Fed karar metni"), ("fomc economic projections", "Fed ekonomik tahminleri"), ("fomc meeting minutes", "Fed toplantı tutanakları"),
         ("fed chair", "Fed başkanı konuşuyor"), ("core cpi m/m", "Çekirdek enflasyon (aylık)"), ("core cpi y/y", "Çekirdek enflasyon (yıllık)"), ("turkish cpi", "Türkiye enflasyonu (TÜFE)"), ("cpi m/m", "Enflasyon (aylık)"), ("cpi y/y", "Enflasyon (yıllık)"),
         ("adp non-farm", "Özel sektör istihdamı (ADP)"), ("non-farm employment change", "Tarım dışı istihdam"), ("average hourly earnings", "Ortalama saatlik kazanç (aylık)"), ("unemployment rate", "İşsizlik oranı"),
         ("unemployment claims", "Haftalık işsizlik başvuruları"), ("core pce price index", "Fed'in izlediği enflasyon (çekirdek PCE)"), ("core ppi", "Çekirdek üretici fiyatları (aylık)"), ("ppi m/m", "Üretici fiyatları (aylık)"),
         ("gdp price index", "Büyüme verisinin fiyat endeksi"), ("gdp", "Ekonomik büyüme"), ("ism manufacturing pmi", "Sanayi endeksi (ISM)"), ("ism services pmi", "Hizmet endeksi (ISM)"), ("core retail sales", "Çekirdek perakende satışlar"),
         ("retail sales", "Perakende satışlar"), ("jolts", "Açık iş sayısı (JOLTS)"), ("consumer confidence", "Tüketici güveni"), ("main refinancing rate", "Avrupa Merkez Bankası faiz kararı"), ("official bank rate", "İngiltere Merkez Bankası faiz kararı"),
         ("boj policy rate", "Japonya Merkez Bankası faiz kararı"), ("monetary policy statement", "Merkez bankası karar metni"), ("one-week repo", "TCMB faiz kararı"), ("flash manufacturing pmi", "Sanayi PMI (öncü)"), ("flash services pmi", "Hizmet PMI (öncü)")]
# başlık → (BLS serisi, hesap, verinin kaç ay öncesine ait olduğu)
SERIES = {"cpi m/m": ("CUSR0000SA0", "mm", 1), "core cpi m/m": ("CUSR0000SA0L1E", "mm", 1), "cpi y/y": ("CUUR0000SA0", "yy", 1), "core cpi y/y": ("CUUR0000SA0L1E", "yy", 1),
          "non-farm employment change": ("CES0000000001", "diff", 1), "unemployment rate": ("LNS14000000", "level", 1), "average hourly earnings m/m": ("CES0500000003", "mm", 1),
          "ppi m/m": ("WPSFD4", "mm", 1), "jolts job openings": ("JTS000000000000000JOL", "mn", 2)}
_FRAC = r"(\d+(?:\.\d+)?(?:-\d/\d)?|\d/\d)"
_tries: dict[str, int] = {}
_fed_at = 0.0
_tc = {"at": 0.0, "day": None, "meet": {2027: [(2027, *d) for d in PPK_2027]}, "rate": "", "skip": set()}
_tf = {"at": 0.0, "day": None, "next": (2027, 1, 4), "last": None}       # sıradaki günü her bülten kendisi yazar
src: dict[str, str] = {}                       # kaynakların son durumu (sağlık sayfasında görünür)
_th: threading.Thread | None = None


def _get(url: str, data: dict | None = None, raw: bool = False):
    q = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers={"User-Agent": "Mozilla/5.0 (compatible; GlobalAITrading)", **({"Content-Type": "application/json"} if data else {})})
    with urllib.request.urlopen(q, timeout=12) as r:  # noqa: S310 (sabit resmî adresler)
        b = r.read(6_000_000 if raw else 2_000_000)
        return b if raw else b.decode("utf-8", "replace")


# ------------------------------------------------------------------ olaylar
def name(title: str) -> str:
    t = title.lower()
    return next((v for k, v in NAMES if k in t), title)


def is_fed(e: dict) -> bool:
    return e["country"] == "USD" and any(k in e["title"].lower() for k in FED_NAMES)


def important(e: dict) -> bool:
    if e["country"] not in FLAG or "press conference" in e["title"].lower():
        return False
    cat = ev.category(e["title"])[0]
    return cat == "rate" or e["impact"] == "High" and (cat != "speech" or e["country"] == "USD")


def groups(rows: list[dict]) -> list[dict]:
    """Aynı ülkenin aynı dakikada açıklanan verileri tek mesajdır."""
    out: dict[str, dict] = {}
    for e in rows:
        if important(e):
            g = out.setdefault(f"{e['country']}:{int(e['ts'])}", {"key": f"{e['country']}:{int(e['ts'])}", "ts": e["ts"], "country": e["country"], "ctry": e["ctry"], "items": []})
            g["items"].append(e)
    for g in out.values():
        num = [e for e in g["items"] if e["forecast"] or e["previous"]]
        g["items"] = num or g["items"][:1]            # sayısı olmayan karar metni, sayının yanında ayrıca yazılmaz
        g["fed"] = any(is_fed(e) for e in g["items"])
        g["items"].sort(key=lambda e: not is_fed(e))
        g["tcmb"] = any(e.get("tcmb") for e in g["items"])
        g["tufe"] = any(e.get("tufe") for e in g["items"])
        g["title"] = name(g["items"][0]["title"])
        g["result"] = g["fed"] or g["tcmb"] or g["tufe"] or any(_series(e) for e in g["items"])
    return sorted(out.values(), key=lambda g: g["ts"])


def _series(e: dict):
    return SERIES.get(e["title"].lower().strip()) if e["country"] == "USD" else None


# ------------------------------------------------------------------ yazım
def val(s: str) -> str:
    """'4.25%' → '%4,25', '215K' → '215 bin', '7.66M' → '7,66 milyon'."""
    m = re.fullmatch(r"\s*([<>]?)(-?)(\d+(?:\.\d+)?)\s*([%KMBT]?)\s*", s or "")
    if not m:
        return s or "yok"
    lt, neg, num, u = m.groups()
    num = num.replace(".", ",")
    return f"{lt}{neg}%{num}" if u == "%" else f"{lt}{neg}{num}" + {"K": " bin", "M": " milyon", "B": " milyar", "T": " trilyon"}.get(u, "")


def when(ts: float, now: float) -> str:
    from app.services import market_card as mc
    tz = mc.now().tzinfo
    d, t = datetime.fromtimestamp(ts, tz), datetime.fromtimestamp(now, tz)
    day = "bugün" if d.date() == t.date() else "yarın" if d.date() == (t + timedelta(days=1)).date() else f"{d:%d.%m}"
    return f"{day} {d:%H:%M}, Türkiye saati"


def _line(e: dict) -> str:
    return f"• {name(e['title'])}" + (f": {e['now']}" if e.get("now") else f": beklenti {val(e['forecast'])}, önceki {val(e['previous'])}" if e["forecast"] or e["previous"] else "")


# ------------------------------------------------------------------ neyi etkiler: BUY / SELL
BANKA, ABD = "bankalar (GARAN, AKBNK, YKBNK, ISCTR)", "Bitcoin, Nasdaq, S&P 500, teknoloji hisseleri (NVDA, TSLA)"


def etki(e: dict, above: bool) -> tuple[str, str]:
    """(BUY, SELL): sonuç beklentinin üstünde ya da altında gelirse olağan yön. Fiyatın ne yapacağını bilmez; bilinen ilişkiyi söyler."""
    cat, inv = ev.category(e["title"])
    c, hot = e["country"], above != inv
    if cat in ("other", "speech", "oil_inv"):
        return "", ""
    if c == "TRY":
        if cat == "rate":
            return ("", f"BIST 100, {BANKA}, EKGYO, Dolar/TL, gram altın") if above else (f"BIST 100, {BANKA}, EKGYO, Dolar/TL, gram altın", "")
        a, b = "Dolar/TL, gram altın", f"BIST 100, {BANKA}, EKGYO"
        return (a, b) if above else (b, a)
    if c == "USD":
        a, b = "Dolar", "Altın" if cat == "growth" else "Altın, " + ABD
        return (a, b) if hot else (b, a)
    p = {"EUR": "EUR/USD", "GBP": "GBP/USD", "JPY": "USD/JPY"}[c]
    return (p, "") if hot != (c == "JPY") else ("", p)


def _bs(buy: str, sell: str) -> list[str]:
    return ([f"🟢 BUY: {buy}"] if buy else []) + ([f"🔴 SELL: {sell}"] if sell else [])


def senaryo(g: dict) -> list[dict]:
    """Beklentiden yüksek ve düşük gelirse; sayısı olmayan olayda boş."""
    e = next((x for x in g["items"] if (x["forecast"] or x["country"] == "TRY") and any(etki(x, True))), None)
    return [{"t": f"Beklentiden {w} gelirse", "l": _bs(*etki(e, up))} for w, up in (("yüksek", True), ("düşük", False))] if e else []


def _sen(g: dict) -> list[str]:
    return [x for s in senaryo(g) for x in ("", s["t"] + ":", *s["l"])]


def _geldi(e: dict, a: float | None, f: float | None, pay: float) -> list[str]:
    """Açıklanan sayı beklentiyle karşılaştırılır; beklenti yoksa yön yazılmaz."""
    if a is None or f is None:
        return []
    if abs(a - f) < pay:
        return ["", "Beklendiği gibi geldi, etkisi sınırlı kalabilir."]
    return ["", f"Beklentinin {'üstünde' if a > f else 'altında'} geldi. Olası etki:", *_bs(*etki(e, a > f))]


# Goril'in o varlıklardaki kendi yönü: arka planda sırayla hesaplanır, ekran ve mesaj hazır olanı okur
YON = {"TRY": (("BIST 100", "indices", "XU100"), ("GARAN", "bist", "GARAN"), ("AKBNK", "bist", "AKBNK"), ("EKGYO", "bist", "EKGYO"), ("Dolar/TL", "forex", "USDTRY")),
       "USD": (("Altın", "forex", "XAUUSD"), ("Bitcoin", "crypto", "BTC/USDT"), ("Nasdaq", "indices", "^IXIC"), ("S&P 500", "indices", "^GSPC"), ("NVDA", "us_equities", "NVDA"))}
_yon: dict[str, tuple[float, str]] = {}
_yon_at = 0.0


def yon_tick(now: float) -> None:
    """Zayıf sunucuyu yormamak için 90 saniyede bir tek varlık."""
    global _yon_at
    if now - _yon_at < 90:
        return
    _yon_at = now
    from app.services import goril_spiker
    if goril_spiker._S["busy"]:                  # video çizilirken işlemci ona kalır
        return
    n, m, sym = min((x for v in YON.values() for x in v), key=lambda x: _yon.get(x[0], (0, ""))[0])
    side = ""
    try:
        from app.services import agent_desk
        d = agent_desk.run(m, sym, "1h")
        side = "" if d["simulated"] else d["side"]
    except Exception:  # noqa: BLE001 (o piyasanın verisi yok: listede yer almaz)
        pass
    _yon[n] = (now, side)


def yonler(curs, now: float) -> list[str]:
    got = [(n, _yon[n][1]) for c in YON if c in curs for n, _, _ in YON[c] if n in _yon and now - _yon[n][0] < 2 * 3600]
    return [f"{t}: " + ", ".join(v) for t, k in (("🟢 BUY yönü", "LONG"), ("🔴 SELL yönü", "SHORT"), ("⚪ HOLD, yön yok", "FLAT")) if (v := [n for n, x in got if x == k])]


def _simdi(curs, now: float) -> list[str]:
    y = yonler(curs, now)
    return ["", "Goril grafiklerde şu an ne görüyor:", *y] if y else []


def pre_text(g: dict, now: float) -> str:
    left = max(1, round((g["ts"] - now) / 60))
    head = f"{left} dakika sonra" if left < 90 else f"{round(left / 60)} saat sonra"
    out = [f"{'🏦' if g['fed'] or g['tcmb'] else '⏰'} {head}: {g['title']}", f"{FLAG[g['country']]} {g['ctry']}, {when(g['ts'], now)}", "", *map(_line, g["items"][:5])]
    out += _sen(g) + _simdi({g["country"]}, now)
    out += ["", "Bu saatte fiyatlar sert oynayabilir, yönler kesin değildir." + (" Sonuç açıklanınca buraya yazacağım." if g["result"] else "")]
    return "\n".join([*out, "", SIGN])


def outcome(e: dict, actual: str) -> tuple[str, list[str]]:
    """(beklentiye göre sonuç, olası BUY / SELL). Yüzdelerde birebir, büyük sayılarda %3 payla karşılaştırılır."""
    a, f = ev._num(actual), ev._num(e["forecast"])
    if a is None or f is None:
        return "", []
    if abs(a - f) < 1e-9 or "%" not in actual and abs(a - f) <= abs(f) * .03:
        return "beklendiği gibi", []
    up = a > f
    return "beklentinin üstünde" if up else "beklentinin altında", _bs(*etki(e, up))


def _effect(t: list[str]) -> list[str]:
    return ["", "Olası etki:", *t] if t else []


# ------------------------------------------------------------------ Fed kararı
def _pct(s: str) -> float:
    whole, _, frac = s.rpartition("-") if "/" in s else (s, "", "")
    a, b = map(int, frac.split("/")) if frac else (0, 1)
    return float(whole or 0) + a / b


def parse_fed(page: str) -> dict | None:
    """Karar metninden faiz aralığı ve değişim. Metin beklenen kalıpta değilse None: sayı uydurulmaz."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).replace("\u2011", "-").replace("\u2010", "-").replace("\u2013", "-")
    m = re.search(r"decided to (\w+)[^.]{0,40}?target range for the federal funds rate(.{0,160})", t, re.I)
    r = m and re.search(_FRAC + r"\s*to\s*" + _FRAC + r"\s*percent(?!age)", m.group(2))
    if not r:
        return None
    lo, hi = _pct(r.group(1)), _pct(r.group(2))
    if not (0 <= lo < hi <= 25 and hi - lo <= 1):
        return None
    way = {"raise": 1, "increase": 1, "lower": -1, "reduce": -1, "cut": -1, "decrease": -1, "maintain": 0, "keep": 0, "leave": 0, "hold": 0}.get(m.group(1).lower())
    by = re.search(r"by\s*" + _FRAC + r"\s*(?:of a )?percentage", m.group(2))
    return {"lo": lo, "hi": hi, "way": way, "bp": round(_pct(by.group(1)) * 100) if by else None}


def fed_latest(now: float) -> dict | None:
    """Son 3 saatte yayımlanan faiz karar metni: {link, page}."""
    x = _get(FED + "/feeds/press_monetary.xml")
    for it in re.findall(r"<item>(.*?)</item>", x, re.S):
        g = lambda k: html.unescape(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", (re.search(rf"<{k}>(.*?)</{k}>", it, re.S) or ["", ""])[1], flags=re.S)).strip()  # noqa: E731, B023
        link = g("link")
        if "fomc statement" in g("title").lower() and link.startswith(FED + "/") and 0 <= now - parsedate_to_datetime(g("pubDate")).timestamp() < 3 * 3600:
            return {"link": link, "page": _get(link)}
    return None


def fed_text(d: dict, e: dict | None) -> str:
    r = parse_fed(d["page"])
    if not r:
        return "\n".join(["🏦 Fed faiz kararını açıkladı", "", "Karar metni: " + d["link"], "", SIGN])
    bp = f"{r['bp']} baz puan " if r["bp"] else ""
    head = {1: f"{bp}ARTIRDI", -1: f"{bp}İNDİRDİ", 0: "DEĞİŞTİRMEDİ"}.get(r["way"])
    out = ["🏦 Fed faizi " + head if head else "🏦 Fed faiz kararı açıklandı", "", f"Yeni faiz: %{tr(r['lo'])} ile %{tr(r['hi'])} arası"]
    if e:
        res, eff = outcome(e, f"{r['hi']:.2f}%")
        out += [f"Üst sınır için beklenti: {val(e['forecast'])}, önceki {val(e['previous'])}"] + ([f"Karar {res}."] if res else []) + _effect(eff)
    return "\n".join([*out, "", "Kaynak: Fed", "", SIGN])


# ------------------------------------------------------------------ TCMB kararı
def _tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo("Europe/Istanbul")


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def _gun(t: str) -> tuple[int, int, int] | None:
    """'10 Aralık 2026' → (2026, 12, 10)"""
    m = re.search(r"(\d{1,2}) (" + "|".join(AYLAR) + r") (20\d\d)", t.replace("İ", "i").lower())
    return m and (int(m.group(3)), AYLAR.index(m.group(2)) + 1, int(m.group(1)))


def ppk_rows(page: str) -> list[tuple[tuple, str | None]]:
    """Yıllık karar sayfası: [(gün, duyuru no ya da None)]. İlk sütun karar, ikinci sütun toplantı özetidir."""
    out = []
    for row in re.findall(r"<tr.*?</tr>", page, re.S | re.I):
        td = (re.findall(r"<td.*?</td>", row, re.S | re.I) or [""])[0]
        d, k = _gun(_text(td)), re.search(r"duy(20\d\d-\d+)", td, re.I)
        if d:
            out.append((d, k and k.group(1)))
    return out


def _duy(no: str) -> str:
    return DUY.format(no[:4], no)


def parse_tcmb(page: str) -> dict | None:
    """Karar metninden yeni ve eski politika faizi. Beklenen kalıpta değilse None: sayı uydurulmaz."""
    m = re.search(r"bir hafta vadeli repo ihale faiz oranının yüzde (\d+(?:,\d+)?)\W?\s?\w+ (?:yüzde (\d+(?:,\d+)?)\W?\s?\w+ )?(sabit|indir|yüksel|artır)", _text(page))
    if not m:
        return None
    a, b = (float(x.replace(",", ".")) if x else None for x in m.group(1, 2))
    way = {"sabit": 0, "indir": -1}.get(m.group(3), 1)
    if (b is None) != (way == 0) or b is not None and (b - a) * way <= 0:
        return None
    return {"old": a, "new": a if b is None else b, "way": way}


def tcmb_events(now: float) -> list[dict]:
    """Sıradaki Kurul toplantısı (ve az önce yapılmış olan). Beklenti Merkez Bankası'nın kendi anketinden gelir."""
    def not_(t: float) -> str:
        d = datetime.fromtimestamp(t, _tz())
        f = faiz_bek(d.year, d.month)
        return ", ".join(x for x in (f"beklenti %{f:g}".replace(".", ",") if f is not None else "", f"şu an {val(_tc['rate'])}" if _tc["rate"] else "") if x)
    ts = sorted(datetime(*d, 14, tzinfo=_tz()).timestamp() for ds in _tc["meet"].values() for d in ds)
    past, nxt = [t for t in ts if 0 <= now - t < 4 * 3600], [t for t in ts if t > now][:1]
    return [{"ts": t, "title": "One-Week Repo Rate", "country": "TRY", "ctry": "Türkiye", "impact": "High", "forecast": "", "previous": "", "actual": "", "tcmb": True, "now": not_(t)} for t in past + nxt]


def rows(now: float) -> list[dict]:
    return [e for e in ev.events()["events"] if e["country"] != "TRY"] + tcmb_events(now) + tufe_events(now)


def tcmb_refresh(now: float) -> None:
    """Günde bir: toplantı günleri ve yürürlükteki faiz resmî sayfadan okunur."""
    d = datetime.fromtimestamp(now, _tz())
    if _tc["day"] == d.date():
        return
    last = []
    for y in (d.year, d.year - 1):
        got = ppk_rows(_get(f"{PPK}{y}"))
        if y == d.year and len(got) >= 4:
            _tc["meet"][y] = [g[0] for g in got]
        last += [g for g in got if g[1] and g[0] <= (d.year, d.month, d.day)]
    r = parse_tcmb(_get(_duy(max(last)[1]))) if last else None
    if r:
        _tc["rate"] = f"{r['new']:g}%"
        _tc["day"] = d.date()


def tcmb_latest(now: float) -> dict | None:
    """Bugün yayımlanan faiz kararı: {link, page}. Ara toplantı kararı da buradan yakalanır."""
    d = datetime.fromtimestamp(now, _tz())
    pages = _get(TCMB + "/") + _get(f"{PPK}{d.year}")
    nos = {n for n in re.findall(r"duy(20\d\d-\d+)", pages, re.I) if n.startswith(f"{d.year}-")} - _tc["skip"]
    for no in sorted(nos, key=lambda n: -int(n[5:]))[:4]:
        page = _get(_duy(no))
        t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
        if not t:
            continue
        body = _text(page)
        if re.search(r"Faiz Oranlarına İlişkin|Toplantı Kararı", _text(t.group(1))) and _gun(body[max(0, body.find("Sayı:")):]) == (d.year, d.month, d.day):
            return {"link": _duy(no), "page": page, "ay": (d.year, d.month)}
        _tc["skip"].add(no)
    return None


def tcmb_text(d: dict) -> str:
    r = parse_tcmb(d["page"])
    if not r:
        return "\n".join(["🏦 Merkez Bankası faiz kararını açıkladı", "", "Karar metni: " + d["link"], "", SIGN])
    bp = round(abs(r["new"] - r["old"]) * 100)
    head = {1: f"{bp} baz puan ARTIRDI", -1: f"{bp} baz puan İNDİRDİ", 0: "DEĞİŞTİRMEDİ"}[r["way"]]
    p = lambda v: "%" + f"{v:g}".replace(".", ",")  # noqa: E731
    out = ["🏦 Merkez Bankası faizi " + head, "🇹🇷 Türkiye", "", f"Politika faizi: {p(r['new'])}"] + ([f"Önceki: {p(r['old'])}"] if bp else [])
    if d.get("ay"):
        f = faiz_bek(*d["ay"])
        out += ([f"Beklenti: {p(f)}"] if f is not None else []) + _geldi({"title": "One-Week Repo Rate", "country": "TRY"}, r["new"], f, .25)
    return "\n".join([*out, "", "Kaynak: TCMB", "", SIGN])


# ------------------------------------------------------------------ Türkiye için beklenti (TCMB Piyasa Katılımcıları Anketi)
ANKET = TCMB + "/wps/wcm/connect/tr/tcmb+tr/main+menu/istatistikler/egilim+anketleri/piyasa+katilimcilari+anketi"
# ay = yıl*12+ay-1; m: o ayın ve sonraki iki ayın aylık enflasyonu, son: yıl sonu yıllık, faiz: ilk ve ikinci toplantı, ilk: ilk toplantının ayı
_pk = {"at": 0.0, "ay": 2026 * 12 + 11, "m": (.79, 3.85, 2.26), "son": 29.93, "faiz": (36.0, 36.0), "ilk": 2026 * 12 + 11}


def parse_anket(t: str) -> dict | None:
    """Anket raporunun metni. Toplu sonuç tablosu kalıba uymuyorsa None: beklenti uydurulmaz."""
    t = re.sub(r"\s+", " ", t)
    n = r"(-?\d+,\d+)"
    ay = re.search(r"Piyasa Katılımcıları Anketi \| (\w+) (20\d\d)", t)
    m = re.search(r"Tüketici enflasyonu beklentiniz nedir\? \(%\) " + " ".join([n] * 4) + " ", t)
    f = re.search(r"İlk Toplantı İkinci Toplantı Üçüncü Toplantı[^\d]*(?:12 Ay Sonrası)?[^\d]*(?:24 Ay Sonrası)? ?" + n + " " + n + " ", t)
    if not ay or ay.group(1).lower() not in AYLAR or not m:
        return None
    v = lambda x: float(x.replace(",", "."))  # noqa: E731
    k = int(ay.group(2)) * 12 + AYLAR.index(ay.group(1).lower())
    i = re.search(r"(\w+) ayı Para Politikası Kurulu toplantısı", t)
    i = AYLAR.index(i.group(1).lower()) if i and i.group(1).lower() in AYLAR else None
    out = {"ay": k, "m": tuple(v(m.group(j)) for j in (1, 2, 3)), "son": v(m.group(4)), "faiz": (v(f.group(1)), v(f.group(2))) if f and i is not None else None,
           "ilk": None if i is None else k + (i - k % 12) % 12}
    return out if all(-5 < x < 20 for x in out["m"]) and 0 < out["son"] < 150 else None


def _anket_link(page: str) -> str | None:
    """Rapor dosyasının adresi; sayfada tam ya da kısa (/wps/...) yazılmış olabilir."""
    m = re.search(r"""(?:https?://www\.tcmb\.gov\.tr)?(/wps/wcm/connect/[^"'<>\s]*PKA_Rapor\.pdf[^"'<>\s]*)""", page)
    return TCMB + html.unescape(m.group(1)) if m else None


def _anket(gs: list[dict], now: float) -> list[str]:
    if now - _pk["at"] < 6 * 3600:
        return []
    _pk["at"] = now
    from io import BytesIO

    from pypdf import PdfReader
    try:
        u = _anket_link(_get(ANKET))
        if not u:
            raise ValueError("bağlantı")
        d = parse_anket("\n".join(p.extract_text() for p in PdfReader(BytesIO(_get(u, raw=True))).pages))
        if not d:
            raise ValueError("tablo")
    except Exception as e:  # noqa: BLE001 (son okunan beklentiler durur, bir saat sonra yeniden)
        _pk["at"] = now - 5 * 3600
        src["anket"] = _hata(e) + (f" {e}" if type(e) is ValueError else "")
        return []
    if d["ay"] >= _pk["ay"]:
        _pk.update(d)
    src["anket"] = "ok"
    return []


def tufe_bek(k: int) -> tuple[float | None, float | None]:
    """k ayının (yıl*12+ay-1) beklenen aylık ve yıllık enflasyonu; yıllık beklenti yalnız yıl sonu için sorulur."""
    i = k - _pk["ay"]
    return _pk["m"][i] if 0 <= i <= 2 else None, _pk["son"] if k % 12 == 11 and k // 12 == _pk["ay"] // 12 and i >= 0 else None


def faiz_bek(y: int, m: int) -> float | None:
    k, i = y * 12 + m - 1, _pk["ilk"]
    if not _pk["faiz"] or i is None or k < i or k - i > 3:
        return None
    ara = any(i < d[0] * 12 + d[1] - 1 < k for v in _tc["meet"].values() for d in v)
    return _pk["faiz"][0] if k == i else None if ara else _pk["faiz"][1]


# ------------------------------------------------------------------ Türkiye enflasyonu (TÜİK)
def _api(path: str):
    return json.loads(_get(f"{TUIK}/api/tr/{path}"))["data"]


def _yuzde(v: float) -> str:
    return ("-" if v < 0 else "") + "%" + tr(abs(v))


def tufe_bulletin(no: str) -> dict:
    """TÜİK bülteni: yıllık ve aylık oran, dönem, açıklanma günü, sonraki bültenin günü. Kalıba uymayan oran None kalır."""
    d = _api("press/" + no)
    t = _text(d["content"])
    m = re.search(r"TÜFE\) yıllık %(\d+(?:,\d+)?) (arttı|azaldı), aylık %(\d+(?:,\d+)?) (arttı|azaldı)", t)
    y, a = ((float(m.group(i).replace(",", ".")) * (1 if m.group(i + 1) == "arttı" else -1)) for i in (1, 3)) if m else (None, None)
    n = re.search(r"sonraki haber bülteninin yayımlanma tarihi:?(.{0,30})", t)
    old = next((p["url"].rsplit("/", 1)[1] for p in d.get("previousPresses") or []), None)
    return {"no": no, "period": d["period"], "date": d["date"][:10], "year": y, "month": a, "next": _gun(n.group(1)) if n else None, "old": old, "link": f"{TUIK}/tr/press/{no}", "src": "TÜİK"}


def _cikis(y: int, m: int) -> tuple[int, int, int]:
    """(yıl, ay) enflasyonunun açıklandığı gün: izleyen ayın 3'ü, hafta sonuna gelirse pazartesi."""
    d = datetime(y + m // 12, m % 12 + 1, 3)
    d += timedelta(days={5: 2, 6: 1}.get(d.weekday(), 0))
    return d.year, d.month, d.day


def tufe_table() -> list[dict]:
    """Yedek kaynak: Merkez Bankası'nın TÜFE tablosu (aynı TÜİK rakamları), en yeni ay başta."""
    page, out = _get(TCMB + "/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"), []
    for m, y, a, b in re.findall(r"<td[^>]*>\s*(\d\d)-(20\d\d)\s*</td>\s*<td[^>]*>\s*(-?[\d.]+)\s*</td>\s*<td[^>]*>\s*(-?[\d.]+)\s*</td>", page):
        y, m = int(y), int(m)
        out.append({"no": f"{y}-{m:02d}", "period": f"{('Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık')[m - 1]} {y}", "date": "{}-{:02d}-{:02d}".format(*_cikis(y, m)),
                    "year": float(a), "month": float(b), "next": _cikis(y + m // 12, m % 12 + 1), "old": None, "link": TCMB, "src": "TÜİK, Merkez Bankası tablosu"})
    out.sort(key=lambda b: b["no"], reverse=True)
    if not out:
        raise ValueError("tablo okunamadı")
    return out[:2]


def tufe_no() -> str:
    """Son TÜFE bülteninin numarası: yeni yayımlananlar listesinden, orada yoksa gösterge sayfasından."""
    T = "Tüketici Fiyat Endeksi"
    got = [p["url"] for p in _api("press/latest") if p["name"].strip() == T and "/press/" in p["url"]] or [p["pressUrl"] for p in _api("indicators") if p["title"].strip() == T]
    return got[0].rsplit("/", 1)[1]


def tufe_events(now: float) -> list[dict]:
    t, b = datetime(*_tf["next"], 10, tzinfo=_tz()).timestamp(), _tf["last"]
    if now - t > 4 * 3600:
        return []
    a, y = tufe_bek(_tf["next"][0] * 12 + _tf["next"][1] - 2)
    bek = "" if a is None else f"beklenti aylık {_yuzde(a)}" + (f", yıllık {_yuzde(y)}" if y else "")
    return [{"ts": t, "title": "Turkish CPI", "country": "TRY", "ctry": "Türkiye", "impact": "High", "forecast": "", "previous": "", "actual": "", "tufe": True,
             "now": "; ".join(x for x in (bek, f"önceki: {b['period']} yıllık {_yuzde(b['year'])}, aylık {_yuzde(b['month'])}" if b and b["year"] is not None else "") if x)}]


def tufe_text(b: dict, old: dict | None) -> str:
    if b["year"] is None:
        return "\n".join(["📢 Türkiye enflasyonu açıklandı", "", "TÜİK bülteni: " + b["link"], "", SIGN])
    o = old if old and old["year"] is not None else None
    was = lambda k: f" (önceki {_yuzde(o[k])})" if o else ""  # noqa: E731
    out = ["📢 Türkiye enflasyonu açıklandı", f"🇹🇷 {b['period']}, TÜFE", "", f"Yıllık: {_yuzde(b['year'])}{was('year')}", f"Aylık: {_yuzde(b['month'])}{was('month')}"]
    if o:
        out += ["", "Yıllık enflasyon " + ("yükseldi." if b["year"] > o["year"] else "düştü." if b["year"] < o["year"] else "değişmedi.")]
    ay, _, yil = b["period"].partition(" ")
    if ay.lower() in AYLAR and yil.isdigit():
        f = tufe_bek(int(yil) * 12 + AYLAR.index(ay.lower()))[0]
        out += ([f"Aylık beklenti: {_yuzde(f)}"] if f is not None else []) + _geldi({"title": "Turkish CPI", "country": "TRY"}, b["month"], f, .05)
    return "\n".join([*out, "", "Kaynak: " + b["src"], "", SIGN])


def _tufe(gs: list[dict], now: float) -> list[str]:
    bugun = datetime.fromtimestamp(now, _tz())
    if now - _tf["at"] < (18 if _near(gs, "tufe", now) else 180 if bugun.timetuple()[:3] == tuple(_tf["next"]) and bugun.hour >= 10 else 1800):
        return []
    _tf["at"] = now
    day, old, durum = bugun.date(), None, "ok"
    try:
        no = tufe_no()
        if _tf["last"] and _tf["last"]["no"] == no and _tf["day"] == day:
            return []
        b = tufe_bulletin(no)
    except Exception as e:  # noqa: BLE001 (TÜİK yanıt vermiyor: aynı rakamlar Merkez Bankası tablosunda)
        b, *rest = tufe_table()
        old, durum = rest[0] if rest else None, f"ok (TCMB; TÜİK {_hata(e)})"
    out, key = [], "tufe:" + b["period"]
    # Merkez Bankası tablosu bir iki gün geç yenilenebilir: yeni ayın sonucu o zaman da gider
    if 0 <= (day - datetime.fromisoformat(b["date"]).date()).days <= 3 and key not in _sent():
        try:
            old = old or b["old"] and tufe_bulletin(b["old"])
        except Exception:  # noqa: BLE001 (önceki ay okunamazsa sonuç yine gider)
            pass
        if not _send(key, tufe_text(b, old), now):
            _tf["at"] = now - 1740
            return []
        out = [key]
    _tf.update(day=day, last=b, next=b["next"] or _tf["next"])
    src["tufe"] = durum
    return out


# ------------------------------------------------------------------ BLS verileri
def _month(ts: float, lag: int) -> tuple[str, str]:
    from zoneinfo import ZoneInfo
    d = datetime.fromtimestamp(ts, ZoneInfo("America/New_York"))
    k = d.year * 12 + d.month - 1 - lag
    return str(k // 12), f"M{k % 12 + 1:02d}"


def compute(rows: list[dict], how: str, ts: float, lag: int) -> str | None:
    """Beklenen ayın değeri yoksa (henüz yüklenmediyse ya da boşsa) None."""
    v = {(x["year"], x["period"]): float(x["value"]) for x in rows if re.fullmatch(r"-?[\d.]+", x.get("value", ""))}
    a = v.get(_month(ts, lag))
    b = v.get(_month(ts, lag + (12 if how == "yy" else 1)))
    if a is None or how not in ("level", "mn") and not b:
        return None
    if how in ("mm", "yy"):
        return f"{round((a / b - 1) * 100, 1) + 0:.1f}%"
    return f"{a:.1f}%" if how == "level" else f"{a / 1000:.2f}M" if how == "mn" else f"{a - b:.0f}K"


def bls(g: dict) -> dict[str, str]:
    want = {e["title"]: _series(e) for e in g["items"] if _series(e)}
    d = json.loads(_get(BLS, {"seriesid": sorted({s for s, _, _ in want.values()})}))
    got = {s["seriesID"]: s["data"] for s in d["Results"]["series"]}
    out = {t: compute(got.get(s, []), how, g["ts"], lag) for t, (s, how, lag) in want.items()}
    return {t: v for t, v in out.items() if v is not None}


def result_text(g: dict, got: dict[str, str]) -> str:
    rows = [e for e in g["items"] if e["title"] in got]
    out, eff = [f"📢 Açıklandı: {name(rows[0]['title'])}", f"{FLAG[g['country']]} {g['ctry']}", ""], []
    for e in rows:
        res, t = outcome(e, got[e["title"]])
        eff = eff or t
        out.append(f"• {name(e['title'])}: {val(got[e['title']])}" + (f", {res}" if res else "") + f"\n   beklenti {val(e['forecast'])}, önceki {val(e['previous'])}")
    return "\n".join([*out, *_effect(eff), "", "Kaynak: ABD istatistik kurumu (BLS)", "", SIGN])


# ------------------------------------------------------------------ gönderme
def _sent() -> dict:
    from app.services import telegram_link as tl
    return (tl._store.get("meta", "econ_sent") if tl._store is not None else None) or {}


def _send(key: str, text: str, now: float) -> bool:
    """Gitti ise işaretlenir; Telegram'a ulaşılamazsa bir sonraki turda yeniden denenir."""
    from app.services import notifier, telegram_link as tl
    if "ok" not in notifier.get_notifier().deliver(text).values():
        return False
    notifier.get_notifier()._public.mirror(text)
    tl._store.put("meta", "econ_sent", {**{k: t for k, t in _sent().items() if now - t < 10 * DAY}, key: now})
    return True


def _hata(e: Exception) -> str:
    return " ".join(str(x) for x in (type(e).__name__, getattr(e, "code", "")) if x)


def _near(gs: list[dict], k: str, now: float) -> bool:
    return any(g[k] and -60 <= now - g["ts"] <= RESULT_WAIT for g in gs)


def _fed(gs: list[dict], now: float) -> list[str]:
    global _fed_at
    if now - _fed_at < (18 if _near(gs, "fed", now) else 600):      # takvim alınamasa da karar 10 dakikada bir yoklanır
        return []
    _fed_at = now
    d = fed_latest(now)
    src["fed"] = "ok"
    if not d or d["link"] in _sent():
        return []
    e = next((e for g in gs if g["fed"] and abs(now - g["ts"]) < 4 * 3600 for e in g["items"] if "federal funds rate" in e["title"].lower()), None)
    return [d["link"]] if _send(d["link"], fed_text(d, e), now) else []


def _tcmb(gs: list[dict], now: float) -> list[str]:
    if now - _tc["at"] < (18 if _near(gs, "tcmb", now) else 1800):
        return []
    _tc["at"] = now
    d = tcmb_latest(now)
    if d and d["link"] not in _sent():
        if not _send(d["link"], tcmb_text(d), now):
            _tc["at"] = now - 1740                       # Telegram yanıt vermedi: bir dakika sonra yeniden
            return []
        _tc["day"] = None
        return [d["link"]]
    tcmb_refresh(now)
    src["tcmb"] = "ok" if _tc["day"] else "okunamadı"
    return []


def tick(now: float | None = None) -> list[str]:
    """Zamanı gelen mesajları yollar; giden mesajların anahtarlarını döndürür."""
    now, out, done = now or time.time(), [], _sent()
    gs = groups(rows(now))
    for g in gs:
        k, left = g["key"], g["ts"] - now
        if 120 < left <= LEAD and k + ":once" not in done:
            out += [k + ":once"] if _send(k + ":once", pre_text(g, now), now) else []
        elif (g["fed"] or g["tcmb"] or g["tufe"]) and 2 * LEAD < left <= DAY and k + ":gun" not in done:
            out += [k + ":gun"] if _send(k + ":gun", pre_text(g, now), now) else []
        elif 0 <= -left <= RESULT_WAIT and not g["fed"] and g["country"] == "USD" and g["result"] and k + ":sonuc" not in done:
            i = _tries.get(k, 0)
            if i < len(BLS_TRIES) and -left >= BLS_TRIES[i]:
                _tries[k] = i + 1
                try:
                    got = bls(g)
                except Exception:  # noqa: BLE001 (kaynak o an yanıt vermedi: sıradaki denemede)
                    got = {}
                if got and (len(got) == sum(bool(_series(e)) for e in g["items"]) or i + 1 >= len(BLS_TRIES) - 2):
                    if _send(k + ":sonuc", result_text(g, got), now):
                        out.append(k + ":sonuc")
    for k, job in (("fed", _fed), ("tcmb", _tcmb), ("tufe", _tufe), ("anket", _anket)):       # biri kapalıysa öteki yine çalışır
        try:
            out += job(gs, now)
        except Exception as e:  # noqa: BLE001
            src[k] = _hata(e)
    return out


def on() -> bool:
    from app.services import notifier
    return notifier.ready() and notifier.get_notifier().settings()["econ"]


def _loop() -> None:
    while True:
        time.sleep(20)
        try:
            if on():
                tick()
            yon_tick(time.time())
        except Exception:  # noqa: BLE001 (takvim ya da Fed sayfası o an kapalı: 20 sn sonra yine)
            pass


def start() -> None:
    global _th
    from app.core import runtime
    if not ev.ENABLED or runtime.CFG.data_mode == "simulated" or _th and _th.is_alive():
        return
    _th = threading.Thread(target=_loop, name="econ-alert", daemon=True)
    _th.start()


# ------------------------------------------------------------------ ekran ve düğme
def _next(now: float, limit: int = 6) -> list[dict]:
    """Sıradakiler; Türkiye faizi ve enflasyonu uzakta olsa da listenin sonunda görünür."""
    gs = [g for g in groups(rows(now)) if g["ts"] > now]
    return gs[:limit] + [g for g in gs[limit:] if g["country"] == "TRY"]


def upcoming(limit: int = 6) -> dict:
    now, d = time.time(), ev.events()
    gs = _next(now, limit)
    return {"events": [{"title": g["title"], "ctry": g["ctry"], "flag": FLAG[g["country"]], "ts": g["ts"], "fed": g["fed"] or g["tcmb"], "lines": [e.get("now") or _line(e)[2:] for e in g["items"][:3]], "sen": senaryo(g)} for g in gs],
            "goril": yonler(YON, now),
            "error": bool(d["error"]) and not d["events"]}


def send_list() -> dict:
    from app.services import market_card as mc, notifier, sade_kanal, telegram_link as tl
    mc.ready()
    now = time.time()
    gs = _next(now)
    if not gs:
        raise tl.TgError("Bu hafta kalan önemli veri yok")
    out = ["📅 Sıradaki önemli veriler"]
    for g in gs:
        out += ["", f"{FLAG[g['country']]} {when(g['ts'], now).split(',')[0]}: {g['title']}", *(_line(e) for e in g["items"][:3] if e["forecast"] or e["previous"] or e.get("now")), *(x for s in senaryo(g) for x in (s["t"] + ":", *s["l"]))]
    tl.call("sendMessage", chat_id=tl.creds()[1], text=(t := "\n".join([*out, *_simdi(YON, now), "", "Yönler olasıdır, kesin değildir. Saatler Türkiye saatidir.", "", SIGN])))
    sade_kanal.post(t)
    return {"ok": True}
