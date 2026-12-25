/* Dip Avcısı ajanı (Borsa İstanbul): düşüşteki hisseleri 4 kriterle süzer.
   Fiyat kriteri gerçek günlük mumlardan; bilanço kriterleri yalnız girilen veriyle çalışır, veri yoksa "veri yok" denir. Yatırım tavsiyesi değildir. */
const DP = { c: ["price", "multiples", "growth", "cash"], drop: 15, show: "aday", t: null, route: "#/dip" };
const DP_ST = { pass: ["✓", "#22c55e", "geçti"], fail: ["✗", "#ef4444", "kaldı"], nodata: ["?", "#64748b", "veri yok"] };
const DP_V = { gecti: ["GEÇTİ", "#22c55e"], veri_eksik: ["VERİ EKSİK", "#f59e0b"], elendi: ["ELENDİ", "#ef4444"] };
const dpChip = (c) => { const s = DP_ST[c.state]; return `<span class="dp-c" style="--c:${s[1]}" title="${esc(c.detail)}"><b>${s[0]}</b> ${esc(c.name)}</span>`; };
function dpRow(r) {
  const v = DP_V[r.verdict];
  return `<div class="dp-r" style="--c:${v[1]}"><div class="dp-h"><a href="#/market/bist/${encodeURIComponent(r.symbol)}"><b>${esc(r.symbol)}</b></a><span class="small dim">${esc(r.name !== r.symbol ? r.name : r.sector || "")}</span><span class="dp-v">${v[0]}</span></div>
    <div class="dp-n mono"><span>${r.price != null ? price(r.price) + " ₺" : "—"}</span><span class="${cls(r.chg)}">gün ${pct(r.chg)}</span><span class="${cls(r.below_hi52)}">zirveden ${pct(r.below_hi52, 1)}</span><span class="dim">RSI ${r.rsi ?? "—"}</span></div>
    <div class="dp-cs">${r.criteria.map(dpChip).join("")}</div>
    <div class="small dim">${esc(r.say)}</div>
    <details class="dp-d"><summary class="small">Kriter ayrıntısı</summary><ul>${r.criteria.map((c) => `<li><b style="color:${DP_ST[c.state][1]}">${esc(c.name)}</b> · ${DP_ST[c.state][2]} — ${esc(c.detail)}</li>`).join("")}</ul>${r.fund_updated ? `<div class="small dim">Bilanço verisi tarihi: ${esc(r.fund_updated)}</div>` : ""}</details></div>`;
}
function dpData(d) {
  const f = d.fundamentals;
  return `<details class="dp-data" ${f.matched ? "" : "open"}><summary><b>Bilanço verisi</b> · ${f.loaded ? `${f.loaded} satır yüklü, ${f.matched} hisseyle eşleşti` : "yüklü değil"}</summary>
    <div class="small dim" style="margin:6px 0">Uygulamada BIST için ücretsiz bir bilanço kaynağı yok. Finbosoft, KAP ya da kendi tablonuzdan şu sütunları CSV olarak yapıştırın; boş bırakılan hücre "veri yok" sayılır, tahmin edilmez.
    <br><span class="mono">${esc(f.columns.join(";"))}</span></div>
    <textarea id="dp-csv" rows="6" spellcheck="false" placeholder="symbol;sector;fk;pddd;…"></textarea>
    <div class="dp-bt"><button class="btn small" id="dp-tpl">Şablonu getir (videodaki 5 hisse)</button><button class="btn primary small" id="dp-save">Kaydet</button></div></details>`;
}
async function dpFilter() {
  const host = $("#dp-host"); if (!host) return;
  try {
    const d = await api(`/agents/dip?c=${DP.c.join(",")}&drop=${DP.drop}&show=${DP.show}`); if (!host.isConnected) return;
    const ix = d.index ? `<div class="dp-ix small">BIST 100 · 5 gün <b class="${cls(d.index.chg5)}">${pct(d.index.chg5)}</b> · zirveden <b class="${cls(d.index.below_hi52)}">${pct(d.index.below_hi52, 1)}</b>${d.index.simulated ? " · SİMÜLASYON" : ""}</div>` : "";
    host.innerHTML = `${ix}
      <div class="small dim">Seçenekler · kriterler</div>
      <div class="chips">${d.criteria.map((c) => `<span class="cp ${c.on ? "on" : ""}" data-c="${c.id}" title="${esc(c.desc)}">${esc(c.name)}</span>`).join("")}</div>
      <div class="small dim">Dip eşiği (zirveden aşağı)</div>
      <div class="chips">${[10, 15, 20, 30].map((n) => `<span class="cp ${DP.drop === n ? "on" : ""}" data-d="${n}">%${n}</span>`).join("")}</div>
      <div class="small dim">Liste</div>
      <div class="chips">${[["aday", "Adaylar"], ["gecen", "Yalnız geçenler"], ["hepsi", "Hepsi"]].map(([k, t]) => `<span class="cp ${DP.show === k ? "on" : ""}" data-s="${k}">${t}</span>`).join("")}</div>
      <div class="dp-sum"><span style="--c:#22c55e"><b>${d.counts.gecti}</b> geçti</span><span style="--c:#f59e0b"><b>${d.counts.veri_eksik}</b> veri eksik</span><span style="--c:#ef4444"><b>${d.counts.elendi}</b> elendi</span><span class="dim">${d.universe} hisse${d.scanning ? ` · taranıyor…` : ""}${d.simulated ? " · SİMÜLASYON" : ""}</span></div>
      ${d.fundamentals.needed && !d.fundamentals.matched ? `<div class="dp-warn small">Bilanço verisi yok: yalnız "Uygun fiyat" kriteri hesaplanabiliyor, diğerleri "veri yok" görünür. Aşağıdan veri ekle ya da kriterleri kapat.</div>` : ""}
      <div class="dp-list">${d.rows.map(dpRow).join("") || `<div class="muted">Bu seçeneklerle listelenecek hisse yok.</div>`}</div>
      ${dpData(d)}<div class="small dim" style="margin-top:8px">${esc(d.note)}</div>`;
    host.querySelectorAll("[data-c]").forEach((e) => (e.onclick = () => { const k = e.dataset.c, on = DP.c.includes(k); if (on && DP.c.length === 1) return toast("En az bir kriter açık kalmalı", "bad"); DP.c = on ? DP.c.filter((x) => x !== k) : [...DP.c, k]; dpFilter(); }));
    host.querySelectorAll("[data-d]").forEach((e) => (e.onclick = () => { DP.drop = +e.dataset.d; dpFilter(); }));
    host.querySelectorAll("[data-s]").forEach((e) => (e.onclick = () => { DP.show = e.dataset.s; dpFilter(); }));
    $("#dp-tpl").onclick = async () => { try { $("#dp-csv").value = (await api("/agents/dip/template")).csv; } catch (e) { toast(e.message, "bad"); } };
    $("#dp-save").onclick = async () => {
      const csv = $("#dp-csv").value.trim(); if (!csv) return toast("Önce CSV yapıştır", "bad");
      try { const o = await api("/agents/dip/data", { method: "POST", body: { csv } }); toast(`${o.saved} satır kaydedildi` + (o.warnings.length ? ` · ${o.warnings.length} uyarı: ${o.warnings[0]}` : "")); dpFilter(); } catch (e) { toast(e.message, "bad"); }
    };
    clearTimeout(DP.t); if (d.scanning) DP.t = setTimeout(() => state.route === DP.route && dpFilter(), 3500);
  } catch (e) { host.innerHTML = `<div class="warn">Dip Avcısı çalışmadı: ${esc(e.message)}</div>`; }
}

