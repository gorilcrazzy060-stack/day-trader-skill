# Global AI Trading v0.3 — Terminal (paper)

## Çalıştırma
Docker: `cp .env.example .env && docker compose up --build` → http://localhost:8000/app/
Hızlı demo (Postgres/FastAPI'siz): `cd backend && pip install numpy PyJWT starlette uvicorn httpx && DATA_MODE=simulated python dev_server.py`
İlk açılışta yönetici hesabı oluşturulur (≥10 karakter, büyük/küçük harf + rakam). Sonraki kayıtlar kapalıdır.

## Neler var
8 piyasa (Kripto, BIST, ABD, Avrupa, Asya, Forex, Emtia, Endeks) · 8 motor (Haber, Grafik, Temel, Makro, Akış, Duyarlılık, Analist, Risk) · Bağımsız Denetçi · Devil's Advocate · Risk Kapısı + Kill Switch · Backtest + walk-forward + Monte Carlo · paper trading · 7/24 izleyici · web paneli (`/app`).
API: `/v1/terminal/*` (JWT). Eski v0.1/v0.2 uçları korunur.

## Dürüst sınırlar
- Varsayılan veri SİMÜLASYONdur ve ekranda etiketlidir; sim veride maliyet sonrası avantaj bulunmadı (beklenen).
- Canlı Binance/Yahoo bağdaştırıcıları bu ortamda ağ olmadığından çalıştırılmadı; Yahoo resmî olmayan uç, gecikmeli. Lisanslı veri sağlayıcı önerilir.
- Haber tonu anahtar-kelime tabanlı; emir akışı OHLCV vekilidir; tatil takvimleri eksik; paper hesap tek para birimli.
- Gerçek emir kodu YOKTUR (`DisabledBroker`). v1.0 kullanıcı onaylı işlem sonraki aşamadır.
- FastAPI/PostgreSQL katmanı bu ortamda çalıştırılmadı (çekirdek + panel + API Starlette ile test edildi; `pytest tests/test_terminal.py` 8 test).
- Yatırım tavsiyesi değildir.

## Bilgisayarda hızlı başlatma (Docker'sız)
- **Windows:** `BASLAT-WINDOWS.bat` dosyasına çift tıkla (Python 3.10+ gerekir; kurarken "Add Python to PATH" işaretli olsun).
- **Mac:** `BASLAT-MAC.command` dosyasına çift tıkla (ilk seferde sağ tık → Aç). **Linux:** `./baslat.sh`.
- Tarayıcı `http://localhost:8000/app/` adresini açar; ilk girişte yönetici hesabını oluştur.
- Telefondan da açmak için: `BASLAT-WINDOWS.bat telefon` veya `./baslat.sh telefon`, sonra telefonda `http://BILGISAYAR-IP:8000/app/`.
- Veri: internet varsa canlı Binance/Yahoo denenir, olmazsa etiketli simülasyon. Kayıtlar `backend/terminal_state.db` dosyasındadır.

## Canlı akış
Sunucu her taramada (kripto her `CRYPTO_FAST_SEC` sn, tüm piyasalar her `MONITOR_INTERVAL_SEC` sn) tarayıcıya anlık olay gönderir (`/v1/terminal/stream`, SSE). Panelde fiyatlar sayfa yenilemeden güncellenir, yeni uyarılar bildirim olarak çıkar, üstte "● AKIŞ saat" rozeti görünür. Akış koparsa panel kendiliğinden yeniden bağlanır.
Kripto fiyatları Binance'in halka açık uçlarından 15 sn önbellekle çekilir; hisse/döviz/emtia Yahoo'dan (gecikmeli, resmî olmayan). Bu bağlantılar geliştirme ortamında denenemedi; ilk çalıştırmada üstteki rozet "CANLI VERİ" yazmalı.

## Saniyelik fiyat katmanı
`services/ticker.py`: seansı açık ürünlerin fiyatı her saniye (kripto) / her 5 sn (Yahoo) güncellenir ve ekrana anında yazılır. Formasyon ve karar analizi kapanmış mumlarla yapılır (yeniden boyama olmaz); seansı açık piyasalar `OPEN_SCAN_SEC` (60 sn), kripto `CRYPTO_FAST_SEC` (30 sn) aralığıyla yeniden analiz edilir. SİMÜLASYON modunda sahte canlı fiyat üretilmez.

## Sinyaller (Al/Sat seviyeleri) ve AI nöbetçi
`#/signals` sayfası aktif AL/SAT sinyallerini giriş bölgesi (sinyal fiyatı ± 0,25 ATR), stop ve hedefle gösterir; durum canlı fiyatla her saniye yeniden hesaplanır. `services/signal_watch.py` (kural tabanlı nöbetçi) giriş bölgesine girişte, hedefte ve stop'ta anında bildirim üretir; tick eskiyse, seans kapalıysa veya veri simülasyonsa bildirim üretmez, aynı durum için tekrar bildirmez.

## Grafik: kendi Fibonacci'n ve canlı mum
Grafiğin üstündeki "✎ Fibonacci çiz" ile başlangıç ve bitiş noktasına tıkla (mum ucuna yapışır); seviyeler (0–100% + %70,5, uzatma hedefleri 127,2–261,8%) fiyat etiketleriyle çizilir, tarayıcıda saklanır (ürün başına en fazla 8). Esc iptal eder. Canlı fiyat son muma işlenir, yeni mum zamanı gelince açılır; gerçek mumlar 15 sn'de bir yenilenir.

## Twelve Data ve emir defteri
`TWELVE_DATA_API_KEY` ile `/v1/market-data/quote` ve `/v1/market-data/time-series` (localhost dışından oturum ister). Kripto detay sayfasında Binance emir defteri + akış kartı (`/v1/terminal/orderflow`, `engines/signal_engine.py`).

## Anlık fiyat (Finnhub + Twelve Data)
`backend/.env` içine `FINNHUB_API_KEY` ve `TWELVE_DATA_API_KEY` yazın (uygulama .env'yi başlangıçta otomatik okur). Finnhub: ABD hisseleri anlık fiyat (AMD/NVDA ~3 sn, diğerleri sırayla). Twelve Data: altın/gümüş/döviz (dakikada 1 toplu istek; ücretsiz kota 8 kredi/dk) ve mum verisi. Durum: `GET /v1/terminal/live-quotes`. Anahtarlar sohbette/paylaşımda göründüyse sağlayıcı panelinden yenileyin.

## v0.6 · Kripto Robotu, tüm piyasalar için indikatörler, küresel veri kaynakları
- **#/crypto — Kripto Robotu (yalnız paper):** 11 coin için 95+ gösterge (1s + 1g) + Binance Futures türev verisi (fonlama, açık pozisyon, long/short, taker) + Korku/Açgözlülük endeksi → AL / SAT / BEKLE ve güven %. Her veri parçası bağımsızdır; gelmeyen bileşen puandan çıkar. Otomatik sanal işlem kapalı gelir; Robot sekmesinden açılır, işlem yine ana analiz motorunun risk kapılarından geçer. Çıkış: stop/hedef veya güçlü SAT sinyali.
- **#/ind — İndikatörler (tüm piyasalar):** hareketli ortalamalar (SMA/EMA/Hull/VWMA), osilatörler (RSI, Stokastik, StochRSI, CCI, Williams %R, MACD, AO, ROC, UO, Aroon, TRIX), trend (ADX, SuperTrend, Parabolik SAR, Ichimoku), volatilite (Bollinger, Keltner, ATR, Donchian), hacim (OBV, CMF, MFI, A/D, Force, VWAP), pivot ve Fibonacci; AL/SAT/NÖTR sayıları ve genel özet.
- **Veri kaynakları (Kripto → Veri kaynakları):** 22 küresel API + 53 ülke açık veri portalı; "Bağlantıyı kontrol et" anahtarsız uçlara erişimi dener. Ülke portalları yalnız liste olup API doğrulanmış sayılmaz.
- Veri akışı: simülasyon yedeği kaldırıldı; kaynak düşerse son gerçek veri "eski" notuyla gösterilir.

## v0.6.1 · Genişletilmiş küresel kaynaklar + Dünya Ülkeleri
- Katalog 100 küresel kaynağa çıktı: ~50 kripto borsası (ülke bazlı: TR, KR, JP, IN, BR, MX, ZA, ID, TH, UA, PL, AU, NG…), zincir/DeFi, türev, merkez bankaları (ECB, Kanada, Norveç, Polonya, Çekya, Brezilya, Sırbistan, NY Fed…), resmî istatistik ve 17 "ücretsiz anahtar" hizmeti (kayıt bağlantısı + `.env` değişken adı + anahtar tanımlı/eksik durumu).
- **#/countries — Dünya Ülkeleri:** World Bank'tan tüm ülkeler (canlı liste), her ülke için 11 makro gösterge (GSYH, büyüme, enflasyon, işsizlik, faiz, borç, kur, nüfus, internet kullanımı), resmî tatiller (Nager.Date) ve ulusal açık veri portalı.
- Uç noktalar sağlayıcı dokümanlarına göre yazıldı; hangisinin çalıştığını **Kripto Robotu → Veri kaynakları → Bağlantıyı kontrol et** ile kendi bilgisayarında doğrula. Anahtarlar yalnız `.env` dosyasına yazılır.

## v0.6.2 · Telefondan giriş
- `BASLAT-WINDOWS.bat telefon` (Mac/Linux: `./baslat.sh telefon`) → terminalde "TELEFONDA AC" başlığıyla telefon adresi yazılır; uygulamada **Telefona Kur** sayfasında da adres (kopyala düğmesiyle) görünür.
- Arayüz dosyaları `no-cache` ile sunulur: bilgisayarda güncelleme yapınca telefon eski sürümde kalmaz; telefon kilitten/uygulamadan dönünce veriler otomatik tazelenir.

## v0.7 — Giriş ekranı + Strateji Kütüphanesi
- Giriş ekranı: tam ekran görsel arka plan (`app/static/login-bg.jpg`), büyük parlayan **CRAZZYGORİLLA** başlığı, cam efektli kullanıcı adı/şifre kartı; telefonda tek sütun.
- **Strateji Kütüphanesi** (`#/strategies`, kod: `app/analysis/strategies.py`): 16 klasik strateji (SMA/EMA kesişim, MACD, Donchian, Turtle 55/20, SuperTrend, Ichimoku, ADX, 200'lük filtre, momentum, RSI x2, Bollinger x2, Keltner, Stokastik).
  Sinyal mum kapanışında, dolum sonraki açılışta; komisyon+kayma dahil; parametre ızgarası **eğitim** diliminde (%60) seçilir, sıralama **görülmemiş test** diliminde yapılır. Az işlem / aşırı uyum şüphesi işaretlenir. API: `POST /v1/terminal/strategies/evaluate`.
- Sınır: geçmiş performans geleceği garanti etmez; hiçbir strateji "en iyi" diye sabit değildir, varlığa ve döneme göre değişir. Sadece paper/analiz.

## v0.7.1 — Canlı Radar (4D akış)
Ana sayfa ve Genel Bakış'ın en üstünde `GET /v1/terminal/radar` ile beslenen, 10 sn'de bir yenilenen akış: onaylı AL/SAT sinyalleri, planlı sinyaller, son 12 saatin haberleri (anahtar-kelime tonu, kesin değil) ve kritik uyarılar; önem = güven × tazelik. "Veri alınamadı" (no_data) kayıtları radar ve uyarı listesinden gizlenir, tek satırlık sayaçla gösterilir. 4D görünüm: perspektif/derinlik, gölge, hover'da öne çıkma, yeni öğede giriş animasyonu. Bilgi amaçlıdır; emir göndermez.

## v0.7.2 — Radar tıklanır + hologram ekranlar + Piyasalar düzeltmesi
- Radar kartına tıklayınca **"Neden bu sinyal?"** penceresi: karar/güven/rejim, gerekçeler, AI kurulu oyları, gösterge alt analizi (RSI, MACD, EMA dizilimi, ADX, CMF), plan (giriş/stop/hedef), senaryo olasılıkları, karşı tez ve engeller (`GET /v1/terminal/radar/detail`). Haber kartında özet + etiketin nedeni + haberi aç.
- Boş/yükleme ekranları hologram animasyonlu (dönen halkalar, tarama çizgisi).
- Piyasalar sayfası "Yükleniyor…"da takılıyordu: tarama artık 8 paralel iş parçacığı + 22 sn süre bütçesi + 15 sn önbellek; arayüzde 40 sn zaman aşımı ve "Yeniden dene".
- Radar kartlarının tıklanamama hatası (3D dönüş hit-test'i bozuyordu) giderildi.

## v0.7.3 — Robotlar tek tık + Holo Dock
- Robotlar "KURULMADI" görünüyordu: her piyasa robotuna bakiye yüklenmesi gerekir. **"⚡ Hepsini otomatik kur ve başlat"** (`POST /v1/terminal/robots/quickstart`) dağıtılabilir paper bakiyeyi kurulmamış robotlara eşit böler, hepsini ve otomatik işlemi açar. İşlem yine yalnız ONAYLI sinyal + taze gerçek veri + risk kapısı koşullarında açılır.
- **Holo Dock** (ekranın altı, her sayfada): her saniye bir sonraki öne çıkan analiz (AL/SAT, güven, canlı fiyat); işlem açılınca/kapanınca/atlanınca hologram bildirim kartı (SSE `trade` olayı). ▾ ile küçültülür.

## v0.7.4 — Sinyal doğrulama
Her radar sinyali yayınlanmadan önce `app/services/signal_verify.py` ile 8 kontrolden geçer: gerçek veri, taze veri, canlı tick fiyatı ile analiz fiyatı uyumu (ikinci kaynak, ≤%1), yeniden analizde aynı karar, bağımsız gösterge oyu (EMA/RSI/MACD/CMF/VWAP), AI kurulu, üst zaman dilimi, risk kapısı. Durum: ✔ DOĞRULANDI / ⚠ ÇELİŞKİ (puanı düşer) / ✖ ESKİ VERİ (gizlenir) / SİMÜLASYON (doğrulanmış sayılmaz). Yapılamayan kontrol "—" gösterilir. Karta tıklayınca hologram doğrulama halkası + madde madde sonuç.

## v0.7.5 — Günlük Sunum (sağda hologram panel)
`GET /v1/terminal/brief[?date=YYYY-MM-DD&refresh=1]` — `app/services/daily_brief.py`. Her gün otomatik hazırlanır (30 dk'da bir tazelenir, 30 gün arşiv; `BRIEF_ENABLED=0` kapatır). 7 slayt: Günün özeti (risk tonu), Ekonomik takvim (ForexFactory, bugün+yarın, yüksek/orta etki, beklenti/önceki, "neden önemli"), Fed & faiz, ABD, BİST, Kripto (hareketliler + onaylı sinyaller + 24 saatlik haberler), Riskler. Sağ kenardaki "GÜNLÜK SUNUM" sekmesi paneli açar; ▶ ile 9 sn'de bir otomatik oynar.
Sınır: yorumlar kural tabanlıdır (eşik + anahtar kelime), uzman/AI görüşü değildir; takvim internet erişimi ister (yoksa slayt bunu açıkça yazar).

## v0.9 — Canlı yorum akışı
Günlük Sunum panelinde ekonomi takviminin altında, **dakikada bir yeni yorum** düşen akış (en yeni üstte, eskiler aşağı kayar).
- Kaynaklar: StockTwits (yatırımcı paylaşımları), Reddit (r/stocks, r/wallstreetbets vb.), analist/haber RSS (uzman), ve **Sistem** (sinyal + doğrulama + kalabalık duygusu uyumu).
- Gerçek paylaşımlar kaynaktan olduğu gibi alıntılanır, uydurulmaz; kaynak durumu akışın altında görünür. İnternet yoksa yalnız Sistem yorumları gelir.
- API: `GET /commentary`, canlı olay: SSE `comment`. Kapatmak için `.env`: `COMMENTARY_ENABLED=0`.
- Yatırım tavsiyesi değildir; yalnızca paper trading.

## v0.9.1 — Kripto Boğa / Ayı arenası + tam Türkçe yorum
- Kripto → **🐂 Boğa / Ayı 🐻** sekmesi: 3D akışlı iki kart (boğa tezi / ayı tezi), güç çubuğu, piyasa hükmü (BOĞA / AYI / YATAY). Güç = motor oylaması %45 + yükselen coin oranı %30 + Korku/Açgözlülük %25 (eksik veri puandan çıkar). 20 sn'de bir yenilenir.
- **Sanal AL/SAT**: `POST /crypto/trade {symbol, side: BUY|SELL, usdt}`. AL → analiz planı (yoksa %2 stop/%4 hedef) ile sanal long; SAT → o coindeki açık sanal pozisyonu kapatır. Kill-switch'e uyar, açığa satış yok, gerçek emir yok. `GET /crypto/arena`.
- Canlı yorum akışı artık **Türkçe**: yatırımcı/uzman paylaşımları makine çevirisiyle Türkçeye çevrilir (özgün metin imleçle görünür); çeviri alınamazsa İngilizce yorum gösterilmez.

## v0.9.2 — TradingView canlı veri ürünleri
Menü → İstihbarat → **TradingView Canlı** (`#/tv`, ana sayfada da kısayol): kayan fiyat şeridi, gelişmiş grafik (RSI+MACD, sembol seçilebilir: BTC/ETH/SOL/BIST/NVDA/AMD/S&P/döviz/altın/petrol), teknik analiz göstergesi, piyasa özeti, ekonomik takvim, kripto ısı haritası. TradingView'ın kendi gömme widget'larıdır; veri tarayıcınızdan tradingview.com'a bağlanarak gelir (internet gerekir, bazı borsalar gecikmeli), robot sinyallerinden bağımsızdır.

## v0.9.3 — TradingView ürün paketi
`#/tv` artık 5 sekme: Grafik (gelişmiş grafik, teknik gösterge, piyasa özeti, hızlı fiyat tablosu, sembol özeti) · Tarayıcı & Haritalar (hisse/kripto tarayıcı, hisse/kripto ısı haritası, döviz çapraz kur ve ısı haritası) · Haber & Temel (sembol haber akışı, ekonomik takvim, şirket profili, temel veriler) · Pine Script (uygulamanın EMA/RSI/MACD AL-SAT mantığının TradingView'da çalışan sadeleştirilmiş kodu, kopyala butonu) · TradingView ürünleri (12 resmi bağlantı: Supercharts, tarayıcılar, ısı haritaları, Pine editörü, strateji test, alarm, fikirler, Paper Trading).

## v0.9.4 — Komuta Merkezi (Ana Sayfa)
Ana Sayfa'da radarın üstünde: **3D fiyat kulesi** (5 piyasadan en çok hareket eden 12 ürün, imleçle 3D eğilen kutular; her kutuda fiyat + 4D zaman izi çizgisi, SSE `tick` ile canlı güncellenir) ve **işlem akışı** (robot + elle tüm açık/kapalı işlemler, istatistik şeridi, `trade` olaylarıyla anlık satır). Hareketli efektler `prefers-reduced-motion`'a uyar.

## v0.9.5 — TradingView altında analiz & sinyal
`#/tv` → Grafik sekmesinde grafiğin altında **🎯 Analiz & sinyal**: seçili TradingView sembolü uygulamanın enstrümanına eşlenir (`GET /tv/signal?tv=BINANCE:BTCUSDT`), motor skorundan **AL/SAT/BEKLE** yönü ve **güç derecesi 0-100** (skor %50 + güven %30 + motor uyumu %20; ZAYIF <35 · ORTA · GÜÇLÜ ≥55 · ÇOK GÜÇLÜ ≥75) verilir; giriş/stop/hedef, doğrulama durumu, engeller ve gerekçeler gösterilir, 20 sn'de bir yenilenir. Risk kapısı kapalıysa "yalnız bilgi sinyali" denir. Kripto için sanal AL/SAT butonu vardır. Listede olmayan semboller için net uyarı verilir.

## v0.9.6 — 95+ ücretsiz gösterge
`app/analysis/indicators_more.py`: TradingView gösterge listesindeki yaygın klasiklerin uygulamanın **kendi hesabıyla** eklenmesi (41 → 95+). Hepsi ücretsiz/sınırsız, tüm piyasalarda `#/ind` ve `GET /ind` içinde AL/SAT/NÖTR sinyaliyle gelir.
- MA: DEMA, TEMA, WMA, SMMA, LSMA, Medyan, Kaufman AMA, McGinley, ALMA, Zarf, MA şeridi, MA çaprazı
- Trend: ADX/DMI, Vortex, Choppiness, Lineer regresyon kanalı, Trend gücü, Sıra korelasyonu, Chandelier Exit, Chande Kroll Stop, Volatility Stop, Boğa/Ayı gücü, Pivot tepe/dip
- Osilatör: PPO, TSI, SMI Ergodic, Fisher, Connors RSI, RVI Vigor, KST, Coppock, BOP, DPO, PMO, Relative Volatility, Performans
- Volatilite: Bollinger %b ve BandWidth, Keltner konumu, ATR %, ADR, Ulcer, Mass Index, yıllık tarihsel oynaklık
- Hacim: Net hacim, PVT, NVI/PVI, Chaikin osilatörü, Klinger, PVO, Ease of Movement, Elder Force, tahmini CVD, VWAP, VWMA
Hesaplanamayanlar (veri/hesap dışı): Open interest, Moon phases, Seasonality, Price target, Gaps, Trading sessions, Multi-time period charts, Technical ratings (zaten özet olarak var). TradingView'ın kendi grafik gösterge listesi/limitleri TradingView'a aittir, değiştirilemez.

## v0.10 — Gerçek yapay zekâ analisti (LLM)
`#/ai` (İstihbarat → AI Analist): Claude (Anthropic API) motor skorlarını, göstergeleri, risk kapısını ve haber başlıklarını okuyup **Türkçe yapılandırılmış yorum** üretir (karar, güven, gerekçe, riskler, 3 senaryo, fikir iptal seviyesi, motorla uyum/çelişki) ve sohbetle soru yanıtlar. TradingView sinyal panelinde de "AI analist yorumu" düğmesi var.
- Kurulum: `.env` → `ANTHROPIC_API_KEY=...` (console.anthropic.com), isteğe bağlı `AI_MODEL`, `AI_DAILY_CALLS=60`, `AI_HOURLY_PER_USER=20`. Anahtar yoksa AI kapalıdır, diğer her şey çalışır. Anahtar zip'e konmaz, loglanmaz. API çağrısı ücretlidir (kendi hesabınızdan).
- Güvenlik: AI **yalnız danışmandır** (emir açmaz, risk kapısı/kill-switch'i aşamaz); haber başlıkları "güvenilmeyen veri" olarak verilir (prompt injection'a karşı); veri dışı sayı/haber uydurması yasaklanır; çıktı doğrulanır (karar AL/SAT/BEKLE'ye, güven 0-100'e sıkıştırılır); günlük/saatlik sınır; 2 dk önbellek.
- API: `GET /ai/status`, `GET /ai/analyze?market=&symbol=`, `POST /ai/ask`.

## v0.10.1 — Canlı AI sohbet (her sayfada 💬)
Sağ altta 💬 düğmesi: AI asistanla Türkçe canlı konuşma. Asistan **araç kullanır** (Anthropic tool-use): `get_analysis`, `scan_market` (7 piyasa), `verify_signal`, `get_account`, `get_news`, `list_instruments` ve `propose_trade`. Fiyat/sinyal/haber uydurmaz; "neden sinyal yok" sorusuna motorun engellerini açıklar.
- **İşlem güvenliği:** AI işlem AÇMAZ. `propose_trade` yalnız öneri kartı üretir; kullanıcı "Onayla (sanal)" derse `POST /ai/trade/confirm` sanal işlemi açar (öneri tek kullanımlık, 10 dk geçerli, yalnız öneriyi isteyen kullanıcı onaylayabilir; kill-switch ve tutar sınırları geçerli). SAT = açık sanal pozisyonu kapatır. Risk kapısı kapalı / sinyal REJECTED / veri SİMÜLASYON ise AI işlem önermemekle yükümlüdür (sistem istemi).
- API: `POST /ai/chat {message, history}`, `POST /ai/trade/confirm {id}`. Aynı günlük/saatlik sınırlar geçerlidir (bir mesaj = bir çağrı sayılır, içindeki araç adımları dahil).

## v0.11 — Canlıya Hazırlık Karnesi, AI bağlantı testi, sade menü
- `#/ready` (Ana → Canlıya Hazırlık Karnesi), `GET /readiness`: gerçek paraya geçmeden önce 10 ölçülebilir kapı (gerçek veri, ≥30 gün ileriye dönük kayıt, ≥100 kapanan işlem, maliyet sonrası beklenen değer>0, kâr faktörü ≥1.3, azami düşüş ≤%15, ≤8 üst üste zarar, sinyal isabet takibi, out-of-sample strateji testi, kill-switch). Simülasyon verisi veya az işlemle ASLA "hazır" denmez. Gerçek emir göndermez; yol haritası: testnet → mikro tutar → sıkı risk → yalnız-işlem API yetkisi.
- `GET /ai/ping` + AI Analist sayfasında "Bağlantıyı test et": anahtar/model sorununu net hata mesajıyla gösterir. Sohbet penceresi AI kapalıyken nedenini ve kurulumu söyler.
- Menü sadeleşti: İstihbarat/Varlıklar/Ayarlar/Piyasa grupları varsayılan kapalı (tıklayınca açılır).

## v0.12 — Küresel veri, canlı grafikler, yuvarlak radar
- **Makro rejim hatası düzeltildi:** Yahoo düşünce makro göstergeler için anahtarsız **Stooq** yedeği (`^spx, ^vix, dx.f, 10usy.b, gc.f, cl.f, ^xu100, usdtry`). Eksik göstergeler ana sayfada adıyla listelenir; eksik varsa 60 sn sonra yeniden denenir.
- **İndikatörler:** `/ind/chart` + SVG canlı grafikler (mum, EMA20/50/200, Bollinger, hacim, RSI, MACD, Stokastik, ADX/DMI); 20 sn'de bir yenilenir.
- **Sinyaller:** `/global/signals` — makro (VIX, DXY, ABD 10Y, altın, petrol, S&P), kripto korku/açgözlülük ve haber başlıklarından kural tabanlı küresel yön sinyalleri; varlık sinyalleri "küresel rüzgâr" uyumuyla etiketlenir.
- **Piyasalar:** küresel gösterge şeridi + her satırda karar, güven, rejim, risk.
- **Ana sayfa:** yuvarlak tarayıcı radar (merkeze yakın = önemli), sağdan kayan canlı haber/sinyal akışı, boş "uyarı yok" yerine küresel uyarılar.
- **Canlıya Hazırlık Karnesi:** kapı başına ilerleme çubuğu ve "nasıl geçilir" ipucu, sanal öz sermaye eğrisi, piyasa kırılımı, sistem sağlığı, süre tahmini, walk-forward özeti.
- Sınırlar: küresel sinyaller kural tabanlıdır, tavsiye değildir; gerçek emir gönderilmez.

- **Eulerpool (isteğe bağlı):** `GET /eulerpool/profile?isin=US0378331005` — anahtar yalnız `.env` içindeki `EULERPOOL_API_KEY`; yanıt sağlayıcının şemasıyla iletilir, 6 saat önbellek.

- **Sadeleştirme (v0.12.1):** Ana sayfa 3 sekmeye bölündü (Radar & Robotlar / Fiyatlar & İşlemler / Piyasa özeti); seçilen sekme hatırlanır. Radardaki 3D dağınık kartlar düz ızgaraya çevrildi.

## v0.13 — Replay
- `#/replay` + `GET /replay/run`: 16 stratejinin geçmiş AL sinyallerini mum mum oynatır (giriş sonraki mum açılışı, stop 1.5 ATR, hedef 3 ATR, maks. 60 mum, maliyet dahil, aynı mumda stop+hedef = STOP). R cinsinden isabet, beklenen değer, kâr faktörü, düşüş, zarar serisi, kümülatif eğri. Az işlem/negatif beklenen değer için uyarı verir. Geçmiş simülasyondur, gelecek garantisi değildir.

## v0.14 — Tarayıcı
- `#/screener` + `GET /screener`: tüm kayıtlı piyasalar (şu an 112 enstrüman) günlük mumlarla taranır; filtreler: kırılım (20g zirve + hacim), hacim patlaması (≥2×), aşırı satım (RSI ≤30), güçlü trend (EMA50>EMA200, ADX≥25), gap (≥
## v0.14 — Tarayıcı
- `#/screener` + `GET /screener`: tüm kayıtlı piyasalar (şu an 112 enstrüman) günlük mumlarla taranır. Filtreler: kırılım (20g zirve + hacim), hacim patlaması (≥2x), aşırı satım (RSI ≤30), güçlü trend (EMA50>EMA200, ADX≥25), gap (≥%2), yüksek volatilite (ATR yüzdesi), 52 hafta zirvesine yakın. Taranamayan semboller listelenir; 5 dk önbellek. Evreni büyütmek için `app/markets/registry.py` içine enstrüman ekleyin.

## v0.15 — Terminal Masası, Gün İçi Zamanlama, Geniş Tarayıcı
- **Terminal Masası** (`#/desk`): koyu/amber terminal düzeni. Kayan fiyat bandı, izleme tablosu (son, %, net AL/SAT + güven), seçili enstrüman için büyük BUY/SELL bandı (güven göstergesi, giriş/stop/hedef, R:R), gün içi grafik (VWAP, açılış aralığı), canlı işlem akışı, sinyal alarmları (yeni AL/SAT'ta ekran bildirimi + isteğe bağlı ses + tarayıcı bildirimi), piyasa haritası, haberler, kripto fonlama (Binance vadeli, anahtarsız).
- **Gün İçi Zamanlama** (`#/intraday`, `GET /intraday`): seans penceresi, açılış aralığı (ilk 30 dk) kırılımı, VWAP ±1σ; "UYGUN / BEKLE / KAPALI" zamanlama kararı. Tek başına sinyal değildir.
- **Geniş Tarayıcı**: evren 112 → 300+ enstrüman. `backend/universe/us_equities.txt`, `bist.txt`, `crypto.txt` ve kendi sembolleriniz için `extra.txt` (biçim dosyada). Tarama arka planda yürür, ilerleme gösterilir.

## v0.16 — Saniyelik terminal, Ajan Masası, hata düzeltmeleri
- **Yahoo 404 düzeltildi:** tek bir sembolün 404'ü artık tüm Yahoo'yu 90 sn kapatmıyor (yalnız 429/403/5xx/ağ hatası kapatır). Hata mesajı hangi sembolde olduğunu söyler.
- **Replay:** piyasa değiştirince boş sembol gitmiyordu → ilk enstrüman otomatik seçilir.
- **Terminal Masası (saniyelik analiz):** `desk_engine.py` tüm evreni (313 enstrüman) her saniye canlı fiyatla yeniden analiz eder (EMA9/21/50, RSI, ATR; histerezisli AL/SAT/BEKLE, güven, stop/hedef). Günlük mum tabanı 5 dk'da bir yenilenir; fiyat 1 sn'de bir işlenir. `GET /v1/terminal/desk/board?market=&action=` ; AL/SAT değişince alarm (yalnız canlı fiyatlı ve güven ≥ %55).
- **Ajan Masası (`#/agents`):** SPOTTER (Aroon: yön → güç → filtre) · PRIOR (aynı durumda geçmiş kazanma oranı) · EDGE (maliyetli beklenen R) · KELLY (çeyrek Kelly, en çok %2 risk) · CLOSER (stop/hedef/zaman stopu) · TAKER (5/5 uyuşursa sanal hesapta uygulanabilir der). `GET /v1/terminal/agents/desk?market=&symbol=&tf=`. Gerçek emir göndermez; örnek sayısı < 30 ise uyarır.
- Not: Videodaki "6 ayda 268 bin dolar" iddiası bu uygulamada doğrulanmış bir sonuç DEĞİLDİR; geçmiş sonuçlar geleceği garanti etmez.

## v0.17 — Yön Olasılığı (`#/updown`)
"Yukarı mı aşağı mı?" ekranı: Aroon durumu × son 3 mum yönünden, seçilen vadede (1/3/6/12 mum) kapanışın yükselme olasılığı. Tahmin **walk-forward** ölçülür (her mumda yalnız o anda sonucu bilinen geçmiş kullanılır): isabet, Brier skoru, tahmin grupları ile gerçekleşen oran. Avantaj istatistiksel olarak kanıtlanmadıkça karar **KANITLANMADI** olur ve risk önerilmez. İsteğe bağlı "piyasa fiyatı" (ör. tahmin piyasasındaki YUKARI fiyatı) girilirse avantaj (puan) ve çeyrek-Kelly riski hesaplanır. `GET /v1/terminal/updown?market=&symbol=&tf=&h=&price=`. Hiçbir tahmin piyasasına bağlı değildir; gerçek emir göndermez.

## v0.18 · Canlı Ajan Masası + İçerik Stüdyosu (+ v0.4/v0.5 birleştirildi)
- **Ajan Masası canlı**: ortada insan yüzlü çekirdek (göz kırpma, fareyi/konuşan ajanı izleyen gözler, ruh haline göre kaş/ağız, konuşurken dudak), gökkuşağı yörüngeler, harfli 6 ajan düğümü, konuşma balonu, isteğe bağlı sesli anlatım.
- **Ajan hesabı (SANAL)**: `services/agent_trader.py` izleme listesini ~1,5 sn arayla tarar, 5/5 uyuşmada sanal işlem açar; stop/hedef/zaman stopu/Aroon dönüşüyle kapatır. 10.000 $ sanal başlangıç, tek işlem ≤ %2 risk, toplam açık risk ≤ %6, komisyon+kayma dahil. `GET /agents/account`, `POST /agents/account/reset`. Avantaj kanıtlanmadan boyut verilmediği için uzun süre işlem açılmayabilir; bu normaldir. 100 işlemden önce sonuçlar kanıt değildir.
- **İçerik Stüdyosu** (`#/studio`): HOOK/SCRIPT/CAPTION/COMPLIANCE ajanları günün gerçek sanal sonuçlarından (veya "nasıl çalışır" serisinden) YouTube Shorts/TikTok senaryosu, başlık, açıklama, etiket üretir; garanti/kesin kazanç ifadelerini engeller; her metne sanal hesap uyarısı ekler. Dikey "kayıt modu" iPhone ekran kaydı içindir. `GET /content/plan`.
- Sizin zip'teki **Ajan Ordusu (v0.4)** ve **Operasyon Planı (v0.5)** korunarak birleştirildi.

### Otomatik video kaydı (bilgisayarda)
`tools/video_cek.py` (Windows için `tools/VIDEO-CEK.bat`): uygulama çalışırken İçerik Stüdyosu senaryosunu dikey 1080x1920 MP4 olarak kaydeder, edge-tts ile Türkçe seslendirir, ffmpeg ile birleştirir.
Kurulum: `pip install playwright edge-tts`, `playwright install chromium`, ffmpeg PATH'te. Kullanım: `python tools/video_cek.py --user KULLANICI --password PAROLA --kind day` veya `--kind series --ep 2`.
Test durumu: kayıt, ölçekleme ve ses birleştirme (sentetik ses ile) çalıştı; edge-tts ile gerçek Türkçe ses bu ortamda internet olmadığı için denenmedi. Uyum ajanı yasaklı ifade bulursa kayıt yapılmaz. Video sanal hesap sonuçlarını gösterir; kazanç vaadi verilmemelidir.

## v0.19 · Yayın Ekibi (ekran kaydı olmadan otomatik Shorts/TikTok videosu)
- **Ham madde "an"lardır**: ajan hesabında işlem açılışı, işlem kapanışı (kâr da zarar da) ve 4/5 "neredeyse anlaştı" durumları `studio_crew` tarafından kaydedilir. Bilgisayarda oynarken ekran kaydı alınmaz.
- **Ekip** (`services/studio_crew.py`): KURUCU BAŞ (tema + son onay), AVCI, SENARİST, HOOK USTASI, SES, KURGU, KAPAK, SEO, UYUM, TAKVİM, YORUM. Videoda altı işlem ajanı (SPOTTER…TAKER) gerçek çıktılarını birbirine konuşur; ekibin toplantısı uygulamada gösterilir.
- **Video** (`services/video_render.py`): Pillow + ffmpeg ile sunucuda dikey 1080x1920 MP4 (grafik, giriş/stop/hedef çizgileri, konuşma balonları, sonuç kartı) + kapak PNG + başlık/açıklama/etiket/bölümler/sabit yorum. Seslendirme için `pip install edge-tts` (internet gerekir); yoksa sessiz çıkar.
- **Otomatik**: günde en çok 6 video (`STUDIO_MAX_PER_DAY`), 3+ video olunca günün birleşik videosu; `STUDIO_AUTO=0` ile kapatılır. Uygulamada İçerik Stüdyosu → Yayın Ekibi.
- UYUM ajanı garanti/kesin kazanç ifadesi bulursa video yayınlanmaz; zarar anları da üretilir. YouTube'a yükleme otomatik DEĞİLDİR: indirip yükleyin.
- Gereken: Pillow, ffmpeg (Docker imajına eklendi), Türkçe karakterli yazı tipi (Windows'ta Arial otomatik; başka için `STUDIO_FONT`). Videolar `static/clips/` altında rastgele adla durur (adresi bilen herkes açabilir; hassas içerik koymayın).

## v0.20 · Yayın Odası 7/24 (12 YouTube + 12 TikTok ajanı canlı)
- `#/newsroom` (**Yayın Odası 7/24**): `services/newsroom.py`. youtube_manager, trend_researcher, idea_generator, script_writer, video_creator, voiceover_agent, thumbnail_creator, seo_optimizer, publisher, comment_manager, analytics_agent, growth_agent ve tiktok_manager, trend_agent, viral_idea_agent, script_agent, video_agent, audio_agent, visual_effects_agent, hashtag_agent, publishing_agent, comment_agent, analytics_agent, monetization_agent canlı çalışır.
- Her tur: konu seçimi (Terminal Masası'ndan; YouTube sinyal gücüne, TikTok hareket büyüklüğüne bakar, anlaşamazlarsa yönetici karar verir) → fikir tartışması (UYUM vetosu: R2 yasaklı ifadeler gerçekten denetlenir) → altı işlem ajanının gerçek analizi → video üretimi (sunucuda, ekran kaydı yok) → ses/kapak/efekt → SEO/etiket → onay → paketleme → rapor. Tur arası 20 sn, 7/24 döner.
- Kurallar R1-R10 ekranda; ajan kartına dokununca o ajanın kuralları açılır. Kayıt defteri kalıcıdır (`/newsroom/journal`), ekrandan JSON/CSV indirilir.
- **Dürüstlük**: ajanlar kural tabanlıdır (LLM değil), sohbet şablonlarla yürür (fikir şablonlarından biri vaat içerir ve UYUM tarafından reddedilir; bu bilerek konmuş bir denetim gösterisidir). Rakamlar ve kontroller gerçektir. Kanal analitiği/yorum erişimi yoktur, otomatik yükleme yoktur. Sanal hesap, yatırım tavsiyesi değildir.
- **ffmpeg artık ayrıca kurulmaz**: `imageio-ffmpeg` paketi getirir (BASLAT-WINDOWS.bat paketleri yeniden kurar). Sesli anlatım için `edge-tts` (internet).
- Ortam: `NEWSROOM=0` kapatır; `NEWSROOM_TICK`/`NEWSROOM_GAP` hız; `NEWSROOM_DEMO=1` yalnız deneme (simülasyon verisiyle konu seçer). Test durumu: sunucuda simülasyon verisiyle 17 tur, 16 video üretildi; gerçek canlı veri ve edge-tts sesi bu ortamda denenemedi.

## v0.21 · İnsan sunucu, hologram grafik, Türk isimli ajanlar
- Yüklenen v0.5 (Canlı Kat, 200 kişilik kadro, trend videoları) ana sürümle birleştirildi.
- Videoda canlı sunucu: kurgusal Türk karakterler (Elif, Emre, Zeynep, Mert); göz kırpar, kafa sallanır, ağız SESİN şiddetine göre açılır (dudak senkronu). Selamlama ve veda cümlesi vardır.
- Hologram grafik: parlayan çizgi, derinlik gölgesi, akan parçacıklar, tarama ışını, nabız atan son fiyat, 15 kare/sn.
- Girişte ve altta "sanal hesap" yazmaz; altta kısa "Yatırım tavsiyesi değildir." Tam uyarı açıklamada kalır. İşlem SONUCU videolarında "sanal hesap" belirtilir (dürüstlük).
- 24 Yayın Odası ajanının ve 6 işlem ajanının Türk adı, unvanı ve sesi var (`personas.py`). Edge-tts'te Türkçe yalnızca kadın Emel ve erkek Ahmet sesi vardır; kişiler hız/ton farkıyla ayrılır.
- Konu seçimi haber başlıklarında geçen sembollere küçük puan ekler.
- Sınır: ses kalitesi edge-tts + internet ister (burada test edilemedi, sessiz video denendi). Ajanlar kural tabanlıdır.

## v0.22 · Ajan faresi
- Yayın Odası, Ajan Ordusu, İçerik Stüdyosu, Canlı Kat, Ajan Masası sayfalarında ajanların imleçleri (isim etiketli) ekranda gezer, kartlara/çiplere tıklar, balonda ne yaptığını yazar (balon metni gerçek canlı mesajlardan gelir).
- Yalnız güvenli öğelere tıklar (kart aç/kapat, çip); silme, sıfırlama, video üretme düğmelerine dokunmaz. Sağ altta açma/kapama düğmesi var. Gerçek emir yok; işlemler yalnız sanal hesapta.

## v0.23 · Her sekmede ajan faresi + Son Tanık Stüdyo sekmesi
- Ajan faresi artık giriş sonrası HER sekmede açık: 8 imleç, sekmeye göre farklı ajan kadrosu, sanal işlem olunca imleç ilgili alana gidip balonda "💹 … (sanal)" yazar. Ajan Ordusu reaktöründe ajanlardan merkeze akan noktalar ve nabız halkaları eklendi.
- Yeni sekme **🎬 Son Tanık Stüdyo**: gönderdiğin `sts/` paketi bu klasöre eklendi (dokunulmadı, yalnız port 8000 → 8001). Ayrı çalışır: `sts/Baslat.bat` (Mac/Linux `./Baslat.sh`). Çalışıyorsa sekmeye gömülür, kapalıysa nasıl başlatılacağını yazar.
- Dikkat: Son Tanık kendi Anthropic API anahtarınla ücretli Claude çağrıları yapar, otopilotu varsayılan 120 dakikada bir çalışır (`sts/.env` içinde AUTOPILOT_MINUTES=0 ile kapat). Paketin kendi README'sine göre test edilmemiştir; burada da çalıştırılmadı (fastapi/anthropic kurulu değil). Anahtarı yalnız onun kendi ekranına gir.

## v0.23b · Son Tanık artık ana uygulamayla birlikte açılır
`app/services/sts_launcher.py`: ana uygulama açılınca `sts/` 8001 portunda kendiliğinden başlar (kapatmak: STS=0). Paketler `requirements-local.txt`'e eklendi; BASLAT dosyaları bir kez yeniden kurar. Anahtar girilmeden ücretli çağrı yapmaz.

## v0.24 · Telegram: bildirimler + videolar
- `.env` dosyasına (kendi bilgisayarında) `TELEGRAM_BOT_TOKEN=` ve `TELEGRAM_CHAT_ID=` yaz. Bildirimler zaten Telegram'a gider; artık hazır olan videolar da `sendVideo` ile gönderilir (50 MB sınırı, `TELEGRAM_VIDEOS=0` ile kapanır).
- Sohbet numarasını bulmak için: bota Telegram'da `/start` yaz, sonra `http://localhost:8000/v1/terminal/notify/telegram-id` adresini aç.
- Token'ı asla sohbete veya paylaşılan dosyaya yapıştırma; yalnız `.env` içinde dursun.

- v0.24b: Telegram video sınırı 50 MB (`TELEGRAM_MAX_MB`); daha büyük video ffmpeg ile otomatik küçültülüp gönderilir. Günlük/trend birleştirme videoları da artık Telegram'a gider.

## v0.25 · Ajan faresi kaldırıldı, Telegram video gönderimi varsayılan kapalı
Ajan faresi (mouse.js) tamamen silindi (giriş yapmadan 401 hatası üretiyordu). Telegram videoları artık yalnız `.env` içinde `TELEGRAM_VIDEOS=1` yazılırsa gönderilir; bildirimler `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` girilmedikçe kapalıdır.

## v0.26 · Daha hızlı ve hevesli anlatım, solda büyük sunucu, hologram arka plan
- Ses tempo +%12..22 (eskiden +%0..10); piyasa yükselişteyse daha hevesli/tiz, sert düşüşte daha ciddi ama akıcı. Satırlar arası boşluk kısaldı. Selamlama piyasa durumuna göre değişir.
- Sunucu videonun SOLUNDA, büyük (kafa eğimi, göz kırpma, ağız sese göre, el hareketi, yanak/kirpik/dudak detayı). Çizgi film tarzı; gerçek insan fotoğrafı DEĞİL.
- Arka plan: dönen tel kafes hologram küre, eğik halkalar, tarama çizgisi, yükselen ışık parçacıkları.

## v0.27 · Sadeleştirme + sohbet görünümlü Canlı Borsa Katı + ajan AL/SAT seçenekleri
- Kaldırıldı: ajan faresi (mouse.js) ve Son Tanık film stüdyosu (sts/, sekme, otomatik başlatıcı, ek paketler).
- Canlı Borsa Katı sohbet görünümüne geçti: baş harfli avatar, konuşma balonu, katman rengi; yüzdeler yeşil/kırmızı, fiyatlar mavi, AL/SAT renkli; KARAR mesajı çerçeveli. Veri kaynağı aynı canlı akıştır (/floor/state).
- Gün İçi Zamanlama sayfasında yeni tablo "Ajanların seçenekleri": her ajan 15m/1h/4h/1d için AL / SAT / BEKLE oyunu ayrı ayrı verir, altta ortak karar (`/agents/options`). Oylar kural tabanlıdır; sanal hesap, yatırım tavsiyesi değildir.
