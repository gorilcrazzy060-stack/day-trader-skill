"""Genişletilmiş küresel kaynak kataloğu: kripto borsaları (ülke bazlı), zincir/DeFi verisi, merkez bankaları, resmî istatistik ve
ANAHTAR (API key) gerektiren ücretsiz hizmetlerin kayıt bağlantıları.

Önemli: Uç noktalar sağlayıcıların herkese açık dokümanlarına göre yazıldı; sağlayıcılar adres/politika değiştirebilir.
Her kaydın gerçekten çalıştığı, kullanıcının makinesinde "Bağlantıyı kontrol et" ile doğrulanır. Kayıt = veri hakkı değildir;
lisans, hız sınırı ve kullanım koşulları sağlayıcıda ayrıca okunmalıdır. Anahtarlar yalnız .env dosyasına yazılır.
"""
from __future__ import annotations

P = "public_no_key"
F = "free_public_access"


def _s(i, name, region, cat, url=None, access=P, free=F, notes="", key=None, signup=None, env=None, portal=None):
    d = {"id": i, "name": name, "region": region, "category": cat, "access": access, "free_status": free, "notes": notes}
    if url:
        d["api_url"] = url
    if portal:
        d["portal_url"] = portal
    if key:
        d["key_required"] = True
        d["signup_url"] = signup
        d["env_key"] = env
    return d