/* ---------- Canlı Dip Ekibi (API anahtarı gerekmez) ---------- */
const DP_VC = { ok: "#22c55e", wait: "#f59e0b", no: "#ef4444" };
const DP_VT = { aday: "#22c55e", izle: "#f59e0b", bicak: "#ef4444", uzak: "#64748b" };
const DP_ORDER = [["deep", "Dip"], ["rsi", "RSI"], ["vol", "Hacim"], ["turn", "Dönüş"], ["risk", "Risk"], ["fund", "Bilanço"]];
function dpCard(b) {
  const c = DP_VT[b.verdict];
  return `<div class="dp-r dp-b" style="--c:${c}" data-sym="${esc(b.symbol)}"><div class="dp-h"><a href="#/market/bist/${encodeURIComponent(b.symbol)}"><b>${esc(b.symbol)}</b></a><span class="small dim">${esc(b.name !== b.symbol ? b.name : "")}</span><span class="dp-v">${esc(b.label)}</span></div>
    <div class="dp-n mono"><span>${b.price != null ? price(b.price) + " ₺" : "—"}</span><span class="${cls(b.chg)}">gün ${pct(b.chg)}</span><span class="${cls(b.below_hi52)}">zirveden ${pct(b.below_hi52, 1)}</span><span class="dim">RSI ${b.rsi != null ? Math.round(b.rsi) : "—"}</span></div>
    <div class="dp-bar"><i style="width:${Math.round(b.score * 100)}%;background:${c}"></i></div><div class="small dim">dip skoru <b>${Math.round(b.score * 100)}</b>/100${b.simulated ? " · SİMÜLASYON" : ""}</div>
    <div class="dp-cs">${DP_ORDER.map(([k, t]) => { const v = b.votes[k]; return v ? `<span class="dp-c" style="--c:${DP_VC[v]}" title="${esc(b.why[k] || "")}">${t}</span>` : `<span class="dp-c off" title="${k === "fund" ? "Bilanço verisi girilmemiş" : ""}">${t} ·</span>`; }).join("")}</div></div>`;
}

