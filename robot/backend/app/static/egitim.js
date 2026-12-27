/* Eğitim: dersler, adım adım onaylı sanal işlem, öğrenci ve sabit eğitim ücreti defteri. Yön önerilmez: her seçimi öğrenci yapar. */
const EG = { d: null, who: "", w: null };
const tl_ = (v) => num(v) + " ₺";
const DERS = [
  ["yon", "Alış ve satış", "Fiyat hangi yöne giderse kazanırsın?", ["<b>AL (BUY)</b>: fiyat yükselirse kazanırsın, düşerse kaybedersin.", "<b>SAT (SELL)</b>: fiyat düşerse kazanırsın, yükselirse kaybedersin."], "Altını 4.000'den aldın, 4.010 oldu: kazandın. 3.990 oldu: kaybettin."],
  ["lot", "Lot", "İşlemin büyüklüğü", ["Lot büyüdükçe hem kazanç hem kayıp aynı oranda büyür.", "Yeni başlayan en küçük lotla, 0,10 ile çalışır."], "0,10 lot altında fiyat 1 $ oynarsa 10 $ kazanır ya da kaybedersin. 1,00 lotta bu 100 $ olur."],
  ["sl", "Zarar durdur (SL)", "En çok ne kadar kaybedeceğini baştan seç", ["Fiyat ters giderse işlem bu seviyede kendiliğinden kapanır.", "AL işleminde fiyatın altına, SAT işleminde üstüne konur.", "Fiyat aniden sıçrarsa kapanış seçtiğin yerden daha kötü olabilir."], "Altını 4.000'den aldın, SL 3.980: 0,10 lotta kaybın yaklaşık 200 $ olur."],
  ["tp", "Kâr al (TP)", "Hedefe gelince kârı cebe koy", ["Fiyat hedefe gelirse işlem kârla kapanır. Gelmesi garanti değildir.", "Hedef, zarar durdurdan uzaksa bir kazanç birden çok kaybı karşılayabilir. Ama uzak hedefe ulaşmak daha zordur."], "Riskin 200 $, hedefin 400 $ ise oran 1'e 2'dir."],
  ["risk", "Risk", "Hesabı korumak kazanmaktan önce gelir", ["Bir işlemde hesabının küçük bir kısmını riske at. Yaygın kural en çok yüzde 1 ya da 2'dir.", "Zararı çıkarmak için lotu büyütme.", "Kaldıraç az parayla büyük işlem açtırır, kaybı da aynı hızda büyütür."], "100.000 $ sanal hesapta yüzde 1 risk 1.000 $ eder."],
  ["robot", "Robotlar nasıl çalışır", "Robot ne yapar, ne yapamaz?", ["Robot fiyatları tarar. Kuralları tutarsa sanal hesapta işlem açar, stop ve hedefini koyar.", "Robotu sen açarsın, sanal bakiyesini sen verirsin, istediğin an durdurursun.", "Robot geleceği bilemez, zarar da eder. Geçmiş sonuç garanti değildir."], "Robotlar sekmesinde anahtarı aç, bakiyeyi yaz, Robotu başlat'a dokun."],
];
const egMine = () => { try { return JSON.parse(localStorage.getItem("eg_done") || "[]"); } catch { return []; } };
const egSt = () => EG.d?.students.find((s) => String(s.id) === EG.who);
const egDone = () => egSt()?.done || egMine();
async function pageEgitim() {
  EG.w = null; setMain(`<div class="ap"><div class="ap-top"><h1>Eğitim</h1></div><div id="eg">${loading}</div></div>`);
  try { EG.d = await api("/egitim"); if (!egSt()) EG.who = ""; if ($("#eg")) egPaint(); } catch (e) { if ($("#eg")) fail("#eg", e, pageEgitim); }
}
async function egPost(path, body) { EG.d = await api("/egitim/" + path, { method: "POST", body: body || {} }); if (!egSt()) EG.who = ""; if ($("#eg") && !EG.w) egPaint(); }
function egPaint() {
  const h = $("#eg"), s = egSt(), done = egDone(), d = EG.d; if (!h) return;
  h.innerHTML = `<div class="eg-who" role="group" aria-label="Kim çalışıyor">${[["", "Kendim"], ...d.students.map((x) => [String(x.id), x.name])].map(([i, n]) => `<button type="button" data-w="${i}" aria-pressed="${i === EG.who}">${esc(n)}</button>`).join("")}<button type="button" id="eg-add">+ Öğrenci</button></div>
  ${s ? `<section class="eg-st"><b>${esc(s.package)}</b><dl><div><dt>Eğitim ücreti</dt><dd>${tl_(s.fee)}</dd></div><div><dt>Ödenen</dt><dd>${tl_(s.paid)}</dd></div><div><dt>Kalan</dt><dd>${tl_(s.left)}</dd></div></dl><div class="r">${s.left > 0 ? `<button type="button" class="btn" id="eg-pay">Ödeme yaz</button>` : `<span class="up">Ücret tamam</span>`}<button type="button" class="btn ghost" id="eg-more">Kayıt</button></div></section>` : ""}
  <button type="button" class="btn primary yd-w" id="eg-go">Adım adım işlem aç</button>
  <h2>Dersler</h2>${DERS.map((x, i) => `<button type="button" class="eg-l ${done.includes(x[0]) ? "ok" : ""}" data-l="${i}"><i>${done.includes(x[0]) ? "✓" : i + 1}</i><span><b>${x[1]}</b><small>${x[2]}</small></span>${ik("caret-right")}</button>`).join("")}
  ${d.students.length ? `<h2>Eğitim ücretleri</h2><p class="muted">${d.students.length} öğrenci. Alınan ${tl_(d.paid)}, kalan ${tl_(d.left)}.</p>` : ""}
  <p class="muted">Eğitim amaçlı, sanal hesap.</p>`;
  h.querySelectorAll("[data-w]").forEach((b) => (b.onclick = () => { EG.who = b.dataset.w; egPaint(); }));
  h.querySelectorAll("[data-l]").forEach((b) => (b.onclick = () => egLesson(+b.dataset.l)));
  $("#eg-go").onclick = egStart; $("#eg-add").onclick = egAdd; if ($("#eg-pay")) $("#eg-pay").onclick = () => egPay(s); if ($("#eg-more")) $("#eg-more").onclick = () => egMore(s);
}
function egLesson(i) {
  const x = DERS[i], s = sheet(`<div class="eg-les"><h2>${x[1]}</h2>${x[3].map((p) => `<p>${p}</p>`).join("")}<p class="ex">Örnek: ${x[4]}</p></div><button type="button" class="btn primary yd-w" id="eg-ok">Anladım</button>`);
  $("#eg-ok").onclick = async (e) => { e.target.disabled = true; try { if (EG.who) await egPost(`ogrenci/${EG.who}/ders`, { lesson: x[0] }); else { localStorage.setItem("eg_done", JSON.stringify([...new Set([...egMine(), x[0]])])); egPaint(); } s.close(); } catch (er) { e.target.disabled = false; toast(er.message, "err"); } };
}
/* tek form kalıbı: hata formun içinde görünür */
function egForm(html, go) {
  const s = sheet(`<form class="eg-f" id="eg-f">${html}<p class="eg-er" role="alert"></p><button class="btn primary yd-w">Kaydet</button></form><button type="button" class="btn yd-w" data-x>Vazgeç</button>`), f = $("#eg-f");
  f.onsubmit = async (e) => { e.preventDefault(); const b = f.querySelector("button"); b.disabled = true; try { await go(f); s.close(); } catch (er) { b.disabled = false; f.querySelector(".eg-er").textContent = er.message; } };
}
const egAdd = () => egForm(`<h2>Yeni öğrenci</h2><label for="eg-n">Adı</label><input id="eg-n" maxlength="60" autocomplete="off" required><label for="eg-p">Eğitim paketi</label><input id="eg-p" maxlength="60" value="Temel eğitim"><label for="eg-u">Sabit eğitim ücreti (₺)</label><input id="eg-u" inputmode="decimal" autocomplete="off" required>`, async () => { const old = new Set(EG.d.students.map((x) => x.id)); await egPost("ogrenci", { name: $("#eg-n").value, package: $("#eg-p").value, fee: ltNum(egTl($("#eg-u").value)) }); const n = EG.d.students.find((x) => !old.has(x.id)); if (n) { EG.who = String(n.id); egPaint(); } });
const egTl = (v) => (/^\d{1,3}(\.\d{3})+$/.test(v.trim()) ? v.replace(/\./g, "") : v); /* 5.000 = beş bin */
const egPay = (s) => egForm(`<h2>Ödeme yaz</h2><p class="muted">${esc(s.name)}, kalan ${tl_(s.left)}. Parayı elden ya da havaleyle aldıktan sonra yaz.</p><label for="eg-a">Alınan tutar (₺)</label><input id="eg-a" inputmode="decimal" autocomplete="off" value="${ltRaw(s.left)}" required>`, () => egPost(`ogrenci/${s.id}/odeme`, { amount: ltNum(egTl($("#eg-a").value)) }));
function egMore(s) {
  const q = sheet(`<h2>${esc(s.name)}</h2><p class="muted">${s.done.length}/${DERS.length} ders bitti, ${s.trades} ders işlemi açıldı.</p>${s.payments.map((p) => `<div class="lt-c"><span>${new Date(p.ts * 1000).toLocaleDateString("tr-TR")}</span><b>${tl_(p.amount)}</b></div>`).join("") || `<p class="muted">Henüz ödeme yok.</p>`}${s.payments.length ? `<button type="button" class="btn yd-w" data-do="odeme-geri">Son ödemeyi geri al</button>` : ""}<button type="button" class="btn yd-w" data-do="sil">Öğrenciyi sil</button><button type="button" class="btn yd-w" data-x>Kapat</button>`);
  q.el.querySelectorAll("[data-do]").forEach((b) => (b.onclick = async () => { if (!b.dataset.ok) { b.dataset.ok = 1; b.textContent = "Emin misin? " + b.textContent; b.classList.add("danger"); return; } b.disabled = true; try { await egPost(`ogrenci/${s.id}/${b.dataset.do}`); q.close(); } catch (e) { b.disabled = false; toast(e.message, "err"); } }));
}

