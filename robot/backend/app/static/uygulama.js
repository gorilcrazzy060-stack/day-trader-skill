/* Uygulama ekranları: Bugün, Piyasa, Robotlar, İşlemler, Ayarlar. Sayfa kabuğu hemen gelir, bölümler kendi verisiyle dolar. */
const APP = { rb: null, tr: null, mk: "crypto", q: "", seg: "open", sp: {} };
const rFace = (r, i) => `robot-${r.id === "co:amd" ? 11 : r.id === "co:nvda" ? 12 : i % 11}.jpg`;
const TONE = { ready: ["ok", "Çalışıyor"], wait: ["wait", "Bekliyor"], off: ["off", "Kapalı"], unset: ["off", "Kurulmadı"], halted: ["bad", "Durdu"] };
const signed = (v, d = 2) => (v > 0 ? "+" : "") + num(v, d);
const here = (r) => state.route === r;
function spark(a, w = 74, h = 28) {
  if (!a || a.length < 3) return `<span class="sp0"></span>`;
  const lo = Math.min(...a), hi = Math.max(...a), k = hi - lo || 1, up = a[a.length - 1] >= a[0];
  const p = a.map((v, i) => `${((i / (a.length - 1)) * w).toFixed(1)},${(h - 2 - ((v - lo) / k) * (h - 4)).toFixed(1)}`).join(" ");
  return `<svg class="spk ${up ? "up" : "down"}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><polygon points="0,${h} ${p} ${w},${h}"/><polyline points="${p}"/></svg>`;
}
/* alttan açılan panel */
function sheet(html, onclose) {
  $("#ap-sheet")?.remove(); const back = document.activeElement;
  document.body.insertAdjacentHTML("beforeend", `<div class="ap-sheet" id="ap-sheet"><div class="ap-sh" role="dialog" aria-modal="true" tabindex="-1">${html}</div></div>`);
  const s = $("#ap-sheet"), close = () => { s.remove(); document.removeEventListener("keydown", esc_); back?.focus?.({ preventScroll: true }); onclose?.(); }, esc_ = (e) => e.key === "Escape" && close();
  s.onclick = (e) => { if (e.target === s || e.target.closest("[data-x]")) close(); }; document.addEventListener("keydown", esc_); s.firstChild.focus();
  return { el: s, close };
}
const stateNote = (lv) => !lv ? "" : lv.state === "live" ? `<span class="ap-live on"><i></i>Canlı, ${lv.fresh} varlık izleniyor</span>` : lv.state === "sim" ? `<span class="ap-live"><i></i>Simülasyon: fiyatlar gerçek değil</span>` : `<span class="ap-live"><i></i>${lv.error ? "Fiyat kaynağı yanıt vermiyor, yeniden deneniyor" : "Sunucu uyanıyor, canlı fiyatlar birazdan gelecek"}</span>`;
const fail = (sel, e, retry) => { const el = $(sel); if (el) el.innerHTML = `<div class="ap-empty ap-err">Yüklenemedi: ${esc(e.message || e)} <button class="btn small" type="button">Tekrar dene</button></div>`; const b = $(sel + " .ap-empty button"); if (b) b.onclick = retry; };
const loading = `<div class="ap-load"></div>`;

