# v0.5 · Operasyon Planı (sinyale göre seçenekler ve adımlar)

Ajan Masası ve Ajan Ordusu artık yalnız "AL/SAT/İŞLEM YOK" demez; sinyale göre **ne yapılabileceğini** ve **hangi sırayla** yapılacağını da gösterir.

Seçenekler (sinyal durumuna göre gelir):
- **uygula**: TAKER 5/5 ise sanal hesapta adımlar (yön, boyut, stop, hedef, zaman stopu, erken çıkış)
- **bekle**: yön var, bazı ajanlar PASS. Hangi koşulda "uygula"ya geçileceği yazılır (kısa vadeli engel varsa)
- **izle**: yön yok ya da yalnız kalıcı engel (PRIOR/EDGE/KELLY: geçmiş veriye bağlı) var
- **acik**: zaten açık sanal pozisyon varsa tut / ekleme / kapat adımları

Her engel "Kısa vadede değişebilir" ya da "Kalıcı" diye ayrılır; kalıcı engelde beklemek önerilmez.

Yeni/değişen dosyalar
- backend/app/services/agent_playbook.py (yeni): build(), run(), army()
- backend/app/api/terminal_api.py: GET /agents/playbook, GET /agents/army; /agents/desk yanıtına `playbook` eklendi
- backend/app/static/swarm.js, swarm.css: Ajan Ordusu'nda "Operasyon planı" kartı (6 piyasa özeti + seçili piyasanın seçenekleri); sayfa artık 6 yerine tek /agents/army isteği atar
- backend/app/static/app.js: Ajan Masası sayfasında "Seçenekler ve adımlar"
- backend/app/static/sw.js: önbellek sürümü v26
- backend/tests/test_agent_playbook.py (yeni)

Toplam açık risk için %5 üst sınırı ÖNERİDİR (agent_playbook.TOTAL_RISK_CAP); tek işlem tavanı %2 (agent_desk.RISK_CAP) aynen kalır.
Gerçek emir gönderilmez. Yatırım tavsiyesi değildir.
