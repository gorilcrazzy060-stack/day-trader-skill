/* Ajan Ordusu · 100 ajan · 5 katman · 6 piyasa
   Karar katmanı canlı Ajan Masası çıktısından beslenir (/agents/army); operasyon planı da buradan gelir. Gerçek emir göndermez. */
const SW_MK = [
  { k: "Kripto", m: "crypto", s: "BTC/USDT", c: "#f59e0b" }, { k: "Forex", m: "forex", s: "EURUSD", c: "#3b82f6" },
  { k: "Hisse", m: "us_equities", s: "NVDA", c: "#22c55e" }, { k: "Endeksler", m: "indices", s: "^GSPC", c: "#a78bfa" },
  { k: "Emtia", m: "commodities", s: "GC=F", c: "#eab308" }, { k: "Vadeli", m: "commodities", s: "CL=F", c: "#ef4444" },
];
const SW_LY = [
  { n: "Veri", f: "Veri Katmanı", c: "#3b82f6", d: "Fiyat, haber ve akışı toplar; veriyi temizler ve doğrular." },
  { n: "Uzman", f: "Uzman Analiz", c: "#22c55e", d: "Her piyasanın kendi uzmanları yön ve fırsat arar." },
  { n: "Sentez", f: "Sentez Katmanı", c: "#a78bfa", d: "Uzman oylarını birleştirir, boğa-ayı tartışmasını yapar." },
  { n: "Risk", f: "Risk ve Denetim", c: "#ef4444", d: "Pozisyon boyutu, düşüş koruması ve VETO yetkisi." },
  { n: "Karar", f: "Karar Katmanı", c: "#f59e0b", d: "Son kararı verir ve nedenini açıklar." },
];
const SW_AN = {
  Kripto: ["BTC Trend Avcısı", "ETH Akış Analisti", "Altcoin Rotasyon Kaşifi", "Zincir Üstü Balina İzleyici", "Fonlama Oranı Analisti", "Likidasyon Isı Haritası Okuyucu", "DeFi TVL Takipçisi"],
  Forex: ["EUR/USD Stratejisti", "GBP/USD Analisti", "USD/JPY Carry Tüccarı", "DXY Dolar Endeksi Takipçisi", "Merkez Bankası Çözümleyici", "Faiz Farkı Analisti", "Para Birimi Güç Ölçer"],
  Hisse: ["Bilanço Sürprizi Analisti", "Teknoloji Sektörü Kaşifi", "Değer Tarayıcı", "Büyüme Momentum Sıralayıcı", "Açığa Satış Sıkışması Dedektörü", "Sektör Rotasyon Haritacısı", "Borsa İstanbul Uzmanı"],
  Endeksler: ["S&P 500 Pusulası", "NASDAQ 100 Analisti", "DAX ve Avrupa İzleyici", "Nikkei ve Asya Kaşifi", "VIX Korku Endeksi Okuyucu", "BIST 100 Analisti", "Piyasa Genişliği Analisti"],
  Emtia: ["Altın Güvenli Liman Analisti", "Gümüş Sanayi Takipçisi", "Ham Petrol Arz Analisti", "Doğalgaz Hava Durumu İzleyici", "Bakır Talep Göstergesi", "OPEC Karar İzleyici", "Tarım Tahıl Kaşifi"],
  Vadeli: ["Vadeli Eğri Analisti", "Contango/Backwardation Dedektörü", "Açık Pozisyon Takipçisi", "Hacim Profili Analisti", "Emir Akışı Okuyucu", "Takvim Spread Stratejisti", "Vade Sonu Risk İzleyici"],
};
const SW_AG = (() => {
  const raw = [], lab = { Endeksler: "Endeks" };
  SW_MK.forEach(({ k }) => { const t = lab[k] || k;
    ["Veri Toplayıcı", "Haber Duyarlılık Analisti", "Veri Bütünlüğü Denetçisi"].forEach((x) => raw.push([0, k, t + " " + x]));
    SW_AN[k].forEach((x) => raw.push([1, k, x]));
    ["Sinyal Füzyoncusu", "Boğa-Ayı Tartışmacısı"].forEach((x) => raw.push([2, k, t + " " + x]));
    ["Risk Yöneticisi", "Pozisyon Boyutlandırıcı", "Düşüş Koruyucusu"].forEach((x) => raw.push([3, k, t + " " + x]));
    raw.push([4, k, t + " Karar Ajanı"]); });
  raw.push([0, "Küresel", "Küresel Bağlam (Makro)"], [2, "Küresel", "Kendi Kendine Öğrenen Ayarlayıcı"], [3, "Küresel", "Bağımsız Denetçi"], [4, "Küresel", "Ana Yapay Zeka"]);
  return raw.map((r, i) => ({ r, i })).sort((a, b) => a.r[0] - b.r[0] || a.i - b.i).map(({ r }, i) => ({ id: i + 1, l: r[0], g: r[1], name: r[2] }));
})();

