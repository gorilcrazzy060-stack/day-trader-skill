/* 3D Çalışma Masası: 12 ajan, tek iş akışı. Veri /workdesk/run'dan gelir; sahne masa_sahne.js'tedir.
   Birleştir/Ayır: masalar tek tek, ekip adası ya da tek büyük masa olur; rapor da aynı gruplara göre birleşir. Sanal hesap. */
const M3 = { ros: null, eng: null, run: null, groups: null, sel: null, pick: null, shown: {}, play: 0, follow: true, auto: 0, f: { market: "crypto", symbol: "", account: 5000, max_loss: 50, or_bars: 2, stop_rule: "or_mid", target_r: 2 } };
const M3_ST = { ok: "Tamam", warn: "Dikkat", block: "Durdurdu", wait: "Bekliyor", off: "Veri yok", work: "Çalışıyor", idle: "Hazır" };
const M3_COL = { ok: "#22c55e", warn: "#f59e0b", block: "#ef4444", wait: "#60a5fa", off: "#64748b", work: "#e2e8f0", idle: "#64748b" };
const M3_V = { HAZIR: "ok", "DİKKAT": "warn", BEKLE: "wait", ENGEL: "block", TEKRAR: "off" };
const m3Save = () => { try { localStorage.setItem("gat-masa3d", JSON.stringify({ groups: M3.groups, f: M3.f, follow: M3.follow })); } catch { /* depolama kapalı */ } };
const m3Preset = (k) => { const a = M3.ros.agents; return k === "tek" ? [a.map((x) => x.id)] : k === "ayri" ? a.map((x) => [x.id]) : M3.ros.teams.map((t) => a.filter((x) => x.team === t.id).map((x) => x.id)); };
const m3Agent = (id) => M3.ros.agents.find((a) => a.id === id);
const m3Team = (id) => M3.ros.teams.find((t) => t.id === id);
const m3Stn = (id) => (M3.shown[id] === "done" ? M3.run?.stations.find((s) => s.id === id) : null);
const m3Stat = (id) => (M3.shown[id] === "work" ? "work" : m3Stn(id)?.status || "idle");
const m3GroupName = (g) => { if (g.length === M3.ros.agents.length) return "Tek masa"; const t = M3.ros.teams.find((t) => { const m = M3.ros.agents.filter((a) => a.team === t.id); return m.length === g.length && m.every((a) => g.includes(a.id)); }); return t ? t.name + " ekibi" : g.map((id) => m3Agent(id).name).join(" + "); };

