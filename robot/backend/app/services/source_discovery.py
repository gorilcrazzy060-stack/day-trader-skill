"""Küresel veri kaynakları dizini (v0.5 kaynak keşfi). Portal URL'si API sayılmaz; yalnız api_url olanlar bağlantı testine girer.
Anahtar/kimlik bilgisi gönderilmez. Sağlayıcı koşulları (lisans, hız sınırı) kullanımdan önce ayrıca doğrulanmalıdır.
"""
from __future__ import annotations

import os
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

GLOBAL_SOURCES: list[dict[str, Any]] = [
    {"id":"gdelt-doc","name":"GDELT DOC API","region":"global","category":"news","api_url":"https://api.gdeltproject.org/api/v2/doc/doc?query=bitcoin&mode=ArtList&maxrecords=1&format=json","access":"public_no_key","free_status":"free_public_access","notes":"Global news search; respect service usage guidance."},
    {"id":"world-bank-countries","name":"World Bank Country API","region":"global","category":"macro","api_url":"https://api.worldbank.org/v2/country?format=json","access":"public_no_key","free_status":"free_public_access","notes":"Country directory and metadata."},
    {"id":"world-bank-indicators","name":"World Bank Indicators API","region":"global","category":"macro","api_url":"https://api.worldbank.org/v2/country/all/indicator/NY.GDP.MKTP.CD?format=json&per_page=1","access":"public_no_key","free_status":"free_public_access","notes":"Macroeconomic indicators."},
    {"id":"fred","name":"FRED API","region":"us_global_series","category":"macro","api_url":"https://api.stlouisfed.org/fred/series?series_id=GDP&api_key=DEMO_KEY&file_type=json","access":"free_key_required","free_status":"free_tier_key_required","notes":"Free API key; quotas and terms apply."},
    {"id":"imf-data","name":"IMF Data","region":"global","category":"macro","portal_url":"https://data.imf.org/","access":"portal_or_sdmx","free_status":"free_data_access_check_endpoint_before_use","notes":"Use IMF SDMX datasets and verify current endpoint/dataset."},
    {"id":"ecb-data","name":"ECB Data Portal","region":"europe","category":"macro","portal_url":"https://data.ecb.europa.eu/","access":"sdmx","free_status":"free_data_access","notes":"ECB SDMX data services."},
    {"id":"eurostat","name":"Eurostat API","region":"europe","category":"macro","api_url":"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_gind?geo=EU27_2020","access":"public_no_key","free_status":"free_public_access","notes":"Eurostat dissemination API; endpoint may need dataset-specific parameters."},
    {"id":"un-data","name":"UN Data","region":"global","category":"statistics","portal_url":"https://data.un.org/","access":"portal_download","free_status":"free_data_access","notes":"Dataset downloads; not a universal API."},
    {"id":"reliefweb","name":"ReliefWeb API","region":"global","category":"geopolitics","api_url":"https://api.reliefweb.int/v1/reports?appname=global-ai-trading&limit=1","access":"public_appname","free_status":"free_public_access_subject_to_terms","notes":"Humanitarian and crisis reporting."},
    {"id":"sec-edgar","name":"SEC EDGAR data API","region":"us","category":"regulation_filings","api_url":"https://data.sec.gov/submissions/CIK0000320193.json","access":"public_no_key_user_agent_required","free_status":"free_public_access","notes":"Provide a descriptive User-Agent in production; SEC fair-access rules apply."},
    {"id":"federal-register","name":"US Federal Register API","region":"us","category":"regulation","api_url":"https://www.federalregister.gov/api/v1/documents.json?per_page=1","access":"public_no_key","free_status":"free_public_access","notes":"US federal rules and notices."},
    {"id":"defillama","name":"DefiLlama API","region":"global","category":"crypto_onchain","api_url":"https://api.llama.fi/protocols","access":"public_no_key_some_endpoints","free_status":"free_public_access_endpoint_dependent","notes":"TVL and protocol data; endpoint policies can vary."},
    {"id":"coingecko","name":"CoinGecko API","region":"global","category":"crypto_market","portal_url":"https://www.coingecko.com/en/api","access":"free_demo_key_required","free_status":"free_tier_limited","notes":"Demo plan has request limits; configure key separately."},
    {"id":"coinpaprika","name":"CoinPaprika API","region":"global","category":"crypto_market","api_url":"https://api.coinpaprika.com/v1/global","access":"public_no_key","free_status":"free_tier_limits_apply","notes":"Check current rate limits and commercial terms."},
    {"id":"dexscreener","name":"DEX Screener API","region":"global","category":"crypto_market","api_url":"https://api.dexscreener.com/latest/dex/search?q=bitcoin","access":"public_no_key","free_status":"free_public_access_rate_limits_apply","notes":"DEX market pairs and token discovery."},
    {"id":"binance-futures","name":"Binance USD-M Futures Market API","region":"global","category":"crypto_market","api_url":"https://fapi.binance.com/fapi/v1/ping","access":"public_no_key_market_data","free_status":"free_public_market_data","notes":"Public market data only; trading requires separate credentials and approval."},
    {"id":"mempool","name":"Mempool.space API","region":"global","category":"crypto_onchain","api_url":"https://mempool.space/api/v1/fees/recommended","access":"public_no_key","free_status":"free_public_access","notes":"Bitcoin mempool and fee data."},
    {"id":"alt-fng","name":"Fear & Greed Index (alternative.me)","region":"global","category":"crypto_market","api_url":"https://api.alternative.me/fng/?limit=2","access":"public_no_key","free_status":"free_public_access","notes":"Kripto korku/açgözlülük endeksi; uygulamada Kripto Robotu kullanır."},
    {"id":"binance-spot","name":"Binance Spot Market API","region":"global","category":"crypto_market","api_url":"https://api.binance.com/api/v3/ping","access":"public_no_key_market_data","free_status":"free_public_market_data","notes":"Spot mum/fiyat verisi (uygulamanın kripto mum kaynağı)."},
    {"id":"binance-funding","name":"Binance Futures fonlama / açık pozisyon","region":"global","category":"crypto_derivatives","api_url":"https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT","access":"public_no_key_market_data","free_status":"free_public_market_data","notes":"Fonlama oranı, açık pozisyon, long/short oranı — Kripto Robotu türev verisi."},
    {"id":"yahoo-chart","name":"Yahoo Finance chart (hisse/döviz/emtia)","region":"global","category":"equity_fx","api_url":"https://query1.finance.yahoo.com/v8/finance/chart/AAPL?interval=1d&range=5d","access":"public_unofficial","free_status":"unofficial_may_rate_limit","notes":"Resmi API değil; sık kullanımda 429 verebilir."},
    {"id":"stooq","name":"Stooq günlük veri","region":"global","category":"equity_fx","api_url":"https://stooq.com/q/d/l/?s=aapl.us&i=d","access":"public_no_key","free_status":"free_public_access","notes":"Gün sonu CSV; yedek kaynak."},
]

