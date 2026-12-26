# v0.5 · Canlı Borsa Katı + hareketsiz ajan düzeltmesi

## Neden hareketsizdi?
1. Yayın Odası konuyu yalnız "canlı + gerçek" fiyattan seçiyordu. Seans kapalı / Binance-Yahoo erişilemez / SIMULATED modunda
   hiç konu bulamayıp her turda "veri bekliyorum" diyordu. Artık kademeli: canlı → gerçek SON KAPANIŞ → SİMÜLASYON, her cümlede etiketli.
   Kapatmak için: NEWSROOM_FALLBACK=0, NEWSROOM_SIM=0.
2. Tur arası bekleme 20 sn → 8 sn (NEWSROOM_GAP).
3. Render ÜCRETSİZ planda servis uykuya dalar; arka plan thread'leri durur (DEPLOY-RENDER.md). 7/24 için ücretli plan ya da sürekli açık makine gerekir.

## Yeni: Canlı Borsa Katı  (#/floor, /v1/terminal/floor/state)
Olay güdümlü: sinyal değişimi → tam tartışma (veri, uzman, boğa, ayı, risk, karar); ani hareket → kısa tepki; 10 sn sessizlik → nöbet; ~3 dk → özet.
Döngü 0,25 sn. Arayüzde "tepki ms" (fiyat hesaplandı → mesaj üretildi) ölçülür. Fiyat kaynağı saniyeliktir; "milisaniye" yalnız tepki gecikmesidir.
Ses: tarayıcı konuşma sentezi (Türkçe), her ajana sabit perde/hız. Yayın Odası sayfasında da "Sesi aç" düğmesi var.
Ayarlar: FLOOR=0 kapatır, FLOOR_TICK, FLOOR_PULSE_SEC, FLOOR_WRAP_SEC.

## Videolar: trend başına ayrı + hepsi birleşik
- Her klip artık piyasa (trend) bilgisini taşır.
- Bir trendin ≥2 yeni klibi birikince "Kripto trendi: N an" gibi o trende ait birleşik video üretilir (en çok saatte 1).
- ≥3 klip ve ≥2 farklı trend olunca "Bugünün tüm trendleri" tek videosu (en çok 6 saatte 1).
- İçerik Stüdyosu'nda elle: "Trend başına birleştir" ve "Tüm trendler tek video".

Dürüstlük: ajanlar kural tabanlıdır (LLM değil), cümleler şablon, rakamlar gerçek terminal verisidir. Gerçek emir yok, yatırım tavsiyesi değildir.

## v0.5.1
- Ajan Ordusu sayfasına canlı akış paneli (1 sn) ve ses düğmesi eklendi; kararlar 30 sn yerine 10 sn'de yenilenir.
- Örnek videolara ufuk seçici: Kısa vade (son 24 saat), Uzun vade (günlük mum, EMA50/EMA200), Günlük özet; her birinde ipucu satırı ve "tavsiye değil" kapanışı.
