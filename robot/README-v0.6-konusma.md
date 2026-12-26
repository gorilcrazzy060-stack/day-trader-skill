# v0.6 · 100 ajan birbiriyle konuşur, konuşma sayfanın üstünde

Ajan Ordusu (#/swarm) ve Canlı Borsa Katı (#/floor):

- Konuşan kadro artık listedeki 100 ajanın TAMAMI; isim ve #numara listeyle birebir aynı (floor.py `_roster`, swarm.js `SW_AG`).
- Sinyal değişince tartışma zinciri: Veri Toplayıcı → Veri Denetçisi → Haber Analisti → 3 uzman (sırayla döner, zamanla 7'si de konuşur) → Füzyoncu → Boğa-Ayı → Risk → Pozisyon Boyutlandırıcı → Düşüş Koruyucusu → Bağımsız Denetçi → Karar.
  Her satırda "→ kime" cevap verdiği ajan görünür.
- Özet turunda Küresel Bağlam (Makro) en çok yükselen/düşen enstrümanı, Bağımsız Denetçi etiketlenen veri sayısını, Ayarlayıcı güven eşiğini söyler.
- Canlı konuşma paneli sayfanın EN ÜSTÜNDE sabittir (liste kaydırılırken de görünür). "Küçült" ile tek satıra iner.
- Ajan listesindeki kart, ajan konuşurken yanar (🔊) ve son sözünü gösterir.
- Ses: "Sesi aç" tercihi hatırlanır; sonraki açılışta ilk dokunuşta ses kendiliğinden açılır (tarayıcılar dokunuşsuz sesi başlatmaz).

Dürüstlük: ajanlar kural tabanlıdır (LLM değil). Cümleler şablon, içindeki rakamlar terminal masasının gerçek çıktısıdır.
Haber verisi sinyale girmediği için Haber Analisti bunu açıkça söyler. Gerçek emir yok, yatırım tavsiyesi değildir.

Değişen dosyalar: backend/app/services/floor.py, backend/app/static/{floor.js,swarm.js,swarm.css,sw.js}, backend/tests/test_floor.py

## v0.6.1 · Reaktör Masası (Ajan Ordusu sayfasının üstü)

Videodaki masa düzeni, ışıklı tema, gerçek verilerle: ajan şeridi (TAKER, SPOTTER, KELLY, EDGE, CLOSER, PRIOR) · gözlü reaktör ve çevresinde dönen 6 ajan ·
sinyal şeridi (fiyat, Aroon yukarı/aşağı, osilatör) · karar paneli · SANAL hesap (bakiye, eğri) · mum grafiği · olasılık dağılımı · 6 piyasa × 6 ajan oy ısı haritası.

İŞLEM NOKTASI: grafikte giriş / stop / hedef çizgileri ve bölgeleri; altındaki "İşlem noktası → Detaylar" kartında yön, giriş, stop, hedef (yüzde ve fiyat), risk/ödül,
zaman stopu, önerilen boyut (önerilmiyorsa nedeni), örnek boyut (%1 risk, "örnek" diye etiketli), uygulanmama nedenleri, adım adım plan, çıkış kuralları, açık sanal pozisyon.
Yön yoksa çizgi çizilmez, neden yazılır. Gerçek emir yok, yatırım tavsiyesi değildir.

Yeni: static/reactor.js, static/reactor.css. Değişen: swarm.js (eski kanvas yerine masa), index.html, sw.js (v43).
