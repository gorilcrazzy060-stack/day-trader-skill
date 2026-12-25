# v0.12 · DJ Canlı Hat (otomatik kesit, video ve yayın)

Önceki sürümlerde parçayı, kesiti ve videoyu elle üretiyordunuz. Bu sürümde ajanlar bu işi baştan sona yapar:
besteler, render eder, en güçlü kesiti **kendileri** seçer, YouTube (16:9) ve Short (9:16) videoyu üretir,
kalite kapısından geçirir ve kuyruğa koyar. Her adım canlı bir sayfada görünür.

## Çalıştırma (backend klasöründen)

```bash
# Durdurulana kadar üretir (Ctrl+C ile durur)
python tools/dj_live.py

# 4 parça üretip biter, 2 tarayıcı paralel
python tools/dj_live.py --count 4 --workers 2
```

Çıktılar `uretim/canli/` klasörüne yazılır:

- `index.html`: canlı sayfa. Her 3 sn'de yenilenir. Solda parçalar ve MP4 bağlantıları, sağda "Ajanlar düşünürken" akışı.
- `olaylar.jsonl`: her ajan mesajı, zaman damgasıyla.
- `<parça>/track.wav`, `youtube.mp4`, `short.mp4`, `cover.png`, `pack.txt`, `tiktok.txt`
- `manifest.json`: tüm parçaların özeti.

## Ajan hattı

| Sıra | Ajan | Ne yapar |
|---|---|---|
| 1 | Besteci | En az üretilen türü seçer, ruh halini döndürür, parçayı besteler |
| 2 | Ses motoru | Tarayıcıda WAV render eder (paralel, `--workers`) |
| 3 | Kalite (QC) | Süre, seviye (−20…−5 dBFS), kırpılma (%0,1), sessizlik (%30) ölçer. Geçemeyen parçaya video üretilmez |
| 4 | Kırpıcı | Parçayı bar bar tarar, en güçlü 45 sn pencereyi seçer (enerji + drop bonusu). Başlangıç bar sınırında olur |
| 5 | Kapak, Başlık, Bölüm, Etiket, Telif | Yayın paketini yazar (YouTube başlığı, açıklama, bölüm damgaları, etiketler) |
| 6 | Video motoru | YouTube 1920×1080 ve Short 1080×1920 MP4 kodlar, boyutları ffprobe ile doğrular |
| 7 | Dağıtım | Kuyruktaki en yüksek skorlu Short'u seçer; yükleme açıksa YouTube'a gönderir |

## YouTube yükleme (isteğe bağlı, varsayılan kapalı)

```bash
export DJ_YT_UPLOAD=1
export YOUTUBE_ACCESS_TOKEN=...            # kısa ömürlü bir test için
# ya da 7/24 için:
export YT_CLIENT_ID=... YT_CLIENT_SECRET=... YT_REFRESH_TOKEN=...
export DJ_YT_PRIVACY=private               # varsayılan; public için değiştirin
python tools/dj_live.py
```

- Varsayılan gizlilik **private**'tır. Herkese açık yüklemeyi bilinçli olarak sizin seçmeniz gerekir.
- YouTube Data API'de bir yükleme varsayılan günlük kotadan (10.000 birim) 1.600 birim harcar; bu da yaklaşık günde 6 yükleme demektir.
- Bu yükleme yolu bu sürümde gerçek bir YouTube hesabına karşı **denenmedi**. İlk seferde `DJ_YT_PRIVACY=private` ile bir test yükleyin.

## TikTok

TikTok'a otomatik yükleme yok. TikTok Content Posting API için uygulamanın TikTok tarafında onaylanması gerekir.
Her parça için `tiktok.txt` (açıklama, hashtag) hazırlanır; videoyu oradan yükleyebilir ya da onay alındığında bağlantı eklenebilir.

## Dürüst sınırlar

- **Hız:** Render tarayıcıda yapılır. Bu geliştirme ortamında (2 çekirdek) 122 sn'lik bir parça yaklaşık 6 dakikada üretildi. Gerçek "anlık" üretim için daha çok çekirdek ya da bir Python sentezleyici gerekir.
- **Kural tabanlı ajanlar:** Kararlar (tür, kesit, skor) kurallarla verilir; LLM kullanılmaz. Rakamlar ise gerçek ses ölçümünden gelir.
- **Ses:** Parçalar sentezlenir. Örnek (sample) ve telifli ses yoktur. Yine de yayından önce içerik beyanını ve telif durumunu kendiniz kontrol edin.
- **7/24 çalışma:** Süreç bir makinede çalışmalıdır. Ücretsiz Render planı uykuya geçer (bkz. DEPLOY-RENDER.md).
- **Tempo eşitleme yok:** Parçalar kendi BPM'lerinde üretilir.

## Test

`tests/test_dj_live.py`: kesit seçiminin drop'a denk gelmesi, bar sınırı hizalaması, QC'nin kırpılmış ve kısa sesi reddetmesi, YouTube yüklemesinin varsayılan kapalı olması, tür rotasyonu. Mevcut DJ testleriyle birlikte 30 test geçti.

## Dosyalar

- Yeni: `backend/tools/dj_live.py`, `backend/tests/test_dj_live.py`, bu README.
- Değişmedi: besteci (`dj_studio.py`), yayın ajanları (`dj_produce.py`), render ve kodlayıcı (`tools/dj_produce.py`).

## Tarzlar ve görseller (sonradan eklendi)
- **Tarz sistemi** (`backend/app/services/dj_styles.py`): her parça kendi tarzını alır (akor döngüleri, swing, hi-hat, kick/bas tınısı, filtre, reverb/delay, tempo kayması, bölüm uzunlukları). Tarz ajanı yeni tarz tasarlar ya da en az kullanılanı seçer; katalog `uretim/canli/tarzlar.json` dosyasında birikir.
- **Görsel arka plan:** `--gorsel gorseller` ile bir klasördeki görseller sırayla kullanılır. Görsel adı ve tarz, akış ve sayfa kartlarında görünür. Kartlarda 480×270 önizleme (`thumb.jpg`) yer alır.
- Kullanım: `python tools/dj_live.py --gorsel gorseller --count 8 --workers 2`
- Düşük çözünürlüklü görseller (ör. 500×500) yatay videoda büyütüldüğünde bulanık çıkabilir; daha büyük görsel kullanın.