/* ---------- ortak veri ---------- */
async function appRobots() { return (APP.rb = await api("/app/robots")); }
async function appTrades() { return (APP.tr = await api("/trades")); }
function appRefresh(ms) { clearTimeout(APP.t); APP.t = setTimeout(appFill, ms); }
function appFill() {
  const r = state.route; clearTimeout(APP.t);
  if (!["#/bugun", "#/robotlar", "#/islemler", "#/piyasa"].includes(r) || !state.token) return;
  if (!document.hidden) {
    if (r === "#/bugun") { bugunMoney(); bugunRobots(); bugunPrices(); bugunPulse(); bugunCal(); }
    if (r === "#/robotlar" && !$("#ap-sheet")) robPaint();
    if (r === "#/islemler" && !$("#ap-sheet")) islPaint();
    if (r === "#/piyasa") piyPaint();
  }
  APP.t = setTimeout(appFill, 20000);
}
/* canlı fiyat gelince açık işlemlerin kâr/zararı anında güncellenir */
function appTick(prices) {
  lotTick(prices);
  if (!APP.tr || !prices) return; let hit = false;
  APP.tr.rows.forEach((p) => { if (p.status !== "open") return; const v = prices[p.market + ":" + p.symbol]; if (!v) return; const g = (v[0] - p.entry) * p.qty * (p.side === "long" ? 1 : -1); APP.tr.delta = (APP.tr.delta || 0) + g - p.pnl; p.pnl = g; p.mark = v[0]; p.pnl_pct = (g / (p.entry * p.qty)) * 100; hit = true;
    document.querySelectorAll(`[data-pos="${p.id}"]`).forEach((el) => { const n = el.querySelector(".tpl"); if (n) { n.textContent = signed(g); n.className = "tpl " + cls(g); } const q = el.querySelector(".tq"); if (q) q.textContent = pct(p.pnl_pct); const k = el.querySelector(".tk"); if (k) k.style.left = posAt(p, v[0]) + "%"; const c = el.querySelector(".tc"); if (c) c.textContent = price(v[0]); }); });
  const e = $("#ap-eq"); if (hit && e) roll(e, APP.tr.account.equity + APP.tr.delta, num);
}
const posAt = (p, v) => { const a = Math.min(p.stop, p.target), b = Math.max(p.stop, p.target), x = ((v - a) / (b - a || 1)) * 100; return Math.max(0, Math.min(100, p.side === "long" ? x : 100 - x)).toFixed(1); };
const tradeCard = (p) => `<button type="button" class="ap-tr" data-pos="${p.id}"><span class="t1"><b>${esc(p.symbol)}</b><small>${p.side === "long" ? "Alış" : "Satış"} · ${p.source === "robot" || p.robot ? "robot açtı" : "sen açtın"}${p.data_source === "simulated" ? " · simülasyon fiyatı" : ""}</small></span><span class="t2"><b class="tpl ${cls(p.pnl)}">${signed(p.pnl)}</b><small class="tq">${pct(p.pnl_pct)}</small></span><span class="tb" aria-hidden="true"><i style="left:${posAt(p, p.entry)}%"></i><u class="tk" style="left:${posAt(p, p.mark)}%"></u></span><span class="t3"><small>Stop ${price(p.stop)}</small><small class="tc">${price(p.mark)}</small><small>Hedef ${price(p.target)}</small></span></button>`;
function bindTrades(sel) { document.querySelectorAll(sel + " .ap-tr").forEach((b) => (b.onclick = () => tradeSheet(+b.dataset.pos))); }
function tradeSheet(id) {
  const p = APP.tr.rows.find((x) => x.id === id && x.status === "open"); if (!p) return;
  const s = sheet(`<h2>${esc(p.symbol)}</h2><p class="muted">${esc(p.name || "")}, ${ago(p.opened_ts)} açıldı. Sanal işlem.</p>
  <dl class="ap-dl"><dt>Kâr / zarar</dt><dd class="${cls(p.pnl)}">${signed(p.pnl)} ${esc(p.currency || "")} (${pct(p.pnl_pct)})</dd><dt>Miktar</dt><dd>${num(p.qty, p.qty % 1 ? 4 : 0)}</dd><dt>Giriş</dt><dd>${price(p.entry)}</dd><dt>Şu an</dt><dd>${price(p.mark)}</dd><dt>Stop</dt><dd class="down">${price(p.stop)}</dd><dt>Hedef</dt><dd class="up">${price(p.target)}</dd></dl>
  <div class="ap-act"><a class="btn" data-x href="#/market/${esc(p.market)}/${encodeURIComponent(p.symbol)}">Grafiği aç</a><button class="btn danger" id="ap-cl" type="button">İşlemi kapat</button></div>`);
  s.el.querySelector("#ap-cl").onclick = async (e) => { const b = e.currentTarget; if (!b.dataset.ok) { b.dataset.ok = 1; b.textContent = "Emin misin? Kapat"; return; } b.disabled = true; try { const c = await api("/paper/close/" + id, { method: "POST" }); s.close(); toast(`${p.symbol} kapandı: ${signed(c.pnl)}`, "ok"); appFill(); } catch (er) { b.disabled = false; toast(er.message, "err"); } };
}

