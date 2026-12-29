/* Beceriler: açık kaynak analiz yöntemleri, uygulamanın verisiyle çalışır. Yalnız yorum yapar, işlem açmaz. */
const BC = { d: null, mk: [], q: "", market: "crypto", symbol: "BTC/USDT" };
const bcKey = (s) => String(s).toLocaleLowerCase("tr");
async function pageBeceri() {
  setMain(`<div class="ap"><div class="ap-top"><h1>Beceriler</h1></div><div id="bc">${loading}</div></div>`);
  try { const [d, m] = await Promise.all([api("/skills"), api("/markets")]); BC.d = d; BC.mk = m.markets || m; if ($("#bc")) bcPaint(); } catch (e) { if ($("#bc")) fail("#bc", e, pageBeceri); }
}
function bcPaint() {
  const d = BC.d;
  $("#bc").innerHTML = `<p class="muted">${d.skills.length} analiz yöntemi. Birini seç, varlığını söyle, yapay zekâ o yöntemle yorumlasın. İşlem açmaz.</p>
  ${d.ai.enabled ? `<p class="muted">Bugün ${d.ai.used_today}/${d.ai.daily_limit} yorum kullanıldı.</p>` : `<div class="bc-off"><b>Yorum şu an kapalı</b><p>${esc(d.ai.hint)}</p></div>`}
  <label class="bc-s" for="bc-q">Beceri ara</label><input id="bc-q" type="search" autocomplete="off" placeholder="Örnek: temettü, risk, bilanço" value="${esc(BC.q)}"><div id="bc-l"></div>`;
  $("#bc-q").oninput = (e) => { BC.q = e.target.value; bcList(); };
  $("#bc-l").onclick = (e) => { const b = e.target.closest("[data-id]"); if (b) bcOpen(b.dataset.id); };
  bcList();
}
function bcList() {
  const q = bcKey(BC.q.trim()), hit = (s) => !q || bcKey(`${s.name} ${s.desc} ${s.id}`).includes(q);
  $("#bc-l").innerHTML = BC.d.cats.map((c) => { const r = BC.d.skills.filter((s) => s.cat === c.id && (hit(s) || bcKey(c.name).includes(q)));
    return r.length ? `<details ${q ? "open" : ""}><summary>${esc(c.name)}<small>${r.length}</small></summary>${r.map((s) => `<button type="button" class="bc-r" data-id="${esc(s.id)}"><span><b>${esc(s.name)}</b><small>${esc(s.desc)}</small></span>${ik("caret-right")}</button>`).join("")}</details>` : ""; }).join("") || `<div class="ap-empty">Bu kelimeyle beceri yok.</div>`;
}
function bcOpen(id) {
  const s = BC.d.skills.find((x) => x.id === id), on = BC.d.ai.enabled, p = BC.d.packs[s.pack], syms = (m) => (BC.mk.find((x) => x.id === m)?.instruments || []).map((i) => i.symbol);
  const w = sheet(`<h2>${esc(s.name)}</h2><p class="muted">${esc(s.desc)}</p>
  <form class="bc-f" id="bc-f"><label for="bc-m">Piyasa</label><select id="bc-m">${BC.mk.map((m) => `<option value="${esc(m.id)}" ${m.id === BC.market ? "selected" : ""}>${esc(m.name || m.id)}</option>`).join("")}</select>
  <label for="bc-y">Varlık</label><select id="bc-y"></select><label for="bc-a">Sorun (istersen)</label><input id="bc-a" maxlength="600" autocomplete="off">
  <button class="btn primary yd-w" ${on ? "" : "disabled"}>${on ? "Yorumla" : "Yorum için anahtar gerekiyor"}</button></form><div id="bc-o" aria-live="polite"></div>
  <details class="bc-t"><summary>Yöntemin aslını oku (İngilizce)</summary><pre id="bc-x">Yükleniyor</pre></details>
  <p class="muted">Kaynak: <a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.author)}</a>, MIT lisansı. Yatırım tavsiyesi değildir.</p><button type="button" class="btn yd-w" data-x>Kapat</button>`);
  const $w = (q) => w.el.querySelector(q), m = $w("#bc-m"), y = $w("#bc-y"), o = $w("#bc-o"), fill = () => { y.innerHTML = syms(m.value).map((x) => `<option ${x === BC.symbol ? "selected" : ""}>${esc(x)}</option>`).join(""); };
  fill(); m.onchange = fill;
  $w(".bc-t").ontoggle = async (e) => { if (!e.target.open || e.target.dataset.ok) return; e.target.dataset.ok = 1; try { $w("#bc-x").textContent = (await api("/skills/" + id)).text; } catch (er) { delete e.target.dataset.ok; $w("#bc-x").textContent = er.message; } };
  $w("#bc-f").onsubmit = async (e) => { e.preventDefault(); const b = $w("#bc-f button"); BC.market = m.value; BC.symbol = y.value; b.disabled = true; o.innerHTML = `<p class="muted">Yorumlanıyor, 10-40 saniye sürebilir.</p>`;
    try { const r = await api(`/skills/${id}/run`, { method: "POST", body: { market: BC.market, symbol: BC.symbol, question: $w("#bc-a").value } }); BC.d.ai.used_today++; o.innerHTML = `<div class="bc-a"><b>${esc(r.symbol)}</b>${r.simulated ? `<p class="warn">Simülasyon verisi, fiyat gerçek değil.</p>` : ""}<p>${esc(r.answer)}</p></div>`; }
    catch (er) { o.innerHTML = `<p class="bc-e" role="alert">${esc(er.message)}</p>`; } b.disabled = false; };
}
