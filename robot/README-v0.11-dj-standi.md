# v0.11 · DJ Standı (canlı deste, otomatik geçiş, keşif, klip → MP4)

v0.10'un DJ Stüdyosu sayfasına eklendi. Sayfanın altında **🎛 DJ Standı** bölümü açılır.

## Ne yapar
- **İki deste (A / B)**: parça keşif listesinden yüklenir, **canlı** çalar (bekleme yok; v0.10'daki zamanlayıcı kullanılır). Her deste için Çal/Duraklat, Başa, Durdur, bölüm çipleri (1–8 tuşu veya çipe tıkla), 3 bantlı EQ (bas/orta/tiz) ve ses.
- **Crossfader**: cos/sin eğrisiyle A↔B.
- **Otomatik mod (🔁 / O)**: çalan parça bitmeden ~14 sn önce sıradaki parçayı (aynı tür ve ruh hali, tohum+1, aynı BPM) hazırlar, sayfada adını gösterir, son 8 sn'de crossfade ile geçer.
- **Keşif listesi**: üretilen her parça (80 ajan üretsin / set / otomatik) listeye düşer. ▶A / ▶B ile yükle, ☆ ile beğen, ✂ Kesit ile seçili uzunlukta (4/8/16 bar) kesiti klip sepetine ekle.
- **Klip sepeti (≤ 90 sn)**: sıra değiştir (↑↓), çıkar (✕). **Klibi birleştir** sepetteki kesitleri tek sese birleştirir (her kesitin başı/sonu 30 ms fade) ve sunucuda MP4'e çevirir:
  - **Short / TikTok 9:16** (1080×1920) veya **YouTube 16:9** (1920×1080)
  - Ses dalga formu + başlık kartı, libx264, AAC 128k.

## Kısayollar
| Tuş | İşlev |
|---|---|
| Boşluk | A çal / duraklat |
| Enter | B çal / duraklat |
| ← / → | Crossfader ±%5 |
| 1–8 | A'da bölüm atla |
| S | Hepsini durdur |
| O | Otomatik modu aç / kapat |

Kısayollar metin alanındayken devre dışıdır.

## Dosyalar
- Yeni: `app/services/dj_clip.py` (WAV süresi, arka plan, ffmpeg MP4) · `app/static/dj_deck.js` · `app/static/dj_deck.css` · `tests/test_dj_clip.py` (4 test)
- Değişen: `app/api/terminal_api.py` (+`POST /v1/terminal/agents/dj/clip`) · `app/static/dj.js` (`djGraph(ctx,T,live,dest)`, `G.comp`, `djDeckMount()`, `djDeckOnNew()`) · `index.html` · `sw.js` (`gat-shell-v49`)

## API
`POST /v1/terminal/agents/dj/clip` · gövde: `{wav_b64, title, color, format: "short"|"youtube"}` (mono WAV, ≤ 8 MiB ≈ 90 sn) · yanıt: `{mp4_b64, bytes, format, seconds}`. Hatalar: 400 (geçersiz biçim/süre), 413 (çok büyük), 500 (ffmpeg).

## Sınırlar (dürüst)
- Tempo eşitleme (beatmatch) yok: parçalar kendi BPM'lerinde çalar; otomatik mod bu yüzden aynı BPM'li sıradaki parçayı seçer.
- Kesit kenarlarında önceki barların reverb/delay kuyruğu tam taşınmaz (kesit kendi başında render edilir).
- Klip MP4'ü için sunucuda ffmpeg gerekir (`imageio-ffmpeg` veya PATH).
- Yüklemeden önce: parçalar bu uygulamada sentezlenmiştir; yine de YouTube/TikTok'un içerik beyanını ve telif kontrolünü kendiniz yapın.
- Otomatik yükleme (upload) yok; MP4 indirilir.

## Doğrulama
- `tests/test_dj_clip.py`, `test_dj_produce.py`, `test_dj_studio.py`: 108 geçti.
- Tarayıcı kontrolü (statik dosyalar + API taklidi): deste yükleme/çalma, Boşluk/S/1/← kısayolları, kesit sepete ekleme, klip MP4 indirme bağlantısı, otomatik aç/kapat; sayfa hatası yok.
