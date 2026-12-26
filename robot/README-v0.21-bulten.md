# v0.21
## Çalışmayan ajanlar
- Canlı veri hiç alınamayınca (Terminal Masası 0/766) Yayın Odası, Canlı Borsa Katı ve masa ajanları "veri bekliyorum" diyerek boşta kalıyordu. Artık gerçek veri yoksa SİMÜLASYON verisiyle çalışırlar; konuşma ve videolarda "SİMÜLASYON" etiketi zorunludur. Eski davranış için `AGENT_SIM_FALLBACK=0`.
- Gerçek veri gelince (Binance/Finnhub erişimi) otomatik olarak gerçek veriye geçer.
## Günlük Ekonomi Bülteni (İstihbarat → 📰 Günlük Bülten)
- Takvimdeki bugünün olaylarına göre: gün özeti, takvim tablosu, kısa vadeli (gün içi) plan, uzun vadeli (hafta/ay) bakış, piyasa bazında senaryo, beklenti üstü/altı etkileri.
- Her gün `backend/bulletins/YYYY-MM-DD_gunluk-bulten.md/.html/.json` dosyaları otomatik yazılır (10 dakikada bir kontrol; takvim veya gerçekleşen değerler değişince güncellenir). Sayfadan yenile ve indir. Kapatmak: `BULLETIN=0`.
- Kural tabanlı senaryodur; tahmin/yatırım tavsiyesi değildir; sanal hesap.
