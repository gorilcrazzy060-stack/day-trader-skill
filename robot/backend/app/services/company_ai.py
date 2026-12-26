"""AMD ve NVIDIA için İKİ BAĞIMSIZ yapay zekâ istihbarat robotu (paper; gerçek emir yok).

Bağımsızlık: her robotun kendi veri kümesi (store türleri `co_*:<id>`), kendi haber toplayıcısı/sınıflandırıcısı, kendi tahmin
veritabanı, kendi performans kaydı, kendi günlük raporu ve kendi arka plan iş parçacığı vardır. Bir robot diğerinin verisini,
tahminini veya kararını OKUMAZ. Ortak olan yalnız teknik altyapıdır: fiyat sağlayıcıları, kimlik doğrulama, olay yolu, izleme.

Dürüstlük kuralları: canlı olmayan veri canlıymış gibi gösterilmez; ölçülmemiş başarı oranı uydurulmaz (n=0 → None); haberler
doğrulanmış/iddia/ikincil kaynak diye ayrılır; statik ilişki haritası "genel bilgi · doğrulanmadı" etiketlidir ve yalnızca
haber kanıtı bulundukça "haberle desteklendi" olur. Güven puanı, ölçülmüş geçmişle kalibre edilir; geçmiş yoksa "kalibre edilmedi".
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

from app.core import runtime

UA = os.getenv("SEC_USER_AGENT") or (f"GlobalAITrading research {os.getenv('SEC_EMAIL')}" if os.getenv("SEC_EMAIL") else "GlobalAITrading research (contact: set SEC_USER_AGENT in .env)")


def alpha_key() -> str:
    return (os.getenv("ALPHA_VANTAGE_API_KEY") or os.getenv("ALPHA_VANTAGE_KEY") or "").strip()

HORIZONS = {"short": {"label": "Kısa (1–5 işlem günü)", "days": 5, "tf": "1h"},
            "mid": {"label": "Orta (1–4 hafta)", "days": 20, "tf": "1d"},
            "long": {"label": "Uzun (1–3 ay)", "days": 60, "tf": "1d"}}
K_TARGET, K_STOP = 0.9, 0.6          # hedef/stop mesafesi = günlük ATR × √gün × katsayı
CAL_PRIOR = 10                        # kalibrasyon: ham puana verilen "sanal örnek sayısı"
CAL_DAYS = 1.45                       # işlem günü → takvim günü
NEWS_KEEP = 400

# ---------------------------------------------------------------------------------------------- şirket tanımları
def _ent(name, kind, note, keys):
    return {"name": name, "kind": kind, "note": note, "keys": keys}


COMPANIES: dict[str, dict] = {
    "amd": {
        "id": "amd", "name": "AMD", "full": "Advanced Micro Devices", "symbol": "AMD", "market": "us_equities", "exchange": "NASDAQ", "cik": "0000002488",
        "color": "#ed1c24", "rss_q": '"AMD" (Instinct OR EPYC OR ROCm OR Ryzen OR stock OR earnings) when:2d', "yahoo_s": "AMD",
        "keys": ("amd", "advanced micro devices", "instinct", "epyc", "rocm", "helios", "ryzen", "radeon", "lisa su", "xilinx"),
        "products": [("Instinct GPU ailesi (MI350 / MI400 / MI450)", ("instinct", "mi300", "mi350", "mi400", "mi450")),
                     ("EPYC sunucu işlemcileri", ("epyc",)), ("ROCm yazılım ekosistemi", ("rocm",)),
                     ("Helios AI sunucu rafı", ("helios",)), ("Ryzen / Radeon", ("ryzen", "radeon")), ("Veri merkezi yatırımları", ("data center", "datacenter", "veri merkezi"))],
        "entities": [_ent("TSMC", "tedarikçi", "Üretim ortağı (foundry)", ("tsmc", "taiwan semiconductor")),
                     _ent("Samsung", "tedarikçi", "Bellek / üretim ilişkisi", ("samsung",)),
                     _ent("Microsoft", "müşteri", "Bulut/AI müşterisi", ("microsoft", "azure")),
                     _ent("Meta", "müşteri", "AI altyapı müşterisi", ("meta platforms", "meta ", "facebook")),
                     _ent("Oracle", "müşteri", "Bulut müşterisi", ("oracle", "oci")),
                     _ent("Dell", "müşteri", "Sunucu OEM ortağı", ("dell",)),
                     _ent("HPE", "müşteri", "Sunucu OEM ortağı", ("hpe", "hewlett packard enterprise")),
                     _ent("NVIDIA", "rakip", "AI hızlandırıcı rakibi", ("nvidia", "nvda", "blackwell", "cuda")),
                     _ent("Intel", "rakip", "x86 / veri merkezi rakibi", ("intel", "xeon", "gaudi"))],
    },
    "nvda": {
        "id": "nvda", "name": "NVIDIA", "full": "NVIDIA Corporation", "symbol": "NVDA", "market": "us_equities", "exchange": "NASDAQ", "cik": "0001045810",
        "color": "#76b900", "rss_q": '"NVIDIA" (Blackwell OR Rubin OR CUDA OR GPU OR stock OR earnings) when:2d', "yahoo_s": "NVDA",
        "keys": ("nvidia", "nvda", "blackwell", "vera rubin", "rubin", "nvlink", "nvswitch", "cuda", "jensen huang", "ai factory", "dgx"),
        "products": [("Blackwell GPU ailesi", ("blackwell",)), ("Vera Rubin platformu", ("vera rubin", "rubin")),
                     ("NVLink / NVSwitch", ("nvlink", "nvswitch")), ("CUDA ekosistemi", ("cuda",)),
                     ("AI Factory projeleri", ("ai factory", "ai factories", "dgx")), ("HBM bellek teknolojileri", ("hbm",)),
                     ("Veri merkezi yatırımları", ("data center", "datacenter", "veri merkezi"))],
        "entities": [_ent("TSMC", "tedarikçi", "Üretim ve ileri paketleme ortağı", ("tsmc", "taiwan semiconductor")),
                     _ent("SK Hynix", "tedarikçi", "HBM bellek tedarikçisi", ("sk hynix", "hynix")),
                     _ent("Micron", "tedarikçi", "HBM / bellek tedarikçisi", ("micron",)),
                     _ent("Samsung", "tedarikçi", "HBM / bellek ilişkisi", ("samsung",)),
                     _ent("Broadcom", "ortak/rakip", "Ağ ve özel AI çipleri (hem ortak hem rakip)", ("broadcom", "avgo")),
                     _ent("Supermicro", "müşteri", "Sunucu OEM ortağı", ("supermicro", "super micro")),
                     _ent("Microsoft", "müşteri", "Bulut/AI müşterisi", ("microsoft", "azure")),
                     _ent("Amazon", "müşteri", "AWS bulut müşterisi", ("amazon", "aws")),
                     _ent("Google", "müşteri", "Bulut müşterisi (aynı zamanda kendi TPU'ları)", ("google", "alphabet", "tpu")),
                     _ent("AMD", "rakip", "AI hızlandırıcı rakibi", ("amd", "instinct", "rocm")),
                     _ent("Intel", "rakip", "Veri merkezi / hızlandırıcı rakibi", ("intel", "gaudi"))],
    },
}

# ---------------------------------------------------------------------------------------------- haber sınıflandırma
CATS = [("sec", r"\b(8-k|10-q|10-k|form 4|sc 13[dg]|13f|s-3|424b)\b", "SEC dosyası"),
        ("earnings", r"earnings|revenue|guidance|quarter|eps\b|results|bilanço|gelir|forecast|outlook", "Bilanço / finansal"),
        ("regulation", r"export|ban\b|china|tariff|licen[cs]e|antitrust|probe|investigat|sanction|restriction|lawsuit|yasak|kısıt", "Düzenleme / jeopolitik"),
        ("supply", r"tsmc|hbm|supply|capacity|shortage|yield|packaging|delay|foundry|fab\b|tedarik|kapasite", "Üretim / tedarik"),
        ("customer", r"deal|agreement|partnership|contract|order|customer|signs|wins|anlaşma|sipariş|müşteri", "Müşteri / anlaşma"),
        ("analyst", r"price target|upgrade|downgrade|analyst|rating|overweight|underweight|outperform|hedef fiyat", "Analist"),
        ("exec", r"\bceo\b|\bcfo\b|appoint|resign|steps down|executive|yönetici", "Yönetim"),
        ("product", r"launch|unveil|announce|roadmap|gpu|chip|mi4\d\d|blackwell|rubin|epyc|instinct|rocm|ürün", "Ürün / proje"),
        ("investor", r"stake|institutional|insider|sells shares|buys shares|13f|fund |etf", "Kurumsal yatırımcı")]
POS = ("beat", "beats", "surge", "soar", "rally", "record", "upgrade", "raises", "growth", "wins", "win", "strong", "jump", "gain", "outperform", "bullish", "expands", "partnership", "approve", "yükseliş", "rekor")
NEG = ("miss", "misses", "plunge", "fall", "falls", "drop", "slump", "downgrade", "cuts", "cut", "weak", "delay", "ban", "probe", "lawsuit", "recall", "bearish", "sell-off", "selloff", "shortage", "decline", "düşüş", "yasak", "soruşturma")
CLAIM = re.compile(r"reportedly|rumou?r|sources? (say|said|familiar)|according to (people|sources)|in talks|said to|may |could |plans? to|expected to|iddia|söylenti", re.I)
CONFIRM = re.compile(r"\b(announces?|announced|confirms?|files?|filed|reports? (results|earnings)|declares?|completes?)\b", re.I)
HORIZON_OF = {"sec": "kısa (1–3 gün)", "earnings": "kısa-orta (1–4 hafta)", "regulation": "orta-uzun (haftalar-aylar)", "supply": "kısa-orta (günler-haftalar)",
              "customer": "orta-uzun (haftalar-aylar)", "analyst": "kısa (1–3 gün)", "exec": "orta (haftalar)", "product": "orta (haftalar)", "investor": "kısa (1–3 gün)", "other": "belirsiz"}
PRIMARY = ("sec.gov", "sec edgar", "amd.com", "nvidia.com", "investor relations", "ir.amd", "nvidianews")
TIER1 = ("reuters", "bloomberg", "cnbc", "financial times", "ft.com", "wall street journal", "wsj", "the information", "barron", "marketwatch")
TECH = ("semianalysis", "tom's hardware", "tomshardware", "anandtech", "servethehome", "the register", "eetimes", "digitimes", "techpowerup", "wccftech")
AGG = ("yahoo", "google news", "investing")
_STOP = set("the a an of to in on for and or at by with is are as from its it this that after new says say will vs".split())


def publisher_of(title: str, source: str) -> tuple[str, str]:
    """Google News başlıkları 'Başlık - Yayıncı' biçimindedir: gerçek yayıncıyı ayır."""
    if " - " in title and source.lower().startswith(("google", "gnews")):
        t, pub = title.rsplit(" - ", 1)
        if 2 <= len(pub) <= 40:
            return t.strip(), pub.strip()
    return title, source


def credibility(publisher: str, link: str = "") -> tuple[float, str]:
    p = (publisher + " " + link).lower()
    if any(k in p for k in PRIMARY):
        return 0.95, "birincil kaynak"
    if any(k in p for k in TIER1):
        return 0.8, "üst düzey haber kuruluşu"
    if any(k in p for k in TECH):
        return 0.65, "sektör yayını"
    if any(k in p for k in AGG):
        return 0.55, "derleyici (asıl kaynağa bakın)"
    return 0.4, "bilinmeyen/ikincil"


def _tokens(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9çğıöşü]+", title.lower()) if w not in _STOP and len(w) > 2}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def classify(title: str, summary: str, source: str, link: str = "", av_score: float | None = None) -> dict:
    """Saf fonksiyon: kategori, duygu, güvenilirlik, iddia/doğrulama ayrımı, etki süresi. LLM kullanılmaz (kural tabanlı)."""
    t, pub = publisher_of(title, source)
    text = (t + " " + summary).lower()
    cat, cat_l = "other", "Genel"
    for k, rx, lab in CATS:
        if re.search(rx, text):
            cat, cat_l = k, lab
            break
    pos = sum(1 for w in POS if re.search(r"\b" + re.escape(w) + r"\b", text))
    neg = sum(1 for w in NEG if re.search(r"\b" + re.escape(w) + r"\b", text))
    sent = (pos - neg) / (pos + neg) if pos + neg else 0.0
    sent_src = "kural tabanlı"
    if av_score is not None:   # Alpha Vantage skoru (−1…+1; ±0,35 üstü belirgin) sözlük skoruyla harmanlanır
        sent = max(-1.0, min(1.0, (sent + av_score * 2.0) / 2 if pos + neg else av_score * 2.0))
        sent_src = "Alpha Vantage + kural"
    cred, cred_l = credibility(pub, link)
    claim = bool(CLAIM.search(t))
    if cred >= 0.9 and not claim:
        vstat = "doğrulanmış (birincil kaynak)"
    elif claim:
        vstat = "iddia / söylenti (doğrulanmadı)"
    elif CONFIRM.search(t) and cred >= 0.8:
        vstat = "güvenilir kaynak, resmî açıklamaya atıf"
    else:
        vstat = "ikincil kaynak (doğrulanmadı)"
    impact = round(cred * abs(sent), 2) if cat != "sec" else round(cred * 0.5, 2)
    return {"title": t, "publisher": pub, "category": cat, "category_label": cat_l, "sentiment": round(sent, 2),
            "sentiment_label": "olumlu" if sent > 0.15 else "olumsuz" if sent < -0.15 else "nötr", "credibility": cred, "credibility_label": cred_l,
            "claim": claim, "verification": vstat, "impact_score": impact, "impact_horizon": HORIZON_OF[cat],
            "sentiment_source": sent_src, "direction_hint": "yükseliş yönlü" if sent > 0.15 else "düşüş yönlü" if sent < -0.15 else "belirsiz"}


# ---------------------------------------------------------------------------------------------- Finnhub / SEC ayrıştırıcıları
def parse_finnhub_metric(payload: dict) -> dict:
    m = (payload or {}).get("metric") or {}
    keys = {"revenue_growth_ttm_yoy": "revenueGrowthTTMYoy", "gross_margin_ttm": "grossMarginTTM", "operating_margin_ttm": "operatingMarginTTM",
            "net_margin_ttm": "netProfitMarginTTM", "eps_growth_ttm_yoy": "epsGrowthTTMYoy", "pe_ttm": "peTTM", "debt_to_equity": "totalDebt/totalEquityQuarterly",
            "current_ratio": "currentRatioQuarterly", "fcf_per_share_ttm": "freeCashFlowPerShareTTM", "52w_high": "52WeekHigh", "52w_low": "52WeekLow"}
    return {k: m[v] for k, v in keys.items() if m.get(v) is not None}


def parse_finnhub_targets(payload: dict) -> dict | None:
    if not payload or payload.get("targetMean") is None:
        return None
    return {k: payload.get(v) for k, v in {"mean": "targetMean", "median": "targetMedian", "high": "targetHigh", "low": "targetLow", "updated": "lastUpdated"}.items()}


def parse_finnhub_reco(payload: list) -> dict | None:
    if not payload:
        return None
    r = payload[0]
    return {"period": r.get("period"), "strong_buy": r.get("strongBuy", 0), "buy": r.get("buy", 0), "hold": r.get("hold", 0), "sell": r.get("sell", 0), "strong_sell": r.get("strongSell", 0)}


def parse_finnhub_earnings(payload: dict) -> list[dict]:
    return [{"date": e.get("date"), "hour": e.get("hour"), "eps_est": e.get("epsEstimate"), "rev_est": e.get("revenueEstimate"), "eps_actual": e.get("epsActual")}
            for e in (payload or {}).get("earningsCalendar", []) if e.get("date")]


INSTITUTIONS = ["Goldman Sachs", "Morgan Stanley", "JPMorgan", "Bank of America", "UBS", "Barclays", "Bernstein", "Citigroup", "Wells Fargo", "Jefferies", "Cantor Fitzgerald", "Deutsche Bank"]
PLATFORMS = {"Bloomberg": "https://www.bloomberg.com/professional/", "LSEG Workspace": "https://www.lseg.com/en/data-analytics/products/workspace",
             "S&P Capital IQ": "https://www.spglobal.com/market-intelligence/", "FactSet": "https://www.factset.com/", "Visible Alpha": "https://visiblealpha.com/"}
IR_PAGES = {"amd": "https://ir.amd.com/stock-data/analyst-coverage", "nvda": "https://investor.nvidia.com/stock-info/analyst-coverage/default.aspx"}


def parse_finnhub_reco_all(payload: list) -> list[dict]:
    return [{"period": r.get("period"), "strong_buy": r.get("strongBuy", 0), "buy": r.get("buy", 0), "hold": r.get("hold", 0), "sell": r.get("sell", 0), "strong_sell": r.get("strongSell", 0)}
            for r in (payload or [])[:6]]


def consensus(r: dict | None) -> dict | None:
    """Analist dağılımından basit uzlaşı: (güçlü al=2, al=1, tut=0, sat=-1, güçlü sat=-2) ortalaması."""
    if not r:
        return None
    n = r["strong_buy"] + r["buy"] + r["hold"] + r["sell"] + r["strong_sell"]
    if not n:
        return None
    sc = (2 * r["strong_buy"] + r["buy"] - r["sell"] - 2 * r["strong_sell"]) / n
    return {"analysts": n, "score": round(sc, 2), "label": "AL yönlü" if sc > 0.5 else "SAT yönlü" if sc < -0.5 else "TUT / karışık"}


def parse_finnhub_surprises(payload: list) -> list[dict]:
    return [{"period": e.get("period"), "actual": e.get("actual"), "estimate": e.get("estimate"), "surprise_pct": e.get("surprisePercent")} for e in (payload or [])[:6]]


def parse_finnhub_company_news(payload: list, limit: int = 30) -> list[dict]:
    out = []
    for a in (payload or [])[:limit]:
        if a.get("headline") and a.get("url"):
            out.append({"id": a["url"], "title": a["headline"][:240], "link": a["url"], "source": a.get("source") or "Finnhub", "summary": (a.get("summary") or "")[:300], "ts": float(a.get("datetime") or time.time())})
    return out


def parse_alpha_news(payload: dict, symbol: str, limit: int = 40) -> list[dict]:
    """Alpha Vantage NEWS_SENTIMENT. Kota/plan mesajı gelirse RuntimeError (sessizce boş dönmez)."""
    for k in ("Note", "Information", "Error Message"):
        if payload.get(k):
            raise RuntimeError(str(payload[k])[:140])
    out = []
    for x in (payload.get("feed") or [])[:limit]:
        if not x.get("title") or not x.get("url"):
            continue
        try:
            ts = datetime.strptime(x["time_published"], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).timestamp()
        except Exception:
            ts = time.time()
        tk = next((t for t in x.get("ticker_sentiment", []) if t.get("ticker") == symbol), None)
        score = float(tk["ticker_sentiment_score"]) if tk and tk.get("ticker_sentiment_score") not in (None, "") else x.get("overall_sentiment_score")
        out.append({"id": x["url"], "title": x["title"][:240], "link": x["url"], "source": x.get("source") or "Alpha Vantage", "summary": (x.get("summary") or "")[:300], "ts": ts,
                    "av_score": float(score) if score is not None else None, "av_label": (tk or {}).get("ticker_sentiment_label") or x.get("overall_sentiment_label"),
                    "av_relevance": float(tk["relevance_score"]) if tk and tk.get("relevance_score") else None})
    return out


_XBRL_TAGS = {"revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"), "net_income": ("NetIncomeLoss",),
              "assets": ("Assets",), "debt": ("LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtCurrent")}


def parse_sec_xbrl(payload: dict) -> dict:
    """SEC companyfacts → çeyreklik/yıllık gelir, net kâr, varlık, borç; YoY büyüme ve net marj (anahtarsız, birincil kaynak)."""
    facts = ((payload or {}).get("facts") or {}).get("us-gaap") or {}
    def series(tags, start_key):
        for tag in tags:
            ent = ((facts.get(tag) or {}).get("units") or {}).get("USD")
            if not ent:
                continue
            seen: dict = {}
            for e in ent:
                if e.get("form") not in ("10-Q", "10-K") or "end" not in e:
                    continue
                try:
                    end = datetime.strptime(e["end"], "%Y-%m-%d").date()
                    dur = (end - datetime.strptime(e["start"], "%Y-%m-%d").date()).days if e.get("start") else None
                except Exception:
                    continue
                kind = "instant" if dur is None else "q" if 80 <= dur <= 100 else "a" if 350 <= dur <= 380 else None
                if kind is None:
                    continue
                k = (kind, e["end"])
                if k not in seen or e.get("filed", "") >= seen[k]["filed"]:
                    seen[k] = {"end": e["end"], "val": e["val"], "filed": e.get("filed", ""), "form": e["form"], "kind": kind, "tag": tag}
            if seen:
                return sorted(seen.values(), key=lambda r: r["end"])
        return []
    res = {}
    for name, tags in _XBRL_TAGS.items():
        rows = series(tags, None)
        if name in ("assets", "debt"):
            res[name] = [r for r in rows if r["kind"] == "instant"][-4:]
        else:
            res[name] = {"quarterly": [r for r in rows if r["kind"] == "q"][-6:], "annual": [r for r in rows if r["kind"] == "a"][-3:]}
    q = res["revenue"]["quarterly"]
    if q:
        last = q[-1]
        prior = next((r for r in q[:-1] if 340 <= (datetime.strptime(last["end"], "%Y-%m-%d") - datetime.strptime(r["end"], "%Y-%m-%d")).days <= 390), None)
        res["revenue_yoy_pct"] = round((last["val"] / prior["val"] - 1) * 100, 1) if prior and prior["val"] else None
        ni = next((r for r in res["net_income"]["quarterly"] if r["end"] == last["end"]), None)
        res["net_margin_pct"] = round(ni["val"] / last["val"] * 100, 1) if ni and last["val"] else None
        res["latest_quarter"] = last["end"]
    return res


def news_summary(rows: list[dict]) -> dict:
    pos = [r for r in rows if r["sentiment"] > 0.15]
    neg = [r for r in rows if r["sentiment"] < -0.15]
    neu = len(rows) - len(pos) - len(neg)
    n = len(rows)
    bias = "Boğa (olumlu)" if len(pos) > len(neg) * 1.3 and pos else "Ayı (olumsuz)" if len(neg) > len(pos) * 1.3 and neg else "Dengeli"
    cats: dict = {}
    for r in rows:
        cats[r["category_label"]] = cats.get(r["category_label"], 0) + 1
    return {"articles": n, "positive": len(pos), "neutral": neu, "negative": len(neg), "bias": bias,
            "pct": {"positive": round(len(pos) / n * 100) if n else 0, "neutral": round(neu / n * 100) if n else 0, "negative": round(len(neg) / n * 100) if n else 0},
            "avg_confidence": round(float(np.mean([r["credibility"] for r in rows])) * 100) if n else None,
            "categories": sorted(cats.items(), key=lambda kv: -kv[1])}


def parse_sec_recent(payload: dict, cik: str, n: int = 20) -> list[dict]:
    rec = ((payload or {}).get("filings") or {}).get("recent") or {}
    out = []
    for i, f in enumerate(rec.get("form", [])[:n]):
        acc = rec["accessionNumber"][i].replace("-", "")
        out.append({"form": f, "label": SEC_FORMS.get(f), "date": rec["filingDate"][i], "link": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{rec['primaryDocument'][i]}"})
    return out


SEC_FORMS = {"8-K": "Önemli olay bildirimi", "10-Q": "Çeyreklik rapor", "10-K": "Yıllık rapor", "4": "İçeriden işlem (Form 4)", "SC 13D": "Büyük pay bildirimi", "SC 13G": "Büyük pay bildirimi",
             "SCHEDULE 13G": "Büyük pay bildirimi", "SCHEDULE 13D": "Büyük pay bildirimi", "S-3": "Yeni menkul kıymet kaydı", "424B5": "Menkul kıymet ihracı", "DEF 14A": "Vekâlet beyanı", "144": "Satış niyeti bildirimi (Form 144)"}


def parse_sec_submissions(payload: dict, cik: str, now_ts: float | None = None, max_age_days: int = 30) -> list[dict]:
    rec = ((payload or {}).get("filings") or {}).get("recent") or {}
    forms, dates, accs, docs = rec.get("form", []), rec.get("filingDate", []), rec.get("accessionNumber", []), rec.get("primaryDocument", [])
    now_ts = now_ts or time.time()
    out = []
    for i, f in enumerate(forms):
        if f not in SEC_FORMS or i >= len(dates) or i >= len(accs):
            continue
        try:
            ts = datetime.strptime(dates[i], "%Y-%m-%d").replace(tzinfo=timezone.utc, hour=21).timestamp()
        except ValueError:
            continue
        if now_ts - ts > max_age_days * 86400:
            continue
        acc = accs[i].replace("-", "")
        link = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{docs[i] if i < len(docs) else ''}"
        out.append({"id": link, "title": f"SEC {f}: {SEC_FORMS[f]}", "link": link, "source": "SEC EDGAR", "summary": f"Form {f} · dosyalama tarihi {dates[i]}", "ts": ts})
    return out


# ---------------------------------------------------------------------------------------------- teknik yardımcılar
def _atr(frame, n: int = 14) -> float | None:
    if frame is None or len(frame.c) < n + 2:
        return None
    h, l, c = frame.h, frame.l, frame.c
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    return float(tr[-n:].mean())


def _sha(core: dict) -> str:
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()


def risk_level(atr_pct: float) -> str:
    return "düşük" if atr_pct < 1.5 else "orta" if atr_pct < 3.0 else "yüksek"


def calibrate(raw: float, wins: int, n: int) -> float | None:
    """Ham model puanı + ölçülmüş isabet (Beta öncül). n=0 ise kalibre edilemez → None."""
    if n <= 0:
        return None
    return round((wins + CAL_PRIOR * raw) / (n + CAL_PRIOR), 3)


def report_to_text(rep: dict) -> str:
    """Raporu kopyalanabilir düz metne çevirir (sohbet/e-posta/not uygulaması için)."""
    S = rep.get("sections", {})
    f = lambda v, n=2: "ölçülmedi" if v is None else (f"{v:,.{n}f}" if isinstance(v, (int, float)) else str(v))
    L = [f"{rep['company']} ({rep['symbol']}) GÜNLÜK RAPOR — {rep['date']}", f"Veri durumu: {rep.get('data_status')} · {rep.get('sufficiency')}", ""]
    m = S.get("1_market", {})
    L += ["1) PİYASA", f"Fiyat: {f(m.get('price'))}{'' if m.get('change_pct') is None else f' ({f(m.get("change_pct"))}%)'} · durum {m.get('status')} · kaynak {m.get('source')}",
          f"Gün açılış/yüksek/düşük: {f(m.get('day_open'))} / {f(m.get('day_high'))} / {f(m.get('day_low'))} · VWAP {f(m.get('vwap'))} · hacim {f(m.get('volume_today'), 0)}", ""]
    n = S.get("2_news", {})
    L += ["2) HABERLER", n.get("summary", "")]
    for i, r in enumerate(n.get("top5", []), 1):
        L.append(f"{i}. {r.get('title')} — {r.get('sentiment_label')}, etki {r.get('impact_horizon', '')}, {r.get('verification', '')} [{r.get('publisher')}] {r.get('link', '')}")
    L.append("")
    pr = S.get("3_projects", [])
    L += ["3) ÜRÜN / PROJELER"] + [f"- {x.get('name', x) if isinstance(x, dict) else x}" for x in pr[:12]] + [""]
    ch = S.get("4_chain", {})
    L += ["4) MÜŞTERİ / TEDARİK / RAKİP"] + [f"{k}: {', '.join(str(i.get('name', i)) if isinstance(i, dict) else str(i) for i in v[:10])}" for k, v in ch.items() if isinstance(v, list) and v] + [""]
    fin = S.get("5_financial", {})
    L += ["5) FİNANSAL", (("Finnhub: " + " · ".join(f"{k}: {f(v)}" for k, v in (fin.get("metrics") or {}).items())) if fin.get("available") else fin.get("note", ""))]
    sx = fin.get("sec") or {}
    if sx.get("available"):
        L.append(f"SEC XBRL: son çeyrek {sx.get('latest_quarter')} · gelir yıllık değişim {f(sx.get('revenue_yoy_pct'))}% · net marj {f(sx.get('net_margin_pct'))}%")
    L.append("")
    t = S.get("6_technical", {})
    L += ["6) TEKNİK", f"ATR(günlük) {f(t.get('atr_daily'))} · 20g volatilite %{f(t.get('volatility_20d_pct'), 1)} · 1s hacim oranı {f(t.get('volume_ratio_1h'))} · VWAP {f(t.get('vwap'))}", ""]
    sc = S.get("7_scenarios", {})
    L += ["7) SENARYO / RİSK", str(sc.get("label", ""))]
    for x in (sc.get("scenarios") or []):
        L.append(f"- {x.get('name', x.get('label', ''))}: {x.get('text', x.get('desc', ''))}" if isinstance(x, dict) else f"- {x}")
    L += ["Risk: " + json.dumps(sc.get("risk"), ensure_ascii=False)[:400], ""]
    pf = S.get("8_performance", {})
    L += ["8) TAHMİN PERFORMANSI", f"Sonuçlanan {pf.get('resolved', pf.get('n', 0))} · yön isabeti {f(pf.get('direction_accuracy_pct'), 1)}%", ""]
    L += ["9) KAYNAKLAR"] + [f"- {x['publisher']}: {x['link']}" for x in S.get("9_sources", [])]
    L += ["", rep.get("status_line", ""), "Not: yatırım tavsiyesi değildir; yalnız sanal (paper) işlem."]
    return "\n".join(L)


def build_prediction(co: dict, horizon: str, price: float, atr_d: float, rep: dict | None, costs_bps: float, now: float) -> dict:
    """Saf fonksiyon (ağsız test edilebilir). rep: terminal.analyze çıktısı (yön + güven + kaynaklar)."""
    h = HORIZONS[horizon]
    act = (rep or {}).get("action")
    d = "up" if act == "BUY" else "down" if act == "SELL" else "flat"
    span = atr_d * math.sqrt(h["days"])
    sgn = 1 if d == "up" else -1 if d == "down" else 0
    target = price + sgn * span * K_TARGET if sgn else None
    stop = price - sgn * span * K_STOP if sgn else None
    gross = sgn * span * K_TARGET / price * 100 if sgn else 0.0
    net = gross - 2 * costs_bps / 100 if sgn else 0.0
    atr_pct = atr_d / price * 100
    raw = float((rep or {}).get("confidence") or 0.0)
    core = {"co": co["id"], "horizon": horizon, "t": now, "price": round(price, 4), "direction": d, "target": target and round(target, 4), "stop": stop and round(stop, 4)}
    return {"co": co["id"], "horizon": horizon, "horizon_label": h["label"], "horizon_days": h["days"], "created_ts": now,
            "created_iso": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"), "price": price, "direction": d,
            "target": target, "stop": stop, "band_pct": round(span * K_TARGET / price * 100, 2), "expected_return_pct": round(net, 2), "expected_gross_pct": round(gross, 2),
            "risk": risk_level(atr_pct), "atr_pct": round(atr_pct, 2), "conf_raw": round(raw, 3), "conf_calibrated": None,
            "rr": round(K_TARGET / K_STOP, 2) if sgn else None, "sources": ["Fiyat/hacim (sağlayıcı zinciri)", "Teknik+makro motorları (terminal.analyze)"],
            "rationale": (rep or {}).get("headline") or ("; ".join((rep or {}).get("blockers", [])[:2]) or "Yön teyidi yok → yatay/belirsiz senaryo"),
            "status": "open", "sha256": _sha(core), "core": core, "version": 1, "supersedes": None}


def resolve_prediction(p: dict, px: float, now: float, news_neg: bool = False) -> dict | None:
    """Açık tahmini sonuçlandırır (hedef/stop/süre sonu). Çekirdek alanlara dokunmaz; yalnız sonuç alanları eklenir."""
    d = p["direction"]
    expire = p["created_ts"] + p["horizon_days"] * 86400 * CAL_DAYS
    st = None
    if d == "up":
        st = "stop" if px <= p["stop"] else "target" if px >= p["target"] else None
    elif d == "down":
        st = "stop" if px >= p["stop"] else "target" if px <= p["target"] else None
    if st is None and now >= expire:
        st = "expired"
    if st is None:
        return None
    exit_px = p["stop"] if st == "stop" else p["target"] if st == "target" else px
    move = (exit_px - p["price"]) / p["price"] * 100
    sgn = 1 if d == "up" else -1 if d == "down" else 0
    if d == "flat":
        hit_dir = abs(move) <= p["band_pct"]
    else:
        hit_dir = (sgn * move) > 0
    cost = (p["expected_gross_pct"] - p["expected_return_pct"]) if sgn else 0.0
    net = sgn * move - cost if sgn else 0.0
    days = (now - p["created_ts"]) / 86400
    reason = None
    if not hit_dir:
        if st == "stop" and days < 1:
            reason = "Çok erken stop: kısa vadeli gürültü / volatilite şoku"
        elif abs(move) > 2.5 * p["atr_pct"]:
            reason = "Beklenenden büyük fiyat şoku (haber/olay olasılığı)"
        elif news_neg and d == "up":
            reason = "Olumsuz haber akışı yönü tersine çevirdi"
        else:
            reason = "Trend tersine döndü / teknik kurulum bozuldu"
    return {"status": st, "closed_ts": now, "exit": round(exit_px, 4), "move_pct": round(move, 2), "net_return_pct": round(net, 2), "hit_dir": bool(hit_dir),
            "target_hit": st == "target", "stop_hit": st == "stop", "abs_error_pct": round(abs(move - p["expected_gross_pct"] * (1 if sgn >= 0 else -1)) if sgn else abs(move), 2),
            "days_to_resolve": round(days, 2), "miss_reason": reason}


def performance(preds: list[dict]) -> dict:
    """Gerçekleşen sonuçlardan ölçüm. n=0 → None (ölçülmemiş oran uydurulmaz)."""
    def agg(rows):
        done = [r for r in rows if r["status"] != "open"]
        dire = [r for r in done if r["direction"] != "flat"]
        n = len(done)
        rate = lambda xs, f: (round(sum(1 for r in xs if f(r)) / len(xs) * 100, 1) if xs else None)  # noqa: E731
        reasons: dict = {}
        for r in done:
            if r.get("miss_reason"):
                reasons[r["miss_reason"]] = reasons.get(r["miss_reason"], 0) + 1
        return {"total": len(rows), "open": len(rows) - n, "resolved": n,
                "direction_accuracy_pct": rate(done, lambda r: r["hit_dir"]), "target_hit_pct": rate(dire, lambda r: r["target_hit"]),
                "stop_hit_pct": rate(dire, lambda r: r["stop_hit"]),
                "mean_abs_error_pct": round(float(np.mean([r["abs_error_pct"] for r in done])), 2) if done else None,
                "avg_net_return_pct": round(float(np.mean([r["net_return_pct"] for r in dire])), 2) if dire else None,
                "avg_days_to_resolve": round(float(np.mean([r["days_to_resolve"] for r in done])), 2) if done else None,
                "wins": sum(1 for r in done if r["hit_dir"]), "miss_reasons": sorted(reasons.items(), key=lambda kv: -kv[1])}
    out = {"all": agg(preds)}
    for k in HORIZONS:
        out[k] = agg([p for p in preds if p["horizon"] == k])
    out["note"] = ("Oranlar yalnız SONUÇLANMIŞ tahminlerden hesaplanır; komisyon, spread ve kayma net getiriye dahildir. "
                   "n küçükken oranlar istatistiksel olarak anlamsızdır." if preds else "Henüz kayıtlı tahmin yok: başarı oranı ölçülmedi.")
    return out


# ---------------------------------------------------------------------------------------------- robot
class CompanyRobot:
    """Tek şirkete özel robot. Tüm kalıcı kayıtlar `co_*:<id>` türlerinde; başka robotun türlerine ERİŞMEZ."""

    def __init__(self, cid: str, terminal) -> None:
        self.co = COMPANIES[cid]
        self.id = cid
        self.t = terminal
        self.store = terminal.store
        self.k = {n: f"co_{n}:{cid}" for n in ("news", "pred", "report", "meta", "crit")}
        self.scan = {"cycles": 0, "last_ms": None, "avg_ms": None, "max_ms": None, "last_ts": None, "price_ticks": 0, "last_price_gap_ms": None}
        self.lock = threading.RLock()
        self.prices: deque = deque(maxlen=900)   # (ts, px) ≈ son 15 dk
        self.health = {"price": {"ok": None, "ts": None, "err": None}, "news": {"ok": None, "ts": None, "err": None}, "sec": {"ok": None, "ts": None, "err": None},
                       "predict": {"ok": None, "ts": None, "err": None}, "fundamentals": {"ok": None, "ts": None, "err": None},
                       "alpha": {"ok": None, "ts": None, "err": None}}
        self._fund: dict = {"ts": 0.0, "data": None}
        self._secf: dict = {"ts": 0.0, "data": None}
        self._last = {"news": 0.0, "sec": 0.0, "resolve": 0.0, "predict": 0.0, "report_day": None, "scan": 0.0}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------- yaşam döngüsü
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name=f"co-{self.id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.cycle()
            except Exception as e:  # tek hata döngüyü öldürmesin
                self.health["predict"]["err"] = f"döngü: {e}"[:160]
            self._stop.wait(float(os.getenv("CO_TICK_SEC", "5" if runtime.light() else "1")))

    def cycle(self, now: float | None = None) -> None:
        t0 = time.perf_counter()
        try:
            self._cycle(now or time.time())
        finally:
            ms = (time.perf_counter() - t0) * 1000
            sc = self.scan
            sc["cycles"] += 1
            sc["last_ms"] = round(ms, 2)
            sc["avg_ms"] = round(ms if sc["avg_ms"] is None else sc["avg_ms"] * 0.98 + ms * 0.02, 2)
            sc["max_ms"] = round(max(sc["max_ms"] or 0, ms), 2)
            sc["last_ts"] = time.time()

    def _cycle(self, now: float) -> None:
        self.tick(now)
        if self.id == "amd" and now - self._last.get("rules", 0) >= 5:
            self._last["rules"] = now
            try:
                from app.services import watch_tools
                watch_tools.check_rules(self.t)
            except Exception as e:
                self.health["price"]["err"] = f"alarm: {e}"[:120]
        if now - self._last["scan"] >= 30:
            self._last["scan"] = now
            self.scan_market(now)
            try:
                self.auto_trade(now)
            except Exception as e:
                self.health["predict"]["err"] = f"robot: {e}"[:120]
        if now - self._last["news"] >= float(os.getenv("CO_NEWS_SEC", "45")):
            self._last["news"] = now
            self.poll_news()
        if now - self._last["sec"] >= 600:
            self._last["sec"] = now
            self.poll_sec()
        if now - self._last["resolve"] >= 30:
            self._last["resolve"] = now
            self.resolve_open(now)
        every = 900 if self.market_open() else 3600
        if now - self._last["predict"] >= every:
            self._last["predict"] = now
            self.make_predictions(now)
        if now - self._last.get("analyst", 0) >= 6 * 3600 and os.getenv("FINNHUB_API_KEY"):
            self._last["analyst"] = now
            self.analyst_snapshot(now)
        self.maybe_daily_report(now)
        self.check_health(now)

    # ------------------------------------------------------------- fiyat / piyasa
    def market_open(self) -> bool:
        try:
            from app.markets.registry import venue_is_open
            return bool(venue_is_open("NYSE", datetime.now(timezone.utc)))
        except Exception:
            return False

    def _live_src(self):
        try:
            from app.services import ticker
            pr = ticker.get_ticker()._pri.get(f"{self.co['market']}:{self.co['symbol']}")
            return {"finnhub": "Finnhub", "twelvedata": "Twelve Data"}.get(pr[0]) if pr and time.time() - pr[1] < 30 else None
        except Exception:
            return None

    def _tick_row(self):
        try:
            from app.services import ticker
            return ticker.get_ticker().ticks.get(f"{self.co['market']}:{self.co['symbol']}")
        except Exception:
            return None

    def tick(self, now: float) -> None:
        tk = self._tick_row()
        if tk and now - tk[2] < 120:
            with self.lock:
                if not self.prices or self.prices[-1][1] != tk[0] or now - self.prices[-1][0] > 5:
                    if self.prices:
                        self.scan["last_price_gap_ms"] = round((now - self.prices[-1][0]) * 1000)
                    self.prices.append((now, float(tk[0])))
                    self.scan["price_ticks"] += 1
            self.health["price"].update({"ok": True, "ts": tk[2], "err": None})
            self.detect_anomaly(now)

    def detect_anomaly(self, now: float) -> None:
        with self.lock:
            pts = list(self.prices)
        if len(pts) < 20:
            return
        px = pts[-1][1]
        ref1 = next((p for t, p in reversed(pts) if now - t >= 60), None)
        ref5 = next((p for t, p in reversed(pts) if now - t >= 300), None)
        for ref, lab, thr in ((ref1, "1 dk", 0.6), (ref5, "5 dk", 1.2)):
            if ref and abs(px / ref - 1) * 100 >= thr:
                mv = (px / ref - 1) * 100
                self._crit("price", "high", f"Olağan dışı fiyat hareketi: {lab}de {mv:+.2f}% (fiyat {px:.2f})", key=f"anom:{lab}:{int(now // 600)}", now=now)
                return

    def frames(self):
        from app.services import market_feed as feed
        out = {}
        for tf, n in (("1h", 120), ("1d", 260)):
            try:
                out[tf] = feed.get_frame(self.co["market"], self.co["symbol"], tf, n)
            except Exception as e:
                out[tf] = None
                self.health["price"]["err"] = f"{tf}: {e}"[:140]
        return out

    def market(self) -> dict:
        now = time.time()
        fr = self.frames()
        h, d = fr.get("1h"), fr.get("1d")
        tk = self._tick_row()
        opened = self.market_open()
        base = h or d
        out = {"symbol": self.co["symbol"], "exchange": self.co["exchange"], "market_open": opened, "price": None, "change_pct": None, "age_s": None,
               "status": "veri yok", "status_detail": "Fiyat sağlayıcılarından veri alınamadı; eski fiyat canlıymış gibi gösterilmez.", "source": None}
        if base is None:
            out["unavailable"] = self.gaps()
            return out
        sim = bool(base.is_simulated)
        src = base.source
        px, ts = (float(tk[0]), float(tk[2])) if tk and now - tk[2] < 600 else (float(base.c[-1]), float(base.t[-1]))
        out.update({"price": px, "price_ts": ts, "age_s": round(now - ts, 1), "source": src, "change_pct": (tk[1] if tk else None)})
        if sim:
            out["status"], out["status_detail"] = "SİMÜLASYON", "Veri gerçek piyasa verisi değildir (SİMÜLASYON modu)."
        elif not opened:
            out["status"], out["status_detail"] = "PİYASA KAPALI", f"Son fiyat {datetime.fromtimestamp(ts, timezone.utc):%d.%m.%Y %H:%M} UTC; seans dışı."
        elif now - ts <= 30 and self._live_src():
            out["status"], out["status_detail"] = "CANLI", f"{self._live_src()} anlık fiyat (borsa zamanı {int(now - ts)} sn önce). Mum/hacim kaynağı: {src}."
            out["source"] = self._live_src()
        elif now - ts <= 30 and src == "alpaca":
            out["status"], out["status_detail"] = "CANLI", "Alpaca/IEX beslemesi (hacim yalnız IEX payı)."
        elif now - ts <= 30:
            out["status"], out["status_detail"] = "CANLI (gecikmeli olabilir)", f"Kaynak {src}: ücretsiz katmanda 0–15 dk gecikme olabilir; lisanslı gerçek zamanlı için Polygon/Alpaca anahtarı girin."
        else:
            out["status"], out["status_detail"] = "BAYAT", f"Son güncelleme {int(now - ts)} sn önce — canlı değil."
        if h is not None and len(h.c):
            last_day = datetime.fromtimestamp(float(h.t[-1]), timezone.utc).date()
            idx = [i for i, t in enumerate(h.t) if datetime.fromtimestamp(float(t), timezone.utc).date() == last_day]
            if idx:
                o = float(h.o[idx[0]]); hi = float(max(h.h[idx])); lo = float(min(h.l[idx]))
                v = h.v[idx]; tp = (h.h[idx] + h.l[idx] + h.c[idx]) / 3
                out.update({"day_open": o, "day_high": hi, "day_low": lo, "volume_today": float(v.sum()),
                            "vwap": float((tp * v).sum() / v.sum()) if v.sum() > 0 else None})
            if len(h.v) > 21 and h.v[-21:-1].mean() > 0:
                out["volume_ratio_1h"] = round(float(h.v[-1] / h.v[-21:-1].mean()), 2)
        if d is not None and len(d.c) >= 2:
            out["prev_close"] = float(d.c[-2] if datetime.fromtimestamp(float(d.t[-1]), timezone.utc).date() == datetime.now(timezone.utc).date() else d.c[-1])
            out["atr_daily"] = _atr(d)
            out["volatility_20d_pct"] = round(float(np.std(np.diff(np.log(d.c[-21:]))) * math.sqrt(252) * 100), 1) if len(d.c) > 21 else None
            out["range_52w"] = [float(d.l[-252:].min()), float(d.h[-252:].max())]
        out["unavailable"] = self.gaps()
        return out

    def gaps(self) -> list[str]:
        g = ["Bid/Ask fiyatları (Level-1 lisanslı besleme gerekir)", "Premarket / after-hours hareketleri (Polygon/Alpaca anahtarı gerekir)",
             "Opsiyon piyasası verileri (opsiyon lisansı gerekir)", "Ekonomik takvim (ücretsiz ve güvenilir kaynak bağlı değil)",
             "Kurumsal 13F portföy değişimleri (yalnız SEC dosyalama başlıkları izlenir)"]
        if not os.getenv("FINNHUB_API_KEY"):
            g.append("Bilanço/analist hedef verileri (FINNHUB_API_KEY girilmedi)")
        return g

    # ------------------------------------------------------------- haber
    def _fetch(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/xml, application/rss+xml, application/json, */*"})
        with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310
            return r.read(2_000_000)

    def poll_news(self) -> int:
        from app.services.news_feed import get_feed, parse_feed
        items, errs = [], []
        urls = [("Google News", "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": self.co["rss_q"], "hl": "en-US", "gl": "US", "ceid": "US:en"})),
                ("Yahoo Finance", f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={self.co['yahoo_s']}&region=US&lang=en-US")]
        for name, u in urls:
            try:
                items += parse_feed(self._fetch(u), name)
            except Exception as e:
                errs.append(f"{name}: {e}"[:100])
        if alpha_key():
            try:
                items += parse_alpha_news(json.loads(self._fetch("https://www.alphavantage.co/query?" + urllib.parse.urlencode({"function": "NEWS_SENTIMENT", "tickers": self.co["symbol"], "sort": "LATEST", "limit": 40, "apikey": alpha_key()}))), self.co["symbol"])
                self.health["alpha"].update({"ok": True, "ts": time.time(), "err": None})
            except Exception as e:
                self.health["alpha"].update({"ok": False, "ts": time.time(), "err": str(e)[:140]})
        if os.getenv("FINNHUB_API_KEY", "").strip():
            try:
                end = datetime.now(timezone.utc).date()
                items += parse_finnhub_company_news(self._fh("company-news", symbol=self.co["symbol"], **{"from": str(end - timedelta(days=5)), "to": str(end)}), 40)
            except Exception as e:
                errs.append(f"Finnhub: {e}"[:100])
        try:  # ortak haber akışından yalnızca KENDİ anahtar sözcüklerine uyanlar
            items += [i for i in get_feed().snapshot(300)["items"]]
        except Exception:
            pass
        n = self.ingest(items)
        ok = len(errs) < len(urls)
        self.health["news"].update({"ok": ok, "ts": time.time(), "err": "; ".join(errs) or None})
        return n

    # ------------------------------------------------------------- kritik veri akışı ve sürekli tarama
    def _crit(self, kind: str, sev: str, text: str, link: str | None = None, key: str | None = None, now: float | None = None, meta: dict | None = None) -> bool:
        """Önemli olayı BU robota ait kritik akışa yazar (tekrarı önler), uyarı üretir ve canlı olay yoluna basar."""
        now = now or time.time()
        k = hashlib.sha1((key or text).encode()).hexdigest()[:16]
        with self.lock:
            if self.store.get(self.k["crit"], k):
                return False
            doc = {"key": k, "ts": now, "seen_ts": time.time(), "kind": kind, "severity": sev, "text": text, "link": link, "co": self.id, "name": self.co["name"], "meta": meta or {}}
            self.store.put(self.k["crit"], k, doc)
        try:
            self.t.add_alert("signal" if sev == "high" else "info", f"co_{kind}", f"{self.co['name']} · {text}"[:200], self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:{k}", ttl=86400)
            from app.services import events
            events.publish("critical", {"co": self.id, "kind": kind, "severity": sev, "text": text, "ts": now})
        except Exception:
            pass
        return True

    def critical(self, limit: int = 80, hours: float | None = None) -> list[dict]:
        rows = self.store.list(self.k["crit"], 500)
        if hours:
            rows = [r for r in rows if time.time() - r["ts"] <= hours * 3600]
        return sorted(rows, key=lambda r: -r["ts"])[:limit]

    def scan_market(self, now: float) -> None:
        """30 sn'de bir: hacim patlaması, günlük kırılım (Donchian-20) ve destek/direnç kaybı taraması."""
        try:
            fr = self.frames()
            h, d = fr.get("1h"), fr.get("1d")
            if h is not None and not h.is_simulated and len(h.v) > 21 and h.v[-21:-1].mean() > 0:
                r = float(h.v[-1] / h.v[-21:-1].mean())
                if r >= 3:
                    self._crit("volume", "high", f"Beklenmeyen işlem hacmi: son saat ortalamanın {r:.1f}× katı", key=f"vol:{int(h.t[-1])}", now=now)
            if d is not None and not d.is_simulated and len(d.c) > 25:
                px = float((self._tick_row() or [d.c[-1]])[0])
                hi, lo = float(d.h[-21:-1].max()), float(d.l[-21:-1].min())
                day = int(d.t[-1])
                if px > hi:
                    self._crit("technical", "high", f"Teknik kırılım: fiyat {px:.2f}, 20 günlük zirve {hi:.2f} üstünde", key=f"brk_up:{day}", now=now)
                elif px < lo:
                    self._crit("technical", "high", f"Teknik kırılım (aşağı): fiyat {px:.2f}, 20 günlük dip {lo:.2f} altında", key=f"brk_dn:{day}", now=now)
                from app.analysis import indicators as I
                a = _atr(d)
                lv = I.sr_levels(d.h, d.l, d.c, a or 0.0)
                sup, res = lv.get("support"), lv.get("resistance")
                prev = float(d.c[-2])
                if sup and prev >= sup["price"] > px:
                    self._crit("technical", "high", f"Önemli destek kaybı: {sup['price']:.2f} seviyesi aşağı kırıldı ({sup['touches']} dokunuş)", key=f"sup:{round(sup['price'],1)}:{day}", now=now)
                if res and prev <= res["price"] < px:
                    self._crit("technical", "medium", f"Direnç aşıldı: {res['price']:.2f} seviyesi yukarı kırıldı", key=f"res:{round(res['price'],1)}:{day}", now=now)
        except Exception as e:
            self.health["price"]["err"] = f"tarama: {e}"[:120]

    def poll_sec(self) -> int:
        try:
            p = json.loads(self._fetch(f"https://data.sec.gov/submissions/CIK{self.co['cik']}.json"))
            fl = parse_sec_submissions(p, self.co["cik"])
            n = self.ingest(fl, force=True)
            for it in fl[:15]:
                if time.time() - it["ts"] <= 3 * 86400 and re.search(r"\b(8-K|10-Q|10-K|4|144)\b", it.get("title", "")):
                    self._crit("sec", "high", it["title"][:160], link=it.get("link"), key=f"sec:{it.get('key') or it['title']}", now=it["ts"])
            self.health["sec"].update({"ok": True, "ts": time.time(), "err": None})
            return n
        except Exception as e:
            self.health["sec"].update({"ok": False, "ts": time.time(), "err": str(e)[:140]})
            return 0

    def relevant(self, it: dict) -> bool:
        text = (it["title"] + " " + it.get("summary", "")).lower()
        return any(re.search(r"\b" + re.escape(k.strip()) + r"\b", text) for k in self.co["keys"])

    def ingest(self, items: list[dict], force: bool = False) -> int:
        new = 0
        with self.lock:
            stored = self.store.list(self.k["news"], NEWS_KEEP)
            seen = {s["id"] for s in stored}
            recent = [(s["tok"], s["key"]) for s in stored if time.time() - s["ts"] < 48 * 3600 and not s.get("dup_of")]
            for it in sorted(items, key=lambda x: x["ts"]):
                if it["id"] in seen or not (force or self.relevant(it)):
                    continue
                c = classify(it["title"], it.get("summary", ""), it["source"], it["link"], it.get("av_score"))
                tok = sorted(_tokens(c["title"]))
                dup = next((k for tk, k in recent if jaccard(set(tok), set(tk)) >= 0.6), None)
                key = hashlib.sha1(it["id"].encode()).hexdigest()[:16]
                doc = {**c, "id": it["id"], "key": key, "link": it["link"], "source": it["source"], "ts": it["ts"], "seen_ts": time.time(), "tok": tok, "dup_of": dup, "company": self.co["name"], "av_label": it.get("av_label"), "av_score": it.get("av_score")}
                self.store.put(self.k["news"], key, doc)
                seen.add(it["id"])
                if not dup:
                    recent.append((tok, key))
                    new += 1
                    self._news_alert(doc)
        return new

    def _news_alert(self, d: dict) -> None:
        if time.time() - d["ts"] > 6 * 3600:
            return
        big = d["credibility"] >= 0.8 and (abs(d["sentiment"]) >= 0.5 or d["category"] in ("earnings", "regulation", "customer", "exec", "sec"))
        if big:
            self._crit("news", "high" if d["category"] in ("earnings", "regulation", "sec") or abs(d["sentiment"]) >= 0.7 else "medium",
                       f"{d['category_label']} · {d['sentiment_label']}: {d['title'][:140]}", link=d["link"], key=f"news:{d['key']}", now=d["ts"], meta={"publisher": d["publisher"], "verification": d["verification"]})

    def news(self, limit: int = 60, hours: float | None = None, include_dups: bool = False) -> list[dict]:
        rows = self.store.list(self.k["news"], NEWS_KEEP)
        if hours:
            rows = [r for r in rows if time.time() - r["ts"] <= hours * 3600]
        if not include_dups:
            rows = [r for r in rows if not r.get("dup_of")]
        rows.sort(key=lambda r: -r["ts"])
        return [{k: v for k, v in r.items() if k not in ("tok", "key")} for r in rows[:limit]]

    def dup_count(self) -> int:
        return sum(1 for r in self.store.list(self.k["news"], NEWS_KEEP) if r.get("dup_of"))

    # ------------------------------------------------------------- proje / tedarik zinciri
    def projects(self) -> dict:
        rows = self.news(200, include_dups=True)
        def evidence(keys):
            hit = [r for r in rows if any(re.search(r"\b" + re.escape(k.strip()) + r"\b", (r["title"]).lower()) for k in keys)]
            return {"mentions": len(hit), "latest": ({"title": hit[0]["title"], "link": hit[0]["link"], "ts": hit[0]["ts"], "verification": hit[0]["verification"]} if hit else None)}
        prods = [{"name": n, **evidence(k)} for n, k in self.co["products"]]
        ents = []
        for e in self.co["entities"]:
            ev = evidence(e["keys"])
            ents.append({"name": e["name"], "kind": e["kind"], "note": e["note"], **ev,
                         "status": "haberle desteklendi (kaynağı kontrol edin)" if ev["mentions"] else "genel bilgi · doğrulanmadı",
                         "verified": False})
        groups = {"customers": [e for e in ents if e["kind"] == "müşteri"], "suppliers": [e for e in ents if e["kind"] == "tedarikçi"],
                  "partners": [e for e in ents if e["kind"] == "ortak/rakip"], "competitors": [e for e in ents if e["kind"] == "rakip"]}
        return {"products": prods, **groups,
                "note": "İlişki listesi şartnamedeki isimlerden gelen STATİK genel bilgidir; 'doğrulanmış' etiketi yalnızca SEC/şirket açıklaması gibi birincil kaynakla konabilir. "
                        "Haber sayacı, başlıklarda geçen anma sayısıdır (kanıt değil, ipucu)."}

    # ------------------------------------------------------------- tahmin veritabanı
    def preds(self) -> list[dict]:
        rows = self.store.list(self.k["pred"], 2000)
        return sorted(rows, key=lambda r: -r["seq"])

    def verify(self, p: dict) -> bool:
        return _sha(p["core"]) == p["sha256"]

    def make_predictions(self, now: float | None = None, force: bool = False) -> list[dict]:
        now = now or time.time()
        made = []
        try:
            fr = self.frames()
            d, h = fr.get("1d"), fr.get("1h")
            if d is None or any(f is not None and f.is_simulated for f in (d, h)):
                self.health["predict"].update({"ok": False, "ts": now, "err": "veri yok veya SİMÜLASYON: tahmin üretilmedi"})
                return []
            atr_d, price = _atr(d), float((self._tick_row() or [d.c[-1]])[0])
            if not atr_d:
                self.health["predict"].update({"ok": False, "ts": now, "err": "ATR hesaplanamadı (yetersiz geçmiş)"})
                return []
            reps = {}
            for tf in ("1h", "1d"):
                try:
                    reps[tf] = self.t.analyze(self.co["market"], self.co["symbol"], tf, persist=False)
                except Exception as e:
                    reps[tf] = None
                    self.health["predict"]["err"] = f"analiz {tf}: {e}"[:140]
            for hz, spec in HORIZONS.items():
                rep = reps.get(spec["tf"])
                if rep is None:
                    continue
                costs = ((rep.get("plan") or {}).get("costs") or {})
                bps = float(costs.get("commission_bps", 2)) + float(costs.get("half_spread_bps", 1.5)) + float(costs.get("slippage_bps", 3))
                p = build_prediction(self.co, hz, price, atr_d, rep, bps, now)
                p["sources"].append("Son haberler: %d kayıt" % len(self.news(100, hours=48)))
                with self.lock:
                    prev = next((x for x in self.preds() if x["horizon"] == hz and x["status"] == "open"), None)
                    if prev and prev["direction"] == p["direction"] and not force and now - prev["created_ts"] < spec["days"] * 86400 * 0.25:
                        continue
                    done = [x for x in self.preds() if x["horizon"] == hz and x["status"] != "open" and x["direction"] != "flat"]
                    p["conf_calibrated"] = calibrate(p["conf_raw"], sum(1 for x in done if x["hit_dir"]), len(done))
                    p["calibration_note"] = (f"{len(done)} sonuçlanmış tahminle kalibre" if done else "kalibre edilmedi: ölçülmüş geçmiş yok — ham model puanı olasılık değildir")
                    if prev and prev["direction"] != p["direction"]:
                        p["supersedes"], p["version"] = prev["seq"], prev["version"] + 1
                        self.t.add_alert("signal", "co_pred_change", f"{self.co['name']} {spec['label']} tahmini değişti: {prev['direction']} → {p['direction']}", self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:chg:{hz}:{p['direction']}:{int(now // 3600)}", ttl=3600)
                    seq = self.store.next_id(self.k["pred"])
                    p["seq"] = seq
                    self.store.put(self.k["pred"], f"{seq:07d}", p)
                    made.append(p)
            self.health["predict"].update({"ok": True, "ts": now, "err": None})
        except Exception as e:
            self.health["predict"].update({"ok": False, "ts": now, "err": str(e)[:160]})
        return made

    def resolve_open(self, now: float | None = None) -> int:
        now = now or time.time()
        n = 0
        tk = self._tick_row()
        px = float(tk[0]) if tk and now - tk[2] < 600 else self.t.price_of(self.co["market"], self.co["symbol"])
        if px is None:
            return 0
        neg = any(r["sentiment"] < -0.3 and r["credibility"] >= 0.6 for r in self.news(30, hours=72))
        with self.lock:
            for p in self.preds():
                if p["status"] != "open":
                    continue
                res = resolve_prediction(p, px, now, neg)
                if res:
                    p.update(res)
                    self.store.put(self.k["pred"], f"{p['seq']:07d}", p)
                    n += 1
        return n

    def performance(self) -> dict:
        ps = self.preds()
        out = performance(ps)
        out["integrity_ok"] = all(self.verify(p) for p in ps)
        out["note_integrity"] = "Tahminlerin çekirdek alanları SHA-256 ile mühürlüdür; sonradan değiştirilirse doğrulama başarısız olur."
        return out

    # ------------------------------------------------------------- finansal (Finnhub)
    def fundamentals(self) -> dict:
        d = self._fundamentals_fh()
        d = dict(d)
        d["sec"] = self.sec_fundamentals()
        return d

    def _fundamentals_fh(self) -> dict:
        key = os.getenv("FINNHUB_API_KEY", "").strip()
        if not key:
            return {"available": False, "note": "FINNHUB_API_KEY girilmedi: gelir/marj/analist hedefi verisi alınamıyor (uydurulmadı)."}
        if self._fund["data"] and time.time() - self._fund["ts"] < 3600:
            return self._fund["data"]
        s, base = self.co["symbol"], "https://finnhub.io/api/v1"
        def get(path, **q):
            return json.loads(self._fetch(f"{base}/{path}?" + urllib.parse.urlencode({**q, "token": key})))
        try:
            today = datetime.now(timezone.utc).date()
            data = {"available": True, "metrics": parse_finnhub_metric(get("stock/metric", symbol=s, metric="all")),
                    "price_target": parse_finnhub_targets(get("stock/price-target", symbol=s)), "recommendation": parse_finnhub_reco(get("stock/recommendation", symbol=s)),
                    "earnings": parse_finnhub_earnings(get("calendar/earnings", symbol=s, **{"from": str(today), "to": str(today.replace(year=today.year + 1))}))[:4]}
            self.health["fundamentals"].update({"ok": True, "ts": time.time(), "err": None})
        except Exception as e:
            self.health["fundamentals"].update({"ok": False, "ts": time.time(), "err": str(e)[:140]})
            return {"available": False, "note": f"Finnhub'a erişilemedi: {str(e)[:100]}"}
        self._fund = {"ts": time.time(), "data": data}
        return data

    def sec_fundamentals(self) -> dict:
        """SEC XBRL companyfacts: gelir, net kâr, varlık, borç (resmî kaynak; anahtar gerekmez)."""
        if self._secf["data"] and time.time() - self._secf["ts"] < 6 * 3600:
            return self._secf["data"]
        try:
            d = parse_sec_xbrl(json.loads(self._fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{self.co['cik']}.json")))
            d = {"available": True, "source": "SEC XBRL companyfacts", **d}
        except Exception as e:
            return {"available": False, "note": f"SEC XBRL alınamadı: {str(e)[:100]} (uydurulmadı)"}
        self._secf = {"ts": time.time(), "data": d}
        return d

    def technical(self, tf: str = "1d", n: int = 120) -> dict:
        """Teknik analiz ekranı: RSI, MACD (çizgi/sinyal/histogram), destek-direnç, EMA, metin sinyalleri."""
        from app.analysis import indicators as I
        from app.services import market_feed as feed
        tf = tf if tf in ("1h", "1d") else "1d"
        f = feed.get_frame(self.co["market"], self.co["symbol"], tf, 260)
        if f is None or len(f.c) < 35:
            return {"available": False, "note": "Yeterli fiyat verisi yok."}
        ind = I.compute_all(f)
        def tail(k):
            return [None if x != x else round(float(x), 4) for x in ind[k][-n:]]
        last = lambda k: (None if ind[k][-1] != ind[k][-1] else float(ind[k][-1]))
        px, rsi_v, m, ms, mh = float(f.c[-1]), last("rsi"), last("macd"), last("macd_signal"), last("macd_hist")
        e20, e50, e200 = last("ema20"), last("ema50"), last("ema200")
        a = last("atr") or 0.0
        lv = I.sr_levels(f.h, f.l, f.c, a)
        sig = []
        if rsi_v is not None:
            sig.append(("RSI", f"{rsi_v:.1f} · " + ("aşırı alım (>70)" if rsi_v > 70 else "aşırı satım (<30)" if rsi_v < 30 else "nötr bölge"), -1 if rsi_v > 70 else 1 if rsi_v < 30 else 0))
        if m is not None and ms is not None:
            sig.append(("MACD", "sinyal çizgisinin üstünde (olumlu)" if m > ms else "sinyal çizgisinin altında (olumsuz)", 1 if m > ms else -1))
        if e20 and e50:
            sig.append(("EMA 20/50", "kısa ortalama uzunun üstünde (yükseliş eğilimi)" if e20 > e50 else "kısa ortalama uzunun altında (düşüş eğilimi)", 1 if e20 > e50 else -1))
        if e200:
            sig.append(("EMA 200", "fiyat üstünde (uzun vade olumlu)" if px > e200 else "fiyat altında (uzun vade zayıf)", 1 if px > e200 else -1))
        score = sum(x[2] for x in sig)
        return {"available": True, "tf": tf, "simulated": bool(f.is_simulated), "source": f.source, "price": px,
                "t": [int(x) for x in f.t[-n:]], "rsi": tail("rsi"), "macd": tail("macd"), "macd_signal": tail("macd_signal"), "macd_hist": tail("macd_hist"),
                "ema": {"ema20": e20, "ema50": e50, "ema200": e200}, "atr": a,
                "last": {"rsi": rsi_v, "macd": m, "macd_signal": ms, "macd_hist": mh},
                "levels": lv.get("levels", []), "support": lv.get("support"), "resistance": lv.get("resistance"),
                "signals": [{"name": a_, "text": b_, "dir": c_} for a_, b_, c_ in sig],
                "verdict": "Teknik görünüm olumlu" if score >= 2 else "Teknik görünüm olumsuz" if score <= -2 else "Teknik görünüm karışık",
                "note": "SİMÜLASYON verisi: sinyaller gerçek piyasayı yansıtmaz." if f.is_simulated else None}

    # ------------------------------------------------------------- analist istihbaratı + SEC
    def _fh(self, path: str, **q):
        key = os.getenv("FINNHUB_API_KEY", "").strip()
        return json.loads(self._fetch(f"https://finnhub.io/api/v1/{path}?" + urllib.parse.urlencode({**q, "token": key})))

    def analysts(self) -> dict:
        base = {"company": self.co["full"], "institutions": INSTITUTIONS, "platforms": PLATFORMS, "official_coverage_page": IR_PAGES[self.id],
                "note": "Kurum adları ARAŞTIRMA KAYNAĞI listesidir; her kurumun bu hisseyi şu an kapsadığının teyidi değildir. Bloomberg/LSEG/CapIQ/FactSet/Visible Alpha lisanslı platformlardır, burada yalnız bağlantıdır."}
        if not os.getenv("FINNHUB_API_KEY", "").strip():
            return {**base, "available": False, "recommendations": [], "price_target": None, "earnings": [], "consensus": None,
                    "unavailable_note": "FINNHUB_API_KEY girilmedi: analist dağılımı, hedef fiyat ve bilanço sürprizleri alınamıyor (uydurulmadı)."}
        try:
            s = self.co["symbol"]
            rec = parse_finnhub_reco_all(self._fh("stock/recommendation", symbol=s))
            return {**base, "available": True, "recommendations": rec, "consensus": consensus(rec[0] if rec else None),
                    "price_target": parse_finnhub_targets(self._fh("stock/price-target", symbol=s)), "earnings": parse_finnhub_surprises(self._fh("stock/earnings", symbol=s))}
        except Exception as e:
            return {**base, "available": False, "recommendations": [], "price_target": None, "earnings": [], "consensus": None, "unavailable_note": f"Finnhub'a erişilemedi: {str(e)[:100]}"}

    def analyst_snapshot(self, now: float | None = None) -> dict | None:
        """Günlük analist anlık görüntüsü (geçmiş izleme). Ortalama hedef fiyat ≥%2 değişirse uyarı."""
        now = now or time.time()
        a = self.analysts()
        if not a["available"]:
            return None
        day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
        m = self.market()
        t = a["price_target"] or {}
        snap = {"date": day, "ts": now, "price": m.get("price"), "price_status": m.get("status"), "target_mean": t.get("mean"), "target_high": t.get("high"), "target_low": t.get("low"),
                "consensus": a["consensus"], "reco": (a["recommendations"] or [None])[0]}
        kind = f"co_analyst:{self.id}"
        prev = next((x for x in self.store.list(kind, 400) if x["date"] != day), None)
        self.store.put(kind, day, snap)
        if prev and prev.get("target_mean") and snap["target_mean"] and abs(snap["target_mean"] / prev["target_mean"] - 1) >= 0.02:
            ch = (snap["target_mean"] / prev["target_mean"] - 1) * 100
            self.t.add_alert("signal", "co_target", f"{self.co['name']} analist ortalama hedef fiyatı değişti: {prev['target_mean']:.1f} → {snap['target_mean']:.1f} ({ch:+.1f}%)", self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:tgt:{day}", ttl=86400)
        return snap

    def analyst_history(self, limit: int = 200) -> list[dict]:
        return sorted(self.store.list(f"co_analyst:{self.id}", limit), key=lambda r: -r["ts"])

    def sec_filings(self, n: int = 20) -> dict:
        try:
            rows = parse_sec_recent(json.loads(self._fetch(f"https://data.sec.gov/submissions/CIK{self.co['cik']}.json")), self.co["cik"], n)
            return {"symbol": self.co["symbol"], "filings": rows, "official_coverage_page": IR_PAGES[self.id], "error": None}
        except Exception as e:
            return {"symbol": self.co["symbol"], "filings": [], "official_coverage_page": IR_PAGES[self.id], "error": f"SEC'e erişilemedi: {str(e)[:100]}"}

    # ------------------------------------------------------------- analiz / sinyal / risk
    def analysis(self) -> dict:
        out = {"frames": {}, "tech": {}}
        for tf in ("1h", "1d"):
            try:
                rep = self.t.analyze(self.co["market"], self.co["symbol"], tf, persist=False)
            except Exception as e:
                out["tech"][tf] = {"error": str(e)[:120]}
                continue
            pl = rep.get("plan") or {}
            out["tech"][tf] = {"action": rep.get("action"), "bias": rep.get("bias"), "confidence": rep.get("confidence"), "score": rep.get("score"),
                               "headline": rep.get("headline"), "plan": pl or None, "blockers": rep.get("blockers", [])[:4], "data": rep.get("data"),
                               "engines": [{"engine": e.get("engine"), "score": e.get("score"), "abstain": e.get("abstain")} for e in rep.get("engines", [])][:12],
                               "levels": rep.get("levels")}
        return out

    def signals(self) -> dict:
        m = self.market()
        a = self.analysis()
        atr_d = m.get("atr_daily")
        px = m.get("price")
        scen = None
        if atr_d and px:
            sp = atr_d * math.sqrt(5)
            scen = {"bull": {"label": "Yükseliş senaryosu", "target": px + sp * K_TARGET, "stop": px - sp * K_STOP, "entry_cond": "Önceki günün zirvesi hacimle aşılırsa veya VWAP üstünde tutunursa"},
                    "bear": {"label": "Düşüş senaryosu", "target": px - sp * K_TARGET, "stop": px + sp * K_STOP, "entry_cond": "Önceki günün dibi hacimle kırılırsa veya VWAP altında reddedilirse"},
                    "flat": {"label": "Yatay piyasa senaryosu", "range": [px - sp * 0.5, px + sp * 0.5], "entry_cond": "Aralık içinde kalındığı sürece işlem yok / düşük kaldıraç"},
                    "rr": round(K_TARGET / K_STOP, 2), "horizon": "kısa vade (5 işlem günü)"}
        risk = self.risk(m, a)
        return {"scenarios": scen, "engine": a["tech"], "risk": risk, "label": "Senaryodur, yatırım tavsiyesi değildir. Gerçek emir gönderilmez; kullanıcı onaylı SANAL pozisyon açılabilir.",
                "data_status": m["status"]}

    def risk(self, m: dict, a: dict) -> dict:
        acc = self.t.account_view()
        eq = float(acc.get("equity") or 0)
        px, atr_d = m.get("price"), m.get("atr_daily")
        r = {"daily_max_loss": round(eq * 0.01, 2) if eq else None, "daily_max_loss_pct": 1.0, "warnings": []}
        if px and atr_d:
            r["stop_distance"] = round(atr_d * 1.5, 2)
            r["suggested_qty"] = math.floor(eq * 0.01 / (atr_d * 1.5)) if eq else None
            r["atr_pct"] = round(atr_d / px * 100, 2)
        f = self.fundamentals()
        for e in (f.get("earnings") or []):
            try:
                days = (datetime.strptime(e["date"], "%Y-%m-%d").date() - datetime.now(timezone.utc).date()).days
            except Exception:
                continue
            if 0 <= days <= 7:
                r["warnings"].append(f"Bilanço {days} gün içinde ({e['date']}): pozisyon boyutunu azaltın, açık boşluk (gap) riski yüksek.")
        if not f.get("available"):
            r["warnings"].append("Bilanço takvimi bağlı değil: bilanço öncesi uyarı üretilemiyor (FINNHUB_API_KEY).")
        r["warnings"].append("Ekonomik veri takvimi bağlı değil: makro veri öncesi uyarı üretilemiyor.")
        if m.get("volume_ratio_1h") and m["volume_ratio_1h"] > 3:
            r["warnings"].append(f"Beklenmeyen işlem hacmi: son saat ortalamanın {m['volume_ratio_1h']}× katı.")
        return r

    def _open_paper(self, horizon: str, user: str = "", budget_left: float | None = None, auto: bool = False) -> dict:
        """Tek giriş noktası (elle onay ve otomatik robot): kill switch, açık pozisyon, açığa satış, taze veri kapıları + bütçe sınırı. SANAL pozisyon."""
        from app.execution import paper_trading
        from app.markets.registry import get_market
        from app.risk import kill_switch
        spec = HORIZONS[horizon]
        if kill_switch.status(self.t.store)["active"]:
            raise ValueError("Kill Switch aktif: yeni pozisyon açılamaz")
        if not self.market_open():
            raise ValueError("piyasa kapalı: işlem açılmaz")
        if any(p["symbol"] == self.co["symbol"] and p["market"] == self.co["market"] for p in self.t.account_view()["open_positions"]):
            raise ValueError("bu varlıkta zaten açık pozisyon var")
        rep = self.t.analyze(self.co["market"], self.co["symbol"], spec["tf"], persist=False)
        if rep.get("action") not in ("BUY", "SELL") or not rep.get("plan"):
            raise ValueError("güncel analiz işlem önermiyor: " + str((rep.get("blockers") or ["kapılar geçmedi"])[0])[:90])
        if (rep.get("data") or {}).get("is_simulated"):
            raise ValueError("simüle veri: işlem açılamaz")
        if rep["action"] == "SELL" and not get_market(self.co["market"]).shortable:
            raise ValueError("bu piyasada açığa satış yok")
        if not rep.get("sizing") or rep["sizing"].get("qty", 0) <= 0:
            raise ValueError("pozisyon büyüklüğü hesaplanamadı")
        if budget_left is not None:
            qty = math.floor(min(rep["sizing"]["qty"], budget_left / rep["plan"]["entry"]))
            if qty < 1:
                raise ValueError(f"robot bakiyesi yetersiz (kalan {budget_left:.0f})")
            rep = {**rep, "sizing": {**rep["sizing"], "qty": qty}}
        pos = paper_trading.open_position(self.store, rep)
        with self.store.lock:
            pos["source"] = f"co:{self.id}"
            pos["approved_by"] = user or ("robot" if auto else "")
            pos["co_horizon"] = horizon
            pos["auto"] = auto
            self.store.put("position", str(pos["id"]), pos)
        self.t.add_alert("info", "co_approve", f"{self.co['name']} {spec['label']} sanal pozisyon açıldı ({'robot' if auto else 'kullanıcı onaylı'})", self.co["market"], self.co["symbol"])
        return pos

    def approve(self, horizon: str, user: str = "") -> dict:
        """Kullanıcı onaylı SANAL pozisyon. Gerçek emir yok."""
        return self._open_paper(horizon, user)

    # ------------------------------------------------------------- Borsa robotu (otomatik SANAL işlem)
    AUTO_DEFAULT = {"enabled": False, "budget": 10000.0, "horizons": ["short", "mid"], "min_conf": 55}

    def auto_cfg(self) -> dict:
        return {**self.AUTO_DEFAULT, **(self.store.get(self.k["meta"], "auto") or {})}

    def set_auto(self, patch: dict) -> dict:
        c = self.auto_cfg()
        if "enabled" in patch:
            c["enabled"] = bool(patch["enabled"])
        if "budget" in patch:
            b = float(patch["budget"])
            if not 100 <= b <= 10_000_000:
                raise ValueError("bakiye 100 – 10.000.000 arasında olmalı")
            c["budget"] = b
        if "min_conf" in patch:
            m = float(patch["min_conf"])
            if not 30 <= m <= 95:
                raise ValueError("asgari güven %30 – %95 olmalı")
            c["min_conf"] = m
        if "horizons" in patch:
            hs = [h for h in patch["horizons"] if h in HORIZONS]
            if not hs:
                raise ValueError("en az bir vade seçin")
            c["horizons"] = hs
        self.store.put(self.k["meta"], "auto", c)
        return c

    def _auto_positions(self) -> list[dict]:
        return [p for p in self.store.list("position", 2000) if str(p.get("source", "")) == f"co:{self.id}" and p.get("auto")]

    def auto_status(self) -> dict:
        c = self.auto_cfg()
        ps = self._auto_positions()
        op = [p for p in ps if p["status"] == "open"]
        cl = [p for p in ps if p["status"] == "closed"]
        used = sum(p["qty"] * p["entry"] for p in op)
        pnl = sum(p.get("pnl", 0) for p in cl)
        wins = sum(1 for p in cl if p.get("pnl", 0) > 0)
        return {"config": c, "used": round(used, 2), "free": round(max(0.0, c["budget"] - used + 0.0), 2), "equity": round(c["budget"] + pnl, 2), "realized_pnl": round(pnl, 2),
                "open": op, "closed": sorted(cl, key=lambda p: -p.get("closed_ts", 0))[:15], "trades": len(cl), "win_rate_pct": round(wins / len(cl) * 100, 1) if cl else None,
                "log": (self.store.get(self.k["meta"], "auto_log") or {}).get("rows", [])[:30],
                "note": "Yalnız SANAL (paper) işlem. Simüle veride, piyasa kapalıyken, Kill Switch aktifken veya risk kapıları geçmezken işlem açılmaz."}

    def _auto_log(self, text: str, ok: bool) -> None:
        rows = (self.store.get(self.k["meta"], "auto_log") or {}).get("rows", [])
        rows.insert(0, {"ts": time.time(), "ok": ok, "text": text})
        self.store.put(self.k["meta"], "auto_log", {"rows": rows[:60]})

    def auto_trade(self, now: float) -> None:
        c = self.auto_cfg()
        if not c["enabled"] or not self.market_open():
            return
        fr = self.frames()
        if any(f is None or f.is_simulated for f in (fr.get("1d"), fr.get("1h"))):
            return
        for hz in c["horizons"]:
            pred = next((x for x in self.preds() if x["horizon"] == hz and x["status"] == "open" and x["direction"] in ("up", "down")), None)
            if not pred:
                continue
            conf = (pred.get("conf_calibrated") if pred.get("conf_calibrated") is not None else pred.get("conf_raw", 0)) * 100
            if conf < c["min_conf"] or self.store.get(self.k["meta"], f"auto_try:{pred['seq']}"):
                continue
            used = sum(p["qty"] * p["entry"] for p in self._auto_positions() if p["status"] == "open")
            self.store.put(self.k["meta"], f"auto_try:{pred['seq']}", {"ts": now})  # her tahmin için YALNIZ bir deneme
            try:
                pos = self._open_paper(hz, auto=True, budget_left=c["budget"] - used)
                self._auto_log(f"{HORIZONS[hz]['label']}: {'AL' if pos['side'] == 'long' else 'SAT'} {pos['qty']:g} @ {pos['entry']:.2f} (tahmin #{pred['seq']}, güven %{conf:.0f})", True)
                self._crit("robot", "medium", f"Borsa robotu sanal pozisyon açtı: {'AL' if pos['side'] == 'long' else 'SAT'} {pos['qty']:g} @ {pos['entry']:.2f}", key=f"auto:{pos['id']}", now=now)
            except ValueError as e:
                self._auto_log(f"{HORIZONS[hz]['label']}: açılmadı — {e}", False)

    # ------------------------------------------------------------- günlük rapor
    def maybe_daily_report(self, now: float) -> None:
        tz = ZoneInfo(os.getenv("CO_REPORT_TZ", "Europe/Belgrade"))
        loc = datetime.fromtimestamp(now, tz)
        day = loc.strftime("%Y-%m-%d")
        if loc.hour >= int(os.getenv("CO_REPORT_HOUR", "8")) and self._last["report_day"] != day:
            self._last["report_day"] = day
            if not self.store.get(self.k["report"], day):
                self.build_report(now)

    def build_report(self, now: float | None = None) -> dict:
        now = now or time.time()
        tz = ZoneInfo(os.getenv("CO_REPORT_TZ", "Europe/Belgrade"))
        day = datetime.fromtimestamp(now, tz).strftime("%Y-%m-%d")
        m, perf = self.market(), self.performance()
        news24 = self.news(100, hours=24)
        top5 = sorted(news24, key=lambda r: -r["impact_score"])[:5]
        sig = self.signals()
        proj = self.projects()
        fund = self.fundamentals()
        preds = [p for p in self.preds() if p["status"] == "open"][:3]
        sources = sorted({(r["publisher"], r["link"]) for r in news24})[:25]
        notable = [r for r in news24 if r["credibility"] >= 0.8 or r["category"] in ("sec", "earnings", "customer", "regulation")]
        sec = {
            "1_market": m,
            "2_news": {"count_24h": len(news24), "top5": top5, "duplicates_filtered": self.dup_count(),
                       "summary": (f"Son 24 saatte {len(news24)} benzersiz haber, {len(notable)} tanesi önemli." if news24 else
                                   "Son 24 saatte kontrol edildi; kaynaklardan önemli yeni gelişme bulunmadı (veya kaynaklar erişilemedi — bkz. sağlık)."), },
            "3_projects": proj["products"],
            "4_chain": {"customers": proj["customers"], "suppliers": proj["suppliers"], "competitors": proj["competitors"], "partners": proj["partners"], "note": proj["note"]},
            "5_financial": fund,
            "6_technical": {"engine": sig["engine"], "atr_daily": m.get("atr_daily"), "volatility_20d_pct": m.get("volatility_20d_pct"), "volume_ratio_1h": m.get("volume_ratio_1h"), "range_52w": m.get("range_52w"), "vwap": m.get("vwap")},
            "7_scenarios": {"scenarios": sig["scenarios"], "risk": sig["risk"], "open_predictions": preds, "label": sig["label"]},
            "8_performance": perf,
            "9_sources": [{"publisher": p, "link": l} for p, l in sources],
        }
        rep = {"company": self.co["name"], "symbol": self.co["symbol"], "date": day, "generated_ts": now, "data_status": m["status"], "sections": sec,
               "status_line": f"{self.co['name']} raporu tamamlandı (bağımsız; diğer robotun bulgularıyla birleştirilmedi).",
               "sufficiency": "Kaynaklar yetersiz: " + "; ".join(k for k, v in self.health.items() if v["ok"] is False) if any(v["ok"] is False for v in self.health.values()) else "Tüm veri kaynakları yanıt verdi."}
        self.store.put(self.k["report"], day, rep)
        self.store.put(self.k["report"], "latest", rep)
        self.t.add_alert("info", "co_report", f"{self.co['name']} günlük derin analiz raporu hazır ({day})", self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:report:{day}", ttl=86400)
        return rep

    def report_text(self, rep: dict | None = None) -> str:
        rep = rep or self.latest_report()
        if not rep:
            return ""
        return report_to_text(rep)

    def latest_report(self) -> dict | None:
        return self.store.get(self.k["report"], "latest")

    # ------------------------------------------------------------- sağlık
    def check_health(self, now: float) -> None:
        if self.market_open():
            ts = self.health["price"]["ts"]
            if ts and now - ts > 180:
                self.t.add_alert("warn", "co_outage", f"{self.co['name']}: canlı fiyat {int(now - ts)} sn'dir güncellenmiyor (veri kesintisi)", self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:price_out:{int(now // 900)}", ttl=900)
        n = self.health["news"]
        if n["ok"] is False:
            self.t.add_alert("warn", "co_outage", f"{self.co['name']}: haber kaynaklarına erişilemiyor ({n['err']})", self.co["market"], self.co["symbol"], dedup=f"co:{self.id}:news_out:{int(now // 1800)}", ttl=1800)

    def status(self) -> dict:
        now = time.time()
        return {"id": self.id, "name": self.co["name"], "symbol": self.co["symbol"], "running": bool(self._thread and self._thread.is_alive()),
                "health": {k: {**v, "age_s": round(now - v["ts"], 0) if v["ts"] else None} for k, v in self.health.items()},
                "news_stored": len(self.store.list(self.k["news"], NEWS_KEEP)), "predictions": len(self.store.list(self.k["pred"], 2000)),
                "last_report": (self.latest_report() or {}).get("date"), "scanner": {**self.scan, "interval_s": float(os.getenv("CO_TICK_SEC", "1"))}, "auto_orders": False,
                "auto_orders_note": "Otomatik emir kapalı: gerçek emir hiçbir koşulda gönderilmez; yalnız kullanıcı onaylı SANAL pozisyon açılır."}


class CompanyHub:
    def __init__(self, terminal) -> None:
        self.robots = {cid: CompanyRobot(cid, terminal) for cid in COMPANIES}

    def start(self) -> None:
        for r in self.robots.values():
            r.start()

    def stop(self) -> None:
        for r in self.robots.values():
            r.stop()

    def critical(self, limit: int = 80, hours: float | None = None) -> list[dict]:
        rows = [x for r in self.robots.values() for x in r.critical(limit, hours)]
        return sorted(rows, key=lambda x: -x["ts"])[:limit]


_HUB: CompanyHub | None = None


def get_hub(terminal=None) -> CompanyHub:
    global _HUB
    if _HUB is None:
        if terminal is None:
            from app.services.terminal import get_terminal
            terminal = get_terminal()
        _HUB = CompanyHub(terminal)
    return _HUB


def robot(cid: str) -> CompanyRobot:
    if cid not in COMPANIES:
        raise LookupError("Bilinmeyen robot: " + cid)
    return get_hub().robots[cid]
