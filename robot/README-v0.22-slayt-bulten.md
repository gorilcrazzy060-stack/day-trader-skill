# v0.22 — Slayt/PDF tarzı Günlük Bülten
- Bülten artık Office sunum görünümünde (16:9): kapak, genel görünüm, takvim tabloları, beklenti okuması, kısa/uzun vade, piyasa senaryosu, **Bülten Ajanları** ve **Çalışan Sistem Durumu** slaytları.
- Uygulamada: Günlük Bülten sayfası → "📄 PDF indir" / "🖥 Slayt görünümü".
- Her gün `backend/bulletins/` içine .md .html .json + `-slayt.html` + `.pdf` yazılır (PDF için Playwright/Chromium kuruluysa; yoksa slayt sayfasından Yazdır → PDF).
- Ajanlar kural tabanlıdır; senaryo üretir, emir vermez. Sanal hesap, yatırım tavsiyesi değildir.
- v0.22.1: 7/24 canlı bülten. "Canlı Bülten Ajanı" takvimi her 30 sn (BULLETIN_EVERY) kontrol eder, takvimi 5 dk'da (BULLETIN_REFRESH) zorla yeniler; veri açıklanınca bülten + PDF/slayt dosyaları yeniden yazılır ve ajan haber verir. Piyasaya göre AL/SAT planı (koşullu senaryo, açıklanmışsa şimdiki net) sayfada, slaytta ve .md'de.
- v0.22.2: tarama düzeltmeleri — test_personas selamlama testi güncellendi (ruh hâline göre "Selam/Merhaba"); sayfa değiştirirken eski isteğin DOM hatası sessizleştirildi.
