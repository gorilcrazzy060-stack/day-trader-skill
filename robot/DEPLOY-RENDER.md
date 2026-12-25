# iPhone'dan, laptop olmadan kullanım (Render)

1. iPhone'da Safari ile aç: https://render.com/deploy?repo=https://github.com/gorilcrazzy060-stack/day-trader-skill/tree/claude/vigilant-bohr-umu0id
2. Render hesabı aç (GitHub ile giriş en kolayı). Bir ad yaz; planların **Free** olduğunu kontrol et ve onayla.
   Bağlantı dalı bulamazsa: render.com → New → Blueprint → depoyu seç → dal olarak `claude/vigilant-bohr-umu0id`.
3. Kurulum bitince verilen adresin sonuna `/app/` ekleyip aç: `https://….onrender.com/app/`
4. **Hemen** yönetici hesabını oluştur. Kayıt yalnızca ilk kişiye açıktır; adres internette olduğu için bekletme.
5. Safari'de Paylaş → Ana Ekrana Ekle → Ekle.

Ücretsiz planın sınırları (https://render.com/docs/free):
- 15 dakika istek gelmezse uyur; ilk açılış yaklaşık 1 dakika sürer. Uyurken tarama ve bildirim çalışmaz.
- Ücretsiz veritabanının süresi 30 günde dolar; 14 gün içinde ücretli plana geçilmezse hesap ve sanal işlem geçmişi silinir.
- 7/24 çalışması için `render.yaml` içindeki iki `plan: free` satırını ücretli planla değiştir.
- Bellek 512 MB olduğu için otomatik video üretimi ve 7/24 Yayın Odası kapalı gelir (`STUDIO_AUTO`, `NEWSROOM`).

API anahtarlarını koda değil, Render'daki "Environment" bölümüne yaz.
Bu depoda uygulama `robot/` klasöründedir; Render kökteki `render.yaml` dosyasını okur.