/* ---------- adım adım işlem: her adım onaylanınca sıradaki açılır ---------- */
const ADIM = [["urun", "Ne ile çalışacaksın?"], ["yon", "Sence fiyat nereye gider?"], ["lot", "Ne kadar büyük?"], ["sl", "Zararı nerede durduralım?"], ["tp", "Kârı nerede alalım?"], ["son", "Son onay"]];
async function egStart() {
  try { LT.d = await api("/lot"); } catch (e) { return toast(e.message, "err"); }
  EG.w = { i: 0, ref: Date.now().toString(36) + Math.random().toString(36).slice(2, 8), lot: 0.1 }; egStep();
  clearInterval(EG.t); EG.t = setInterval(async () => { if (!EG.w || EG.w.end || !$("#eg")) return clearInterval(EG.t); if (document.hidden) return; try { LT.d = await api("/lot"); if (EG.w && EG.w.i !== 5 && !EG.w.end && !$("#eg input:focus")) egStep(true); } catch { /* sıradaki turda yeniden denenir */ } }, 5000);
}
function egStep(soft) {
  const h = $("#eg"), w = EG.w, d = LT.d; if (!h || !w) return; const it = w.item && ltItem(w.item), k = w.side === "buy" ? 1 : -1, q = it ? w.lot * it.contract : 0, en = it ? (w.side === "buy" ? it.ask : it.bid) : 0;
  const op = (v, on, a, b, c = "", dis) => `<button type="button" data-v="${v}" aria-pressed="${!!on}" ${dis ? "disabled" : ""}><span><b>${a}</b><small>${b}</small></span><em class="${c.startsWith("-") ? "down" : c.startsWith("+") ? "up" : ""}">${c}</em></button>`;
  const [key, title] = ADIM[w.i], loss = (x) => (x - w.en) * k * q;
  if ((key === "sl" || key === "tp") && !w.en) w.en = en;
  const body = {
    urun: () => [`Bir ürün seç. Kapalı piyasada işlem açılmaz.`, d.items.map((x) => op(x.id, w.item === x.id, esc(x.name), x.live ? "Piyasa açık" : x.open ? "Fiyat bekleniyor" : "Piyasa kapalı", x.mid ? num(x.mid) + " $" : "—", !x.live)).join(""), w.item && it.live],
    yon: () => [`Kararı sen verirsin. Uygulama burada yön önermez.`, op("buy", w.side === "buy", "AL (BUY)", "Yükselirse kazanır, düşerse kaybedersin") + op("sell", w.side === "sell", "SAT (SELL)", "Düşerse kazanır, yükselirse kaybedersin"), w.side],
    lot: () => [`Lot büyüdükçe kazanç da kayıp da büyür. İlk derste 0,10 yeter.`, [0.1, 0.25, 0.5, 1].map((l) => op(l, w.lot === l, num(l) + " lot", it.unit === "$/puan" ? `1 puan oynarsa ${num(l * it.contract)} $` : `Fiyat 1 $ oynarsa ${num(l * it.contract)} $`)).join(""), w.lot],
    sl: () => [`Fiyat ters giderse işlem burada kapanır. Kaybetmeye razı olduğun tutarı seç.`, [["Yakın", 0.5], ["Orta", 1], ["Uzak", 2]].map(([n, m]) => { const v = w.en * (1 - (k * it.sl * m) / 100); return op(m, w.slm === m, n, "Fiyat " + num(v), usd(loss(v))); }).join(""), w.slm],
    tp: () => [`Fiyat buraya gelirse işlem kârla kapanır. Gelmesi garanti değildir.`, [["Riskin kadar", 1], ["Riskin 1,5 katı", 1.5], ["Riskin 2 katı", 2]].map(([n, m]) => { const v = w.en + (w.en - w.sl) * m; return op(m, w.tpm === m, n, "Fiyat " + num(v), usd(loss(v))); }).join(""), w.tpm],
    son: () => [`Oku, sonra onayla. İşlem ancak sen onaylarsan açılır.`, `<div class="eg-sum">${[["Ürün", esc(it.name)], ["Yön", w.side === "buy" ? "AL (BUY)" : "SAT (SELL)"], ["Lot", num(w.lot)], ["Fiyat", num(en)], ["Zarar durdur", `${num(w.sl)} <span class="down">${usd((w.sl - en) * k * q)}</span>`], ["Kâr al", `${num(w.tp)} <span class="up">${usd((w.tp - en) * k * q)}</span>`]].map(([a, b]) => `<div><span>${a}</span><b>${b}</b></div>`).join("")}</div><label class="eg-ck"><input type="checkbox" id="eg-ck">Zarar edebileceğimi biliyorum. Bu işlem sanal parayla açılacak ve kararı ben verdim.</label>`, false],
  }[key]();
  const y = soft && $("#main")?.scrollTop;
  h.innerHTML = `<div class="eg-step"><div class="eg-bar" role="img" aria-label="Adım ${w.i + 1}, toplam 6">${ADIM.map((_, i) => `<i class="${i <= w.i ? "on" : ""}"></i>`).join("")}</div><span class="eg-no">Adım ${w.i + 1}/6${egSt() ? ", " + esc(egSt().name) : ""}</span><h2>${title}</h2><p>${body[0]}</p><div class="eg-op">${body[1]}</div><p class="eg-er" role="alert"></p><div class="eg-nx"><button type="button" class="btn" id="eg-b">${w.i ? "Geri" : "Vazgeç"}</button><button type="button" class="btn primary" id="eg-n" ${body[2] ? "" : "disabled"}>${key === "son" ? "Onaylıyorum, işlemi aç" : "Onaylıyorum, devam"}</button></div></div>`;
  if (y != null && $("#main")) $("#main").scrollTop = y;
  h.querySelectorAll("[data-v]").forEach((b) => (b.onclick = () => { const v = b.dataset.v;
    if (key === "urun") { if (w.item !== v) { w.en = w.slm = w.tpm = null; } w.item = v; } if (key === "yon") { if (w.side !== v) w.en = w.slm = w.tpm = null; w.side = v; } if (key === "lot") w.lot = +v;
    if (key === "sl") { w.slm = +v; w.sl = w.en * (1 - (k * it.sl * w.slm) / 100); if (w.tpm) w.tp = w.en + (w.en - w.sl) * w.tpm; } if (key === "tp") { w.tpm = +v; w.tp = w.en + (w.en - w.sl) * w.tpm; } egStep(true); }));
  $("#eg-b").onclick = () => { if (!w.i) { EG.w = null; egPaint(); } else { w.i--; egStep(); } };
  const n = $("#eg-n"); if (key === "son") $("#eg-ck").onchange = (e) => (n.disabled = !e.target.checked);
  n.onclick = async () => { if (key !== "son") { w.i++; egStep(); const m = $("#main"); if (m) m.scrollTop = 0; return; }
    n.disabled = true; try { const p = await api("/egitim/islem", { method: "POST", body: { student: EG.who, approved: ADIM.map((x) => x[0]), item: w.item, side: w.side, lot: w.lot, sl: w.sl, tp: w.tp, ref: w.ref } }); w.end = 1;
      h.innerHTML = `<div class="eg-step"><h2>Sanal işlem açıldı</h2><p>${p.side === "long" ? "AL" : "SAT"} ${num(p.lot)} lot ${esc(p.name)}, giriş ${num(p.entry)}. Zarar durdur ya da kâr al seviyesine gelince kendiliğinden kapanır. İstersen önce sen kapatabilirsin.</p><a class="btn primary yd-w lt-link" href="#/alsat">İşlemi izle</a><button type="button" class="btn yd-w" id="eg-d">Derslere dön</button></div>`; $("#eg-d").onclick = pageEgitim;
    } catch (e) { n.disabled = false; h.querySelector(".eg-er").textContent = e.message; } };
}