/* ---------- Fiyat hareketi · işlem planı · ürünlerin etrafında dönen ajanlar (TradingView bağlı) ---------- */
const DPO_AG = [["deep", "D", "Dip Dedektörü"], ["rsi", "A", "Aşırı Satım"], ["vol", "H", "Hacim"], ["turn", "Ö", "Dönüş"], ["risk", "R", "Risk"], ["fund", "B", "Bilanço"]];
const DPO_ST = { go: ["SANAL İŞLEME UYGUN", "#22c55e"], wait: ["TEYİT BEKLE", "#f59e0b"], no: ["GİRME", "#ef4444"] };
const DPO_VT = { ok: "onayladı", wait: "kararsız", no: "onaylamadı" };
const DPO = { f: "onay", sel: null, auto: false };
function dpoOrbit(b) {
  const c = DPO_ST[b.plan.state][1], N = DPO_AG.length;
  const dots = DPO_AG.map(([k, ch, nm], i) => {
    const a = (i / N) * 2 * Math.PI - Math.PI / 2, x = 70 + 52 * Math.cos(a), y = 70 + 52 * Math.sin(a), v = b.votes[k], col = v ? DP_VC[v] : "#475569";
    return `<g class="dpo-dot ${v === "ok" ? "ok" : ""}" data-ag="${k}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><title>${nm}: ${v ? DPO_VT[v] + " — " + esc(b.why[k] || "") : "bilanço verisi girilmemiş, oy vermedi"}</title><circle r="10" fill="${col}" fill-opacity=".18" stroke="${col}" stroke-width="1.5"/><text class="dpo-l" y="3.5" text-anchor="middle" fill="${col}">${ch}</text></g>`;
  }).join("");
  return `<svg viewBox="0 0 140 140" class="dpo-svg"><circle cx="70" cy="70" r="52" fill="none" stroke="${c}" stroke-opacity=".3" stroke-dasharray="2 4"/><g class="dpo-spin">${dots}</g><circle cx="70" cy="70" r="30" fill="${c}" fill-opacity=".1" stroke="${c}" stroke-width="2"/><text x="70" y="74" text-anchor="middle" class="dpo-sym" fill="currentColor">${esc(b.symbol)}</text></svg>`;
}
function dpoPlan(b) {
  const p = b.plan;
  if (!p.entry) return `<div class="small dim">${esc(p.reason)}</div>`;
  return `<div class="dpo-pl mono small"><span>Giriş <b>${price(p.entry)}</b></span><span class="down">Stop <b>${price(p.stop)}</b> <i>−%${p.stop_pct}</i></span><span class="up">Hedef <b>${price(p.target)}</b> <i>+%${p.target_pct}</i></span><span>R/R <b>${p.rr.toFixed(1)}</b></span></div>
    <div class="small dim">${p.signals}/${p.voters} ajan sinyal verdi · ${esc(p.reason)}</div>`;
}
function dpoTop(b) {
  const [lb, c] = DPO_ST[b.plan.state];
  return `<div class="dp-h"><a href="#/market/bist/${encodeURIComponent(b.symbol)}"><b>${esc(b.symbol)}</b></a><span class="small dim">${esc(b.name !== b.symbol ? b.name : "")}</span><span class="dp-v" style="--c:${c}">${lb}</span></div>
    <div class="dpo-mid">${dpoOrbit(b)}<div class="dpo-info"><div class="dp-n mono"><span>${b.price != null ? price(b.price) + " ₺" : "—"}</span><span class="${cls(b.chg)}">gün ${pct(b.chg)}</span><span class="${cls(b.below_hi52)}">zirveden ${pct(b.below_hi52, 1)}</span></div>${dpoPlan(b)}<div class="small dim">${esc(b.label)} · skor ${Math.round(b.score * 100)}/100${b.simulated ? " · SİMÜLASYON" : ""}</div></div></div>`;
}
function dpoPing(sym, k) {
  const el = document.querySelector(`[data-orb="${CSS.escape(sym)}"] [data-ag="${k}"]`); if (!el) return;
  el.classList.add("ping"); setTimeout(() => el.classList.remove("ping"), 1800);
}
function dpoRender(board) {
  const grid = $("#dpo-grid"); if (!grid) return;
  const go = board.filter((b) => b.plan.state === "go"), wait = board.filter((b) => b.plan.state === "wait"), no = board.length - go.length - wait.length;
  if (!DPO.auto && board.length) { DPO.auto = true; if (!go.length) DPO.f = "tum"; }
  $("#dpo-sum").innerHTML = `<div class="dp-sum"><span style="--c:#22c55e"><b>${go.length}</b> ajanlar onayladı</span><span style="--c:#f59e0b"><b>${wait.length}</b> teyit bekliyor</span><span style="--c:#ef4444"><b>${no}</b> girme</span></div>
    <div class="chips">${[["onay", "Onaylananlar"], ["bekle", "Teyit bekleyen"], ["tum", "Tümü"]].map(([k, t]) => `<span class="cp ${DPO.f === k ? "on" : ""}" data-of="${k}">${t}</span>`).join("")}</div>`;
  document.querySelectorAll("[data-of]").forEach((e) => (e.onclick = () => { DPO.f = e.dataset.of; dpoRender(DPC.board || []); }));
  const list = DPO.f === "onay" ? go : DPO.f === "bekle" ? wait : board;
  const keep = new Set(list.map((b) => b.symbol));
  grid.querySelectorAll("[data-orb]").forEach((e) => { if (!keep.has(e.dataset.orb)) e.remove(); });
  grid.querySelectorAll(".dpo-empty").forEach((e) => e.remove());
  if (!list.length) grid.insertAdjacentHTML("beforeend", `<div class="muted dpo-empty">${DPO.f === "onay" ? "Şu an ajanların onayladığı ürün yok: dönüş ve risk ajanları birlikte olumlu oy verince burada belirir. “Tümü”ne bakabilirsin." : "Bu seçimde ürün yok."}</div>`);
  list.forEach((b) => {
    const c = DPO_ST[b.plan.state][1];
    let el = grid.querySelector(`[data-orb="${CSS.escape(b.symbol)}"]`);
    if (!el) {
      el = document.createElement("div"); el.className = "dp-r dpo-c"; el.dataset.orb = b.symbol;
      el.innerHTML = `<div class="dpo-top"></div><div class="dpo-btns"><button class="btn small" data-op>📈 Grafik · teknik analiz · motor sinyali</button></div><div class="dpo-chart"></div>`;
      el.querySelector("[data-op]").onclick = () => dpoSelect(b.symbol, true); grid.appendChild(el);
    }
    el.style.setProperty("--c", c); el.classList.toggle("go", b.plan.state === "go");
    el.querySelector(".dpo-top").innerHTML = dpoTop(b);
    const ch = el.querySelector(".dpo-chart");   // sinyal verip onaylananların TradingView fiyat hareketi kendiliğinden açılır (iframe yeniden yüklenmesin diye bir kez)
    if (b.plan.state === "go" && !ch.dataset.tv && grid.querySelectorAll("[data-tv]").length < 8) { ch.dataset.tv = "1"; tvWidget(ch, "mini-symbol-overview", { symbol: b.tv, dateRange: "1M", chartOnly: false, largeChartUrl: "" }, 200); }
  });
  if (!DPO.sel && board.length) dpoSelect((go[0] || board[0]).symbol, false);
}
function dpoSelect(sym, scroll) {
  const b = (DPC.board || []).find((x) => x.symbol === sym), host = $("#dpo-detail"); if (!b || !host) return;
  DPO.sel = sym; const c = DPO_ST[b.plan.state][1];
  host.innerHTML = `<div class="sec" style="margin-top:14px">${esc(b.symbol)} · TradingView fiyat hareketi <span class="small dim">· ${esc(b.tv)} · veri TradingView'dan gelir, bazı borsalarda gecikmeli olabilir</span></div>
    <div class="dpo-plan" style="--c:${c}"><b>Ekibin planı: ${DPO_ST[b.plan.state][0]}</b> — ${esc(b.plan.reason)}${b.plan.entry ? `<div class="mono small" style="margin-top:4px">Giriş ${price(b.plan.entry)} · Stop ${price(b.plan.stop)} (−%${b.plan.stop_pct}) · Hedef ${price(b.plan.target)} (+%${b.plan.target_pct}) · R/R ${b.plan.rr.toFixed(1)}</div>` : ""}</div>
    <div id="dpo-sig" class="small dim" style="margin:8px 0">Uygulamanın analiz motoru sinyali alınıyor…</div>
    <div class="dpo-tv"><div id="dpo-chart"></div><div id="dpo-ta"></div></div>`;
  tvWidget($("#dpo-chart"), "advanced-chart", { symbol: b.tv, interval: "D", timezone: "Europe/Istanbul", style: "1", allow_symbol_change: false, studies: ["RSI@tv-basicstudies"] }, 460);
  tvWidget($("#dpo-ta"), "technical-analysis", { symbol: b.tv, interval: "1D", showIntervalTabs: true }, 460);
  dpoSig(b); if (scroll) host.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function dpoSig(b) {
  let s; try { s = await api(`/tv/signal?tv=${encodeURIComponent(b.tv)}&tf=1d`); } catch (e) { const h = $("#dpo-sig"); if (h && DPO.sel === b.symbol) h.innerHTML = `Motor sinyali: ${esc(e.message)}`; return; }
  const h = $("#dpo-sig"); if (!h || DPO.sel !== b.symbol) return;
  const c = s.side === "AL" ? "up" : s.side === "SAT" ? "down" : "flat", px = (v) => (v == null ? "—" : price(v));
  const clash = b.plan.state === "go" && s.side !== "AL";
  h.innerHTML = `<div class="small"><b>Uygulama motoru (günlük):</b> <span class="${c}"><b>${s.side}</b></span> · güç ${s.power}/100 (${esc(s.degree)}) · ${s.actionable ? "risk kapısı açık" : "risk kapısı kapalı, bilgi sinyali"}${s.simulated ? " · SİMÜLASYON" : ""}</div>
    ${s.plan ? `<div class="mono small dim">Motor planı: giriş ${px(s.plan.entry)} · stop ${px(s.plan.stop)} · hedef ${px(s.plan.target)} · net R/R ${s.plan.net_rr == null ? "—" : (+s.plan.net_rr).toFixed(2)}</div>` : ""}
    ${clash ? `<div class="dp-warn small">Dikkat: dip ekibi onayladı ama uygulamanın kendi motoru şu an AL demiyor. İki kaynak çelişiyor; sanal işlemde de önce teyit bekle.</div>` : ""}
    ${s.blockers.length ? `<div class="small warn">Engeller: ${s.blockers.map(esc).join(" · ")}</div>` : ""}<div class="small dim">${esc(s.note)}</div>`;
}
const DPC = { after: 0, st: null, bts: 0, board: [] };
async function dpPoll() {
  if (state.route !== DP.route) return;
  try {
    const d = (DPC.st = await api(`/agents/dip/crew?after=${DPC.after}`)); const feed = $("#dp-feed"); if (!feed) return;
    const atEnd = feed.scrollTop + feed.clientHeight >= feed.scrollHeight - 50;
    if (d.messages.length) { feed.insertAdjacentHTML("beforeend", d.messages.map(flMsg).join("")); DPC.after = d.messages[d.messages.length - 1].id; while (feed.children.length > 120) feed.firstChild.remove(); if (atEnd) feed.scrollTop = feed.scrollHeight; VOICE.feed(d.messages); d.messages.forEach((m) => { if (m.sym && m.agent && m.agent.startsWith("dip.")) dpoPing(m.sym, m.agent.slice(4)); }); }
    d.agents.forEach((a) => { const el = document.querySelector(`[data-fa="${a.key}"]`); if (!el) return; el.classList.toggle("sp", !!a.speaking); if (a.last) el.title = a.last; });
    const s = d.stats, ok = s.mode === "canlı", ix = d.index;
    $("#dp-top").innerHTML = `<span class="fl-chip" style="border-color:${ok ? "#22c55e" : "#f59e0b"}">${d.running ? "●" : "○"} <b>${esc(s.mode)}</b></span><span class="fl-chip">taranan <b>${s.scanned ?? 0}</b> / ${s.total ?? "—"}${s.scanning ? " …" : ""}</span><span class="fl-chip">dip panosu <b>${d.board.length}</b></span><span class="fl-chip">aday <b>${d.board.filter((b) => b.verdict === "aday").length}</b></span><span class="fl-chip">tartışma <b>${s.debates}</b></span>${ix ? `<span class="fl-chip">BIST 100 5g <b class="${cls(ix.chg5)}">${pct(ix.chg5, 1)}</b></span>` : ""}${s.err ? `<span class="fl-chip warn">${esc(s.err)}</span>` : ""}`;
    $("#dp-why").innerHTML = s.mode === "veri bekleniyor" ? `<div class="banner sim">Borsa İstanbul taraması sürüyor (ilk tarama 10-25 sn). Dip adayları çıkınca ajanlar tartışmaya başlar.</div>` : s.mode === "simülasyon" ? `<div class="banner sim">Veri kaynağına erişilemiyor, SİMÜLASYON verisi gösteriliyor. Gerçek piyasa verisi değildir.</div>` : "";
    if (d.board_ts !== DPC.bts) { DPC.bts = d.board_ts; DPC.board = d.board; dpoRender(d.board); $("#dp-board").innerHTML = d.board.map(dpCard).join("") || `<div class="muted">Şu an zirveden %8+ aşağıda hisse yok ya da tarama sürüyor.</div>`; }
  } catch (e) { const t = $("#dp-top"); if (t) t.innerHTML = `<span class="warn">Bağlantı hatası: ${esc(e.message)}</span>`; }
}
async function pageDip() {
  clearInterval(state.dpP); clearTimeout(DP.t); DPC.after = 0; DPC.bts = 0; DPC.board = []; DPO.auto = false; DPO.sel = null; DPO.f = "onay"; DP.route = "#/dip";
  setMain(`<div class="page-h"><h1>🪂 Dip Avcısı · Canlı Ekip</h1><div class="small muted">Borsa İstanbul'daki düşüşteki hisseleri 9 ajan canlı tartışır: veri, BIST 100, dip, aşırı satım, hacim, dönüş, risk, bilanço, karar. Gerçek günlük mumlarla çalışır, <b>API anahtarı gerekmez</b>. Yatırım tavsiyesi değildir.</div></div>
    <div id="dp-why"></div><div class="card"><div id="dp-top" class="fl-top">Bağlanıyor…</div>
    <div class="dp-bt"><button class="btn voice-btn" id="dp-voice">${VOICE.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"}</button><button class="btn" id="dp-pause">⏸ Duraklat</button></div></div>
    <div class="fl-wrap"><div class="card"><div class="sec" style="margin-top:0">Canlı konuşma</div><div id="dp-feed" class="fl-feed"></div></div>
    <div class="card"><div class="sec" style="margin-top:0">Ekip (konuşan yeşil yanar)</div><div id="dp-ros" class="fl-ros"></div></div></div>
    <div class="card dpo-card" style="margin-top:14px"><div class="sec" style="margin-top:0">📈 Fiyat hareketi · işlem planı <span class="small dim">· ajanlar ürünün etrafında döner; sinyal verip onaylayanların TradingView fiyat hareketi açılır</span></div>
      <div class="small muted" style="margin-bottom:8px">Halkadaki harfler: <b>D</b> dip · <b>A</b> aşırı satım · <b>H</b> hacim · <b>Ö</b> dönüş · <b>R</b> risk · <b>B</b> bilanço. Yeşil = onayladı, sarı = kararsız, kırmızı = onaylamadı. Plan (giriş / stop / hedef) ATR'den hesaplanır; sanal işlem içindir, tavsiye değildir.</div>
      <div id="dpo-sum"></div><div id="dpo-grid" class="dp-list dpo-grid"></div><div id="dpo-detail"></div></div>
    <div class="card" style="margin-top:14px"><div class="sec" style="margin-top:0">Dip panosu <span class="small dim">· rozetin üstüne gel: ajanın gerekçesi</span></div><div id="dp-board" class="dp-list"></div></div>
    <details class="card dp-sec" style="margin-top:14px"><summary><b>4 kriterli süzgeç (video yöntemi)</b> <span class="small dim">· bilanço kriterleri için veri girilebilir</span></summary><div id="dp-host" style="margin-top:10px">Açmak için tıkla…</div></details>`);
  const d = await api("/agents/dip/crew?after=0").catch((e) => { toast(e.message, "bad"); return null; }); if (!d) return; DPC.st = d;
  $("#dp-ros").innerHTML = d.agents.map((a) => `<div class="fl-ag" data-fa="${esc(a.key)}" style="border-left:3px solid ${flLayerCol[a.layer] || "#64748b"}"><div class="n">${esc(a.name)}</div><div class="r">${esc(a.role)}</div></div>`).join("");
  $("#dp-voice").onclick = () => VOICE.toggle();
  const pb = $("#dp-pause"); pb.onclick = async () => { const p = !(DPC.st && DPC.st.paused); await api("/agents/dip/crew/pause", { method: "POST", body: { paused: p } }); pb.textContent = p ? "▶ Sürdür" : "⏸ Duraklat"; dpPoll(); };
  let loaded = false; document.querySelector(".dp-sec").addEventListener("toggle", (e) => { if (e.target.open && !loaded) { loaded = true; $("#dp-host").textContent = "Taranıyor…"; dpFilter(); } });
  await dpPoll(); state.dpP = setInterval(() => { if (state.route !== DP.route) return clearInterval(state.dpP); dpPoll(); }, 1000);
}
