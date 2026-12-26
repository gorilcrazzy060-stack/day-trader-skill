# v0.14 · Ekonomik takvime göre anlık videolar (Yayın Odası)

## Ne değişti
- **Yayın Odası'nda 📅 Ekonomik takvim paneli:** yaklaşan ve yeni açıklanan olaylar; beklenti, önceki, gerçekleşen, «beklentinin üstünde/altında gelirse» okuması ve her satırda **🎬 Video** düğmesi.
- **Ajanlar takvime göre çalışır (iki turdan biri):** açıklamadan 8 saat önce *beklenti videosu*, açıklandıktan sonra (4 saat içinde) *sonuç videosu* (sürpriz yüzdesi + fiyat tepkisi). Tur akışı: takvimi tara → fikir → senaryo → video → ses/kapak → paket → uyum onayı.
- Video: sunucu sesi/avatar + ilgili parite/endeks grafiği (USD→EURUSD, GBP→GBPUSD, JPY→USDJPY, TRY→USDTRY...) + beklenti/önceki/gerçek kartları. Kapak ve paket (başlık, açıklama, etiket) otomatik.
- API: `GET /newsroom/calendar`, `POST /newsroom/calendar/video {id, mode?}`.
- Ayarlar: `ECON_CAL=0` kapatır, `ECON_PRE_H` (8), `ECON_POST_H` (4), `ECON_MAX_PER_DAY` (8), `ECON_TTL` (600 sn). `ECON_DEMO=1` yalnız deneme: örnek olaylar, videoda «Örnek veri».

## Dürüst sınırlar
- Takvim alınamazsa (internet yok) video üretilmez, ajanlar normal tura döner; veri uydurulmaz.
- Okuma **kural tabanlıdır**: «yüksek enflasyon → dolar güçlenebilir» gibi genel kabul gören senaryolardır; tahmin ve vaat değildir. Gerçek fiyat her zaman bu kurala uymaz.
- Beklenti/önceki/gerçek değerler ForexFactory'den gelir ve düzeltilebilir; yayından önce kendiniz de kontrol edin.
- Ses için edge-tts + internet gerekir (yoksa video sessiz). Otomatik YouTube/TikTok yükleme yok. Sanal hesap, yatırım tavsiyesi değildir.

## v0.14.1 · Takvim tanısı
- Takvim kaynağı tarayıcı başlıklarıyla, ikinci adresle (cdn) ve yeniden denemeyle çekilir; başarılı kayıt diske yazılır (`econ_calendar_cache.json`), kaynak 429/engel verirse son kayıt kullanılır.
- Yayın Odası'ndaki takvim panelinin üstünde **Takvim durumu** satırı: olay sayısı, son çekim saati, hata (varsa), sıradaki olay ve otomatik videonun ne zaman başlayacağı.