EXTRA_SOURCES: list[dict] = [
    # ---------------- Kripto · küresel borsalar (anahtarsız herkese açık piyasa verisi)
    _s("kraken", "Kraken", "global", "crypto_exchange", "https://api.kraken.com/0/public/Time", notes="Spot fiyat/mum/derinlik; ABD/AB merkezli."),
    _s("coinbase", "Coinbase Exchange", "US", "crypto_exchange", "https://api.exchange.coinbase.com/products/BTC-USD/ticker"),
    _s("bitstamp", "Bitstamp", "LU", "crypto_exchange", "https://www.bitstamp.net/api/v2/ticker/btcusd/"),
    _s("bitfinex", "Bitfinex", "global", "crypto_exchange", "https://api-pub.bitfinex.com/v2/platform/status"),
    _s("okx", "OKX", "global", "crypto_exchange", "https://www.okx.com/api/v5/public/time", notes="Spot + türev herkese açık uçlar."),
    _s("bybit", "Bybit", "global", "crypto_exchange", "https://api.bybit.com/v5/market/time", notes="Spot + vadeli herkese açık uçlar."),
    _s("kucoin", "KuCoin", "global", "crypto_exchange", "https://api.kucoin.com/api/v1/timestamp"),
    _s("gateio", "Gate.io", "global", "crypto_exchange", "https://api.gateio.ws/api/v4/spot/time"),
    _s("htx", "HTX (Huobi)", "global", "crypto_exchange", "https://api.huobi.pro/v1/common/timestamp"),
    _s("mexc", "MEXC", "global", "crypto_exchange", "https://api.mexc.com/api/v3/ping"),
    _s("bitget", "Bitget", "global", "crypto_exchange", "https://api.bitget.com/api/v2/public/time"),
    _s("gemini", "Gemini", "US", "crypto_exchange", "https://api.gemini.com/v1/pricefeed"),
    _s("deribit", "Deribit (opsiyon/vadeli)", "global", "crypto_derivatives", "https://www.deribit.com/api/v2/public/get_time", notes="BTC/ETH opsiyon ve vadeli verisi (implied vol dahil)."),
    _s("bitmex", "BitMEX", "global", "crypto_derivatives", "https://www.bitmex.com/api/v1/trade?symbol=XBTUSD&count=1"),
    # ---------------- Kripto · ülke bazlı borsalar
    _s("btcturk", "BtcTurk", "TR", "crypto_exchange_country", "https://api.btcturk.com/api/v2/ticker?pairSymbol=BTC_TRY", notes="Türkiye · TRY çiftleri."),
    _s("paribu", "Paribu", "TR", "crypto_exchange_country", "https://www.paribu.com/ticker", notes="Türkiye · TRY çiftleri."),
    _s("upbit", "Upbit", "KR", "crypto_exchange_country", "https://api.upbit.com/v1/market/all", notes="Güney Kore · KRW."),
    _s("bithumb", "Bithumb", "KR", "crypto_exchange_country", "https://api.bithumb.com/public/ticker/BTC_KRW", notes="Güney Kore · KRW."),
    _s("korbit", "Korbit", "KR", "crypto_exchange_country", "https://api.korbit.co.kr/v1/ticker/detailed?currency_pair=btc_krw"),
    _s("coinone", "Coinone", "KR", "crypto_exchange_country", "https://api.coinone.co.kr/public/v2/ticker_new/KRW/BTC"),
    _s("bitflyer", "bitFlyer", "JP", "crypto_exchange_country", "https://api.bitflyer.com/v1/ticker?product_code=BTC_JPY", notes="Japonya · JPY."),
    _s("coincheck", "Coincheck", "JP", "crypto_exchange_country", "https://coincheck.com/api/ticker", notes="Japonya · JPY."),
    _s("gmocoin", "GMO Coin", "JP", "crypto_exchange_country", "https://api.coin.z.com/public/v1/status"),
    _s("coindcx", "CoinDCX", "IN", "crypto_exchange_country", "https://api.coindcx.com/exchange/ticker", notes="Hindistan · INR."),
    _s("mercadobitcoin", "Mercado Bitcoin", "BR", "crypto_exchange_country", "https://api.mercadobitcoin.net/api/v4/tickers?symbols=BTC-BRL", notes="Brezilya · BRL."),
    _s("foxbit", "Foxbit", "BR", "crypto_exchange_country", "https://api.foxbit.com.br/rest/v3/markets"),
    _s("bitso", "Bitso", "MX", "crypto_exchange_country", "https://api.bitso.com/v3/ticker/?book=btc_mxn", notes="Meksika/Arjantin/Brezilya."),
    _s("luno", "Luno", "ZA", "crypto_exchange_country", "https://api.luno.com/api/1/ticker?pair=XBTZAR", notes="Güney Afrika, Nijerya, Malezya, Endonezya."),
    _s("valr", "VALR", "ZA", "crypto_exchange_country", "https://api.valr.com/v1/public/BTCZAR/marketsummary"),
    _s("indodax", "Indodax", "ID", "crypto_exchange_country", "https://indodax.com/api/ticker/btcidr", notes="Endonezya · IDR."),
    _s("bitkub", "Bitkub", "TH", "crypto_exchange_country", "https://api.bitkub.com/api/market/ticker", notes="Tayland · THB."),
    _s("whitebit", "WhiteBIT", "UA", "crypto_exchange_country", "https://whitebit.com/api/v4/public/ticker", notes="Ukrayna/Avrupa."),
    _s("zonda", "Zonda", "PL", "crypto_exchange_country", "https://api.zonda.exchange/rest/trading/ticker", notes="Polonya · PLN."),
    _s("independentreserve", "Independent Reserve", "AU", "crypto_exchange_country", "https://api.independentreserve.com/Public/GetMarketSummary?primaryCurrencyCode=xbt&secondaryCurrencyCode=aud", notes="Avustralya/Yeni Zelanda."),
    _s("coinspot", "CoinSpot", "AU", "crypto_exchange_country", "https://www.coinspot.com.au/pubapi/v2/latest"),
    _s("quidax", "Quidax", "NG", "crypto_exchange_country", "https://www.quidax.com/api/v1/markets/tickers", notes="Nijerya · NGN."),
    # ---------------- Kripto · piyasa / zincir / DeFi verisi
    _s("coingecko-ping", "CoinGecko (herkese açık, düşük limit)", "global", "crypto_market", "https://api.coingecko.com/api/v3/ping", access="public_no_key_low_limit", free="free_tier_limited", notes="Demo anahtarla limit artar (aşağıda)."),
    _s("coinlore", "CoinLore", "global", "crypto_market", "https://api.coinlore.net/api/global/", notes="Küresel kripto piyasa özeti, anahtarsız."),
    _s("alt-global", "alternative.me küresel", "global", "crypto_market", "https://api.alternative.me/v2/global/"),
    _s("cryptocompare-pub", "CryptoCompare (anahtarsız fiyat)", "global", "crypto_market", "https://min-api.cryptocompare.com/data/price?fsym=BTC&tsyms=USD,EUR,TRY", free="free_tier_limited", notes="Anahtar ücretsiz alınabilir; limit artar."),
    _s("coinmetrics", "Coin Metrics Community", "global", "crypto_onchain", "https://community-api.coinmetrics.io/v4/catalog/assets?assets=btc", free="free_community_tier", notes="Zincir üstü ölçümler (topluluk katmanı)."),
    _s("blockchain-info", "Blockchain.com veri", "global", "crypto_onchain", "https://blockchain.info/ticker", notes="BTC fiyat ve ağ istatistikleri."),
    _s("blockchair", "Blockchair", "global", "crypto_onchain", "https://api.blockchair.com/bitcoin/stats", free="free_tier_limits_apply", notes="Çoklu zincir istatistikleri."),
    _s("blockstream", "Blockstream Esplora", "global", "crypto_onchain", "https://blockstream.info/api/blocks/tip/height", notes="Bitcoin blok/işlem verisi."),
    _s("llama-coins", "DefiLlama Coins (fiyat)", "global", "crypto_market", "https://coins.llama.fi/prices/current/coingecko:bitcoin"),
    _s("llama-stable", "DefiLlama Stablecoins", "global", "crypto_onchain", "https://stablecoins.llama.fi/stablecoins"),
    # ---------------- Merkez bankaları / resmî istatistik (anahtarsız)
    _s("ecb-fx", "ECB döviz kurları (SDMX)", "europe", "central_bank", "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=jsondata", notes="Avrupa Merkez Bankası."),
    _s("frankfurter", "Frankfurter (ECB kurları)", "global", "fx_rates", "https://api.frankfurter.dev/v1/latest", notes="30+ para birimi, anahtarsız."),
    _s("boc-valet", "Bank of Canada Valet", "CA", "central_bank", "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=1"),
    _s("norges", "Norges Bank", "NO", "central_bank", "https://data.norges-bank.no/api/data/EXR/B.USD.NOK.SP?lastNObservations=1&format=sdmx-json"),
    _s("nbp", "Narodowy Bank Polski", "PL", "central_bank", "https://api.nbp.pl/api/exchangerates/tables/A/?format=json"),
    _s("cnb", "Česká národní banka", "CZ", "central_bank", "https://api.cnb.cz/cnbapi/exrates/daily?lang=EN"),
    _s("bcb-sgs", "Banco Central do Brasil (SGS)", "BR", "central_bank", "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json", notes="Selic hedef faizi (seri 432); binlerce seri."),
    _s("nbs-kurs", "NBS kurs listesi (topluluk API'si)", "RS", "central_bank", "https://kurs.resenje.org/api/v1/rates", free="free_community_unofficial", notes="Sırbistan Merkez Bankası kurları; resmî olmayan topluluk servisi."),
    _s("nyfed", "NY Fed (SOFR vb.)", "US", "central_bank", "https://markets.newyorkfed.org/api/rates/secured/sofr/last/1.json"),
    _s("ust-fiscal", "US Treasury FiscalData", "US", "government", "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates?page[size]=1"),
    _s("bls", "US Bureau of Labor Statistics", "US", "macro", "https://api.bls.gov/publicAPI/v2/timeseries/data/LNS14000000", free="free_tier_key_optional", notes="İşsizlik oranı örneği; anahtarla limit artar."),
    _s("cftc-cot", "CFTC Commitments of Traders", "US", "derivatives_positioning", "https://publicreporting.cftc.gov/resource/jun7-fc8e.json?$limit=1", notes="Vadeli pozisyon verisi (altın, petrol, döviz, BTC)."),
    _s("imf-datamapper", "IMF DataMapper", "global", "macro", "https://www.imf.org/external/datamapper/api/v1/countries", notes="Ülke bazlı GSYH, enflasyon, borç tahminleri."),
    _s("restcountries", "REST Countries", "global", "countries", "https://restcountries.com/v3.1/all?fields=name,cca2", notes="Tüm ülkelerin listesi, para birimi, bölge."),
    _s("nager-holidays", "Nager.Date resmî tatiller", "global", "calendar", "https://date.nager.at/api/v3/PublicHolidays/2026/TR", notes="100+ ülke resmî tatili (piyasa kapanış takvimi için)."),
    # ---------------- ANAHTAR gerekir (ücretsiz kayıt) — anahtar .env'ye yazılır
    _s("k-coingecko", "CoinGecko Demo API", "global", "key_free", access="free_demo_key_required", free="free_tier_limited", key=True, signup="https://www.coingecko.com/en/api/pricing", env="COINGECKO_API_KEY", notes="Ücretsiz Demo plan; aylık çağrı limiti var.", portal="https://docs.coingecko.com/"),
    _s("k-cryptocompare", "CryptoCompare / CoinDesk Data", "global", "key_free", "https://min-api.cryptocompare.com/data/price?fsym=BTC&tsyms=USD", access="free_key", free="free_tier_limited", key=True, signup="https://www.cryptocompare.com/cryptopian/api-keys", env="CRYPTOCOMPARE_API_KEY"),
    _s("k-etherscan", "Etherscan (çok zincirli)", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://etherscan.io/apis", env="ETHERSCAN_API_KEY", notes="Ethereum + L2 zincir verisi; ücretsiz limit düşük.", portal="https://docs.etherscan.io/"),
    _s("k-messari", "Messari", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://messari.io/api", env="MESSARI_API_KEY"),
    _s("k-glassnode", "Glassnode (zincir üstü)", "global", "key_free", access="free_key_limited", free="free_tier_very_limited", key=True, signup="https://studio.glassnode.com/settings/api", env="GLASSNODE_API_KEY", notes="Ücretsiz katman çok kısıtlı."),
    _s("k-cryptopanic", "CryptoPanic haber/duygu", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://cryptopanic.com/developers/api/", env="CRYPTOPANIC_API_KEY"),
    _s("k-fred", "FRED (ABD makro seriler)", "US", "key_free", access="free_key", free="free_key", key=True, signup="https://fredaccount.stlouisfed.org/apikey", env="FRED_API_KEY", notes="800 bin+ seri."),
    _s("k-evds", "TCMB EVDS (Türkiye)", "TR", "key_free", access="free_key", free="free_key", key=True, signup="https://evds2.tcmb.gov.tr/", env="EVDS_API_KEY", notes="Kur, faiz, enflasyon, ödemeler dengesi."),
    _s("k-ecos", "Kore Merkez Bankası ECOS", "KR", "key_free", access="free_key", free="free_key", key=True, signup="https://ecos.bok.or.kr/api/", env="ECOS_API_KEY"),
    _s("k-banxico", "Banxico SIE (Meksika)", "MX", "key_free", access="free_token", free="free_token", key=True, signup="https://www.banxico.org.mx/SieAPIRest/service/v1/token", env="BANXICO_TOKEN"),
    _s("k-estat", "e-Stat (Japonya istatistik)", "JP", "key_free", access="free_key", free="free_key", key=True, signup="https://www.e-stat.go.jp/api/", env="ESTAT_APP_ID"),
    _s("k-alphavantage", "Alpha Vantage", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://www.alphavantage.co/support/#api-key", env="ALPHA_VANTAGE_API_KEY", notes="Uygulama haber duygusu için kullanır."),
    _s("k-finnhub", "Finnhub", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://finnhub.io/register", env="FINNHUB_API_KEY", notes="Uygulama canlı fiyat için kullanır."),
    _s("k-twelvedata", "Twelve Data", "global", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://twelvedata.com/account/api-keys", env="TWELVE_DATA_API_KEY", notes="Uygulama mum ve kur verisi için kullanır."),
    _s("k-polygon", "Polygon.io", "US", "key_free", access="free_key", free="free_tier_limited", key=True, signup="https://polygon.io/dashboard/signup", env="POLYGON_API_KEY"),
    _s("k-alpaca", "Alpaca Market Data", "US", "key_free", access="free_key", free="free_iex_feed", key=True, signup="https://app.alpaca.markets/signup", env="ALPACA_API_KEY", notes="Ayrıca ALPACA_API_SECRET gerekir; ücretsiz IEX beslemesi."),
    _s("k-newsapi", "NewsAPI", "global", "key_free", access="free_key", free="dev_use_only", key=True, signup="https://newsapi.org/register", env="NEWSAPI_KEY", notes="Ücretsiz plan yalnız geliştirme içindir."),
]
