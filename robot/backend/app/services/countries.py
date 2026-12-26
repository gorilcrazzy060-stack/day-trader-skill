"""Dünya ülkeleri: World Bank (ücretsiz, anahtarsız) ile TÜM ekonomiler için canlı liste ve temel makro göstergeler.

Ayrıca Nager.Date ile resmî tatiller (piyasa kapanış takvimi için). Dönen değerler sağlayıcının son yayımladığı yıllık/çeyreklik
veridir (gecikmeli olabilir); tarih her değerle birlikte gösterilir. Uydurma/tahmini değer üretilmez.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

from app.services.crypto_ai import ERRORS, _get, cached
from app.services.source_discovery import COUNTRY_PORTALS

WB = "https://api.worldbank.org/v2"
INDICATORS = [
    ("NY.GDP.MKTP.CD", "GSYH (ABD$)", "usd"), ("NY.GDP.MKTP.KD.ZG", "GSYH büyümesi", "pct"), ("NY.GDP.PCAP.CD", "Kişi başı GSYH (ABD$)", "usd"),
    ("FP.CPI.TOTL.ZG", "Enflasyon (TÜFE)", "pct"), ("SL.UEM.TOTL.ZS", "İşsizlik", "pct"), ("FR.INR.LEND", "Kredi faizi", "pct"),
    ("BN.CAB.XOKA.GD.ZS", "Cari denge / GSYH", "pct"), ("GC.DOD.TOTL.GD.ZS", "Merkezi yönetim borcu / GSYH", "pct"),
    ("PA.NUS.FCRF", "Resmî kur (yerel/ABD$)", "num"), ("SP.POP.TOTL", "Nüfus", "int"), ("IT.NET.USER.ZS", "İnternet kullanımı", "pct"),
]
_PORTAL = {c: (n, u) for c, n, _a, u in COUNTRY_PORTALS}


def parse_countries(payload) -> list[dict]:
    """World Bank /country yanıtı → yalnız gerçek ülkeler (bölge/gelir grubu toplulukları elenir)."""
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return []
    out = []
    for c in payload[1]:
        if (c.get("region") or {}).get("id") in (None, "NA", ""):
            continue
        iso2 = (c.get("iso2Code") or "").upper()
        if len(iso2) != 2:
            continue
        out.append({"iso2": iso2, "iso3": c.get("id"), "name": c.get("name"), "region": (c.get("region") or {}).get("value", "").strip(),
                    "income": (c.get("incomeLevel") or {}).get("value", "").strip(), "capital": c.get("capitalCity") or "",
                    "lat": float(c["latitude"]) if c.get("latitude") else None, "lon": float(c["longitude"]) if c.get("longitude") else None})
    return sorted(out, key=lambda x: x["name"] or "")


def parse_indicator(payload) -> dict | None:
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return None
    row = payload[1][0]
    if row.get("value") is None:
        return None
    return {"value": float(row["value"]), "date": str(row.get("date", ""))}


def all_countries() -> list[dict]:
    rows = cached("wb:countries", 86400, lambda: parse_countries(_get(f"{WB}/country?format=json&per_page=400", 12)))
    out = []
    for r in rows or []:
        p = _PORTAL.get(r["iso2"])
        out.append({**r, "open_data_portal": p[1] if p else None, "wb_page": f"https://data.worldbank.org/country/{r['iso2']}"})
    return out


def profile(iso2: str) -> dict:
    iso2 = (iso2 or "").upper()
    if not re.fullmatch(r"[A-Z]{2}", iso2):
        raise ValueError("Geçersiz ülke kodu")
    known = {c["iso2"]: c for c in all_countries()}
    if iso2 not in known:
        raise KeyError(iso2)

    def one(ind):
        code, label, kind = ind
        try:
            v = cached(f"wb:{iso2}:{code}", 21600, lambda: parse_indicator(_get(f"{WB}/country/{iso2}/indicator/{code}?format=json&mrnev=1", 10)))
        except Exception:  # noqa: BLE001
            v = None
        return {"code": code, "label": label, "kind": kind, **(v or {"value": None, "date": None})}
    with ThreadPoolExecutor(max_workers=6) as ex:
        inds = list(ex.map(one, INDICATORS))
    return {"country": {**known[iso2], "open_data_portal": (_PORTAL.get(iso2) or (None, None))[1]}, "indicators": inds,
            "errors": {k: v for k, v in ERRORS.items() if k.startswith(f"wb:{iso2}")}, "ts": time.time(),
            "note": "Veriler World Bank'ın son yayımladığı değerlerdir; tarih sütunu verinin dönemini gösterir (gecikmeli olabilir)."}


def holidays(iso2: str, year: int) -> list[dict]:
    if not re.fullmatch(r"[A-Za-z]{2}", iso2 or "") or not (2000 <= int(year) <= 2100):
        raise ValueError("Geçersiz ülke/yıl")
    data = cached(f"holi:{iso2.upper()}:{year}", 86400, lambda: _get(f"https://date.nager.at/api/v3/PublicHolidays/{int(year)}/{iso2.upper()}", 10))
    return [{"date": h.get("date"), "name": h.get("localName") or h.get("name"), "en": h.get("name")} for h in (data or [])]
