# v0.27: 3D Çalışma Masası

Menü: **Ajan Masaları → Çalışma Masası 3D** (`#/masa3d`)

## Ne yapar?
day-trader-skill paketindeki 11 ajan ve uygulamanın Karar Kurulu aynı ofiste, tek iş akışında çalışır:

Tarayıcı → Haberci → Bilançocu → Kongre Takipçisi → Giriş Zamanlayıcı → Karar Kurulu → Çıkış Planlayıcı → Time Machine → Bütçeci → Risk Müdürü → Emir Masası → Alarmcı

Her robotun ekranında kendi sonucu görünür. Duvar ekranı grafiği, planı ve hükmü gösterir.

## Birleştir / ayır
- **Ayrı masalar**, **Ekip adaları**, **Tek masa**: hazır düzenler.
- **Kendin birleştir**: ajanlara dokun, sonra "Masaları birleştir". Bir ajanı seçip "Bu masayı ayır" ile çıkarırsın.
- Yandaki rapor da aynı gruplara göre birleşir. Düzen tarayıcıda saklanır.

## Hükümler
| Hüküm | Anlamı |
|---|---|
| HAZIR | Bütün masalar geçti, onayın bekleniyor |
| DİKKAT | Plan geçti, en az bir ajan itiraz etti |
| BEKLE | Giriş henüz yok |
| TEKRAR | Seans kapalı, son seans gösteriliyor |
| ENGEL | Risk, veri ya da fiyat nedeniyle durduruldu |

"Sanal alışı onayla" bileti o anki fiyatla yeniden denetler, sanal pozisyonu açar, stop ve hedef alarmını kurar. Bilet tek kullanımlıktır ve 15 dakika geçerlidir.

## Sınırlar
- Gerçek emir gönderilmez. Ajanlar kural tabanlıdır, yalnız alış yönünü izler. Yatırım tavsiyesi değildir.
- `DATA_MODE=auto` gerçek veri dener, alamazsa SİMÜLASYON etiketi gösterir.
- Bilançocu yalnız ABD hisselerinde çalışır ve `.env` içinde `SEC_EMAIL` ister.
- Son saat hatırlatmadır; pozisyonu kendiliğinden kapatmaz.

## Düzeltmeler
- Ucuz kripto ve döviz fiyatlarında stop/hedef yuvarlaması
- PyPI'de bulunmayan `ccxt==4.4.84` sürümü `4.4.85` yapıldı
- Menü yedi gruba ayrıldı, iki kez görünen Yapay Zekâ Merkezi teke indi; hiçbir sayfa kaldırılmadı

## Dosyalar
`services/workdesk.py`, `skills/`, `static/masa3d.js`, `static/masa3d.css`, `static/masa_sahne.js`, `static/vendor/three.min.js`, `tests/test_workdesk.py`

## Her sayfa masaya bağlı
Menüde yalnız Çalışma Masası, Hesabım ve Ayarlar var. Diğer sayfalar masadaki bir ajana bağlıdır (`app.js` içindeki `DESKG`).
Ajana dokununca raporu ve sayfaları açılır; sayfanın üstündeki "Masaya dön" masaya geri götürür.
Yeni sayfa eklerken `DESKG`'de ilgili ajanın listesine yazmak yeterlidir.
