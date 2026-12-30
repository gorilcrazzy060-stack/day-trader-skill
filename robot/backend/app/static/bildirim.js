/* Bildirimler: Telegram'ı telefondan bağlama (bot anahtarı → kanala ekle → kanalı seç) ve neyin gönderileceği */
const BD = { t: null, chats: null };
const bdRow = (k, t, s, on) => `<div class="bd-w"><span><b>${t}</b><small>${s}</small></span><button type="button" class="ap-sw" role="switch" aria-checked="${on}" aria-label="${t}" data-k="${k}"><i></i></button></div>`;
const bdStep = (i, now, t, body) => `<li class="${i < now ? "ok" : i === now ? "on" : ""}" ${i === now ? 'aria-current="step"' : ""}><b>${t}</b>${i === now ? `<div>${body}</div>` : ""}</li>`;
/* goril videosu sunucuda birkaç dakikada hazırlanır: sayfa açıkken durumu yazar */
function bdGoril(g) {
  const b = $("#bd-gor"), s = $("#bd-gs"); if (!b) return; clearTimeout(BD.g);
  const l = g.last; b.disabled = g.busy; b.textContent = g.busy ? "Goril hazırlanıyor…" : "Goril şimdi anlatsın";
  s.textContent = g.busy ? "Video yaklaşık 20 dakikada hazır olur ve kanala gider. Bu sayfayı kapatabilirsin." : l ? (l.sent ? `Son video ${dt(l.t)} kanala gitti.` : `Son video gönderilemedi: ${l.error}`) : "";
  if (g.busy) BD.g = setTimeout(async () => { try { const r = await api("/notify"); bdGoril(r.goril); } catch { bdGoril(g); } }, 8000);
  b.onclick = async () => { b.disabled = true; try { await api("/notify/telegram/video", { method: "POST", body: {} }); bdGoril({ busy: true, last: l }); } catch (e) { b.disabled = false; s.textContent = e.message; } };
}
/* ikinci, herkese açık kanal: ders, fiyat, haber ve takvim gider */
const bdPub = (body) => api("/notify/telegram/public", { method: "POST", body });
function bdPubHtml(r) {
  const g = r.telegram; if (g.env) return "";
  if (!g.pub) return `<h2>Ders kanalı</h2><p class="muted">İkinci bir kanal bağla. Oraya fiyatlar, haberler, ekonomik takvim, dersler ve robotların sanal işlemleri (BUY, SELL ve sonucu) gider.</p><button type="button" class="btn primary yd-w" id="bd-p0">Ders kanalı bağla</button>`;
  return `<h2>Ders kanalı: ${esc(g.pub_title)}</h2><p class="muted">Bot buraya da yazıyor: saat başı fiyatlar, sert hareketler, haberler, ekonomik takvim ve sonuçları, her pazar 19:00'da bir ders ve robotların sanal işlemleri: BUY, SELL ve sonucu.</p>
  <form id="bd-pf"><label for="bd-pn">Öğrenciler kime yazsın?</label><input id="bd-pn" value="${g.contact ? "@" + esc(g.contact) : ""}" placeholder="@kullaniciadin" autocomplete="off" autocapitalize="off" spellcheck="false"><button class="btn yd-w">Kaydet</button></form>
  <p class="muted">Sıradaki ders: ${esc(r.ders.next)}</p><button type="button" class="btn primary yd-w" id="bd-pd">Dersi şimdi paylaş</button><button type="button" class="btn yd-w" id="bd-ps">İki kanalın yerini değiştir</button><button type="button" class="bd-re" id="bd-px">Ders kanalını ayır</button>`;
}
function bdPubOn(r) {
  const again = async () => bdPaint(await api("/notify")), run = (id, body, msg) => { const b = $(id); if (b) b.onclick = async () => { b.disabled = true; try { const o = await bdPub(body); toast(msg(o), "ok"); await again(); } catch (e) { toast(e.message, "bad"); b.disabled = false; } }; };
  run("#bd-pd", { act: "ders" }, () => "Ders kanala gitti"); run("#bd-px", { act: "ayir" }, () => "Ders kanalı ayrıldı");
  if ($("#bd-ps")) $("#bd-ps").onclick = () => { const g = r.telegram, s = sheet(`<h2>Yerleri değişsin mi?</h2><p>BUY ve SELL: <b>${esc(g.pub_title)}</b><br>Dersler ve fiyatlar: <b>${esc(g.title)}</b></p><button type="button" class="btn primary yd-w" id="bd-ps2">Değiştir</button><button type="button" class="btn yd-w" data-x>Vazgeç</button>`); $("#bd-ps2").onclick = async () => { try { await bdPub({ act: "degistir" }); s.close(); await again(); toast("Kanallar yer değiştirdi", "ok"); } catch (e) { toast(e.message, "bad"); } }; };
  if ($("#bd-pf")) $("#bd-pf").onsubmit = async (e) => { e.preventDefault(); try { await bdPub({ act: "iletisim", name: $("#bd-pn").value }); toast("Kaydedildi", "ok"); await again(); } catch (er) { toast(er.message, "bad"); } };
  if ($("#bd-p0")) $("#bd-p0").onclick = (e) => {
    const g = r.telegram; BD.pub = r; BD.chats = null;
    e.currentTarget.outerHTML = `<p>1. Telegram'da yeni bir kanal aç, türünü <b>Herkese açık</b> seç.<br>2. <b>@${esc(g.bot)}</b> botunu o kanala yönetici olarak ekle.</p><a class="btn primary yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?startchannel&admin=post_messages" target="_blank" rel="noopener">Botu kanala ekle</a><div id="bd-ch" role="status"><p class="muted">Kanal bekleniyor. Ekleyince burada çıkar.</p></div>`;
    bdFind(); BD.t = setInterval(bdFind, 4000);
  };
}
/* ikinci bot: aynı bilgi, kısa yazı ve sade resim */
const bdS = (body) => api("/notify/telegram/sade", { method: "POST", body });
function bdSade(g) {
  const h = $("#bd-sade"); if (!h) return; clearInterval(BD.s); BD.sk = null;
  const act = async (b, body, msg) => { b.disabled = true; try { bdSade(await bdS(body)); if (msg) toast(msg, "ok"); } catch (e) { toast(e.message, "bad"); b.disabled = false; } };
  const off = (id) => { $(id).onclick = (e) => act(e.currentTarget, { act: "ayir" }, "Bot ayrıldı"); };
  if (g.chat) {
    h.innerHTML = `<h2>Sade bot: @${esc(g.bot)}</h2><p>Bilgiler buraya gidiyor: <b>${esc(g.title)}</b></p><p class="muted">İşlemler, piyasa listesi ve haberler buraya da gider: kısa yazı ve sade resim. Goril ve videolar gitmez.</p>${g.error ? `<div class="banner crit">${esc(g.error)}</div>` : ""}${g.open ? `<div class="banner crit">Bu kanal herkese açık ve BUY, SELL buraya gidiyor. Kanalın türünü Telegram'dan gizli yap.</div>` : ""}${g.own ? g.kanal ? `<p>Gizli kanalına da gidiyor: <b>${esc(g.kanal_ad)}</b></p>${g.kanal_hata ? `<div class="banner crit">${esc(g.kanal_hata)}</div>` : ""}<button type="button" class="btn yd-w" id="bs-kx">Kanala göndermeyi durdur</button>` : `<p>Bota gelen her şey sinyal kanalına da gitsin:</p><p class="muted">1. Telegram'da yeni bir kanal aç, türünü <b>Gizli</b> seç.<br>2. Aşağıdaki düğmeyle botu o kanala ekle. Kendiliğinden bağlanır.</p><a class="btn primary yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?startchannel&admin=post_messages" target="_blank" rel="noopener">Botu sinyal kanalına ekle</a><div id="bs-kc" role="status"></div>` : ""}<button type="button" class="bd-re" id="bs-off">Bu botu ayır</button>`;
    if ($("#bs-kx")) $("#bs-kx").onclick = (e) => act(e.currentTarget, { act: "kanal_ayir" }, "Kanala gönderme durdu");
    if ($("#bs-kc")) {
      const find = async () => { const c = $("#bs-kc"); if (!c) return clearInterval(BD.s); if (document.hidden || BD.sb) return; BD.sb = true;
        try { const { chats, durum } = await bdS({ act: "kanal_ara" }), k = JSON.stringify(chats); if (durum.kanal) { bdSade(durum); return toast("Kanal bağlandı", "ok"); } if (k !== BD.sk && c.isConnected) { BD.sk = k; c.innerHTML = chats.length ? `<p>Hangi kanala gitsin?</p>${chats.map((x) => `<button type="button" class="ap-set" data-id="${esc(x.id)}"><span><b>${esc(x.title)}</b><small>${x.public ? "Herkese açık, önce gizli yap" : "Gizli"}</small></span>${ik("caret-right")}</button>`).join("")}` : ""; } }
        catch { /* sıradaki turda yeniden */ } finally { BD.sb = false; } };
      $("#bs-kc").onclick = (e) => { const b = e.target.closest("[data-id]"); if (b) act(b, { act: "kanal_sec", id: b.dataset.id }, "Kanal bağlandı"); };
      find(); BD.s = setInterval(find, 6000);
    }
    return off("#bs-off");
  }
  if (g.has_token) {
    h.innerHTML = `<h2>Sade bot</h2><p><b>@${esc(g.bot)}</b> botunu aç ve <b>Başlat</b>'a bas. Birkaç saniye içinde kendiliğinden bağlanır.</p><a class="btn primary yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?start=1" target="_blank" rel="noopener">Botu aç</a><a class="btn yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?startchannel&admin=post_messages" target="_blank" rel="noopener">Ya da bir kanala ekle</a><div id="bs-ch" role="status"><p class="muted">Başlat'a basman bekleniyor.</p></div><button type="button" class="bd-re" id="bs-off">Başka bot kullan</button>`;
    off("#bs-off"); const find = async () => {
      const c = $("#bs-ch"); if (!c) return clearInterval(BD.s); if (document.hidden || BD.sb) return; BD.sb = true;
      try { const { chats, durum } = await bdS({ act: "ara" }), k = JSON.stringify(chats); if (durum.chat) { bdSade(durum); return toast("Bağlandı, Telegram'a bak", "ok"); } if (k !== BD.sk && c.isConnected) { BD.sk = k; c.innerHTML = chats.length ? `<p>İşlemler hangisine gitsin?</p>${chats.map((x) => `<button type="button" class="ap-set" data-id="${esc(x.id)}"><span><b>${esc(x.title)}</b><small>${x.type === "channel" ? (x.public ? "Herkese açık kanal" : "Gizli kanal") : x.type === "private" ? "Botun kendi sohbeti" : "Grup"}</small></span>${ik("caret-right")}</button>`).join("")}` : `<p class="muted">Başlat'a basman bekleniyor.</p>`; } }
      catch (e) { if (c.isConnected) { BD.sk = null; c.innerHTML = `<p class="muted">${esc(e.message)}</p>`; } } finally { BD.sb = false; }
    };
    $("#bs-ch").onclick = (e) => { const b = e.target.closest("[data-id]"); if (b) act(b, { act: "sec", id: b.dataset.id }, "Bağlandı, Telegram'a bak"); };
    find(); BD.s = setInterval(find, 4000); return;
  }
  h.innerHTML = `<h2>Sade bot</h2><p class="muted">İkinci bir bot bağla. Ana kanala giden bilgiler oraya da gider: kısa yazı, sade resim. Goril ve videolar gitmez.</p><button type="button" class="btn primary yd-w" id="bs-0">Yeni bot bağla</button>`;
  $("#bs-0").onclick = (e) => {
    e.currentTarget.outerHTML = `<p>BotFather'da <b>/newbot</b> yaz, yeni bir bot aç. Gelen mesajı kopyala, buraya yapıştır.</p><a class="btn yd-w" href="https://t.me/BotFather" target="_blank" rel="noopener">BotFather'ı aç</a><form id="bs-f"><label for="bs-tok">Yeni botun anahtarı</label><input id="bs-tok" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="123456789:AA…" required><button class="btn primary yd-w">Bağla</button></form><p class="muted">Anahtarı kimseye gösterme.</p>`;
    $("#bs-f").onsubmit = (ev) => { ev.preventDefault(); act(ev.target.querySelector("button"), { act: "bot", token: $("#bs-tok").value }); };
  };
}
/* kendi WhatsApp'ı: callmebot.com üzerinden kısa yazı */
function bdWa(w) {
  const h = $("#bd-wa"); if (!h) return;
  const go = async (b, body, msg) => { b.disabled = true; try { bdWa(await api("/notify/whatsapp", { method: "POST", body })); toast(msg, "ok"); } catch (e) { toast(e.message, "bad"); b.disabled = false; } };
  if (w.on) {
    h.innerHTML = `<h2>WhatsApp bağlı</h2><p>Sonu <b>${esc(w.tail)}</b> olan numaraya yazılıyor.</p><p class="muted">Açılan ve kapanan işlemler, önemli haberler ve özetler gider. Yalnız yazı, resim gitmez.</p>${w.error ? `<div class="banner crit">${esc(w.error)}</div>` : ""}<button type="button" class="bd-re" id="wa-off">WhatsApp'ı ayır</button>`;
    $("#wa-off").onclick = (e) => go(e.currentTarget, { act: "ayir" }, "WhatsApp ayrıldı"); return;
  }
  h.innerHTML = `<h2>WhatsApp</h2><p class="muted">İşlemler kendi WhatsApp'ına da yazılsın. Yalnız yazı gider, resim gitmez.</p><button type="button" class="btn primary yd-w" id="wa-0">WhatsApp bağla</button>`;
  $("#wa-0").onclick = (e) => {
    e.currentTarget.outerHTML = `<p>1. Düğmeye bas, WhatsApp'ta hazır gelen mesajı gönder.</p><a class="btn yd-w" href="https://wa.me/34644597167?text=${encodeURIComponent("I allow callmebot to send me messages")}" target="_blank" rel="noopener">WhatsApp'ta mesajı aç</a><p>2. Birkaç dakika içinde <b>APIKEY</b> yazan bir cevap gelir. Oradaki sayıyı aşağıya yaz.</p><form id="wa-f"><label for="wa-p">WhatsApp numaran</label><input id="wa-p" type="tel" autocomplete="tel" placeholder="+90 5xx xxx xx xx" required><label for="wa-k">Gelen kod</label><input id="wa-k" type="password" inputmode="numeric" autocomplete="off" placeholder="123456" required><button class="btn primary yd-w">Bağla</button></form><p class="muted">Mesajlar CallMeBot adlı ücretsiz bir servisin üzerinden gelir, WhatsApp'ın kendi servisi değildir. Numaranı ve mesajları o servis de görür.</p>`;
    $("#wa-f").onsubmit = (ev) => { ev.preventDefault(); go(ev.target.querySelector("button"), { act: "bagla", phone: $("#wa-p").value, key: $("#wa-k").value }, "Bağlandı, WhatsApp'a bak"); };
  };
}
async function pageNotify() {
  clearInterval(BD.t); BD.chats = null; BD.pub = null;
  setMain(`<div class="ap bd"><div class="ap-top"><h1>Bildirimler</h1></div><div id="bd">${loading}</div></div>`);
  bdPaint(await api("/notify"));
}
function bdPaint(r) {
  const h = $("#bd"), g = r.telegram; if (!h) return; clearInterval(BD.t); BD.pub = null;
  const other = r.channels.filter((c) => c !== "telegram").length ? `<p class="muted">WhatsApp da bağlı.</p>` : "";
  if (r.channels.includes("telegram")) {
    const errs = r.status.errors;
    h.innerHTML = `<section class="yd-now"><b>${g.title ? esc(g.title) : "Telegram bağlı"}</b><span>Robotlar buraya yazıyor. Sunucu açıldığından beri ${r.status.sent} mesaj gitti.</span></section>
    ${errs.length ? `<div class="banner crit">${esc(errs[errs.length - 1].replace(/^telegram: /, ""))}</div>` : ""}
    ${g.main_open ? `<div class="banner crit">Bu kanal herkese açık ve BUY, SELL mesajları buraya gidiyor. ${g.pub ? "Kanalın türünü Telegram'dan gizli yap." : "Aşağıdan ders kanalı bağla, BUY ve SELL gizli kanalda kalsın."}</div>` : ""}
    ${bdPubHtml(r)}<div id="bd-sade"></div><div id="bd-wa"></div><h2>Goril spiker</h2><p class="muted">Goril piyasayı anlatır, video kanala kendiliğinden gider: her gün 09:00, 15:00 ve 21:00'de, bir de yeni işlem açılınca.</p><button type="button" class="btn primary yd-w" id="bd-gor">Goril şimdi anlatsın</button><p class="muted" id="bd-gs" role="status"></p><h2>İşlem aç</h2><p class="muted">Açtığın, kapanan ve kâra geçen her işlem bu Telegram'a yazılır.</p><div id="lt">${loading}</div><h2>Telegram</h2><button type="button" class="btn yd-w" id="bd-test">Şimdi özet gönder</button><p class="muted" id="bd-res" role="status"></p>
    <h2>Ne gönderilsin?</h2>${bdRow("piyasa", "Canlı piyasa", "Saatte bir fiyatlar; sert yükseliş ya da düşüşte hemen haber", r.piyasa)}${bdRow("haber", "Canlı haberler", "Türkçe ekonomi haberleri, 15 dakikada en çok bir mesaj", r.haber)}${bdRow("trades", "İşlemler", "Açılan, kâra geçen ve kapanan her sanal işlem", r.trades)}${bdRow("agents", "Ajan Masası", "Ajanların açtığı her BUY ve SELL, resmiyle; kapanınca sonucu", r.agents)}${bdRow("econ", "Faiz kararları ve önemli veriler", "Fed, Türkiye faizi, enflasyon ve öbür veriler: 1 saat önce haber, açıklanınca sonuç", r.econ)}${bdRow("summary", "Günlük özet", "09:00, 15:00 ve 21:00'de hesap durumu", r.summary)}${bdRow("video", "Videolar", "Günde 3 goril bülteni, yeni işlem haberleri ve stüdyoda biten her video", r.video)}${bdRow("signals", "Sinyaller ve uyarılar", "Giriş bölgesi, hedef, stop ve acil durdurma", r.signals)}
    ${r.recent.length ? `<h2>Son gönderilenler</h2>${r.recent.slice().reverse().slice(0, 5).map((m) => `<div class="bd-m"><small>${dt(m.ts)}</small>${esc(m.text)}</div>`).join("")}` : ""}
    ${other}${g.env ? `<p class="muted">Telegram, sunucu ayarlarından bağlı.</p>` : `<button type="button" class="btn yd-w" id="bd-off">Telegram bağlantısını kaldır</button>`}`;
    lotMount(); bdGoril(r.goril); bdPubOn(r); bdSade(r.sade); bdWa(r.wa);
    $("#bd-test").onclick = async (e) => { const b = e.currentTarget; b.disabled = true; try { const v = Object.values((await api("/notify/test", { method: "POST", body: {} })).result); $("#bd-res").textContent = v.every((x) => x === "ok") ? "Gönderildi, Telegram'a bak." : v.filter((x) => x !== "ok").join(" "); } catch (er) { $("#bd-res").textContent = er.message; } b.disabled = false; };
    h.querySelectorAll(".ap-sw").forEach((b) => (b.onclick = async () => { const on = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(on)); try { await api("/notify/telegram/want", { method: "POST", body: { [b.dataset.k]: on } }); } catch (er) { b.setAttribute("aria-checked", String(!on)); toast(er.message, "bad"); } }));
    if ($("#bd-off")) $("#bd-off").onclick = () => { const s = sheet(`<h2>Bağlantı kaldırılsın mı?</h2><p class="muted">Robotlar çalışmaya devam eder, yalnız Telegram'a yazmaz.</p><button type="button" class="btn primary yd-w" id="bd-off2">Kaldır</button><button type="button" class="btn yd-w" data-x>Vazgeç</button>`); $("#bd-off2").onclick = async () => { try { await api("/notify/telegram/unlink", { method: "POST", body: {} }); s.close(); pageNotify(); } catch (er) { toast(er.message, "bad"); } }; };
    return;
  }
  const now = g.has_token ? 2 : 1;
  h.innerHTML = `<p class="bd-lead">Robotlar açtığı ve kapattığı her işlemi, günlük özeti ve canlı piyasa bilgisini Telegram kanalına yazsın.</p><ol class="bd-st">
  ${bdStep(1, now, "Botunu oluştur", `<p>BotFather'da <b>/newbot</b> yaz. Bota bir ad ver, sonra sonu <b>bot</b> ile biten bir kullanıcı adı seç. Gelen mesajı kopyala, buraya yapıştır.</p><a class="btn yd-w" href="https://t.me/BotFather" target="_blank" rel="noopener">BotFather'ı aç</a><form id="bd-f"><label for="bd-tok">Bot anahtarı</label><input id="bd-tok" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="123456789:AA…" required><button class="btn primary yd-w">Bağla</button></form><p class="muted">Anahtarı kimseye gösterme. Yalnız kendi sunucunda durur, yedeğe girmez.</p>`)}
  ${bdStep(2, now, "Kanala ekle ve seç", `<p>Telegram'da yeni bir kanal aç (<b>gizli</b> seçersen yalnız davet ettiklerin görür). Sonra <b>@${esc(g.bot)}</b> botunu o kanala yönetici olarak ekle.</p><a class="btn primary yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?startchannel&admin=post_messages" target="_blank" rel="noopener">Botu kanala ekle</a><a class="btn yd-w" href="https://t.me/${encodeURIComponent(g.bot)}?start=1" target="_blank" rel="noopener">Kanal istemiyorum, bana yazsın</a><div id="bd-ch" role="status"><p class="muted">Kanal bekleniyor. Ekleyince burada çıkar.</p></div><button type="button" class="bd-re" id="bd-re">Başka bot kullan</button>`)}</ol>${other}`;
  if (now === 1) $("#bd-f").onsubmit = async (e) => { e.preventDefault(); const b = e.target.querySelector("button"); b.disabled = true; try { await api("/notify/telegram/connect", { method: "POST", body: { token: $("#bd-tok").value } }); bdPaint(await api("/notify")); } catch (er) { toast(er.message, "bad"); b.disabled = false; } };
  else { $("#bd-re").onclick = async () => { try { await api("/notify/telegram/unlink", { method: "POST", body: {} }); pageNotify(); } catch (er) { toast(er.message, "bad"); } }; BD.chats = null; bdFind(); BD.t = setInterval(bdFind, 4000); }
}
async function bdFind() {
  if (!$("#bd-ch")) return clearInterval(BD.t); if (document.hidden || BD.busy) return; BD.busy = true;
  try { const { chats: all } = await api("/notify/telegram/chats"), chats = BD.pub ? all.filter((c) => c.type !== "private" && c.id !== BD.pub.telegram.chat_id) : all, k = JSON.stringify(chats), h = $("#bd-ch"); if (!h || k === BD.chats) return; BD.chats = k;
    h.innerHTML = chats.length ? `<p>${BD.pub ? "Dersler hangisine gitsin?" : "Hangisine yazsın?"}</p>${chats.map((c) => `<button type="button" class="ap-set" data-id="${esc(c.id)}"><span><b>${esc(c.title)}</b><small>${c.type === "channel" ? (c.public ? "Herkese açık kanal" : "Gizli kanal") : c.type === "private" ? "Özel sohbet" : "Grup"}</small></span>${ik("caret-right")}</button>`).join("")}` : `<p class="muted">Kanal bekleniyor. Ekleyince burada çıkar.</p>`;
    if (chats.length) h.scrollIntoView({ block: "center", behavior: "smooth" });
    h.onclick = async (e) => { const b = e.target.closest("[data-id]"); if (!b) return; b.disabled = true; try { BD.pub ? await bdPub({ act: "sec", id: b.dataset.id }) : await api("/notify/telegram/choose", { method: "POST", body: { id: b.dataset.id } }); toast("Bağlandı, Telegram'a bak", "ok"); bdPaint(await api("/notify")); } catch (er) { b.disabled = false; toast(er.message, "bad"); } };
  } catch (e) { const h = $("#bd-ch"); if (h) { BD.chats = null; h.innerHTML = `<p class="muted">${esc(e.message)}</p>`; } } finally { BD.busy = false; }
}
