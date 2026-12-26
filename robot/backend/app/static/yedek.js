/* Yedek: hesap, işlemler ve robot ayarları. Her gün kendiliğinden bu telefona kaydedilir; istenirse dosya olarak iCloud'a da konur.
   Ücretsiz veritabanı yenilenince (süresi dolunca) telefondaki yedek tek dokunuşla geri yüklenir. Şifre yedeğe girmez. */
const YD = { info: null, text: null, offer: null, keep: 7, every: 20 * 3600e3 };
function ydDb() { return new Promise((ok, no) => { const q = indexedDB.open("gat-yedek", 1); q.onupgradeneeded = () => q.result.createObjectStore("y", { keyPath: "id" }); q.onsuccess = () => ok(q.result); q.onerror = () => no(q.error); }); }
async function ydTx(mode, fn) { const db = await ydDb(); try { return await new Promise((ok, no) => { const t = db.transaction("y", mode), q = fn(t.objectStore("y")); t.oncomplete = () => ok(q?.result); t.onerror = t.onabort = () => no(t.error); }); } finally { db.close(); } }
const ydList = async () => (await ydTx("readonly", (s) => s.getAll())).sort((a, b) => b.ts - a.ts);
/* aynı güne tek yedek; hesap başına son 7 gün. Başka (eski) hesabın yedekleri yeni hesabınkiler gelince silinmez. */
async function ydSave(text) {
  const b = JSON.parse(text), ts = b.created_ts * 1000, id = b.summary.account + "|" + new Date(ts).toLocaleDateString("sv-SE");
  await ydTx("readwrite", (s) => s.put({ id, ts, acc: b.summary.account, sum: b.summary, text })); navigator.storage?.persist?.().catch(() => {});
  const old = (await ydList()).filter((x) => x.acc === b.summary.account).slice(YD.keep); if (old.length) await ydTx("readwrite", (s) => { old.forEach((x) => s.delete(x.id)); });
}
async function ydPull() { YD.text = JSON.stringify(await api("/backup")); await ydSave(YD.text); return YD.text; }
/* sunucudaki hesap boşsa ve telefonda dolu bir yedek varsa geri yükleme önerilir */
function ydOffer(rows) { const i = YD.info; return i && !i.positions ? rows.find((x) => x.acc !== i.account && x.sum.positions && localStorage.getItem("gat_yd_no") !== x.id) || null : null; }
async function ydAuto() {
  if (window.__DEMO || document.hidden || !state.token) return;
  try { YD.info = await api("/backup/info"); const rows = await ydList(), last = rows.find((x) => x.acc === YD.info.account); if (!last || Date.now() - last.ts > YD.every) await ydPull(); YD.offer = ydOffer(await ydList()); yedekBanner(); }
  catch (e) { console.warn("yedek alınamadı:", e.message); }
}
function yedekInit() { clearInterval(YD.t); YD.t = setInterval(ydAuto, 3600e3); setTimeout(ydAuto, 5000); }
const ydDate = (ts) => new Date(ts).toLocaleString("tr-TR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const ydSum = (s) => `${s.positions} işlem, bakiye ${num(s.balance)}`;
function yedekBanner() {
  const h = $("#yd-ban"); if (!h) return; const i = YD.info, o = YD.offer, late = i?.hosted && i.db_days_left <= 7; h.hidden = !(o || late); if (h.hidden) return;
  h.innerHTML = o ? `<b>Telefonunda yedeğin var</b><p>${ydDate(o.ts)}: ${ydSum(o.sum)}. Bu hesap boş görünüyor.</p><div><button type="button" class="btn primary" id="yd-y">Geri yükle</button><button type="button" class="btn" id="yd-n">Gerek yok</button></div>`
    : `<b>${i.db_days_left ? `Veritabanı yaklaşık ${i.db_days_left} gün sonra doluyor` : "Veritabanının süresi dolmak üzere"}</b><p>Ücretsiz plandaysan yedeğini şimdi dosya olarak da kaydet.</p><div><a class="btn primary" href="#/yedek">Yedeğe git</a></div>`;
  if (o) { $("#yd-y").onclick = () => ydAsk(o.text); $("#yd-n").onclick = () => { localStorage.setItem("gat_yd_no", o.id); YD.offer = null; yedekBanner(); }; }
}
/* geri yükleme: önce ne olacağı söylenir, şimdiki durum da telefona kaydedilir, sonra değiştirilir */
function ydAsk(text) {
  let b; try { b = JSON.parse(text); } catch { /* aşağıda söylenir */ } if (b?.format !== "gat-yedek" || !b.summary) return toast("Bu dosya bir CRAZZYGORİLLA yedeği değil", "bad");
  const s = sheet(`<h2>Geri yüklensin mi?</h2><p><b>${ydDate(b.created_ts * 1000)}</b><br>${esc(ydSum(b.summary))}</p><p class="muted">Şimdiki sanal hesap, işlemler ve robot ayarları bu yedekle değişir. Şimdiki hal önce telefonuna kaydedilir. Giriş şifren değişmez.</p><button type="button" class="btn primary yd-w" id="yd-go">Geri yükle</button><button type="button" class="btn yd-w" data-x>Vazgeç</button>`);
  $("#yd-go").onclick = async (e) => {
    const k = e.currentTarget; k.disabled = true; k.textContent = "Yükleniyor…";
    try {
      const now = JSON.stringify(await api("/backup")), n = JSON.parse(now); await ydTx("readwrite", (st) => st.put({ id: "once|" + n.summary.account, ts: n.created_ts * 1000, acc: n.summary.account, sum: n.summary, text: now, before: true }));
      const r = await api("/backup/restore", { method: "POST", body: { confirm: "GERI-YUKLE", backup: b } }); s.close(); YD.offer = null; YD.info = { ...YD.info, ...r.summary }; toast(`Geri yüklendi: ${ydSum(r.summary)}`, "ok"); route();
    } catch (er) { k.disabled = false; k.textContent = "Geri yükle"; toast(er.message, "bad"); }
  };
}
async function pageYedek() {
  setMain(`<div class="ap yd"><div class="ap-top"><h1>Yedek</h1></div><section class="yd-now" id="yd-now">${loading}</section>
  <button type="button" class="btn primary yd-w" id="yd-file" disabled>Dosya olarak kaydet</button><p class="muted">iPhone'da açılan menüden <b>Dosyalara Kaydet</b>'i, sonra iCloud Drive'ı seç. Telefonun değişse bile yedeğin durur.</p>
  <label class="btn yd-w yd-in">Dosyadan geri yükle<input type="file" id="yd-inp" aria-label="Yedek dosyası seç"></label>
  <h2>Telefondaki yedekler</h2><div id="yd-list">${loading}</div><p class="muted">Uygulamayı açtığın her gün kendiliğinden yenilenir. Sanal hesap, işlemler, robot ayarları ve alarmlar kaydedilir. Şifren yedeğe girmez.</p></div>`);
  $("#yd-inp").onchange = async (e) => { const f = e.target.files[0]; e.target.value = ""; if (!f) return; if (f.size > 7.5e6) return toast("Dosya çok büyük", "bad"); ydAsk(await f.text()); };
  try {
    const [info] = await Promise.all([api("/backup/info"), ydPull()]); YD.info = info; if (!here("#/yedek")) return;
    $("#yd-now").innerHTML = `<b>Yedeğin güncel</b><span>${esc(ydSum(JSON.parse(YD.text).summary))}</span>${info.hosted ? `<span>${info.db_days_left ? `Ücretsiz veritabanının bitmesine yaklaşık ${info.db_days_left} gün var` : "Ücretsiz veritabanının süresi dolmak üzere"}</span>` : ""}`;
    const b = $("#yd-file"); b.disabled = false; b.onclick = ydFile;      // dosya önceden hazır: iPhone paylaşma menüsünü yalnız dokunuş anında açar
  } catch (e) { if (here("#/yedek")) $("#yd-now").innerHTML = `<b>Yedek alınamadı</b><span>${esc(e.message)}</span>`; }
  ydRows();
}
async function ydRows() {
  let rows = []; try { rows = await ydList(); } catch { /* özel sekmede depolama kapalı olabilir */ } const h = $("#yd-list"); if (!h) return;
  h.innerHTML = rows.length ? rows.map((x, i) => `<button type="button" class="ap-set" data-i="${i}">${ik("clock-counter-clockwise")}<span><b>${ydDate(x.ts)}</b><small>${x.before ? "Geri yüklemeden önceki hal, " : ""}${esc(ydSum(x.sum))}</small></span>${ik("caret-right")}</button>`).join("") : `<div class="ap-empty">Bu telefonda henüz yedek yok.</div>`;
  h.onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) ydAsk(rows[+b.dataset.i].text); };
}
async function ydFile() {
  const name = `crazzygorilla-yedek-${new Date().toLocaleDateString("sv-SE")}`, js = new File([YD.text], name + ".json", { type: "application/json" }), tx = new File([YD.text], name + ".txt", { type: "text/plain" });
  const f = [js, tx].find((x) => { try { return navigator.canShare?.({ files: [x] }); } catch { return false; } });
  if (f && matchMedia("(pointer:coarse)").matches) { try { await navigator.share({ files: [f] }); toast("Dosya hazırlandı", "ok"); return; } catch (e) { if (e.name === "AbortError") return; } }
  const a = document.createElement("a"); a.href = URL.createObjectURL(js); a.download = js.name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