/* ---------- Bugün ---------- */
async function pageBugun() {
  setMain(`<div class="ap ap-home"><h1 class="m3-h1">Bugün</h1>
  <div id="yd-ban" class="yd-ban" hidden></div>
  <section class="ap-money" id="ap-money">${loading}</section>
  <a class="ap-desk" href="#/masa3d"><img src="goril-ekip.jpg" alt="" width="1000" height="848"><span><b>Çalışma Masası</b><small>12 ajan masada, 4 ekip arka ofiste. Açtığın anda kendiliğinden çalışır.</small></span></a>
  <section class="ap-a"><header><h2>Fiyatlar</h2><a href="#/piyasa">Hepsi</a></header><div class="ap-px" id="ap-px">${loading}</div></section>
  <section class="ap-nbs"><header><h2>Piyasa nabzı</h2><a href="#/piyasa">Hepsi</a></header><div class="nbs" id="ap-nb">${loading}</div></section>
  <section class="ap-cals"><header><h2>Ekonomik takvim</h2><small>Türkiye saati</small></header><div id="ap-cal">${loading}</div></section>
  <section class="ap-b"><header><h2>Robotlar</h2><a href="#/robotlar">Yönet</a></header><div id="ap-rb">${loading}</div></section>
  <section class="ap-c"><header><h2>Açık işlemler</h2><a href="#/islemler">Hepsi</a></header><div id="ap-tr">${loading}</div></section>
  <section class="ap-d"><header><h2>Haberler</h2><a href="#/news">Hepsi</a></header><div id="ap-nw">${loading}</div></section></div>`);
  yedekBanner(); bugunNews(); appFill();
}
function bugunMoney() {
  return swr("tr", "#ap-money", appTrades, (d) => { APP.tr = d; const a = d.account, all = a.equity - a.initial, op = d.rows.filter((r) => r.status === "open");
    const was = $("#ap-eq")?._v; if (put("#ap-money", `<small>Sanal hesabın</small><b class="ap-eq" id="ap-eq">${num(a.equity)}</b><div class="ap-day"><span>Bugün <b class="${cls(a.day_pnl)}">${signed(a.day_pnl)}</b></span><span>Toplam <b class="${cls(all)}">${signed(all)}</b></span></div>${eqCurve(d)}<div id="ap-lv">${stateNote(state.live)}</div>`)) { eqBind(); const e = $("#ap-eq"); if (was != null) { e._v = was; e.textContent = num(was); } roll(e, a.equity, num); }
    if (put("#ap-tr", op.length ? op.slice(0, 3).map(tradeCard).join("") : `<div class="ap-empty">Açık işlem yok. Robotları başlat ya da masadan bir plan onayla.</div>`)) bindTrades("#ap-tr");
  }, bugunMoney);
}
function bugunRobots() {
  return swr("rb", "#ap-rb", appRobots, (d) => { APP.rb = d; state.live = d.live; const lv = $("#ap-lv"); if (lv) lv.innerHTML = stateNote(d.live); const on = d.robots.filter((r) => r.enabled), pn = d.robots.reduce((s, r) => s + r.pnl, 0);
    put("#ap-rb", `<a class="ap-team" href="#/robotlar"><span class="ap-faces">${d.robots.map((r, i) => `<img src="${rFace(r, i)}" alt="" width="46" height="46" class="${TONE[r.state][0]}">`).join("")}</span><span class="ap-tl"><b>${on.length ? `${on.length} robot çalışıyor` : "Robotlar bekliyor"}</b><small>${on.length ? `Robotların kâr/zararı ${signed(pn)}` : "Başlatmak için dokun."}</small></span></a>${d.log.length ? `<div class="fls">${d.log.slice(0, 4).map(flowRow).join("")}</div>` : ""}`);
  }, bugunRobots);
}
async function appSparks(mk) { try { APP.sp[mk] = (await api("/app/sparks?market=" + encodeURIComponent(mk))).sparks; } catch { APP.sp[mk] = APP.sp[mk] || {}; } return APP.sp[mk]; }
function bugunPrices() {
  return swr("px", "#ap-px", async () => { const d = await quotes("crypto"); let ok = d.rows, sp = d.sparks; if (!ok.length) { ok = (await scanRows("crypto")).filter((r) => r.price != null); sp = await appSparks("crypto"); } return { ok, sp }; }, ({ ok, sp }) => {
    put("#ap-px", ok.length ? ok.slice(0, 8).map((r) => `<a href="#/market/crypto/${encodeURIComponent(r.symbol)}"><small>${esc(r.name || r.symbol)}</small>${spark(sp[r.symbol], 118, 34)}<b data-px="crypto:${esc(r.symbol)}">${price(r.price)}</b>${chgPill("crypto", r.symbol, r.change_pct)}</a>`).join("") : `<div class="ap-empty">Fiyat kaynağı şu an yanıt vermiyor. Kendiliğinden yeniden denenecek.</div>`);
  }, bugunPrices);
}
function bugunNews() {
  return swr("nw", "#ap-nw", () => api("/live-news?limit=4"), (d) => {
    put("#ap-nw", d.items.length ? d.items.map((n) => `<a class="ap-nw" ${/^https?:/.test(n.link) ? `href="${esc(n.link)}" target="_blank" rel="noopener noreferrer"` : 'href="#/news"'}><b>${esc(n.title)}</b><small>${esc(n.source)}, ${ago(n.ts)}</small></a>`).join("") : `<div class="ap-empty">Haber kaynaklarından henüz başlık gelmedi.</div>`);
  }, bugunNews);
}

