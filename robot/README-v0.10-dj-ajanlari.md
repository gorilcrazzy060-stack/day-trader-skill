# v0.10 · DJ Ajanları (birleştirilmiş sürüm)

Bu sürüme DJ Stüdyosu ve DJ yayın ekibi eklendi.

## Eklenenler
- **DJ Stüdyosu (80 ajan):** `backend/app/services/dj_studio.py` — 13 tür, 6 ruh hali, tohumla tekrarlanabilir parça ve set planı. Sayfa: `#/dj` (menü: Robotlar › DJ Stüdyosu).
- **DJ yayın ekibi (8 ajan):** `backend/app/services/dj_produce.py` — Short penceresi, YouTube başlık/açıklama, bölüm damgaları, etiketler, telif ve kalite kontrol kararları.
- **Toplu üretim aracı:** `backend/tools/dj_produce.py` — her tür için özgün WAV + YouTube (16:9) + Short (9:16) + yayın paketi.
- **API:** `GET /v1/terminal/agents/dj/roster`, `POST /v1/terminal/agents/dj/make`, `POST /v1/terminal/agents/dj/set`, `GET /v1/terminal/agents/dj/publish/roster`, `POST /v1/terminal/agents/dj/publish`.
- **Arayüz:** `app/static/dj.js`, `dj.css` (index.html'e bağlandı, sw.js v48).
- **Testler:** `tests/test_dj_studio.py`, `tests/test_dj_produce.py` (104 test).

## Kapsam ve sınırlar
- Ses kural tabanlı sentezdir; hazır örnek (sample) ya da telifli ses kullanılmaz.
- Yayın ekibi, uygulamanın Yayın Stüdyosu'ndaki (200 kişilik) kadroya **dahil değildir**; DJ sayfasında ayrı çalışır.
- Video dosyası üretimi için `tools/dj_produce.py` kullanılır; sunucu tarafı video render'ı bu sürümde bağlı değildir.

## Test sonucu
- Birleşik paket: 236 geçti, 2 başarısız, 9 hata, 1 atlandı.
- Bu başarısızlıkların hepsi birleştirme öncesi uygulamada da vardı (dış veri kaynaklarına erişim engeli ve eski test beklentileri); DJ kodundan kaynaklanmıyor.
