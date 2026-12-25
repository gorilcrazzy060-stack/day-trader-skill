"""Markets, venues, trading sessions and watchlists.

Each venue has its own timezone/session (rule: markets are monitored per their own sessions; crypto 24/7).
Holiday calendars are INCOMPLETE (fixed-date holidays only) — a licensed calendar is needed for production.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Venue:
    id: str
    tz: str
    sessions: tuple[tuple[int, int, int, int], ...] = ()  # (open_h, open_m, close_h, close_m) local
    kind: str = "exchange"  # exchange | always | fx
    holidays: frozenset = frozenset()  # (month, day) fixed-date holidays


VENUES: dict[str, Venue] = {
    "CRYPTO": Venue("CRYPTO", "UTC", kind="always"),
    "FX": Venue("FX", "UTC", kind="fx"),
    "NYSE": Venue("NYSE", "America/New_York", ((9, 30, 16, 0),), holidays=frozenset({(1, 1), (6, 19), (7, 4), (12, 25)})),
    "BIST": Venue("BIST", "Europe/Istanbul", ((10, 0, 18, 0),),
                  holidays=frozenset({(1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29)})),
    "XETRA": Venue("XETRA", "Europe/Berlin", ((9, 0, 17, 30),), holidays=frozenset({(1, 1), (5, 1), (12, 25), (12, 26)})),
    "EURONEXT": Venue("EURONEXT", "Europe/Paris", ((9, 0, 17, 30),), holidays=frozenset({(1, 1), (5, 1), (12, 25)})),
    "LSE": Venue("LSE", "Europe/London", ((8, 0, 16, 30),), holidays=frozenset({(1, 1), (12, 25), (12, 26)})),
    "TSE": Venue("TSE", "Asia/Tokyo", ((9, 0, 11, 30), (12, 30, 15, 30)), holidays=frozenset({(1, 1), (1, 2), (1, 3), (12, 31)})),
    "HKEX": Venue("HKEX", "Asia/Hong_Kong", ((9, 30, 12, 0), (13, 0, 16, 0)), holidays=frozenset({(1, 1), (7, 1), (10, 1), (12, 25)})),
    "KRX": Venue("KRX", "Asia/Seoul", ((9, 0, 15, 30),), holidays=frozenset({(1, 1), (3, 1), (5, 5), (8, 15), (10, 3), (10, 9), (12, 25)})),
}


@dataclass(frozen=True)
class Instrument:
    symbol: str  # symbol shown in the UI / used as the key
    name: str
    venue: str
    yahoo: str | None = None  # provider symbol (Yahoo Finance)
    binance: str | None = None  # provider symbol (Binance REST)
    aliases: tuple[str, ...] = ()  # strings used to match news


@dataclass(frozen=True)
class MarketDef:
    id: str
    name: str
    short: str
    currency: str
    default_tf: str
    shortable: bool
    commission_bps: float  # per side
    base_slippage_bps: float
    asset_class: str  # crypto | equity | fx | commodity | index
    instruments: tuple[Instrument, ...] = field(default_factory=tuple)


def _i(symbol, name, venue, yahoo=None, binance=None, aliases=()):
    return Instrument(symbol, name, venue, yahoo, binance, tuple(aliases))


MARKETS: dict[str, MarketDef] = {
    "crypto": MarketDef("crypto", "Kripto Para", "Kripto", "USDT", "1h", False, 10.0, 6.0, "crypto", (
        _i("BTC/USDT", "Bitcoin", "CRYPTO", binance="BTCUSDT", aliases=("BTC", "BITCOIN")),
        _i("ETH/USDT", "Ethereum", "CRYPTO", binance="ETHUSDT", aliases=("ETH", "ETHEREUM")),
        _i("SOL/USDT", "Solana", "CRYPTO", binance="SOLUSDT", aliases=("SOL", "SOLANA")),
        _i("BNB/USDT", "BNB", "CRYPTO", binance="BNBUSDT", aliases=("BNB",)),
        _i("XRP/USDT", "XRP", "CRYPTO", binance="XRPUSDT", aliases=("XRP", "RIPPLE")),
        _i("ADA/USDT", "Cardano", "CRYPTO", binance="ADAUSDT", aliases=("ADA", "CARDANO")),
        _i("DOGE/USDT", "Dogecoin", "CRYPTO", binance="DOGEUSDT", aliases=("DOGE", "DOGECOIN")),
        _i("AVAX/USDT", "Avalanche", "CRYPTO", binance="AVAXUSDT", aliases=("AVAX", "AVALANCHE")),
        _i("LINK/USDT", "Chainlink", "CRYPTO", binance="LINKUSDT", aliases=("LINK", "CHAINLINK")),
        _i("DOT/USDT", "Polkadot", "CRYPTO", binance="DOTUSDT", aliases=("DOT", "POLKADOT")),
        _i("LTC/USDT", "Litecoin", "CRYPTO", binance="LTCUSDT", aliases=("LTC", "LITECOIN")),
    )),
    "bist": MarketDef("bist", "Borsa İstanbul", "BIST", "TRY", "1h", False, 8.0, 8.0, "equity", (
        _i("ASELS", "Aselsan", "BIST", yahoo="ASELS.IS", aliases=("ASELS", "ASELSAN")),
        _i("THYAO", "Türk Hava Yolları", "BIST", yahoo="THYAO.IS", aliases=("THYAO", "TURKISH AIRLINES")),
        _i("GARAN", "Garanti BBVA", "BIST", yahoo="GARAN.IS", aliases=("GARAN", "GARANTI")),
        _i("AKBNK", "Akbank", "BIST", yahoo="AKBNK.IS", aliases=("AKBNK", "AKBANK")),
        _i("EREGL", "Ereğli Demir Çelik", "BIST", yahoo="EREGL.IS", aliases=("EREGL", "EREGLI")),
        _i("KCHOL", "Koç Holding", "BIST", yahoo="KCHOL.IS", aliases=("KCHOL", "KOC HOLDING")),
        _i("BIMAS", "BİM Mağazaları", "BIST", yahoo="BIMAS.IS", aliases=("BIMAS", "BIM")),
        _i("TUPRS", "Tüpraş", "BIST", yahoo="TUPRS.IS", aliases=("TUPRS", "TUPRAS")),
        _i("SISE", "Şişecam", "BIST", yahoo="SISE.IS", aliases=("SISE", "SISECAM")),
        _i("PGSUS", "Pegasus", "BIST", yahoo="PGSUS.IS", aliases=("PGSUS", "PEGASUS")),
        _i("SASA", "Sasa Polyester", "BIST", yahoo="SASA.IS", aliases=("SASA",)),
        _i("FROTO", "Ford Otosan", "BIST", yahoo="FROTO.IS", aliases=("FROTO", "FORD OTOSAN")),
        _i("TOASO", "Tofaş", "BIST", yahoo="TOASO.IS", aliases=("TOASO", "TOFAS")),
        _i("YKBNK", "Yapı Kredi", "BIST", yahoo="YKBNK.IS", aliases=("YKBNK", "YAPI KREDI")),
        _i("ISCTR", "İş Bankası (C)", "BIST", yahoo="ISCTR.IS", aliases=("ISCTR", "IS BANKASI")),
        _i("TCELL", "Turkcell", "BIST", yahoo="TCELL.IS", aliases=("TCELL", "TURKCELL")),
        _i("SAHOL", "Sabancı Holding", "BIST", yahoo="SAHOL.IS", aliases=("SAHOL", "SABANCI")),
        _i("ENKAI", "Enka İnşaat", "BIST", yahoo="ENKAI.IS", aliases=("ENKAI", "ENKA")),
    )),
    "us_equities": MarketDef("us_equities", "ABD Hisseleri", "ABD", "USD", "1h", True, 2.0, 3.0, "equity", (
        _i("AAPL", "Apple", "NYSE", yahoo="AAPL", aliases=("AAPL", "APPLE")),
        _i("MSFT", "Microsoft", "NYSE", yahoo="MSFT", aliases=("MSFT", "MICROSOFT")),
        _i("NVDA", "NVIDIA", "NYSE", yahoo="NVDA", aliases=("NVDA", "NVIDIA")),
        _i("TSLA", "Tesla", "NYSE", yahoo="TSLA", aliases=("TSLA", "TESLA")),
        _i("AMZN", "Amazon", "NYSE", yahoo="AMZN", aliases=("AMZN", "AMAZON")),
        _i("GOOGL", "Alphabet", "NYSE", yahoo="GOOGL", aliases=("GOOGL", "GOOG", "ALPHABET", "GOOGLE")),
        _i("META", "Meta Platforms", "NYSE", yahoo="META", aliases=("META", "FACEBOOK")),
        _i("AMD", "AMD", "NYSE", yahoo="AMD", aliases=("AMD",)),
        _i("NFLX", "Netflix", "NYSE", yahoo="NFLX", aliases=("NFLX", "NETFLIX")),
        _i("AVGO", "Broadcom", "NYSE", yahoo="AVGO", aliases=("AVGO", "BROADCOM")),
        _i("TSM", "Taiwan Semiconductor (ADR)", "NYSE", yahoo="TSM", aliases=("TSM", "TSMC", "TAIWAN SEMICONDUCTOR")),
        _i("MU", "Micron Technology", "NYSE", yahoo="MU", aliases=("MU", "MICRON")),
        _i("ARM", "Arm Holdings", "NYSE", yahoo="ARM", aliases=("ARM HOLDINGS",)),
        _i("INTC", "Intel", "NYSE", yahoo="INTC", aliases=("INTC", "INTEL")),
        _i("JPM", "JPMorgan Chase", "NYSE", yahoo="JPM", aliases=("JPM", "JPMORGAN")),
        _i("V", "Visa", "NYSE", yahoo="V", aliases=("VISA",)),
        _i("WMT", "Walmart", "NYSE", yahoo="WMT", aliases=("WMT", "WALMART")),
        _i("XOM", "Exxon Mobil", "NYSE", yahoo="XOM", aliases=("XOM", "EXXON")),
        _i("DIS", "Disney", "NYSE", yahoo="DIS", aliases=("DIS", "DISNEY")),
    )),
    "europe": MarketDef("europe", "Avrupa Hisseleri", "Avrupa", "EUR", "1h", True, 5.0, 5.0, "equity", (
        _i("ASML", "ASML Holding", "EURONEXT", yahoo="ASML.AS", aliases=("ASML",)),
        _i("SAP", "SAP SE", "XETRA", yahoo="SAP.DE", aliases=("SAP",)),
        _i("SIE", "Siemens", "XETRA", yahoo="SIE.DE", aliases=("SIEMENS",)),
        _i("MC", "LVMH", "EURONEXT", yahoo="MC.PA", aliases=("LVMH",)),
        _i("SHEL", "Shell", "LSE", yahoo="SHEL.L", aliases=("SHELL",)),
        _i("TTE", "TotalEnergies", "EURONEXT", yahoo="TTE.PA", aliases=("TTE", "TOTALENERGIES")),
        _i("AIR", "Airbus", "EURONEXT", yahoo="AIR.PA", aliases=("AIRBUS",)),
        _i("SAN", "Sanofi", "EURONEXT", yahoo="SAN.PA", aliases=("SANOFI",)),
        _i("ALV", "Allianz", "XETRA", yahoo="ALV.DE", aliases=("ALLIANZ",)),
        _i("BMW", "BMW", "XETRA", yahoo="BMW.DE", aliases=("BMW",)),
        _i("HSBA", "HSBC", "LSE", yahoo="HSBA.L", aliases=("HSBC",)),
        _i("AZN", "AstraZeneca", "LSE", yahoo="AZN.L", aliases=("ASTRAZENECA",)),
    )),
    "asia": MarketDef("asia", "Asya Hisseleri", "Asya", "LOCAL", "1h", True, 8.0, 8.0, "equity", (
        _i("7203", "Toyota", "TSE", yahoo="7203.T", aliases=("TOYOTA",)),
        _i("6758", "Sony", "TSE", yahoo="6758.T", aliases=("SONY",)),
        _i("0700", "Tencent", "HKEX", yahoo="0700.HK", aliases=("TENCENT",)),
        _i("005930", "Samsung Electronics", "KRX", yahoo="005930.KS", aliases=("SAMSUNG",)),
        _i("9984", "SoftBank Group", "TSE", yahoo="9984.T", aliases=("SOFTBANK",)),
        _i("7974", "Nintendo", "TSE", yahoo="7974.T", aliases=("NINTENDO",)),
        _i("9988", "Alibaba", "HKEX", yahoo="9988.HK", aliases=("ALIBABA",)),
        _i("000660", "SK Hynix", "KRX", yahoo="000660.KS", aliases=("SK HYNIX", "HYNIX")),
    )),
    "forex": MarketDef("forex", "Döviz (Forex)", "Döviz", "QUOTE", "1h", True, 1.5, 1.5, "fx", (
        _i("EURUSD", "EUR/USD", "FX", yahoo="EURUSD=X", aliases=("EURUSD", "EUR/USD", "EURO")),
        _i("GBPUSD", "GBP/USD", "FX", yahoo="GBPUSD=X", aliases=("GBPUSD", "GBP/USD", "STERLING")),
        _i("USDJPY", "USD/JPY", "FX", yahoo="USDJPY=X", aliases=("USDJPY", "USD/JPY", "YEN")),
        _i("USDTRY", "USD/TRY", "FX", yahoo="USDTRY=X", aliases=("USDTRY", "USD/TRY", "LIRA")),
        _i("AUDUSD", "AUD/USD", "FX", yahoo="AUDUSD=X", aliases=("AUDUSD", "AUD/USD")),
        _i("USDCHF", "USD/CHF", "FX", yahoo="USDCHF=X", aliases=("USDCHF", "USD/CHF", "FRANC")),
        _i("USDCAD", "USD/CAD", "FX", yahoo="USDCAD=X", aliases=("USDCAD", "USD/CAD")),
        _i("NZDUSD", "NZD/USD", "FX", yahoo="NZDUSD=X", aliases=("NZDUSD", "NZD/USD")),
        _i("EURGBP", "EUR/GBP", "FX", yahoo="EURGBP=X", aliases=("EURGBP", "EUR/GBP")),
        _i("EURJPY", "EUR/JPY", "FX", yahoo="EURJPY=X", aliases=("EURJPY", "EUR/JPY")),
        _i("EURTRY", "EUR/TRY", "FX", yahoo="EURTRY=X", aliases=("EURTRY", "EUR/TRY")),
        _i("XAUUSD", "Altın / ABD Doları (spot)", "FX", yahoo="XAUUSD=X", aliases=("XAUUSD", "XAU/USD", "GOLD", "ALTIN", "ONS ALTIN")),
        _i("XAGUSD", "Gümüş / ABD Doları (spot)", "FX", yahoo="XAGUSD=X", aliases=("XAGUSD", "XAG/USD", "SILVER", "GUMUS")),
    )),
    "commodities": MarketDef("commodities", "Emtia", "Emtia", "USD", "1h", True, 3.0, 4.0, "commodity", (
        _i("GC=F", "Altın (vadeli)", "FX", yahoo="GC=F", aliases=("GOLD", "ALTIN")),
        _i("SI=F", "Gümüş (vadeli)", "FX", yahoo="SI=F", aliases=("SILVER", "GUMUS")),
        _i("CL=F", "Ham Petrol WTI", "FX", yahoo="CL=F", aliases=("OIL", "CRUDE", "WTI", "PETROL")),
        _i("NG=F", "Doğalgaz", "FX", yahoo="NG=F", aliases=("NATURAL GAS", "NATGAS")),
        _i("BZ=F", "Brent Petrol", "FX", yahoo="BZ=F", aliases=("BRENT",)),
        _i("HG=F", "Bakır (vadeli)", "FX", yahoo="HG=F", aliases=("COPPER", "BAKIR")),
        _i("PL=F", "Platin (vadeli)", "FX", yahoo="PL=F", aliases=("PLATINUM", "PLATIN")),
        _i("ZW=F", "Buğday (vadeli)", "FX", yahoo="ZW=F", aliases=("WHEAT", "BUGDAY")),
        _i("ZC=F", "Mısır (vadeli)", "FX", yahoo="ZC=F", aliases=("CORN", "MISIR")),
    )),
    "etf": MarketDef("etf", "ETF & Fonlar", "ETF", "USD", "1h", True, 2.0, 3.0, "equity", (
        _i("SPY", "SPDR S&P 500 ETF", "NYSE", yahoo="SPY", aliases=("SPY",)),
        _i("QQQ", "Invesco QQQ (Nasdaq-100)", "NYSE", yahoo="QQQ", aliases=("QQQ",)),
        _i("IWM", "iShares Russell 2000", "NYSE", yahoo="IWM", aliases=("IWM",)),
        _i("DIA", "SPDR Dow Jones ETF", "NYSE", yahoo="DIA", aliases=("DIA",)),
        _i("GLD", "SPDR Altın ETF", "NYSE", yahoo="GLD", aliases=("GLD",)),
        _i("SLV", "iShares Gümüş ETF", "NYSE", yahoo="SLV", aliases=("SLV",)),
        _i("TLT", "iShares 20Y+ Tahvil ETF", "NYSE", yahoo="TLT", aliases=("TLT",)),
        _i("XLE", "Enerji Sektör ETF", "NYSE", yahoo="XLE", aliases=("XLE",)),
        _i("XLF", "Finans Sektör ETF", "NYSE", yahoo="XLF", aliases=("XLF",)),
        _i("XLK", "Teknoloji Sektör ETF", "NYSE", yahoo="XLK", aliases=("XLK",)),
        _i("EEM", "iShares Gelişen Piyasalar ETF", "NYSE", yahoo="EEM", aliases=("EEM",)),
        _i("VNQ", "Vanguard Gayrimenkul ETF", "NYSE", yahoo="VNQ", aliases=("VNQ",)),
    )),
    "indices": MarketDef("indices", "Endeksler", "Endeks", "PTS", "1h", True, 2.0, 3.0, "index", (
        _i("^GSPC", "S&P 500", "NYSE", yahoo="^GSPC", aliases=("S&P 500", "SPX", "S&P500")),
        _i("^IXIC", "Nasdaq Composite", "NYSE", yahoo="^IXIC", aliases=("NASDAQ",)),
        _i("^GDAXI", "DAX 40", "XETRA", yahoo="^GDAXI", aliases=("DAX",)),
        _i("^N225", "Nikkei 225", "TSE", yahoo="^N225", aliases=("NIKKEI",)),
        _i("XU100", "BIST 100", "BIST", yahoo="XU100.IS", aliases=("BIST 100", "BIST100", "XU100")),
        _i("^DJI", "Dow Jones", "NYSE", yahoo="^DJI", aliases=("DOW JONES", "DJIA")),
        _i("^RUT", "Russell 2000", "NYSE", yahoo="^RUT", aliases=("RUSSELL 2000",)),
        _i("^FTSE", "FTSE 100", "LSE", yahoo="^FTSE", aliases=("FTSE",)),
        _i("^FCHI", "CAC 40", "EURONEXT", yahoo="^FCHI", aliases=("CAC 40", "CAC40")),
        _i("^HSI", "Hang Seng", "HKEX", yahoo="^HSI", aliases=("HANG SENG",)),
    )),
}

# Reference (non-traded) series used by the macro / cross-market engines.
MACRO_REFS: dict[str, tuple[str, str, str]] = {
    # key: (yahoo symbol, venue, label)
    "spx": ("^GSPC", "NYSE", "S&P 500"),
    "vix": ("^VIX", "NYSE", "VIX (korku endeksi)"),
    "dxy": ("DX-Y.NYB", "FX", "Dolar Endeksi (DXY)"),
    "us10y": ("^TNX", "NYSE", "ABD 10Y Tahvil Faizi"),
    "gold": ("GC=F", "FX", "Altın"),
    "oil": ("CL=F", "FX", "Petrol (WTI)"),
    "xu100": ("XU100.IS", "BIST", "BIST 100 Endeksi"),
    "usdtry": ("TRY=X", "FX", "Dolar/TL"),
}


def get_market(market_id: str) -> MarketDef:
    if market_id not in MARKETS:
        raise KeyError(f"Bilinmeyen piyasa: {market_id}")
    return MARKETS[market_id]


EXTRA: dict[str, list[Instrument]] = {}   # tarayıcı evreni (arayüz listelerinde görünmez, robotlar kullanmaz)


def _load_extra() -> None:
    """backend/universe/*.txt dosyalarından ek enstrümanları yükler (tarayıcı evreni). Bozuk satırlar atlanır."""
    from pathlib import Path
    d = Path(__file__).resolve().parents[2] / "universe"
    if not d.is_dir():
        return
    known = {(m, i.symbol) for m, md in MARKETS.items() for i in md.instruments}

    def add(mid, ins):
        if mid in MARKETS and (mid, ins.symbol) not in known:
            known.add((mid, ins.symbol))
            EXTRA.setdefault(mid, []).append(ins)
    for fn, mid in (("us_equities.txt", "us_equities"), ("bist.txt", "bist"), ("crypto.txt", "crypto")):
        f = d / fn
        if not f.is_file():
            continue
        for ln in f.read_text("utf-8").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            sym, _, name = ln.partition(";")
            sym, name = sym.strip().upper(), (name.strip() or sym.strip().upper())
            if not sym.replace("-", "").replace(".", "").isalnum():
                continue
            if mid == "crypto":
                add(mid, _i(f"{sym}/USDT", name, "CRYPTO", binance=f"{sym}USDT", aliases=(sym, name.upper())))
            elif mid == "bist":
                add(mid, _i(sym, name, "BIST", yahoo=f"{sym}.IS", aliases=(sym, name.upper())))
            else:
                add(mid, _i(sym, name, "NYSE", yahoo=sym, aliases=(sym, name.upper())))
    f = d / "extra.txt"
    if f.is_file():
        for ln in f.read_text("utf-8").splitlines():
            parts = [x.strip() for x in ln.split(";")]
            if ln.strip().startswith("#") or len(parts) < 4 or not all(parts[:2]):
                continue
            mid, sym, name, ysym = parts[0], parts[1].upper(), parts[2] or parts[1], parts[3]
            if mid in MARKETS:
                add(mid, _i(sym, name, MARKETS[mid].instruments[0].venue if MARKETS[mid].instruments else "NYSE", yahoo=ysym, aliases=(sym,)))


def get_instrument(market_id: str, symbol: str) -> Instrument:
    for ins in get_market(market_id).instruments:
        if ins.symbol == symbol:
            return ins
    for ins in EXTRA.get(market_id, ()):
        if ins.symbol == symbol:
            return ins
    raise KeyError(f"{market_id} içinde izlenen sembol yok: {symbol}")


def venue_is_open(venue_id: str, now: datetime | None = None) -> bool:
    v = VENUES[venue_id]
    now = now or datetime.now(timezone.utc)
    if v.kind == "always":
        return True
    if v.kind == "fx":  # 24/5: Sunday 22:00 UTC -> Friday 22:00 UTC
        wd, hr = now.weekday(), now.hour
        if wd == 5:
            return False
        if wd == 6:
            return hr >= 22
        if wd == 4:
            return hr < 22
        return True
    local = now.astimezone(ZoneInfo(v.tz))
    if local.weekday() >= 5 or (local.month, local.day) in v.holidays:
        return False
    minutes = local.hour * 60 + local.minute
    return any(oh * 60 + om <= minutes < ch * 60 + cm for oh, om, ch, cm in v.sessions)


def market_status(market_id: str, now: datetime | None = None) -> dict:
    m = get_market(market_id)
    now = now or datetime.now(timezone.utc)
    venues = sorted({i.venue for i in m.instruments})
    states = {v: venue_is_open(v, now) for v in venues}
    return {"id": m.id, "open": any(states.values()), "venues": states}


try:
    _load_extra()
except Exception:  # noqa: BLE001 - evren dosyası bozuksa çekirdek çalışmaya devam etsin
    EXTRA.clear()
