# v0.6 · Dip Avcısı (BIST) — yeni ajan + seçenekler

Menü: Ana → "Dip Avcısı (BIST)"  (#/dip)

Videodaki yöntem: borsa düşerken dipteki hisseleri 4 kriterle süz.
1. Uygun fiyat  — zirveden en az %eşik aşağıda (GERÇEK günlük mumlardan, tarayıcı altyapısıyla)
2. Çarpanlar < sektör — F/K, PD/DD, FD/FAVÖK'ün geneli (2/3) sektör ortalamasının altında (zarar eden şirketin F/K'sı ucuz sayılmaz)
3. Çeyreklik artış — satış, FAVÖK, net kârın geneli (2/3) önceki döneme göre artışta
4. Nakit > net kâr — işletme nakit akışı pozitif ve net kârdan büyük

Seçenekler (arayüzde çip): kriterleri aç/kapat · dip eşiği %10/15/20/30 · liste: Adaylar / Yalnız geçenler / Hepsi.
Sonuç her hisse için GEÇTİ / VERİ EKSİK / ELENDİ.

## Dürüstlük: bilanço verisi
Uygulamada BIST için ücretsiz bir bilanço kaynağı yoktur, bu yüzden 2-4. kriterler senin vereceğin veriyle çalışır.
- Arayüzde "Bilanço verisi" bölümüne CSV yapıştır (ya da backend/universe/bist_fundamentals.csv dosyasını düzenle).
- "Şablonu getir" videodaki 5 hisseyi (TTKOM, TRGYO, ISMEN, ISDMR, AGHOL) boş değerlerle getirir.
- Boş hücre = "veri yok". Hiçbir değer uydurulmaz; veri yoksa kriter geçti/kaldı sayılmaz.
- "prev" sütunları karşılaştırma dönemidir (önceki çeyrek ya da geçen yılın aynı çeyreği; hangisini seçersen tüm satırlarda aynısını kullan).

## Dosyalar
- backend/app/services/dip_hunter.py (yeni) · backend/tests/test_dip_hunter.py (yeni, 13 test)
- backend/app/api/terminal_api.py: GET /agents/dip (c, drop, show) · GET /agents/dip/template · POST /agents/dip/data
- backend/app/services/personas.py: "dip" ajanı (Aylin Tan · Dip Hisse Avcısı)
- backend/universe/bist.txt: TRGYO, ISDMR eklendi (videodaki hisseler taransın)
- backend/app/static: dip.js, dip.css (yeni); app.js (menü + rota), index.html, sw.js (v42)

Gerçek emir gönderilmez. Yatırım tavsiyesi değildir.

## v0.6.1 · Canlı Dip Ekibi (API anahtarı gerekmez)
Sayfa artık Canlı Borsa Katı gibi çalışır: 9 ajan gerçek günlük mumlarla (ücretsiz Yahoo verisi, tarayıcı altyapısı) dip hisseleri CANLI tartışır.
Ekip: Veri Toplayıcı · BIST 100 Analisti · Dip Dedektörü · Aşırı Satım · Hacim · Dönüş · Risk · Bilanço · Dip Hisse Avcısı (karar).
- Her hisse için oylar (olumlu/kararsız/olumsuz) → dip skoru → etiket: ADAY / İZLE / DÜŞEN BIÇAK / DİP DEĞİL.
- Etiket değişince (örn. İZLE → ADAY) tartışma öne alınır; ara sıra BIST 100 okuması ve özet gelir. Sesli okuma (tarayıcı, ek anahtar yok).
- Dip panosu: 30 hisse kartı, rozetlerin üstüne gelince ajanın gerekçesi.
- Bilanço Analisti yalnız veri girilmişse oy verir; yoksa bunu açıkça söyler. 4 kriterli süzgeç sayfanın altında açılır bölümde durur.
- Yeni: services/dip_crew.py, tests/test_dip_crew.py (9 test); GET /agents/dip/crew, POST /agents/dip/crew/pause; bootstrap'ta otomatik başlar (DIPCREW=0 kapatır).
Ajanlar kural tabanlıdır (LLM değil); rakamlar gerçek hesaptır. Yatırım tavsiyesi değildir, gerçek emir yok.

## v0.7 · Birleştirme
Dip Avcısı + Canlı Dip Ekibi, en güncel sürüm olan v0.6 Reaktör (konuşma + Reaktör Masası) üzerine taşındı; mevcut hiçbir dosya silinmedi.
Dokunulan mevcut dosyalar (yalnız küçük eklemeler): static/app.js (menü + rota), index.html (dip.css, dip.js), sw.js (v44, dip dosyaları), api/terminal_api.py (4 yeni rota),
services/personas.py (9 dip ajanı), services/bootstrap.py (ekip otomatik başlar), universe/bist.txt (TRGYO, ISDMR). Menü: Ana → "Dip Avcısı (BIST)".

## v0.7.1 · Fiyat hareketi · işlem planı · yörüngedeki ajanlar
Dip Avcısı sayfasında "Canlı konuşma / Ekip" ile "Dip panosu" arasına yeni bölüm: **📈 Fiyat hareketi · işlem planı**.
- Her dip ürününün etrafında 6 ajan (D dip · A aşırı satım · H hacim · Ö dönüş · R risk · B bilanço) halka olarak döner; yeşil = onayladı, sarı = kararsız, kırmızı = onaylamadı.
  Ajan konuşurken ilgili ürünün halkasında o ajanın noktası parlar. Bilanço verisi yoksa B noktası gri kalır (oy vermez).
- Plan (dip_crew.trade_plan): giriş = güncel fiyat · stop = 1,5 ATR altı · hedef = 3 ATR üstü (R/R 2). Durum: SANAL İŞLEME UYGUN (dip adayı + dönüş ve risk ajanı onayladı) · TEYİT BEKLE · GİRME.
  Ekip bunu canlı konuşmada da söyler ("Sanal işlem planı hazır: giriş …, stop …, hedef …") ve özet satırı onaylı ürünleri sayar.
- Ajanların onayladığı ürünlerde TradingView fiyat hareketi (mini-symbol-overview, BIST:SEMBOL) kendiliğinden açılır (en çok 8). Karttaki düğme: TradingView gelişmiş grafik + teknik analiz + uygulamanın kendi motor sinyali (/tv/signal).
  Ekip "uygun" derken motor AL demiyorsa uyarı çıkar; iki kaynağın çelişkisi gizlenmez.
- Gerçek emir yok, tavsiye değil. TradingView widget'ları tarayıcıdan doğrudan tradingview.com'a bağlanır (internet gerekir; bazı borsalarda veri gecikmelidir).
- Dosyalar: services/dip_crew.py (trade_plan, plan/tv alanları) · static/dip.js, dip.css · sw.js (v45) · tests/test_dip_crew.py (+4 test)
