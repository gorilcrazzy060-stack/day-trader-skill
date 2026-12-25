# v0.13 · İçerik Stüdyosu: ajanlar uygulamanın içinde, canlı çalışır

## Ne değişti
- **Sunucu açılınca başlar.** Önceden Yayın Ekibi yalnız Stüdyo sayfasını açınca başlıyordu. Artık sunucu ayağa kalkınca arka planda çalışır (kapatmak için `STUDIO_AUTO=0`).
- **An yoksa durmaz.** Ajan hesabında yeni an (işlem açılışı/kapanışı) yoksa AVCI piyasaları sırayla gezer (kripto, forex, hisse, endeks, emtia, vadeli) ve kısa vade / plan / uzun vade / günlük özet videolarını döndürür.
- **Canlı panel (İçerik Stüdyosu, en üst):** şu an üretilen video ve yüzde çubuğu; 11 ajanın kartı (çalışıyor / bitti / bekliyor / hata) ve son yaptığı iş; adım adım canlı akış.
- **Hazır videolar en üstte**, yakalanan anların üstünde. Her videoda «Videoda hangi görüntüler var» listesi (hangi saniyede ne çiziliyor).
- Ayarlar: `STUDIO_MAX_PER_DAY` (varsayılan 12, önce 6'ydı), `STUDIO_GAP_MIN` (otomatik videolar arası dakika, varsayılan 10).

## Dürüst sınırlar
- Video sunucuda çizilir; test ortamında 50 sn'lik bir video ~65 sn sürdü (2 çekirdek). Gerçek zamanlı değil, ama sürekli üretir.
- edge-tts kurulu değilse video sessiz çıkar (`pip install edge-tts`).
- YouTube/TikTok'a otomatik yükleme yok; indirip yüklenir.
- Kural tabanlı ajanlar; LLM yok. Sanal hesap, yatırım tavsiyesi değildir.
- **DJ canlı hattı (v0.12) hâlâ ayrı script** (`tools/dj_live.py`): ses tarayıcıda render ediliyor. Uygulama içine alınması sonraki adım.

## Test
`tests/test_studio_crew.py`: canlı akış durumu, ajan kartları, görüntü listesi ve sunucu açılışında başlama eklendi. Beş test geçti.