from app.services.source_catalog_extra import EXTRA_SOURCES  # noqa: E402

_ids = {x["id"] for x in GLOBAL_SOURCES}
GLOBAL_SOURCES.extend(x for x in EXTRA_SOURCES if x["id"] not in _ids)

COUNTRY_PORTALS: list[dict[str, str]] = [
    ("RS","Serbia","Europe","https://data.gov.rs/"),("TR","Türkiye","Asia/Europe","https://data.tuik.gov.tr/"),
    ("DE","Germany","Europe","https://www.govdata.de/"),("FR","France","Europe","https://www.data.gouv.fr/"),
    ("GB","United Kingdom","Europe","https://www.data.gov.uk/"),("IT","Italy","Europe","https://www.dati.gov.it/"),
    ("ES","Spain","Europe","https://datos.gob.es/"),("NL","Netherlands","Europe","https://data.overheid.nl/"),
    ("BE","Belgium","Europe","https://data.gov.be/"),("PL","Poland","Europe","https://dane.gov.pl/"),
    ("PT","Portugal","Europe","https://dados.gov.pt/"),("AT","Austria","Europe","https://www.data.gv.at/"),
    ("FI","Finland","Europe","https://www.avoindata.fi/"),("EE","Estonia","Europe","https://avaandmed.eesti.ee/"),
    ("HR","Croatia","Europe","https://data.gov.hr/"),("BG","Bulgaria","Europe","https://data.egov.bg/"),
    ("RO","Romania","Europe","https://data.gov.ro/"),("MD","Moldova","Europe","https://date.gov.md/"),
    ("GR","Greece","Europe","https://data.gov.gr/"),("SK","Slovakia","Europe","https://data.gov.sk/"),
    ("JP","Japan","Asia","https://www.data.go.jp/"),("KR","South Korea","Asia","https://www.data.go.kr/"),
    ("IN","India","Asia","https://www.data.gov.in/"),("SG","Singapore","Asia","https://data.gov.sg/"),
    ("MY","Malaysia","Asia","https://data.gov.my/"),("TH","Thailand","Asia","https://data.go.th/"),
    ("BD","Bangladesh","Asia","https://data.gov.bd/"),("PH","Philippines","Asia","https://data.gov.ph/"),
    ("PK","Pakistan","Asia","https://www.pbs.gov.pk/"),("AE","United Arab Emirates","Middle East","https://bayanat.ae/"),
    ("QA","Qatar","Middle East","https://www.data.gov.qa/"),("BH","Bahrain","Middle East","https://www.data.gov.bh/"),
    ("IL","Israel","Middle East","https://data.gov.il/"),("TW","Taiwan","Asia","https://data.gov.tw/"),
    ("HK","Hong Kong","Asia","https://data.gov.hk/"),("US","United States","North America","https://data.gov/"),
    ("CA","Canada","North America","https://open.canada.ca/"),("BR","Brazil","South America","https://dados.gov.br/"),
    ("AR","Argentina","South America","https://datos.gob.ar/"),("CL","Chile","South America","https://datos.gob.cl/"),
    ("CO","Colombia","South America","https://www.datos.gov.co/"),("MX","Mexico","North America","https://www.datos.gob.mx/"),
    ("PE","Peru","South America","https://www.datosabiertos.gob.pe/"),("UY","Uruguay","South America","https://catalogodatos.gub.uy/"),
    ("EC","Ecuador","South America","https://www.datosabiertos.gob.ec/"),("ZA","South Africa","Africa","https://www.data.gov.za/"),
    ("KE","Kenya","Africa","https://opendata.go.ke/"),("NG","Nigeria","Africa","https://data.gov.ng/"),
    ("GH","Ghana","Africa","https://data.gov.gh/"),("MA","Morocco","Africa","https://data.gov.ma/"),
    ("TN","Tunisia","Africa","https://www.data.gov.tn/"),("AU","Australia","Oceania","https://data.gov.au/"),
    ("NZ","New Zealand","Oceania","https://www.data.govt.nz/"),
]

