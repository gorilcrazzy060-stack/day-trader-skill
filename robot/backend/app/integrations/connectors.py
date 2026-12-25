"""Veri bağlantıları kaydı: hangi kaynak aktif (anahtar .env'de var mı). Anahtarlar yalnızca .env'den okunur."""
from __future__ import annotations

import os

CONNECTORS = [
    {"id": "binance", "name": "Binance (kripto, emir defteri)", "covers": "kripto fiyat, derinlik, işlem akışı", "env": None},
    {"id": "yahoo", "name": "Yahoo Finance", "covers": "hisse, endeks, forex, emtia (gecikmeli olabilir)", "env": None},
    {"id": "rss", "name": "Haber RSS kaynakları", "covers": "canlı haber akışı", "env": None},
    {"id": "twelvedata", "name": "Twelve Data", "covers": "hisse, forex, kripto", "env": "TWELVE_DATA_API_KEY"},
    {"id": "alpaca", "name": "Alpaca Market Data", "covers": "ABD hisseleri (gerçek zamanlı IEX; ALPACA_API_SECRET de gerekir)", "env": "ALPACA_API_KEY"},
    {"id": "polygon", "name": "Polygon.io", "covers": "ABD hisse/opsiyon tick verisi", "env": "POLYGON_API_KEY"},
    {"id": "finnhub", "name": "Finnhub", "covers": "hisse, haber, bilanço, ekonomik takvim", "env": "FINNHUB_API_KEY"},
    {"id": "gdelt", "name": "GDELT (küresel haber)", "covers": "dünya genelinde haber başlıkları, anahtar gerekmez", "env": None},
    {"id": "evds", "name": "TCMB EVDS", "covers": "Türkiye: resmî döviz kurları ve ekonomik göstergeler", "env": "EVDS_API_KEY"},
    {"id": "fred", "name": "FRED", "covers": "makro: faiz, enflasyon, istihdam", "env": "FRED_API_KEY"},
]


def status() -> list[dict]:
    return [dict(c, active=(c["env"] is None) or bool(os.getenv(c["env"], "").strip())) for c in CONNECTORS]