/* ---------- ekran çizimleri (canvas) ---------- */
const m3P = (v) => (v == null ? "—" : price(v));
function m3Wrap(x, txt, X, Y, W, lh, max) { const ws = String(txt).split(/\s+/); let l = "", n = 0; for (let i = 0; i < ws.length; i++) { const t = l ? l + " " + ws[i] : ws[i]; if (x.measureText(t).width > W && l) { if (++n >= max) { x.fillText(l.replace(/.{1}$/, "") + "…", X, Y); return Y + lh; } x.fillText(l, X, Y); Y += lh; l = ws[i]; } else l = t; } if (l) { x.fillText(l, X, Y); Y += lh; } return Y; }
function m3Candles(x, R, X, Y, W, H, o = {}) {
  const B = R.bars, p = o.plan ? R.plan : null, st = R.or; if (!B?.length) return; let lo = Math.min(...B.map((b) => b[3])), hi = Math.max(...B.map((b) => b[2])); if (p) { lo = Math.min(lo, p.stop); hi = Math.max(hi, p.target); } const pd = (hi - lo) * 0.07 || 1; lo -= pd; hi += pd;
  const fs = o.fs || 17, Rg = p || o.axis ? fs * 7.4 : 6, y = (v) => Y + ((hi - v) / (hi - lo)) * H, n = Math.max(B.length, 24), cw = (W - Rg) / n; x.font = `500 ${fs}px ui-monospace,Menlo,monospace`; x.textAlign = "left"; x.textBaseline = "middle";
  x.strokeStyle = "#18233a"; x.lineWidth = 1; for (let g = 0; g < 5; g++) { const v = lo + ((hi - lo) * (g + 0.5)) / 5; x.beginPath(); x.moveTo(X, y(v)); x.lineTo(X + W - Rg, y(v)); x.stroke(); if (o.axis && !p) { x.fillStyle = "#7587a3"; x.fillText(m3P(v), X + W - Rg + 8, y(v)); } }
  if (st?.high != null) { x.fillStyle = "rgba(56,189,248,.13)"; x.fillRect(X, y(st.high), W - Rg, Math.max(2, y(st.low) - y(st.high))); x.fillStyle = "rgba(56,189,248,.28)"; x.fillRect(X, y(st.high), cw * st.bars, Math.max(2, y(st.low) - y(st.high))); }
  B.forEach((b, i) => { const c = b[4] >= b[1] ? "#22c55e" : "#ef4444", cx = X + cw * (i + 0.5); x.strokeStyle = x.fillStyle = c; x.lineWidth = Math.max(1, cw * 0.12); x.beginPath(); x.moveTo(cx, y(b[2])); x.lineTo(cx, y(b[3])); x.stroke(); const t = Math.min(y(b[1]), y(b[4])); x.fillRect(cx - cw * 0.34, t, cw * 0.68, Math.max(1.5, Math.abs(y(b[1]) - y(b[4])))); });
  if (R.entry_bar != null && o.mark) { const cx = X + cw * (R.entry_bar + 0.5), b = B[R.entry_bar], yy = y(b[3]) + 8; x.fillStyle = "#fbbf24"; x.beginPath(); x.moveTo(cx, yy); x.lineTo(cx - 9, yy + 16); x.lineTo(cx + 9, yy + 16); x.fill(); }
  const ly = p && m3Spread([y(p.target), y(p.entry), y(p.stop)], fs * 2);
  if (p) [["Hedef", p.target, "#22c55e"], ["Giriş", p.entry, "#e2e8f0"], ["Stop", p.stop, "#ef4444"]].forEach(([k, v, c], i) => { x.strokeStyle = c; x.lineWidth = 2; x.setLineDash([8, 5]); x.beginPath(); x.moveTo(X, y(v)); x.lineTo(X + W - Rg, y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = c; x.fillText(m3P(v), X + W - Rg + 8, ly[i]); x.font = `500 ${fs * 0.72}px system-ui,sans-serif`; x.fillText(k, X + W - Rg + 8, ly[i] - fs * 0.95); x.font = `500 ${fs}px ui-monospace,Menlo,monospace`; });
  x.textBaseline = "alphabetic";
}
function m3Spread(ys, gap) { const o = ys.map((y, i) => [y, i]).sort((a, b) => a[0] - b[0]), r = []; const mid = o[1][0]; o[0][0] = Math.min(o[0][0], mid - gap); o[2][0] = Math.max(o[2][0], mid + gap); o.forEach(([y, i]) => (r[i] = y)); return r; }
function m3Head(x, w, a, st, c) { x.fillStyle = "#070b13"; x.fillRect(0, 0, w, 9999); x.fillStyle = "#0e1624"; x.fillRect(0, 0, w, 50); x.fillStyle = c; x.fillRect(0, 48, w, 2); x.textAlign = "left"; x.fillStyle = "#e8eef8"; x.font = "700 25px system-ui,sans-serif"; x.fillText(a.name, 20, 34); x.textAlign = "right"; x.fillStyle = M3_COL[st]; x.font = "700 20px system-ui,sans-serif"; x.fillText("● " + M3_ST[st], w - 18, 33); x.textAlign = "left"; }
function m3Screen(id, tick = 0) {
  const u = M3.eng?.by(id); if (!u) return; const a = m3Agent(id), c = m3Team(a.team).color, st = m3Stat(id), s = m3Stn(id), R = M3.run, x = u.cv.getContext("2d"), W = 768, H = 448; m3Head(x, W, a, st, c);
  const big = (t, col = "#f1f5f9", y = 108, fs = 34) => { x.fillStyle = col; x.font = `700 ${fs}px system-ui,sans-serif`; return m3Wrap(x, t, 24, y, W - 48, fs * 1.2, 2); }, small = (t, y, col = "#a9b8cf", fs = 22, max = 2) => { x.fillStyle = col; x.font = `500 ${fs}px system-ui,sans-serif`; return m3Wrap(x, t, 24, y, W - 48, fs * 1.32, max); };
  if (st === "work") { x.strokeStyle = "#1b2740"; x.lineWidth = 1; for (let i = 0; i < 9; i++) { x.beginPath(); for (let k = 0; k <= W; k += 12) x.lineTo(k, 90 + i * 38 + Math.sin(k * 0.02 + i + tick * 0.5) * 9); x.stroke(); } big("Çalışıyor" + ".".repeat(tick % 4), c, 220, 44); small(a.role, 272); x.fillStyle = "#16213a"; x.fillRect(24, 320, W - 48, 8); x.fillStyle = c; x.fillRect(24 + ((tick * 60) % (W - 200)), 320, 150, 8); }
  else if (!s) { x.globalAlpha = 0.16; x.fillStyle = c; x.font = "800 190px system-ui,sans-serif"; x.fillText(String(u.i + 1).padStart(2, "0"), W - 280, 400); x.globalAlpha = 1; big(a.role, "#e2e8f0", 170, 38); small("beceri: " + a.skill, 290, "#7587a3"); }
  else if (["entry", "exit"].includes(id) && R.bars.length) { x.fillStyle = "#f1f5f9"; x.font = "700 24px system-ui,sans-serif"; m3Wrap(x, `${R.symbol}  ${s.headline}`, 20, 86, W - 40, 30, 1); m3Candles(x, R, 18, 108, W - 30, 318, { plan: id === "exit", mark: true, axis: true, fs: 19 }); }
  else if (id === "timemachine" && s.bands?.length > 2) { const B = s.bands, p = R.plan; let lo = Math.min(p.stop, ...B.map((b) => b[0])), hi = Math.max(p.target, ...B.map((b) => b[4])); const y = (v) => 116 + ((hi - v) / (hi - lo)) * 300, X = (i) => 20 + (i / (B.length - 1)) * (W - 190), poly = (i, j, al) => { x.globalAlpha = al; x.fillStyle = c; x.beginPath(); B.forEach((b, k) => x.lineTo(X(k), y(b[i]))); for (let k = B.length - 1; k >= 0; k--) x.lineTo(X(k), y(B[k][j])); x.fill(); x.globalAlpha = 1; };
    x.fillStyle = "#f1f5f9"; x.font = "700 27px system-ui,sans-serif"; x.fillText(s.headline, 20, 88); poly(0, 4, 0.16); poly(1, 3, 0.32); x.strokeStyle = "#ddd6fe"; x.lineWidth = 3; x.beginPath(); B.forEach((b, k) => x.lineTo(X(k), y(b[2]))); x.stroke(); const ly = m3Spread([y(p.target), y(p.entry), y(p.stop)], 24); [["Hedef", p.target, "#22c55e"], ["Giriş", p.entry, "#e2e8f0"], ["Stop", p.stop, "#ef4444"]].forEach(([k, v, cc], i) => { x.strokeStyle = cc; x.lineWidth = 2; x.setLineDash([8, 6]); x.beginPath(); x.moveTo(20, y(v)); x.lineTo(W - 170, y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = cc; x.font = "600 19px system-ui,sans-serif"; x.fillText(`${k} ${m3P(v)}`, W - 162, ly[i] + 6); }); }
  else if (id === "scanner") { big(s.headline, "#f1f5f9", 92, 28); const nm = { triggered: "KIRILIM", waiting: "bekliyor", forming: "oluşuyor", below: "altında" }, cl = { triggered: "#22c55e", waiting: "#60a5fa", forming: "#60a5fa", below: "#ef4444" }; s.rows.forEach((r, i) => { const y = 142 + i * 38; if (r.symbol === R.symbol) { x.fillStyle = "rgba(56,189,248,.16)"; x.fillRect(12, y - 27, W - 24, 36); } x.font = "600 23px ui-monospace,Menlo,monospace"; x.fillStyle = "#e2e8f0"; x.fillText(r.symbol, 24, y); x.textAlign = "right"; x.fillText(m3P(r.last), 440, y); x.fillStyle = cl[r.state]; x.fillText(nm[r.state], 600, y); x.fillText(r.pct_over != null ? pct(r.pct_over) : "", W - 24, y); x.textAlign = "left"; }); }
  else if (id === "council" && s.votes) { big(s.headline, "#f1f5f9", 96, 30); const vc = { LONG: "#16a34a", SHORT: "#dc2626" }, vt = { LONG: "AL", SHORT: "SAT", FLAT: "YÖNSÜZ", PASS: "PAS" }; s.votes.forEach((v, i) => { const X = 20 + (i % 3) * 246, Y = 136 + ((i / 3) | 0) * 146; x.fillStyle = vc[v.vote] || "#263248"; x.beginPath(); x.roundRect(X, Y, 234, 132, 12); x.fill(); x.fillStyle = "#fff"; x.font = "700 22px system-ui,sans-serif"; x.fillText(v.name, X + 16, Y + 38); x.font = "800 42px system-ui,sans-serif"; x.fillText(vt[v.vote] || v.vote, X + 16, Y + 98); }); }
  else if (id === "risk" && s.checks) { big(s.headline, M3_COL[s.status], 98, 32); let y = 146; [...s.checks.fails.map((t) => [0, t]), ...s.checks.passes.map((t) => [1, t])].slice(0, 7).forEach(([ok, t]) => { x.fillStyle = ok ? "#22c55e" : "#ef4444"; x.font = "800 24px system-ui,sans-serif"; x.fillText(ok ? "✔" : "✖", 24, y); x.fillStyle = "#d5deec"; x.font = "500 23px system-ui,sans-serif"; x.fillText(t, 62, y, W - 90); y += 41; }); }
  else if (id === "broker" && s.ticket) { const t = s.ticket; x.fillStyle = "#f2efe6"; x.beginPath(); x.roundRect(110, 74, W - 220, 350, 8); x.fill(); x.fillStyle = "#1b2230"; x.font = "800 27px ui-monospace,Menlo,monospace"; x.fillText("SANAL EMİR BİLETİ", 140, 120); x.fillStyle = "#15803d"; x.font = "800 38px system-ui,sans-serif"; x.fillText(`AL ${t.symbol}`, 140, 176, 480); x.font = "600 23px ui-monospace,Menlo,monospace"; [["Adet", num(t.qty, t.qty % 1 ? 4 : 0)], ["Giriş", m3P(t.entry)], ["Stop", m3P(t.stop)], ["Hedef", m3P(t.target)], ["En çok kayıp", `${num(t.max_loss)} ${t.currency}`]].forEach(([k, v], i) => { x.fillStyle = "#4b5668"; x.fillText(k, 140, 220 + i * 34); x.textAlign = "right"; x.fillStyle = "#111827"; x.fillText(v, W - 140, 220 + i * 34); x.textAlign = "left"; }); x.fillStyle = R.can_approve ? "#b45309" : "#6b7280"; x.font = "800 23px system-ui,sans-serif"; x.fillText(M3.opened ? "AÇILDI (sanal hesap)" : R.can_approve ? "ONAY BEKLİYOR" : "ONAYLANAMAZ", 140, 402); }
  else if (id === "analyst" && s.quarters) { big(s.headline, "#f1f5f9", 92, 26); const Q = [...s.quarters].reverse(), mx = Math.max(...Q.map((q) => q.revenue || 0)) || 1; Q.forEach((q, i) => { const X = 40 + i * 142, h = ((q.revenue || 0) / mx) * 210, n = (Math.max(0, q.net_income || 0) / mx) * 210; x.fillStyle = "#1d4e78"; x.fillRect(X, 390 - h, 96, h); x.fillStyle = "#38bdf8"; x.fillRect(X, 390 - n, 96, n); x.fillStyle = "#9fb0c9"; x.font = "600 18px system-ui,sans-serif"; x.fillText(q.fiscal, X, 418); x.fillText(num((q.revenue || 0) / 1e9, 1) + " mr$", X, 380 - h); }); x.fillStyle = "#7587a3"; x.fillText("koyu: gelir, açık: net kâr", W - 250, 150); }
  else { let y = big(s.headline, s.status === "off" ? "#94a3b8" : "#f1f5f9", 112, 34) + 10; s.lines.forEach((l) => { if (y < 430) { x.fillStyle = c; x.fillRect(24, y - 15, 5, 18); x.fillStyle = "#c2cee0"; x.font = "500 22px system-ui,sans-serif"; y = m3Wrap(x, l, 42, y, W - 70, 29, 2) + 9; } }); }
  // dikey ekran: iş akışında neredeyiz
  const z = u.cv2.getContext("2d"); z.fillStyle = "#070b13"; z.fillRect(0, 0, 320, 528); z.fillStyle = c; z.fillRect(0, 0, 320, 4); z.fillStyle = "#8fa1bd"; z.font = "700 19px system-ui,sans-serif"; z.fillText(R ? R.symbol : "İş akışı", 16, 34); M3.ros.agents.forEach((g, i) => { const q = m3Stat(g.id), y = 68 + i * 38; if (g.id === id) { z.fillStyle = "rgba(255,255,255,.09)"; z.fillRect(6, y - 25, 308, 35); } z.fillStyle = M3_COL[q]; z.beginPath(); z.arc(24, y - 7, 7, 0, 7); z.fill(); z.fillStyle = g.id === id ? "#fff" : "#a9b8cf"; z.font = `${g.id === id ? 700 : 500} 20px system-ui,sans-serif`; z.fillText(g.name, 44, y); });
  M3.eng.screens(id);
}
function m3Wall() {
  const e = M3.eng; if (!e) return; const x = e.wallCv.getContext("2d"), W = 1792, H = 704, R = M3.run && Object.values(M3.shown).some((v) => v === "done") ? M3.run : null; x.fillStyle = "#060a12"; x.fillRect(0, 0, W, H); x.textAlign = "left";
  if (!R) { const g = x.createLinearGradient(500, 0, 1300, 0); g.addColorStop(0, "#22c55e"); g.addColorStop(1, "#38bdf8"); x.textAlign = "center"; x.fillStyle = g; x.font = "900 128px system-ui,sans-serif"; x.fillText("CRAZZYGORİLLA", W / 2, 330); x.fillStyle = "#9fb0c9"; x.font = "500 46px system-ui,sans-serif"; x.fillText("12 ajan, tek masa. Çalıştırınca plan burada görünür.", W / 2, 420); x.textAlign = "left"; }
  else {
    const fin = M3.shown.alerts === "done", v = fin ? R.verdict : null, vc = v ? M3_COL[M3_V[v.code]] : "#e2e8f0", pl = M3.shown.exit === "done" && R.plan; x.fillStyle = "#e8eef8"; x.font = "800 58px system-ui,sans-serif"; x.fillText(R.symbol, 40, 78); const sw = x.measureText(R.symbol).width; x.fillStyle = "#8fa1bd"; x.font = "500 32px system-ui,sans-serif"; x.fillText(`${R.name}, ${R.market_name}, ${R.day.split("-").reverse().join(".")}`, 64 + sw, 76, 640); if (R.sim) { x.fillStyle = "#f59e0b"; x.font = "800 30px system-ui,sans-serif"; x.fillText("SİMÜLASYON VERİSİ", 40, 122); }
    m3Candles(x, R, 40, 146, 1130, 520, { plan: pl, mark: M3.shown.entry === "done", axis: true, fs: 26 }); x.fillStyle = "#0c1422"; x.beginPath(); x.roundRect(1210, 34, 546, 636, 18); x.fill(); x.fillStyle = vc; x.font = "900 74px system-ui,sans-serif"; x.fillText(v ? v.code : "Çalışıyor", 1244, 122, 480); x.fillStyle = "#c2cee0"; x.font = "500 25px system-ui,sans-serif"; if (v) m3Wrap(x, v.text, 1244, 162, 480, 32, 3);
    M3.ros.agents.forEach((g, i) => { const q = m3Stat(g.id), y = 288 + i * 32; x.fillStyle = M3_COL[q]; x.beginPath(); x.arc(1254, y - 8, 8, 0, 7); x.fill(); x.fillStyle = "#d5deec"; x.font = "600 23px system-ui,sans-serif"; x.fillText(g.name, 1276, y); x.textAlign = "right"; x.fillStyle = M3_COL[q]; x.fillText(M3_ST[q], 1726, y); x.textAlign = "left"; });
  }
  e.wallTx.needsUpdate = true;
}

/* ---------- panel ---------- */
const m3Badge = (st) => `<span class="m3-st" style="--c:${M3_COL[st]}">${M3_ST[st]}</span>`;
function m3Rail() {
  const h = $("#m3-rail"); if (!h) return;
  h.innerHTML = M3.ros.agents.map((a, i) => { const st = m3Stat(a.id); return `<button type="button" class="m3-step ${M3.sel === a.id ? "sel" : ""} ${st === "work" ? "work" : ""} ${M3.pick?.includes(a.id) ? "pick" : ""}" data-id="${a.id}" style="--c:${M3_COL[st]};--t:${m3Team(a.team).color}" title="${esc(a.role)}"><i>${i + 1}</i><span>${esc(a.name)}</span></button>`; }).join("");
}
function m3Side() {
  const h = $("#m3-side"); if (!h) return; const R = M3.run, fin = M3.shown.alerts === "done"; let html = "";
  if (M3.busy) html += `<div class="m3-verd" style="--c:#e2e8f0"><b>Çalışıyor</b><span>Ajanlar sonuçlarını sıradaki masaya veriyor.</span></div>`;
  else if (R && fin) html += `<div class="m3-verd" style="--c:${M3_COL[M3_V[R.verdict.code]]}"><b>${esc(R.verdict.code)}</b><span>${esc(R.verdict.text)}</span></div>`;
  else html += `<div class="m3-verd" style="--c:#60a5fa"><b>Masa hazır</b><span>Piyasayı seç ve çalıştır. Enstrümanı boş bırakırsan Tarayıcı kendisi seçer.</span></div>`;
  if (R && fin && R.ticket) { const t = R.ticket; html += `<div class="m3-tick"><div class="m3-tt"><b>AL ${esc(t.symbol)}</b><span>sanal hesap</span></div><dl><dt>Adet</dt><dd>${num(t.qty, t.qty % 1 ? 4 : 0)}</dd><dt>Giriş</dt><dd>${price(t.entry)}</dd><dt>Stop</dt><dd class="down">${price(t.stop)}</dd><dt>Hedef</dt><dd class="up">${price(t.target)}</dd><dt>En çok kayıp</dt><dd>${num(t.max_loss)} ${esc(t.currency)}</dd><dt>Son saat</dt><dd>${esc(R.flat_by)}</dd></dl>${M3.opened ? `<div class="m3-okd">Sanal pozisyon açıldı. <a href="#/trades">Açık işlemlere git</a></div>` : R.can_approve ? `<button type="button" class="btn primary m3-wide" id="m3-ok">Sanal alışı onayla</button>` : `<button type="button" class="btn m3-wide" disabled>Bu bilet onaylanamaz</button>`}</div>`; }
  if (M3.sel) {
    const a = m3Agent(M3.sel), s = m3Stn(M3.sel), g = M3.groups.find((x) => x.includes(M3.sel));
    html += `<div class="m3-card" style="--t:${m3Team(a.team).color}"><div class="m3-ch"><b>${esc(a.name)}</b>${m3Badge(m3Stat(a.id))}<button type="button" class="m3-x" id="m3-close" aria-label="Kapat">✕</button></div><div class="m3-role">${esc(a.role)} · <code>${esc(a.skill)}</code></div>${s ? `<p>${esc(s.headline)}</p><ul>${s.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}<div class="m3-row"><button type="button" class="btn small" id="m3-over">Ekranına yaklaş</button>${g.length > 1 ? `<button type="button" class="btn small" id="m3-split">Bu masayı ayır</button>` : ""}<button type="button" class="btn small" id="m3-join">Birleştir</button></div></div>`;
  }
  const rank = { block: 5, warn: 4, work: 3, wait: 2, off: 1, ok: 0, idle: 0 };
  html += `<div class="m3-gh">Masalar <span>${M3.groups.length}</span></div>` + M3.groups.map((g, i) => { const w = g.map(m3Stat).sort((a, b) => rank[b] - rank[a])[0]; return `<details class="m3-g" data-i="${i}" ${M3.open?.has(i) || M3.groups.length === 1 ? "open" : ""}><summary><b>${esc(m3GroupName(g))}</b>${m3Badge(w)}</summary>${g.map((id) => { const s = m3Stn(id); return `<button type="button" class="m3-l" data-id="${id}" style="--c:${M3_COL[m3Stat(id)]}"><i></i><span><b>${esc(m3Agent(id).name)}</b>${esc(s ? s.headline : m3Agent(id).role)}</span></button>`; }).join("")}</details>`; }).join("");
  if (R) html += `<div class="m3-note">${esc(R.disclaimer)}</div>`;
  h.innerHTML = html;
  const on = (q, f) => { const b = $(q); if (b) b.onclick = f; };
  on("#m3-close", () => m3Select(null)); on("#m3-over", () => M3.eng?.focus(M3.sel, true)); on("#m3-split", () => { const id = M3.sel; m3Groups(M3.groups.flatMap((g) => (g.includes(id) ? [g.filter((x) => x !== id), [id]] : [g]))); });
  on("#m3-join", () => m3PickStart([M3.sel])); on("#m3-ok", m3Approve);
  h.querySelectorAll(".m3-l").forEach((b) => (b.onclick = () => m3Select(b.dataset.id))); h.querySelectorAll("details").forEach((d) => (d.ontoggle = () => { M3.open = M3.open || new Set(); d.open ? M3.open.add(+d.dataset.i) : M3.open.delete(+d.dataset.i); }));
}
function m3Bar() {
  const k = JSON.stringify(M3.groups), cur = ["ayri", "ekip", "tek"].find((p) => JSON.stringify(m3Preset(p)) === k); document.querySelectorAll("#m3-lay [data-p]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.p === cur)));
  const c = $("#m3-cust"); if (!c) return; c.setAttribute("aria-pressed", String(!cur || !!M3.pick)); const p = $("#m3-pick"); p.hidden = !M3.pick; if (M3.pick) p.innerHTML = `<span>${M3.pick.length ? esc(M3.pick.map((id) => m3Agent(id).name).join(" + ")) : "Birleştirmek istediğin ajanlara dokun"}</span><button type="button" class="btn small primary" id="m3-do" ${M3.pick.length > 1 ? "" : "disabled"}>Masaları birleştir</button><button type="button" class="btn small" id="m3-cancel">Vazgeç</button>`;
  if (M3.pick) { $("#m3-do").onclick = () => { const s = M3.pick; M3.pick = null; m3Groups([s, ...M3.groups.map((g) => g.filter((id) => !s.includes(id)))]); }; $("#m3-cancel").onclick = () => { M3.pick = null; m3Paint(); }; }
  M3.eng?.units.forEach((u) => u.lab.classList.toggle("pick", !!M3.pick?.includes(u.a.id)));
}
const m3Paint = () => { m3Rail(); m3Side(); m3Bar(); };
function m3PickStart(ids) { M3.pick = ids; M3.sel = null; M3.eng?.home(); m3Paint(); }
function m3Groups(gs) { const ord = M3.ros.agents.map((a) => a.id); M3.groups = gs.map((g) => [...g].sort((a, b) => ord.indexOf(a) - ord.indexOf(b))).filter((g) => g.length).sort((a, b) => ord.indexOf(a[0]) - ord.indexOf(b[0])); M3.open = null; M3.sel = null; m3Save(); M3.eng?.layout(M3.groups); M3.eng?.home(); m3Paint(); }
function m3Select(id) { if (M3.pick && id) { M3.pick = M3.pick.includes(id) ? M3.pick.filter((x) => x !== id) : [...M3.pick, id]; return m3Paint(); } M3.sel = id; id ? M3.eng?.focus(id) : M3.eng?.home(); m3Rail(); m3Side(); }

/* ---------- çalıştırma ---------- */
const m3Wait = (ms) => new Promise((r) => setTimeout(r, ms));
const m3Here = () => state.route === "#/masa3d" && !!$("#m3-stage");
async function m3Run(auto) {
  if (M3.busy) return; const my = ++M3.play, alive = () => m3Here() && my === M3.play, ids = M3.ros.agents.map((a) => a.id); M3.busy = true; M3.skip = false; M3.opened = null; M3.shown = {}; M3.run = null; if (!auto) { M3.sel = null; M3.eng?.home(); }
  const btn = $("#m3-go"); btn.textContent = "Atla"; ids.forEach((id) => { M3.eng?.setStatus(id, "idle"); M3.eng?.label(id, ""); m3Screen(id); }); m3Wall();
  const set = (id, st) => { M3.shown[id] = st; M3.eng?.setStatus(id, m3Stat(id)); M3.eng?.label(id, st === "done" ? m3Stn(id).headline : "çalışıyor…"); m3Screen(id); };
  set("scanner", "work"); M3.eng?.setActive("scanner"); m3Paint();
  try {
    M3.run = await api("/workdesk/run", { method: "POST", body: M3.f }); if (!alive()) return;
    for (let i = 0; i < ids.length; i++) {
      const id = ids[i]; if (!M3.skip) { if (M3.shown[id] !== "work") set(id, "work"); M3.eng?.setActive(id); if (M3.follow && !auto) M3.eng?.focus(id); m3Rail(); await m3Wait(M3.follow && !auto ? 1500 : 650); if (!alive()) return; }
      set(id, "done"); const s = m3Stn(id); if (VOICE.on && !M3.skip && s.status !== "off") VOICE.feed([{ t: Date.now() / 1000, agent: id, label: m3Agent(id).name, text: s.headline, kind: "" }]);
      m3Wall(); if (!M3.skip) { m3Side(); m3Rail(); if (M3.follow && !auto) await m3Wait(700); if (ids[i + 1]) M3.eng?.pass(id, ids[i + 1]); if (!alive()) return; }
    }
    ids.forEach((id) => m3Screen(id));
  } catch (e) { if (alive()) { M3.shown = {}; M3.run = null; ids.forEach((id) => { M3.eng?.setStatus(id, "idle"); M3.eng?.label(id, ""); m3Screen(id); }); m3Wall(); toast(e.message, "bad"); } }
  finally { if (my === M3.play) { M3.busy = false; M3.eng?.setActive(null); if (m3Here()) { if (!M3.sel && !auto) M3.eng?.home(); $("#m3-go").textContent = "Masayı çalıştır"; m3Paint(); } } }
}
async function m3Approve() {
  const b = $("#m3-ok"), id = M3.run?.run_id; if (!id) return; b.disabled = true;
  try { const r = await api("/workdesk/approve", { method: "POST", body: { run_id: id } }); M3.opened = r.opened; toast(`Sanal alış açıldı: ${r.opened.symbol}. Stop ve hedef alarmı kuruldu.`, "ok"); m3Screen("broker"); } catch (e) { toast(e.message, "bad"); M3.run.can_approve = false; }
  if (m3Here()) m3Side();
}
async function pageMasa3d() {
  clearInterval(M3.auto); M3.auto = 0; M3.play++; M3.busy = false; M3.pick = null;
  const ros = M3.ros || (M3.ros = await api("/workdesk/roster")); if (state.route !== "#/masa3d") return;
  if (!M3.groups) { let s = {}; try { s = JSON.parse(localStorage.getItem("gat-masa3d") || "{}"); } catch { /* bozuk kayıt */ } const all = ros.agents.map((a) => a.id).sort().join(); M3.groups = Array.isArray(s.groups) && s.groups.flat().sort().join() === all ? s.groups : m3Preset("ekip"); if (s.f) Object.keys(M3.f).forEach((k) => { if (typeof s.f[k] === typeof M3.f[k]) M3.f[k] = s.f[k]; }); if (s.follow === false) M3.follow = false; }
  if (!state.markets.some((m) => m.id === M3.f.market)) M3.f.market = state.markets[0]?.id || "crypto";
  const f = M3.f, opt = (v, t, c) => `<option value="${esc(v)}" ${String(v) === String(c) ? "selected" : ""}>${esc(t)}</option>`;
  setMain(`<div class="m3">
  <div class="m3-top"><h1>Çalışma Masası</h1><div class="m3-seg" id="m3-lay" role="group" aria-label="Masa düzeni"><button type="button" data-p="ayri">Ayrı masalar</button><button type="button" data-p="ekip">Ekip adaları</button><button type="button" data-p="tek">Tek masa</button><button type="button" id="m3-cust">Kendin birleştir</button></div></div>
  <div class="m3-pick" id="m3-pick" hidden></div>
  <form class="m3-form" id="m3-form"><label>Piyasa<select name="market">${state.markets.map((m) => opt(m.id, m.name, f.market)).join("")}</select></label><label>Enstrüman<select name="symbol"></select></label><label>Bütçe<input name="account" type="number" min="100" step="any" value="${f.account}"></label><label>İşlem başı en çok kayıp<input name="max_loss" type="number" min="1" step="any" value="${f.max_loss}"></label><label>Açılış aralığı<select name="or_bars">${[1, 2, 3, 4].map((n) => opt(n, n * 15 + " dk", f.or_bars)).join("")}</select></label><label>Stop<select name="stop_rule">${opt("or_mid", "Aralık ortası", f.stop_rule)}${opt("or_low", "Aralık dibi", f.stop_rule)}</select></label><label>Hedef<select name="target_r">${[1, 1.5, 2, 3].map((n) => opt(n, String(n).replace(".", ",") + "R", f.target_r)).join("")}</select></label><button class="btn primary" id="m3-go">Masayı çalıştır</button></form>
  <div class="m3-body"><div class="m3-stage" id="m3-stage"><div class="m3-labs" id="m3-labs"></div><div class="m3-load" id="m3-load">Ofis hazırlanıyor…</div><div class="m3-cam"><button type="button" id="m3-home">Genel görünüm</button><button type="button" id="m3-wall">Duvar ekranı</button><button type="button" id="m3-fol" aria-pressed="${M3.follow}">Ajanı takip et</button><button type="button" id="m3-lab" aria-pressed="true">Etiketler</button><button type="button" id="m3-auto" aria-pressed="false">Her dakika çalıştır</button><button type="button" class="voice-btn" id="m3-voice">${VOICE.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"}</button><button type="button" id="m3-full">Tam ekran</button></div></div><div class="m3-side" id="m3-side"></div></div>
  <div class="m3-rail" id="m3-rail" aria-label="İş akışı"></div></div>`);
  const F = $("#m3-form"), syms = () => { const m = state.markets.find((x) => x.id === f.market); if (f.symbol && !m.instruments.some((i) => i.symbol === f.symbol)) f.symbol = ""; F.symbol.innerHTML = opt("", "Tarayıcı seçsin", f.symbol) + m.instruments.map((i) => opt(i.symbol, i.symbol === i.name ? i.symbol : `${i.symbol} · ${i.name}`, f.symbol)).join(""); }; syms();
  const read = () => { ["account", "max_loss", "or_bars", "target_r"].forEach((k) => (f[k] = +F[k].value)); f.market = F.market.value; f.symbol = F.symbol.value; f.stop_rule = F.stop_rule.value; m3Save(); };
  F.onchange = (e) => { read(); if (e.target.name === "market") { f.symbol = ""; syms(); } }; F.onsubmit = (e) => { e.preventDefault(); if (M3.busy) { M3.skip = true; return; } read(); m3Run(); };
  $("#m3-lay").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; if (b.id === "m3-cust") return M3.pick ? ((M3.pick = null), m3Paint()) : m3PickStart([]); M3.pick = null; m3Groups(m3Preset(b.dataset.p)); };
  $("#m3-rail").onclick = (e) => { const b = e.target.closest(".m3-step"); if (b) m3Select(b.dataset.id); };
  const tog = (q, fn) => ($(q).onclick = (e) => e.currentTarget.setAttribute("aria-pressed", String(fn())));
  $("#m3-home").onclick = () => m3Select(null); $("#m3-wall").onclick = () => { M3.sel = null; M3.eng?.wallView(); m3Rail(); m3Side(); }; tog("#m3-fol", () => { M3.follow = !M3.follow; m3Save(); return M3.follow; }); tog("#m3-lab", () => !$("#m3-labs").classList.toggle("off")); $("#m3-voice").onclick = () => VOICE.toggle();
  tog("#m3-auto", () => { if (M3.auto) { clearInterval(M3.auto); M3.auto = 0; return false; } M3.auto = setInterval(() => { if (!m3Here()) { clearInterval(M3.auto); M3.auto = 0; return; } if (!document.hidden) m3Run(true); }, 60000); if (!M3.busy) m3Run(true); return true; });
  $("#m3-full").onclick = () => { const s = $("#m3-stage"); document.fullscreenElement ? document.exitFullscreen() : s.requestFullscreen ? s.requestFullscreen().catch(() => s.classList.toggle("big")) : s.classList.toggle("big"); };
  if (M3.run && M3.shown.alerts !== "done") { M3.shown = {}; M3.run = null; } m3Paint();
  try {
    if (!M3.eng) { const mod = await import("./masa_sahne.js"); if (!m3Here()) return; M3.eng = new mod.Sahne(ros.agents, ros.teams, { onPick: m3Select, onTick: (n) => { Object.keys(M3.shown).forEach((id) => M3.shown[id] === "work" && m3Screen(id, n)); if (n % 60 === 0) M3.eng.clocks(); } }); }
    M3.eng.layout(M3.groups, true); ros.agents.forEach((a) => { M3.eng.setStatus(a.id, m3Stat(a.id)); M3.eng.label(a.id, m3Stn(a.id)?.headline || ""); m3Screen(a.id); }); M3.eng.setActive(null); m3Wall(); M3.eng.clocks(); M3.eng.mount($("#m3-stage"), $("#m3-labs")); M3.eng.home(true); m3Bar(); $("#m3-load").remove();
  } catch (e) { console.warn("3D sahne açılamadı:", e); const l = $("#m3-load"); if (l) l.textContent = "Bu cihazda 3D açılamadı (WebGL gerekli). Ajanlar yine çalışır; sonuçlar yandaki listede."; }
}
