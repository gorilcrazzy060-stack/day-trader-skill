# v0.15 · İndikatör Ajanları

## Ne değişti
- **İndikatörler sayfasının üstünde 41 ajan:** her indikatör kendi ajanıdır (ortalamalar, osilatörler, momentum, hacim, trend, volatilite). Her kartta o indikatörün **canlı çizgisi** (ortalama/Supertrend/SAR çizgileri fiyatla birlikte), **AL / SAT / BEKLE** oyu, gerekçe cümlesi ve kaç mumdur aynı yönde olduğu görünür. Oyu değişen ajanın kartı sarı yanıp söner.
- **Üstte canlı fiyat grafiği:** son mumlar + her 2 saniyede gelen canlı fiyat noktaları (nabız atan son nokta). Kurul çubuğu: kaç AL / BEKLE / SAT.
- **Ajanlar konuşuyor:** en kararlı AL ajanı ile en kararlı SAT ajanı birbirine itiraz eder, yeni yön değiştirenler duyurur, KURUL sayıları özetler.
- API: `GET /ind/agents?market&symbol&tf`. Kod: `services/indicator_agents.py`. Test: `tests/test_indicator_agents.py`.

## Dürüst sınırlar
- Ajanlar kural tabanlıdır (LLM değil); çizgiler ve rakamlar fiyat verisinden hesaplanır. Yatırım tavsiyesi değildir.
- Saniyelik hareket için canlı fiyat gerekir (Binance/Finnhub/Twelve Data ticker'ı). Canlı fiyat yoksa ekranda "canlı fiyat yok (son mum)" yazar ve ajanlar son mumla çalışır; mum kapanışı gelince oylar değişir.
- ATR ajanı yön vermez (yalnız dalgalanma bilgisi).