def list_sources(category: str | None = None, region: str | None = None) -> dict[str, Any]:
    items = [{**x, **({"key_status": "tanımlı" if os.environ.get(x.get("env_key") or "", "").strip() else "eksik"} if x.get("key_required") else {})} for x in GLOBAL_SOURCES]
    if category:
        items = [x for x in items if x["category"] == category]
    if region:
        items = [x for x in items if x["region"].lower() == region.lower()]
    countries = [{"id": f"country-{c.lower()}", "country_code": c, "country": n, "region": a, "category": "national_open_data", "portal_url": u,
                  "access": "portal_api_discovery_required", "free_status": "portal_listed_api_not_yet_verified",
                  "notes": "Yalnız portal listesi; API var mı, lisans ve hız sınırı ayrıca doğrulanmalı."} for c, n, a, u in COUNTRY_PORTALS]
    if region:
        countries = [x for x in countries if x["region"].lower() == region.lower()]
    cats = sorted({x["category"] for x in GLOBAL_SOURCES})
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "global_sources": items, "country_portals": countries, "categories": cats,
            "counts": {"global_sources": len(items), "country_portals": len(countries)},
            "warning": "Herkese açık bir portal otomatik olarak ücretsiz API demek değildir. Üretimde uç nokta, lisans, kimlik doğrulama ve hız sınırını doğrulayın."}


def _check_one(item: dict[str, Any]) -> dict[str, Any]:
    url = item.get("api_url")
    if item.get("key_required") and not url:
        has = bool(os.environ.get(item.get("env_key") or "", "").strip())
        return {"id": item["id"], "name": item["name"], "status": "key_set" if has else "key_missing",
                "detail": "Anahtar .env içinde tanımlı (değeri gösterilmez)." if has else f"Ücretsiz anahtar için kayıt gerekli → .env: {item.get('env_key')}"}
    if not url:
        return {"id": item["id"], "name": item["name"], "status": "manual_review", "detail": "Güvenli test ucu kayıtlı değil; sağlayıcı dokümanına bakın."}
    req = urllib.request.Request(url, headers={"User-Agent": "GlobalAITrading/0.5 (public-data-source-check)", "Accept": "application/json"})
    t0 = datetime.now(timezone.utc)
    try:
        with urllib.request.urlopen(req, timeout=7) as r:  # noqa: S310 - katalogdaki sabit https adresler
            code = r.status
        ms = int((datetime.now(timezone.utc) - t0).total_seconds() * 1000)
        return {"id": item["id"], "name": item["name"], "status": "reachable", "http_status": code, "ms": ms, "detail": "Uç nokta yanıt verdi; bu, API hakkı veya veri lisansı kanıtı değildir."}
    except urllib.error.HTTPError as e:
        return {"id": item["id"], "name": item["name"], "status": "http_error" if e.code >= 400 else "reachable", "http_status": e.code, "detail": f"HTTP {e.code}"}
    except Exception as e:  # noqa: BLE001
        return {"id": item["id"], "name": item["name"], "status": "unreachable", "detail": type(e).__name__}


def check_sources(ids: list[str] | None = None) -> dict[str, Any]:
    selected = [x for x in GLOBAL_SOURCES if (not ids or x["id"] in ids)]
    with ThreadPoolExecutor(max_workers=16) as ex:
        results = list(ex.map(_check_one, selected))
    s = lambda k: sum(x["status"] == k for x in results)  # noqa: E731
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "results": results,
            "summary": {"reachable": s("reachable"), "unreachable": s("unreachable"), "http_error": s("http_error"), "manual_review": s("manual_review"), "key_set": s("key_set"), "key_missing": s("key_missing")}}