/* ---------- Piyasa ---------- */
async function pagePiyasa() {
  if (!state.markets.some((m) => m.id === APP.mk)) APP.mk = state.markets[0].id;
  setMain(`<div class="ap"><div class="ap-top"><h1>Piyasa</h1><input id="ap-q" type="search" placeholder="Varlık ara" aria-label="Varlık ara" value="${esc(APP.q)}"></div><div class="ap-chips" id="ap-mk">${state.markets.map((m) => `<button type="button" data-m="${esc(m.id)}" aria-pressed="${m.id === APP.mk}">${esc(m.short || m.name)}</button>`).join("")}</div><div id="ap-list">${loading}</div></div>`);
  $("#ap-mk").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; APP.mk = b.dataset.m; document.querySelectorAll("#ap-mk button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); $("#ap-list").innerHTML = loading; appFill(); };
  $("#ap-q").oninput = (e) => { APP.q = e.target.value; piyDraw(); }; appFill();
}
async function piyPaint() {
  const mk = APP.mk, mine = () => here("#/piyasa") && mk === APP.mk;
  try { /* önce hazır fiyatlar, sonra taramanın sinyalleri; fiyat ve yüzde hep canlı akıştan */
    const c0 = scanCache[mk]; if (c0 && $("#ap-list .ap-load")) { APP.rows = c0.rows; piyDraw(); } const d = await quotes(mk); if (!mine()) return; APP.sp[mk] = d.sparks; if (d.rows.length && !scanCache[mk]) { APP.rows = d.rows; piyDraw(); }
    const rows = await scanRows(mk), q = Object.fromEntries(d.rows.map((r) => [r.symbol, r])); if (!mine()) return;
    APP.rows = rows.map((r) => { const v = q[r.symbol]; return v ? { ...r, price: v.price, change_pct: v.change_pct ?? r.change_pct } : r; }); if (!d.rows.length) await appSparks(mk); if (mine()) piyDraw();
  } catch (e) { if (mine()) fail("#ap-list", e, piyPaint); }
}
function piyDraw() {
  const mk = APP.mk, el = $("#ap-list"), q = APP.q.trim().toLocaleLowerCase("tr"), m = state.markets.find((x) => x.id === mk); if (!el || !APP.rows) return;
  const all = APP.rows.filter((r) => r.price != null), rows = all.filter((r) => !q || (r.symbol + " " + (r.name || "")).toLocaleLowerCase("tr").includes(q)), c = scanCache[mk], so = APP.sort || "all"; if (so !== "all") rows.sort((a, b) => (so === "up" ? 1 : -1) * ((b.change_pct ?? 0) - (a.change_pct ?? 0)));
  const br = breadth(all); if (!put(el, `<p class="ap-sub">${esc(m.name)}, piyasa ${(c ? c.open : m.status?.open) ? "açık" : "kapalı"}${all.some((r) => r.simulated) ? ". Simülasyon fiyatları" : ""}</p>${br.n ? breadthBar(br) + `<div class="nb-t" style="margin-top:7px"><b class="up">${br.up} yükselen</b><b class="down">${br.dn} düşen</b></div>` : ""}<div class="ap-sort">${[["all", "Hepsi"], ["up", "Çok yükselen"], ["down", "Çok düşen"]].map(([k, t]) => `<button type="button" data-so="${k}" aria-pressed="${so === k}">${t}</button>`).join("")}</div>` + (rows.length ? `<div class="ap-rows">${rows.map((r) => `<a class="ap-row" href="#/market/${esc(mk)}/${encodeURIComponent(r.symbol)}"><span class="n"><b>${esc(r.symbol)}</b><small>${esc(r.name || "")}</small></span>${spark(APP.sp[mk]?.[r.symbol])}<span class="p"><b data-px="${esc(mk)}:${esc(r.symbol)}">${price(r.price)}</b>${chgPill(mk, r.symbol, r.change_pct)}</span><span class="s ${r.action === "BUY" ? "up" : r.action === "SELL" ? "down" : ""}">${esc(r.action_label || "")}</span></a>`).join("")}</div>` : `<div class="ap-empty">${q && all.length ? "Bu isimde varlık yok." : "Bu piyasanın fiyatı şu an gelmiyor. Kendiliğinden yeniden denenecek."}</div>`))) return;
  el.querySelectorAll("[data-so]").forEach((b) => (b.onclick = () => { APP.sort = b.dataset.so; piyDraw(); }));
}

/* ---------- Robotlar ---------- */
async function pageRobotlar() { setMain(`<div class="ap"><div class="ap-top"><h1>Robotlar</h1></div><div id="ap-rbs">${loading}</div></div>`); appFill(); }
async function robPaint(d) {
  if (!d) return swr("rb", "#ap-rbs", appRobots, robPaint, () => robPaint());
  APP.rb = PANO.c[state.user + "rb"] = d; if (!here("#/robotlar")) return;
  const on = d.robots.filter((r) => r.enabled), pn = d.robots.reduce((s, r) => s + r.pnl, 0), op = d.robots.reduce((s, r) => s + r.open, 0);
  const rows = d.robots.map((r, i) => ({ r, i })).sort((a, b) => b.r.enabled - a.r.enabled || b.r.open - a.r.open || a.i - b.i);
  if (!put("#ap-rbs", `<section class="ap-rsum"><dl><div><dt>Çalışan</dt><dd>${on.length}<small>/${d.robots.length}</small></dd></div><div><dt>Açık işlem</dt><dd>${op}</dd></div><div><dt>Kâr / zarar</dt><dd class="${cls(pn)}">${signed(pn)}</dd></div></dl><button type="button" class="btn ${on.length ? "" : "primary"}" id="ap-all">${on.length ? "Hepsini durdur" : "Hepsini başlat"}</button>${stateNote(d.live)}</section>
  <div class="ap-rl">${rows.map(({ r, i }) => `<div class="ap-rb ${TONE[r.state][0]}"><button type="button" class="ap-ri" data-i="${i}"><img src="${rFace(r, i)}" alt="" width="64" height="64"><span><b>${esc(r.name)}</b><small>${esc(r.why)}</small>${r.budget ? `<em>Bakiye ${num(r.equity, 0)}${r.pnl ? ` <i class="${cls(r.pnl)}">${signed(r.pnl)}</i>` : ""}</em>` : ""}</span></button><button type="button" role="switch" class="ap-sw" data-i="${i}" aria-checked="${r.enabled}" aria-label="${esc(r.name)}"><i></i></button></div>`).join("")}</div>
  <section><header><h2>Son hareketler</h2></header>${d.log.length ? `<div class="fls">${d.log.slice(0, 12).map(flowRow).join("")}</div>` : `<div class="ap-empty">Robotlar işlem açınca burada görünür.</div>`}</section>`)) return;
  const send = async (body, ok) => { try { const n = await api("/app/robots", { method: "POST", body }); if (ok) toast(ok, "ok"); robPaint(n); return true; } catch (e) { toast(e.message, "err"); return false; } };
  $("#ap-all").onclick = (e) => { if (on.length) { const b = e.currentTarget; if (!b.dataset.ok) { b.dataset.ok = 1; b.textContent = "Emin misin? Durdur"; return; } b.disabled = true; send({ id: "all", enabled: false }, "Robotlar durdu. Açık işlemlerin stop ve hedefi izleniyor."); } else { e.currentTarget.disabled = true; send({ id: "all", enabled: true }, "Bütün robotlar başladı"); } };
  document.querySelectorAll(".ap-sw").forEach((b) => (b.onclick = () => { const r = d.robots[+b.dataset.i]; if (!r.enabled && !r.budget) return robSheet(r, +b.dataset.i, d, send); b.setAttribute("aria-checked", String(!r.enabled)); send({ id: r.id, enabled: !r.enabled }).then((ok) => { if (!ok) b.setAttribute("aria-checked", String(r.enabled)); }); }));
  document.querySelectorAll(".ap-ri").forEach((b) => (b.onclick = () => robSheet(d.robots[+b.dataset.i], +b.dataset.i, d, send)));
}
function robSheet(r, i, d, send) {
  const mk = r.id.startsWith("m:"), max = mk ? Math.floor(d.unallocated + r.budget) : 1e7, ch = [1000, 5000, 10000, 25000].filter((v) => v <= max), v0 = r.budget || (max >= 5000 ? 5000 : max);
  const s = sheet(`<div class="ap-rh"><img src="${rFace(r, i)}" alt="" width="84" height="84"><div><h2>${esc(r.name)}</h2><p class="muted">${esc(r.why)}</p></div></div>
  <label>Sanal bakiye<input id="ap-bd" type="number" inputmode="numeric" min="100" max="${max}" step="100" value="${Math.round(v0)}"></label><div class="ap-chips">${ch.map((v) => `<button type="button" data-v="${v}">${num(v, 0)}</button>`).join("")}</div>${mk ? `<p class="small muted">Bu robota en çok ${num(max, 0)} verebilirsin.</p>` : ""}
  <div class="ap-act"><a class="btn" data-x href="${mk ? "#/auto" : r.id === "crypto" ? "#/crypto" : "#/co/" + r.id.slice(3)}">Ayrıntılı ayar</a><button type="button" class="btn primary" id="ap-go">${r.enabled ? "Bakiyeyi kaydet" : "Robotu başlat"}</button></div>`);
  const inp = s.el.querySelector("#ap-bd"); s.el.querySelectorAll("[data-v]").forEach((b) => (b.onclick = () => (inp.value = b.dataset.v)));
  s.el.querySelector("#ap-go").onclick = async (e) => { const b = e.currentTarget; b.disabled = true; if (await send({ id: r.id, enabled: true, budget: +inp.value }, r.enabled ? "Bakiye kaydedildi" : r.name + " başladı")) s.close(); else b.disabled = false; };
}

/* ---------- İşlemler ---------- */
async function pageIslemler() { setMain(`<div class="ap"><div class="ap-top"><h1>İşlemler</h1></div><a class="btn primary yd-w lt-link" href="#/alsat">Altın, Bitcoin, S&P 500: Al / Sat</a><div id="ap-isl">${loading}</div></div>`); appFill(); }
const islPaint = () => swr("tr", "#ap-isl", appTrades, islDraw, islPaint);
function islDraw(d) {
  APP.tr = d;
  const op = d.rows.filter((r) => r.status === "open"), cl = d.rows.filter((r) => r.status !== "open"), s = d.stats, o = APP.seg === "open";
  $("#ap-isl").innerHTML = `<section class="ap-rsum"><dl><div><dt>Hesap</dt><dd id="ap-eq">${num(d.account.equity)}</dd></div><div><dt>Kapanan kâr</dt><dd class="${cls(s.realized)}">${signed(s.realized)}</dd></div><div><dt>Kazanma</dt><dd>${s.win_rate == null ? "–" : "%" + num(s.win_rate <= 1 ? s.win_rate * 100 : s.win_rate, 0)}</dd></div></dl></section>
  <div class="ap-seg"><button type="button" data-s="open" aria-pressed="${o}">Açık (${op.length})</button><button type="button" data-s="closed" aria-pressed="${!o}">Kapanan (${cl.length})</button></div>
  <div class="ap-tl2">${o ? op.map(tradeCard).join("") || `<div class="ap-empty">Açık işlem yok. <a href="#/robotlar">Robotları başlat</a> ya da <a href="#/masa3d">masayı çalıştır</a>.</div>` : cl.slice(0, 60).map((p) => `<a class="ap-row c" href="#/market/${esc(p.market)}/${encodeURIComponent(p.symbol)}"><span class="n"><b>${esc(p.symbol)}</b><small>${esc(p.reason || p.close_reason || (p.side === "long" ? "Alış" : "Satış"))}, ${ago(p.ts)}</small></span><span class="p"><b class="${cls(p.pnl)}">${signed(p.pnl)}</b><small>${pct(p.pnl_pct)}</small></span></a>`).join("") || `<div class="ap-empty">Henüz kapanan işlem yok.</div>`}</div>`;
  document.querySelectorAll(".ap-seg button").forEach((b) => (b.onclick = () => { APP.seg = b.dataset.s; islDraw(APP.tr); })); bindTrades("#ap-isl");
}

/* ---------- Canlı şerit: fiyatlar telefona doğrudan borsadan akar (yavaş sunucuyu beklemez), solda bağlantı hızı ----------
   Doğrudan hat kopar ya da engellenirse sunucu akışı kesintisiz sürer. Simülasyonda gerçek fiyat karıştırılmaz. */
const HAT = { ws: null, i: 0, bad: 0, q: {}, at: 0, ms: null, t: null, seen: false, urls: ["wss://data-stream.binance.vision/stream", "wss://stream.binance.com:9443/stream"] };
const hatPairs = () => (state.markets.find((m) => m.id === "crypto")?.instruments || []).filter((i) => /\/USDT$/.test(i.symbol));
const hatDirect = () => Date.now() - HAT.at < 6000;
function hatShow() {
  const el = $("#hat"); if (!el || !state.markets) return;
  const on = ["#/bugun", "#/piyasa", "#/robotlar", "#/islemler", "#/ayarlar"].includes(state.route) || (state.route || "").startsWith("#/market/"); el.hidden = !on;
  if (!HAT.seen) {
    HAT.seen = true;
    el.innerHTML = `<button type="button" class="hat-s" id="hat-s" aria-label="Bağlantı bilgisi"></button><div class="hat-r">${hatPairs().map((i) => `<a href="#/market/crypto/${encodeURIComponent(i.symbol)}"><b>${esc(i.symbol.split("/")[0])}</b><span data-px="crypto:${esc(i.symbol)}">—</span><i class="chg flat" data-ch="crypto:${esc(i.symbol)}"></i></a>`).join("")}</div>`;
    $("#hat-s").onclick = hatSheet;
    api("/app/quotes?market=crypto").then((d) => patchPrices(Object.fromEntries(d.rows.filter((r) => !hatDirect()).map((r) => ["crypto:" + r.symbol, [r.price, r.change_pct]])))).catch(() => {});
    setInterval(hatPing, 20000); setInterval(hatFlush, 400); hatPing();
  }
  hatPaint(); hatOpen();
}
const hatSpeed = () => (!navigator.onLine ? ["off", "İnternet yok"] : HAT.ms == null ? ["mid", "Ölçülüyor"] : HAT.ms < 0 ? ["off", "Sunucu yanıt vermiyor"] : [HAT.ms < 500 ? "ok" : HAT.ms < 1500 ? "mid" : "off", (HAT.ms < 500 ? "Hızlı" : HAT.ms < 1500 ? "Orta" : "Yavaş") + " " + HAT.ms + " ms"]);
function hatPaint() { const b = $("#hat-s"); if (!b) return; const [c, t] = hatSpeed(); if (b.textContent !== t) b.textContent = t; b.className = "hat-s " + c; }
async function hatPing() {
  if (document.hidden || !state.token) return;
  const t0 = performance.now(), c = new AbortController(), k = setTimeout(() => c.abort(), 10000);
  try { const r = await fetch(API + "/health", { cache: "no-store", signal: c.signal }); const d = await r.json().catch(() => null); HAT.up = d?.awake || null; HAT.ms = r.ok ? Math.round(performance.now() - t0) : -1; } catch { HAT.ms = -1; }
  clearTimeout(k); hatPaint();
}
function hatOpen() {
  if (HAT.ws || HAT.t || window.__DEMO || document.hidden || !state.token || !state.live || state.live.state === "sim") return;
  const map = Object.fromEntries(hatPairs().map((i) => [i.symbol.replace("/", ""), "crypto:" + i.symbol])); if (!Object.keys(map).length) return;
  let ws; try { ws = new WebSocket(HAT.urls[HAT.i % HAT.urls.length] + "?streams=" + Object.keys(map).map((s) => s.toLowerCase() + "@miniTicker").join("/")); } catch { return; }
  HAT.ws = ws; let last = Date.now(); const dog = setInterval(() => { if (Date.now() - last > 9000) { drop(); ws.close(); } }, 3000);   // sessizce kopan hatta kapanma haberi beklenmez
  ws.onmessage = (e) => { let m; try { m = JSON.parse(e.data).data; } catch { return; } const k = m && map[m.s]; if (!k) return; last = HAT.at = Date.now(); HAT.bad = 0; HAT.q[k] = [+m.c, +m.o > 0 ? (+m.c / +m.o - 1) * 100 : null]; };
  function drop() { clearInterval(dog); if (HAT.ws !== ws) return; HAT.ws = null; if (document.hidden) return; HAT.i++; HAT.bad++; HAT.t = setTimeout(() => { HAT.t = null; hatOpen(); }, Math.min(60000, 1000 * 2 ** HAT.bad)); }
  ws.onclose = drop;
}
function hatFlush() {
  const p = HAT.q; if (document.hidden || !Object.keys(p).length) return; HAT.q = {};
  Object.entries(p).forEach(([k, v]) => { lvPut(k, v[0], v[1], true); DOCK.px[k] = v; }); patchPrices(p); appTick(p); Object.entries(p).forEach(([k, v]) => chartTick(k, v[0]));
}
const hatUp = (s) => (s >= 172800 ? Math.floor(s / 86400) + " gündür" : s >= 7200 ? Math.floor(s / 3600) + " saattir" : Math.max(1, Math.floor(s / 60)) + " dakikadır");
function hatSheet() {
  const [c, t] = hatSpeed();
  sheet(`<h2>Bağlantı</h2><dl class="ap-dl"><dt>Sunucu yanıtı</dt><dd class="${c === "ok" ? "up" : c === "off" ? "down" : ""}">${t}</dd>${HAT.up ? `<dt>Aralıksız çalışıyor</dt><dd>${hatUp(HAT.up.up_s)}</dd>` : ""}<dt>Kripto fiyatları</dt><dd>${state.live?.state === "sim" ? "Simülasyon" : hatDirect() ? "Doğrudan borsadan, her saniye" : "Sunucudan, birkaç saniyede bir"}</dd><dt>Son fiyat</dt><dd>${state.lastTick || HAT.at ? ago(Math.max(HAT.at / 1000, state.lastTick || 0)) : "bekleniyor"}</dd></dl><p class="muted">Yavaş görünüyorsa Wi-Fi ya da mobil verini kontrol et. Sunucu yeni uyandıysa bir dakika sürebilir.</p>`);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) { const w = HAT.ws; HAT.ws = null; w?.close(); } else { clearTimeout(HAT.t); HAT.t = null; HAT.bad = 0; hatOpen(); hatPing(); } });