const SW = { live: {}, army: null, sel: 0, q: "", fm: "Tümü", fl: "Tümü", raf: 0, lc: 0, say: {}, tg: {} };
/* satırdaki piyasanın resmini kanala yollar; liste 10 sn'de bir yenilendiği için düğmenin durumu SW.tg'de durur */
async function swSend(k) {
  if (SW.tg[k]) return; const put = (t) => { SW.tg[k] = t; const b = document.querySelector(`[data-tg="${k}"]`); if (b) { b.disabled = !!t; b.textContent = t || "Telegram'a resim gönder"; } };
  put("Resim hazırlanıyor…");
  try { await api("/notify/telegram/market", { method: "POST", body: { name: k } }); put("Gönderildi ✓"); toast(k + " resmi Telegram'a gitti", "ok"); setTimeout(() => put(""), 6000); }
  catch (e) { put(""); toast(e.message, "bad"); }
}
const swTk = (r) => r && r.agents.find((a) => a.id === "taker");
function swVerdict(r) {
  if (!r) return { t: "veri yok", c: "#807c6f" };
  const tk = swTk(r), n = tk && tk.metrics ? tk.metrics.agree : "?";
  return r.go ? { t: (r.side === "LONG" ? "AL" : "SAT") + " · uygulanabilir", c: AG_COL[r.side] } : { t: "İŞLEM YOK · " + n + "/5", c: AG_COL.PASS };
}
/* Operasyon planı: sinyale göre seçenekler ve adımlar (Ajan Masası + Ajan Ordusu ortak çizici) */
function pbHtml(pb) {
  const rec = pb.recommended;
  const opts = pb.options.map((o) => `<details class="pb-o ${o.id === rec ? "rec" : ""} ${o.available ? "" : "off"}" ${o.id === rec ? "open" : ""}><summary><b>${esc(o.title)}</b>${o.id === rec ? `<span class="pb-t">ÖNERİLEN</span>` : ""}${o.available ? "" : `<span class="pb-t off">KAPALI</span>`}</summary>
    <div class="small dim">${esc(o.risk)}</div>${o.steps.length ? `<ol class="pb-s">${o.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>` : ""}</details>`).join("");
  const bl = pb.blockers && pb.blockers.length ? `<details class="pb-o"><summary><b>Engeller (${pb.blockers.length})</b></summary><ul class="pb-s">${pb.blockers.map((b) => `<li><b>${esc(b.agent)}</b> · ${esc(b.why)}<div class="small dim">${b.kind === "bekle" ? "Kısa vadede değişebilir" : "Kalıcı (geçmiş veriye bağlı)"} → ${esc(b.until)}</div></li>`).join("")}</ul></details>` : "";
  return `<div class="pb">${opts}${bl}<div class="small dim">${esc(pb.note)}</div></div>`;
}
async function swLoad() {
  SW.army = null;
  try { SW.army = await api("/agents/army?tf=1h"); } catch (e) { SW.army = null; }
  SW_MK.forEach((m) => {
    const row = SW.army && SW.army.rows.find((x) => x.name === m.k);
    SW.live[m.k] = row && row.ok ? { price: row.price, side: row.side, go: row.go, state: row.playbook.state, simulated: row.simulated, agents: row.playbook.agents, playbook: row.playbook } : null;
  });
}
function swPaintPlan() {
  const b = $("#sw-plan"); if (!b) return;
  const a = SW.army; if (!a) { b.innerHTML = `<div class="muted">Operasyon planı alınamadı. Sunucu çalışıyor mu kontrol et.</div>`; return; }
  const s = a.summary, m = SW_MK[SW.sel], r = SW.live[m.k];
  const chip = (t, c) => `<span class="pb-chip" style="--c:${c}">${t}</span>`;
  b.innerHTML = `<div class="sec" style="margin-top:0">Operasyon planı · sinyale göre seçenekler ve adımlar</div>
  <div class="pb-chips">${chip(s.go + " uygulanabilir", "#22c55e")}${chip(s.wait + " onay bekliyor", "#f59e0b")}${s.watch ? chip(s.watch + " yalnız izle", "#a78bfa") : ""}${chip(s.flat + " yönsüz", "#aeaa9e")}${s.failed ? chip(s.failed + " veri yok", "#ef4444") : ""}${chip("toplam risk %" + (s.total_risk_pct * 100).toFixed(2) + " / %" + (s.risk_cap_pct * 100).toFixed(0), s.total_risk_pct > s.risk_cap_pct ? "#ef4444" : "#3b82f6")}</div>
  <ol class="pb-s">${a.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ol>
  <div class="sec">${esc(m.k)} · ${esc(m.s)} için seçenekler</div>${r && r.playbook ? pbHtml(r.playbook) : `<div class="muted">${esc(m.k)} için karar verisi yok; plan üretilmedi.</div>`}`;
}
function swPaintLive() {
  const b = $("#sw-live"); if (!b) return;
  b.innerHTML = SW_MK.map((m, i) => { const r = SW.live[m.k], v = swVerdict(r);
    return `<div class="sw-row ${i === SW.sel ? "on" : ""}" data-i="${i}"><span class="sw-dot" style="background:${m.c}"></span><b>${m.k}</b><span class="dim small">${esc(m.s)}${r ? " · " + price(r.price) : ""}</span><span class="sw-v" style="color:${v.c}">${esc(v.t)}</span><button type="button" class="btn sw-tg" data-tg="${m.k}" ${SW.tg[m.k] ? "disabled" : ""}>${SW.tg[m.k] || "Telegram'a resim gönder"}</button></div>`; }).join("");
  const sim = Object.values(SW.live).some((r) => r && r.simulated), none = Object.values(SW.live).every((r) => !r);
  const w = $("#sw-warn"); if (w) w.innerHTML = none ? `<div class="banner sim">Canlı karar verisi alınamadı. Sunucu çalışıyor mu kontrol et.</div>` : sim ? `<div class="banner sim">Veri SİMÜLASYON: gerçek piyasa sonucu değildir.</div>` : "";
}
function swPaintChain() {
  const b = $("#sw-chain"); if (!b) return;
  const m = SW_MK[SW.sel], r = SW.live[m.k];
  if (!r) { b.innerHTML = `<div class="muted">${m.k} için canlı karar hattı yok.</div>`; return; }
  const v = swVerdict(r);
  b.innerHTML = `<div class="sw-ch"><div><div class="small muted">${m.k} · ${esc(m.s)} · ${price(r.price)} · ${esc(r.state)}</div><div style="font-size:20px;font-weight:800;color:${v.c}">${esc(v.t)}</div></div><a class="btn ghost small" id="sw-go" href="#/agents">Ajan Masası’nda aç</a></div>
  <div class="sw-chg">${r.agents.map((a) => { const c = AG_COL[a.vote] || AG_COL.PASS; return `<div class="sw-ca" style="border-left:3px solid ${c}"><div style="display:flex;justify-content:space-between"><b>${a.name}</b><span style="color:${c};font-weight:700">${a.vote === "LONG" ? "AL" : a.vote === "SHORT" ? "SAT" : a.vote === "FLAT" ? "NÖTR" : "GEÇ"}</span></div><div class="small dim">${esc(a.role)}</div><div class="small">${esc(a.headline)}</div></div>`; }).join("")}</div>`;
  $("#sw-go").onclick = () => { state.agSel = { market: m.m, symbol: m.s, tf: "" }; };
}
function swPaintRoster() {
  const g = $("#sw-grid"); if (!g) return;
  const q = SW.q.toLowerCase().trim(), goN = SW_MK.filter((m) => SW.live[m.k] && SW.live[m.k].go).length;
  const rows = SW_AG.filter((a) => (SW.fm === "Tümü" || a.g === SW.fm) && (SW.fl === "Tümü" || String(a.l) === SW.fl) && a.name.toLowerCase().includes(q));
  $("#sw-n").textContent = rows.length + " / " + SW_AG.length + " ajan";
  g.innerHTML = rows.length ? rows.map((a) => { const y = SW_LY[a.l]; let live = "";
    if (a.l === 4 && a.g === "Küresel") live = `<div class="sw-lv" style="color:${goN ? "#22c55e" : "#807c6f"}">${goN}/6 piyasada uygulanabilir sinyal</div>`;
    else if (a.l === 4) { const v = swVerdict(SW.live[a.g]), pb = SW.live[a.g] && SW.live[a.g].playbook; live = `<div class="sw-lv" style="color:${v.c}">${esc(v.t)}</div>${pb ? `<div class="small dim">önerilen: ${esc(pb.options.find((o) => o.id === pb.recommended).title)}</div>` : ""}`; }
    return `<div class="sw-ag" data-fn="${a.id}" style="--c:${y.c}"><div class="small dim">#${String(a.id).padStart(3, "0")} · <span style="color:${y.c};font-weight:700">K${a.l + 1} ${y.n}</span></div><div class="sw-nm">${esc(a.name)}</div><div class="small muted">${esc(a.g)}</div>${live}<div class="sw-say small dim">${esc(SW.say[a.id] || "")}</div></div>`; }).join("") : `<div class="muted">Ajan bulunamadı.</div>`;
}
function swReactor() {
  const cv = $("#sw-rc"); if (!cv) return; cancelAnimationFrame(SW.raf);
  const d = devicePixelRatio || 1, x = cv.getContext("2d"); let W = 0, H = 0;
  const loop = (ts) => {
    if (!cv.isConnected) return;
    if (cv.clientWidth !== W || cv.clientHeight !== H) { W = cv.clientWidth; H = cv.clientHeight; cv.width = W * d; cv.height = H * d; }
    const t = ts * 0.001, cx = W / 2, cy = H / 2, R0 = Math.min(W, H) * 0.27;
    x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, W, H);
    for (let k = 0; k < 40; k++) { const ph = k * 0.35; x.beginPath();
      for (let a = 0; a <= 64; a++) { const th = a / 64 * Math.PI * 2, rr = R0 * (0.85 + 0.3 * k / 40) + Math.sin(th * 3 + t * 1.2 + ph) * R0 * 0.07 + Math.cos(th * 5 - t + ph) * R0 * 0.04;
        const X = cx + Math.cos(th + k * 0.03) * rr * 1.12, Y = cy + Math.sin(th + k * 0.03) * rr * 0.8; a ? x.lineTo(X, Y) : x.moveTo(X, Y); }
      x.closePath(); x.strokeStyle = `hsla(${(k * 9 + t * 20) % 360},85%,60%,.4)`; x.lineWidth = 1; x.stroke(); }
    const g = x.createRadialGradient(cx - 8, cy - 10, 4, cx, cy, R0 * 0.55); g.addColorStop(0, "#6b6657"); g.addColorStop(1, "#201f18");
    x.fillStyle = g; x.shadowColor = "#4c9aff"; x.shadowBlur = 26; x.beginPath(); x.arc(cx, cy, R0 * 0.5, 0, 7); x.fill(); x.shadowBlur = 0;
    const bl = (t % 4) > 3.85 ? 0.15 : 1; x.fillStyle = "#edece9"; [-1, 1].forEach((s) => { x.beginPath(); x.ellipse(cx + s * R0 * 0.13, cy, R0 * 0.035, R0 * 0.1 * bl, 0, 0, 7); x.fill(); });
    SW_MK.forEach((m, i) => { const r = SW.live[m.k], th = t * 0.3 + i * Math.PI / 3, X = cx + Math.cos(th) * R0 * 1.32, Y = cy + Math.sin(th) * R0 * 0.95;
      const go = r && r.go, sp = go ? 0.9 : 0.4; x.strokeStyle = (r && r.go ? AG_COL[r.side] : m.c) + "55"; x.lineWidth = 1; x.beginPath(); x.moveTo(cx, cy); x.lineTo(X, Y); x.stroke();
      for (let q = 0; q < 5; q++) { const u = ((t * sp + q / 5 + i * 0.13) % 1), PX = X + (cx - X) * u, PY = Y + (cy - Y) * u; x.fillStyle = "#fff"; x.globalAlpha = 0.9 - u * 0.6; x.beginPath(); x.arc(PX, PY, 2.2, 0, 7); x.fill(); x.globalAlpha = 1; }
      for (let q = 0; q < 2; q++) { const u = ((t * 0.7 + q * 0.5 + i * 0.2) % 1); x.strokeStyle = (r && r.go ? AG_COL[r.side] : m.c); x.globalAlpha = 0.5 * (1 - u); x.beginPath(); x.arc(X, Y, 10 + u * 22, 0, 7); x.stroke(); x.globalAlpha = 1; }
      const col = r && r.go ? AG_COL[r.side] : m.c, big = r && r.go ? 13 : 10;
      x.fillStyle = col; x.shadowColor = col; x.shadowBlur = r && r.go ? 20 : 10; x.beginPath(); x.arc(X, Y, big, 0, 7); x.fill(); x.shadowBlur = 0;
      x.fillStyle = "#0f0f0c"; x.fillRect(X - 3, Y - 3, 1.8, 6); x.fillRect(X + 1.5, Y - 3, 1.8, 6);
      x.fillStyle = "#edece9"; x.font = "700 10px system-ui"; x.textAlign = "center"; x.fillText(m.k.toUpperCase(), X, Y + big + 12); });
    SW.raf = requestAnimationFrame(loop);
  };
  SW.raf = requestAnimationFrame(loop);
}
async function swRefresh() {
  await swLoad(); if (state.route !== "#/swarm" || !$("#sw-live")) return;
  swPaintLive(); swPaintChain(); swPaintPlan(); swPaintRoster();
  state.swT = setTimeout(swRefresh, 10000);
}
function pageSwarm() {
  clearTimeout(state.swT);
  setMain(`<div class="sw-live ${SW.lc ? "min" : ""}" id="sw-livebar"><div class="sw-lh"><b>🎙 Canlı konuşma · 100 ajan</b><span class="sw-ls" id="sw-now">Bağlanıyor…</span><span class="sw-lb"><button class="btn small voice-btn" id="sw-voice">${VOICE.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"}</button><button class="btn small" id="sw-min">${SW.lc ? "▼ Aç" : "▲ Küçült"}</button></span></div><div id="fl-why"></div><div id="fl-top" class="fl-top">Bağlanıyor…</div><div id="fl-feed" class="fl-feed"></div></div>
  <div class="page-h"><h1>Ajan Ordusu <a class="btn pri small" href="#/robo3d" style="margin-left:10px;vertical-align:middle">🤖 3D robot görünümü</a></h1><div class="small muted">100 uzman ajan, 5 katman, 6 piyasa. Her piyasada aynı hat çalışır: <b>Veri → Uzman → Sentez → Risk → Karar</b>. Karar katmanı canlı Ajan Masası’ndan (SPOTTER, PRIOR, EDGE, KELLY, CLOSER, TAKER) beslenir; her sinyal için <b>seçenekler ve adımlar</b> aşağıdaki Operasyon planında çıkar. Gerçek emir göndermez. Eğitim amaçlı, sanal hesap.</div></div>
  <div id="sw-warn"></div>
  <div class="sw-pipe">${SW_LY.map((y, i) => `<div class="sw-ly" style="--c:${y.c}"><div class="small dim">KATMAN ${i + 1} · ${SW_AG.filter((a) => a.l === i).length} ajan</div><b>${y.f}</b><div class="small muted">${y.d}</div></div>`).join("")}</div>
  <div id="rx-host"></div>
  <div class="card" style="margin-top:14px"><div class="sec" style="margin-top:0">Piyasa kararları (canlı)</div><div id="sw-live" class="muted">Yükleniyor…</div></div>
  <div class="card" id="sw-chain" style="margin-top:14px"></div>
  <div class="card" id="sw-plan" style="margin-top:14px">Yükleniyor…</div>
  <div class="sec">Ajan listesi</div>
  <div class="sw-tools"><input class="inp" id="sw-q" placeholder="Ajan ara…" value="${esc(SW.q)}">
  <select class="inp" id="sw-fm">${["Tümü", ...SW_MK.map((m) => m.k), "Küresel"].map((x) => `<option ${x === SW.fm ? "selected" : ""}>${x}</option>`).join("")}</select>
  <select class="inp" id="sw-fl"><option value="Tümü">Tüm katmanlar</option>${SW_LY.map((y, i) => `<option value="${i}" ${String(i) === SW.fl ? "selected" : ""}>K${i + 1} ${y.n}</option>`).join("")}</select><span class="small muted" id="sw-n"></span></div>
  <div class="sw-grid" id="sw-grid"></div>`);
  $("#sw-q").oninput = (e) => { SW.q = e.target.value; swPaintRoster(); };
  $("#sw-fm").onchange = (e) => { SW.fm = e.target.value; swPaintRoster(); };
  $("#sw-fl").onchange = (e) => { SW.fl = e.target.value; swPaintRoster(); };
  $("#sw-live").onclick = (e) => { const g = e.target.closest("[data-tg]"); if (g) return swSend(g.dataset.tg); const r = e.target.closest(".sw-row"); if (r) { SW.sel = +r.dataset.i; swPaintLive(); swPaintChain(); swPaintPlan(); rxLoad(); } };
  $("#sw-voice").onclick = () => VOICE.toggle();
  $("#sw-min").onclick = () => { SW.lc = SW.lc ? 0 : 1; $("#sw-livebar").classList.toggle("min", !!SW.lc); $("#sw-min").textContent = SW.lc ? "▼ Aç" : "▲ Küçült"; };
  swPaintLive(); swPaintChain(); swPaintPlan(); swPaintRoster(); swReactor(); swRefresh(); flEmbed(); rxMount();
}
