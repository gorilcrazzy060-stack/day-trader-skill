# v0.24 — Day Trader modülü (sanal hesap)

Yeni sayfa: **#/daytrader** (menü: Ana → "Day Trader (ORB + Time Machine)", Merkez'de "Day Trader Ajanı").

Ne yapar
- Piyasayı tarar: açılış aralığı (15/30/45/60 dk) üstünde ilk kapanış = TETİK.
- Plan: giriş, stop (aralık ortası/dibi), hedef (R katı), adet (en çok kayıp ve nakde göre; kriptoda kesirli).
- Risk kontrolü: stop kaybı, günlük kayıp, işlem sayısı, ödül/risk, pozisyon yüzdesi → GEÇTİ / ENGEL.
- Time Machine: geçmiş seans mumlarından 10.000 senaryo (seed 19, tekrarlanabilir) + aynı kuralın geçmiş seanslarda sonucu.

API: GET /v1/terminal/dt/scan?market=&or_bars= · POST /v1/terminal/dt/run

Önemli
- **Emir göndermez.** Kaynak paketteki `trader-broker` karşılığı bilerek yoktur.
- Veri SİMÜLASYON ise sayfa uyarı gösterir; sonuçlar yalnızca mekanik denemedir.
- Canlı veri (Yahoo/Binance) bu ortamda denenemedi; kendi bilgisayarında DATA_MODE=auto ile dene.
- Yöntem kaynağı: github.com/Jakeschincariol/day-trader-skill (MIT). Kod bu uygulama için yeniden yazıldı.
- Yatırım tavsiyesi değildir; geçmiş sonuç gelecek için garanti vermez.

Testler: tests/test_daytrader.py (5 test). sw.js cache: gat-shell-v69.
