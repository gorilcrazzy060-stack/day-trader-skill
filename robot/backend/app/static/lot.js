/* Al / Sat: altın, Bitcoin, S&P 500 için lotlu sanal işlem. Ayrı sanal hesap; robotların hesabına dokunmaz. */
const LT = { d: null, sel: "btc", lot: 0.1, t: null };
const usd = (v) => (v > 0 ? "+" : v < 0 ? "-" : "") + num(Math.abs(v)) + " $";
const ltItem = (id) => LT.d.items.find((x) => x.id === (id || LT.sel));
const ltNum = (s) => { s = String(s).trim(); return parseFloat(s.includes(",") ? s.replace(/\./g, "").replace(",", ".") : s); };
const ltRaw = (v) => v.toFixed(2).replace(".", ",");
const ltWhen = (t) => new Date(t * 1000).toLocaleString("tr-TR", { weekday: "long", hour: "2-digit", minute: "2-digit" });
async function pageAlsat() { setMain(`<div class="ap"><div class="ap-top"><h1>Al / Sat</h1></div><div id="lt">${loading}</div></div>`); await lotMount(); }
async function lotMount() {
  clearInterval(LT.t); LT.sig = null; await lotLoad();
  LT.t = setInterval(() => { if (!$("#lt")) return clearInterval(LT.t); if (!document.hidden) lotLoad(); }, 5000);
}
async function lotLoad() {
  if (LT.busy) return; LT.busy = true;
  try { const first = !LT.d; LT.d = await api("/lot"); if (first && !ltItem().live) LT.sel = (LT.d.items.find((x) => x.live) || LT.d.items[0]).id; if ($("#lt")) lotPaint(); }
  catch (e) { if ($("#lt") && !LT.sig) fail("#lt", e, lotMount); } finally { LT.busy = false; }
}
function lotPaint() {
  const h = $("#lt"), d = LT.d, it = ltItem(), sig = JSON.stringify([LT.sel, LT.lot, d.items.map((x) => [x.open, x.live, !x.mid]), d.open.map((p) => p.id), d.closed.map((p) => p.id)]);
  if (LT.sig === sig) return lotNums(); LT.sig = sig;
  const note = d.simulated ? "Simülasyon: fiyatlar gerçek değil" : it.live ? (it.id === "gold" ? "Canlı. Altın fiyatı kaynakta birkaç dakika gecikebilir." : "Canlı fiyat") : it.open ? "Canlı fiyat bekleniyor" : `Piyasa kapalı${it.opens_ts ? `. Açılış: ${ltWhen(it.opens_ts)}` : ""}`;
  h.innerHTML = `<div class="lt-tabs" role="group" aria-label="Ürün">${d.items.map((x) => `<button type="button" data-i="${x.id}" aria-pressed="${x.id === LT.sel}"><b>${esc(x.name)}</b><small data-mid="${x.id}">${x.mid ? num(x.mid) : "—"}</small></button>`).join("")}</div>
  <p class="lt-note ${it.live && !d.simulated ? "on" : ""}"><i></i>${note}</p>
  <div class="lt-lot"><button type="button" data-d="-0.05" aria-label="Lotu azalt">−</button><label><span>Lot</span><input id="lt-lot" inputmode="decimal" value="${ltRaw(LT.lot)}" aria-describedby="lt-size"></label><button type="button" data-d="0.05" aria-label="Lotu artır">+</button></div>
  <div class="lt-chips" role="group" aria-label="Hazır lotlar">${d.lots.map((l) => `<button type="button" data-l="${l}" aria-pressed="${l === LT.lot}">${num(l)}</button>`).join("")}</div>
  <p class="lt-size" id="lt-size"></p>
  <div class="lt-go"><button type="button" class="s" data-side="sell" ${it.live ? "" : "disabled"}><span>SAT</span><b data-q="bid"></b></button><button type="button" class="b" data-side="buy" ${it.live ? "" : "disabled"}><span>AL</span><b data-q="ask"></b></button></div>
  <section class="lt-acc"><dl><div><dt>Lot hesabı (sanal)</dt><dd data-a="equity"></dd></div><div><dt>Açık kâr</dt><dd data-a="pnl"></dd></div><div><dt>Boşta</dt><dd data-a="free"></dd></div></dl></section>
  <h2>Açık işlemler${d.open.length ? ` (${d.open.length})` : ""}</h2>${d.open.map((p) => `<div class="lt-p" data-p="${p.id}"><div class="h"><span><b>${p.side === "long" ? "AL" : "SAT"} ${num(p.lot)} ${esc(p.name)}</b><small>${price(p.entry)} → <span class="m"></span></small></span><b class="g"></b></div><div class="w" aria-hidden="true"><i></i></div><div class="f"><small>SL ${price(p.stop)}</small><small>TP ${price(p.target)}</small></div><button type="button" class="btn" data-c="${p.id}">Kapat</button></div>`).join("") || `<p class="muted">Açık işlem yok.</p>`}
  ${d.closed.length ? `<h2>Kapananlar</h2>${d.closed.slice(0, 10).map((p) => `<div class="lt-c"><span><b>${p.side === "long" ? "AL" : "SAT"} ${num(p.lot)} ${esc(p.name)}</b><small>${{ hedef: "TP geldi", stop: "SL geldi", teminat: "Teminat bitti" }[p.reason] || "Elle kapatıldı"}, ${ago(p.closed_ts)}</small></span><b class="${cls(p.pnl)}">${usd(p.pnl)}</b></div>`).join("")}${d.open.length ? "" : `<button type="button" class="bd-re" id="lt-reset">Lot hesabını sıfırla</button>`}` : ""}
  <p class="muted">Sanal para, 1:${d.leverage} kaldıraç. Bu hesap robotların hesabından ayrıdır.</p>`;
  h.querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => { LT.sel = b.dataset.i; lotPaint(); }));
  const set = (v) => { LT.lot = Math.min(d.lot_max, Math.max(d.lot_min, Math.round((Number.isFinite(v) ? v : LT.lot) * 100) / 100)); $("#lt-lot").value = ltRaw(LT.lot); h.querySelectorAll("[data-l]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.l === LT.lot))); LT.sig = LT.sig && JSON.stringify(Object.assign(JSON.parse(LT.sig), { 1: LT.lot })); lotNums(); };
  h.querySelectorAll("[data-l]").forEach((b) => (b.onclick = () => set(+b.dataset.l))); h.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => set(LT.lot + +b.dataset.d)));
  $("#lt-lot").onchange = (e) => set(ltNum(e.target.value));
  h.querySelectorAll("[data-side]").forEach((b) => (b.onclick = () => { set(ltNum($("#lt-lot").value)); lotSheet(b.dataset.side); }));
  h.querySelectorAll("[data-c]").forEach((b) => (b.onclick = async () => { if (!b.dataset.ok) { b.dataset.ok = 1; b.textContent = "Emin misin? Kapat"; b.classList.add("danger"); return; } b.disabled = true; try { const c = await api("/lot/close/" + b.dataset.c, { method: "POST" }); toast(`${c.name} kapandı: ${usd(c.pnl)}`, "ok"); await lotLoad(); } catch (e) { b.disabled = false; toast(e.message, "bad"); } }));
  if ($("#lt-reset")) $("#lt-reset").onclick = () => { const s = sheet(`<h2>Lot hesabı sıfırlansın mı?</h2><p class="muted">Bakiye 100.000 $ olur, kapanan lot işlemleri silinir. Robotların hesabı değişmez.</p><button type="button" class="btn danger yd-w" id="lt-r2">Sıfırla</button><button type="button" class="btn yd-w" data-x>Vazgeç</button>`); $("#lt-r2").onclick = async () => { try { await api("/lot/reset", { method: "POST", body: { confirm: "SIFIRLA" } }); s.close(); lotLoad(); } catch (e) { toast(e.message, "bad"); } }; };
  lotNums();
}
function lotNums() {
  const h = $("#lt"), d = LT.d, it = ltItem(); if (!h || !d) return; const put = (s, v, c) => { const e = h.querySelector(s); if (e && e.textContent !== v) e.textContent = v; if (e && c != null) e.className = c; };
  d.items.forEach((x) => put(`[data-mid="${x.id}"]`, x.mid ? num(x.mid) : "—")); put('[data-q="bid"]', it.bid ? num(it.bid) : "—"); put('[data-q="ask"]', it.ask ? num(it.ask) : "—");
  const q = LT.lot * it.contract; put("#lt-size", it.unit === "$/puan" ? `1 puan oynarsa ${num(q)} $. Teminat ${it.mid ? num((it.mid * q) / d.leverage) : "—"} $` : `Fiyat 1 $ oynarsa ${num(q)} $. Teminat ${it.mid ? num((it.mid * q) / d.leverage) : "—"} $`);
  const pn = d.open.reduce((a, p) => a + p.pnl, 0), eq = d.account.balance + pn; put('[data-a="equity"]', num(eq)); put('[data-a="pnl"]', usd(pn), cls(pn)); put('[data-a="free"]', num(eq - d.account.margin));
  d.open.forEach((p) => { const w = `[data-p="${p.id}"] `; put(w + ".g", usd(p.pnl), "g " + cls(p.pnl)); put(w + ".m", price(p.mark)); const i = h.querySelector(w + ".w i"); if (i) i.style.left = posAt(p, p.mark) + "%"; });
}
/* canlı fiyat: sunucu ya da borsadan gelen her tick ekrandaki AL/SAT fiyatını ve açık kârı günceller */
function lotTick(px) {
  if (!LT.d || !px || !$("#lt")) return; let hit = false;
  LT.d.items.forEach((x) => { const v = px[x.key]; if (!v || !x.open) return; hit = true; x.mid = v[0]; x.bid = v[0] * (1 - x.half / 1e4); x.ask = v[0] * (1 + x.half / 1e4); LT.d.open.forEach((p) => { if (p.item !== x.id) return; p.mark = p.side === "long" ? x.bid : x.ask; p.pnl = (p.mark - p.entry) * p.qty * (p.side === "long" ? 1 : -1); }); });
  if (hit) { lotNums(); LT.sheet?.(); }
}
function lotSheet(side) {
  const it = ltItem(), buy = side === "buy", k = buy ? 1 : -1, qty = LT.lot * it.contract, lot = LT.lot, ref = Date.now().toString(36) + Math.random().toString(36).slice(2, 8), e0 = buy ? it.ask : it.bid;
  const s = sheet(`<h2>${buy ? "AL" : "SAT"} ${num(lot)} lot ${esc(it.name)}</h2><p class="muted">Fiyat ${buy ? "yükselirse" : "düşerse"} kazanırsın. Şu anki fiyat <b id="lt-e"></b></p>
  <form id="lt-f"><label for="lt-tp">Kâr al (TP)</label><div class="lt-in"><input id="lt-tp" inputmode="decimal" autocomplete="off" value="${ltRaw(e0 * (1 + (k * it.tp) / 100))}"><b class="up" id="lt-g"></b></div><label for="lt-sl">Zarar durdur (SL)</label><div class="lt-in"><input id="lt-sl" inputmode="decimal" autocomplete="off" value="${ltRaw(e0 * (1 - (k * it.sl) / 100))}"><b class="down" id="lt-l"></b></div>
  <p class="lt-err" id="lt-x" role="alert"></p><button class="btn yd-w lt-ok ${buy ? "b" : "s"}">${buy ? "AL" : "SAT"}, işlemi aç</button></form><button type="button" class="btn yd-w" data-x>Vazgeç</button>`, () => (LT.sheet = null));
  const calc = () => { const x = ltItem(it.id), en = buy ? x.ask : x.bid; $("#lt-e").textContent = num(en); const g = (ltNum($("#lt-tp").value) - en) * k * qty, l = (ltNum($("#lt-sl").value) - en) * k * qty; $("#lt-g").textContent = Number.isFinite(g) ? usd(g) : "—"; $("#lt-g").className = cls(g); $("#lt-l").textContent = Number.isFinite(l) ? usd(l) : "—"; $("#lt-l").className = cls(l); };
  LT.sheet = calc; calc(); $("#lt-f").oninput = () => { $("#lt-x").textContent = ""; calc(); };
  $("#lt-f").onsubmit = async (e) => { e.preventDefault(); const b = e.target.querySelector("button"); b.disabled = true; try { const p = await api("/lot/open", { method: "POST", body: { item: it.id, side, lot, tp: ltNum($("#lt-tp").value), sl: ltNum($("#lt-sl").value), ref } }); s.close(); toast(`İşlem açıldı: ${num(p.entry)}`, "ok"); await lotLoad(); } catch (er) { b.disabled = false; $("#lt-x").textContent = er.message; } };
}