window.addEventListener("online", () => { hatPing(); hatOpen(); }); window.addEventListener("offline", hatPaint);

/* ---------- Ayarlar ---------- */
function pageAyarlar() {
  const row = (ic, t, s, at) => `<${at.startsWith("href") ? "a" : 'button type="button"'} class="ap-set" ${at}>${ik(ic)}<span><b>${t}</b><small>${s}</small></span>${ik("caret-right")}</${at.startsWith("href") ? "a" : "button"}>`;
  setMain(`<div class="ap"><div class="ap-top"><h1>Ayarlar</h1></div><div class="ap-sets">${row("device-mobile", "Telefona kur", "Ana ekrana simge ekle", 'href="#/phone"')}${row("clock-counter-clockwise", "Yedek", "Hesabını kaydet ya da geri yükle", 'href="#/yedek"')}${row("shield-check", "Risk ve kurallar", "Zarar sınırları, acil durdurma, hesabı sıfırlama", 'href="#/risk"')}${row("bell-ringing", "Bildirimler", "Telegram ve uyarılar", 'href="#/notify"')}${row("presentation", "Günlük sunum", "Bugünün özetini dinle ve izle", 'data-a="brief"')}${row("ticker", "Canlı akış çubuğu", "Ekranın altında son fiyat ve işlemler", 'data-a="dock"')}${row("sparkle", "Görsel efektler", "Hareketleri aç ya da kapat", 'data-a="fx"')}${row("sign-out", "Çıkış yap", esc(state.user || ""), 'data-a="out"')}</div></div>`);
  $(".ap-sets").onclick = (e) => { const a = e.target.closest("[data-a]")?.dataset.a; if (!a) return; if (a === "out") $("#logout").click(); else { document.querySelector(`#ch-menu [data-a="${a}"]`)?.click(); if (a !== "brief") toast(a === "dock" ? (document.body.classList.contains("dock-on") ? "Canlı akış açıldı" : "Canlı akış kapandı") : "Efekt ayarı değişti", "ok"); } };
}
$("#tb-ai").innerHTML = ik("chat"); $("#tb-set").innerHTML = ik("gear-six"); $("#tb-ai").onclick = () => chatToggle(true);
