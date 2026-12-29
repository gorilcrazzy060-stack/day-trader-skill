/* 3D Çalışma Masası: 12 ajan masada, 4 yardımcı ekip arka ofiste, tek iş akışı. Veri /workdesk/run'dan gelir; sahne masa_sahne.js'tedir.
   Birleştir/Ayır: masalar tek tek, ekip adası ya da tek büyük masa olur; rapor da aynı gruplara göre birleşir. Sanal hesap. */
const M3 = { ros: null, eng: null, run: null, groups: null, sel: null, pick: null, shown: {}, play: 0, follow: false, tm: 0, next: 0, n: 0, at: 0, cur: null, err: "", px: null, side: null, f: { market: "crypto", symbol: "", account: 5000, max_loss: 50, or_bars: 2, stop_rule: "or_mid", target_r: 2 } };
const M3_ST = { ok: "Tamam", warn: "Dikkat", block: "Durdurdu", wait: "Bekliyor", off: "Veri yok", work: "Çalışıyor", idle: "Hazır" };
const M3_COL = { ok: "#22c55e", warn: "#f59e0b", block: "#ef4444", wait: "#60a5fa", off: "#807c6f", work: "#eceae6", idle: "#807c6f" };
const M3_V = { HAZIR: "ok", "DİKKAT": "warn", BEKLE: "wait", ENGEL: "block", TEKRAR: "off" };
const m3Save = () => { try { localStorage.setItem("gat-masa3d", JSON.stringify({ groups: M3.groups, f: M3.f, fol: M3.follow })); } catch { /* depolama kapalı */ } };
const m3Preset = (k) => { const a = M3.ros.agents; return k === "tek" ? [a.map((x) => x.id)] : k === "ayri" ? a.map((x) => [x.id]) : M3.ros.teams.map((t) => a.filter((x) => x.team === t.id).map((x) => x.id)); };
const m3Agent = (id) => M3.ros.agents.find((a) => a.id === id);
const m3Team = (id) => M3.ros.teams.find((t) => t.id === id);
/* arka ofis ekipleri: kimlikleri b- ile başlar; hangi masaya iş verdikleri M3_TO'dadır (Yayın Ekibi en sonda özet yazar) */
const m3Back = (id) => M3.ros.back.find((b) => b.id === id);
const M3_TO = { news: ["b-ara"], council: ["b-ordu", "b-ind"] };
const M3_IC = { scanner: "funnel", news: "newspaper", analyst: "article", congress: "globe-hemisphere-west", entry: "crosshair", council: "users-three", exit: "flag-banner", timemachine: "clock-counter-clockwise", budget: "briefcase", risk: "shield-check", broker: "swap", alerts: "bell-ringing", "b-ind": "wave-sine", "b-ordu": "brain", "b-ara": "map-trifold", "b-yayin": "broadcast" };
const m3Stn = (id) => (M3.shown[id] === "done" ? [...M3.run.stations, ...M3.run.back].find((s) => s.id === id) : null);
const m3Stat = (id) => (M3.shown[id] === "work" || M3.cur === id ? "work" : m3Stn(id)?.status || "idle");
const m3GroupName = (g) => { if (g.length === M3.ros.agents.length) return "Tek masa"; const t = M3.ros.teams.find((t) => { const m = M3.ros.agents.filter((a) => a.team === t.id); return m.length === g.length && m.every((a) => g.includes(a.id)); }); return t ? t.name + " ekibi" : g.map((id) => m3Agent(id).name).join(" + "); };

/* ---------- ekran çizimleri (canvas) ---------- */
const m3P = (v) => (v == null ? "—" : price(v));
function m3Wrap(x, txt, X, Y, W, lh, max) { const ws = String(txt).split(/\s+/); let l = "", n = 0; for (let i = 0; i < ws.length; i++) { const t = l ? l + " " + ws[i] : ws[i]; if (x.measureText(t).width > W && l) { if (++n >= max) { x.fillText(l.replace(/.{1}$/, "") + "…", X, Y); return Y + lh; } x.fillText(l, X, Y); Y += lh; l = ws[i]; } else l = t; } if (l) { x.fillText(l, X, Y); Y += lh; } return Y; }
function m3Candles(x, R, X, Y, W, H, o = {}) {
  const B = R.bars, p = o.plan ? R.plan : null, st = R.or; if (!B?.length) return; let lo = Math.min(...B.map((b) => b[3])), hi = Math.max(...B.map((b) => b[2])); if (p) { lo = Math.min(lo, p.stop); hi = Math.max(hi, p.target); } const pd = (hi - lo) * 0.07 || 1; lo -= pd; hi += pd;
  const fs = o.fs || 17, Rg = p || o.axis ? fs * 7.4 : 6, y = (v) => Y + ((hi - v) / (hi - lo)) * H, n = Math.max(B.length, 24), cw = (W - Rg) / n; x.font = `500 ${fs}px ui-monospace,Menlo,monospace`; x.textAlign = "left"; x.textBaseline = "middle";
  x.strokeStyle = "#2f2e21"; x.lineWidth = 1; for (let g = 0; g < 5; g++) { const v = lo + ((hi - lo) * (g + 0.5)) / 5; x.beginPath(); x.moveTo(X, y(v)); x.lineTo(X + W - Rg, y(v)); x.stroke(); if (o.axis && !p) { x.fillStyle = "#969182"; x.fillText(m3P(v), X + W - Rg + 8, y(v)); } }
  if (st?.high != null) { x.fillStyle = "rgba(56,189,248,.13)"; x.fillRect(X, y(st.high), W - Rg, Math.max(2, y(st.low) - y(st.high))); x.fillStyle = "rgba(56,189,248,.28)"; x.fillRect(X, y(st.high), cw * st.bars, Math.max(2, y(st.low) - y(st.high))); }
  B.forEach((b, i) => { const c = b[4] >= b[1] ? "#22c55e" : "#ef4444", cx = X + cw * (i + 0.5); x.strokeStyle = x.fillStyle = c; x.lineWidth = Math.max(1, cw * 0.12); x.beginPath(); x.moveTo(cx, y(b[2])); x.lineTo(cx, y(b[3])); x.stroke(); const t = Math.min(y(b[1]), y(b[4])); x.fillRect(cx - cw * 0.34, t, cw * 0.68, Math.max(1.5, Math.abs(y(b[1]) - y(b[4])))); });
  if (R.entry_bar != null && o.mark) { const cx = X + cw * (R.entry_bar + 0.5), b = B[R.entry_bar], yy = y(b[3]) + 8; x.fillStyle = "#fbbf24"; x.beginPath(); x.moveTo(cx, yy); x.lineTo(cx - 9, yy + 16); x.lineTo(cx + 9, yy + 16); x.fill(); }
  const ly = p && m3Spread([y(p.target), y(p.entry), y(p.stop)], fs * 2);
  if (p) [["Hedef", p.target, "#22c55e"], ["Giriş", p.entry, "#eceae6"], ["Stop", p.stop, "#ef4444"]].forEach(([k, v, c], i) => { x.strokeStyle = c; x.lineWidth = 2; x.setLineDash([8, 5]); x.beginPath(); x.moveTo(X, y(v)); x.lineTo(X + W - Rg, y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = c; x.fillText(m3P(v), X + W - Rg + 8, ly[i]); x.font = `500 ${fs * 0.72}px system-ui,sans-serif`; x.fillText(k, X + W - Rg + 8, ly[i] - fs * 0.95); x.font = `500 ${fs}px ui-monospace,Menlo,monospace`; });
  x.textBaseline = "alphabetic";
}
function m3Spread(ys, gap) { const o = ys.map((y, i) => [y, i]).sort((a, b) => a[0] - b[0]), r = []; const mid = o[1][0]; o[0][0] = Math.min(o[0][0], mid - gap); o[2][0] = Math.max(o[2][0], mid + gap); o.forEach(([y, i]) => (r[i] = y)); return r; }
function m3Head(x, w, a, st, c) { x.fillStyle = "#0f0f0a"; x.fillRect(0, 0, w, 9999); x.fillStyle = "#1d1c14"; x.fillRect(0, 0, w, 50); x.fillStyle = c; x.fillRect(0, 48, w, 2); x.textAlign = "left"; x.fillStyle = "#f4f2eb"; x.font = "800 33px 'Big Shoulders',system-ui,sans-serif"; x.fillText(a.name, 20, 34); x.textAlign = "right"; x.fillStyle = M3_COL[st]; x.font = "700 20px system-ui,sans-serif"; x.fillText("● " + M3_ST[st], w - 18, 33); x.textAlign = "left"; }
function m3Screen(id, tick = 0) {
  const u = M3.eng?.by(id); if (!u) return; const a = m3Agent(id), c = m3Team(a.team).color, st = m3Stat(id), s = m3Stn(id), R = M3.run, x = u.cv.getContext("2d"), W = 768, H = 448; m3Head(x, W, a, st, c);
  const big = (t, col = "#f7f6f3", y = 108, fs = 34) => { x.fillStyle = col; x.font = `800 ${Math.round(fs * 1.25)}px 'Big Shoulders',system-ui,sans-serif`; return m3Wrap(x, t, 24, y, W - 48, fs * 1.2, 2); }, small = (t, y, col = "#c5c0b3", fs = 22, max = 2) => { x.fillStyle = col; x.font = `500 ${fs}px system-ui,sans-serif`; return m3Wrap(x, t, 24, y, W - 48, fs * 1.32, max); };
  if (st === "work") { x.strokeStyle = "#343325"; x.lineWidth = 1; for (let i = 0; i < 9; i++) { x.beginPath(); for (let k = 0; k <= W; k += 12) x.lineTo(k, 90 + i * 38 + Math.sin(k * 0.02 + i + tick * 0.5) * 9); x.stroke(); } big("Çalışıyor" + ".".repeat(tick % 4), c, 220, 44); small(a.role, 272); x.fillStyle = "#2e2d1f"; x.fillRect(24, 320, W - 48, 8); x.fillStyle = c; x.fillRect(24 + ((tick * 60) % (W - 200)), 320, 150, 8); }
  else if (!s) { x.globalAlpha = 0.16; x.fillStyle = c; x.font = "800 190px 'Big Shoulders',system-ui,sans-serif"; x.fillText(String(u.i + 1).padStart(2, "0"), W - 280, 400); x.globalAlpha = 1; big(a.role, "#eceae6", 170, 38); small("beceri: " + a.skill, 290, "#969182"); }
  else if (["entry", "exit"].includes(id) && R.bars.length) { x.fillStyle = "#f7f6f3"; x.font = "700 24px system-ui,sans-serif"; m3Wrap(x, `${R.symbol}  ${s.headline}`, 20, 86, W - 40, 30, 1); m3Candles(x, R, 18, 108, W - 30, 318, { plan: id === "exit", mark: true, axis: true, fs: 19 }); }
  else if (id === "timemachine" && s.bands?.length > 2) { const B = s.bands, p = R.plan; let lo = Math.min(p.stop, ...B.map((b) => b[0])), hi = Math.max(p.target, ...B.map((b) => b[4])); const y = (v) => 116 + ((hi - v) / (hi - lo)) * 300, X = (i) => 20 + (i / (B.length - 1)) * (W - 190), poly = (i, j, al) => { x.globalAlpha = al; x.fillStyle = c; x.beginPath(); B.forEach((b, k) => x.lineTo(X(k), y(b[i]))); for (let k = B.length - 1; k >= 0; k--) x.lineTo(X(k), y(B[k][j])); x.fill(); x.globalAlpha = 1; };
    x.fillStyle = "#f7f6f3"; x.font = "700 27px system-ui,sans-serif"; x.fillText(s.headline, 20, 88); poly(0, 4, 0.16); poly(1, 3, 0.32); x.strokeStyle = "#f0ede4"; x.lineWidth = 3; x.beginPath(); B.forEach((b, k) => x.lineTo(X(k), y(b[2]))); x.stroke(); const ly = m3Spread([y(p.target), y(p.entry), y(p.stop)], 24); [["Hedef", p.target, "#22c55e"], ["Giriş", p.entry, "#eceae6"], ["Stop", p.stop, "#ef4444"]].forEach(([k, v, cc], i) => { x.strokeStyle = cc; x.lineWidth = 2; x.setLineDash([8, 6]); x.beginPath(); x.moveTo(20, y(v)); x.lineTo(W - 170, y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = cc; x.font = "600 19px system-ui,sans-serif"; x.fillText(`${k} ${m3P(v)}`, W - 162, ly[i] + 6); }); }
  else if (id === "scanner") { big(s.headline, "#f7f6f3", 92, 28); const nm = { triggered: "KIRILIM", waiting: "bekliyor", forming: "oluşuyor", below: "altında" }, cl = { triggered: "#22c55e", waiting: "#60a5fa", forming: "#60a5fa", below: "#ef4444" }; s.rows.forEach((r, i) => { const y = 142 + i * 38; if (r.symbol === R.symbol) { x.fillStyle = "rgba(56,189,248,.16)"; x.fillRect(12, y - 27, W - 24, 36); } x.font = "600 23px ui-monospace,Menlo,monospace"; x.fillStyle = "#eceae6"; x.fillText(r.symbol, 24, y); x.textAlign = "right"; x.fillText(m3P(r.last), 440, y); x.fillStyle = cl[r.state]; x.fillText(nm[r.state], 600, y); x.fillText(r.pct_over != null ? pct(r.pct_over) : "", W - 24, y); x.textAlign = "left"; }); }
  else if (id === "council" && s.votes) { big(s.headline, "#f7f6f3", 96, 30); const vc = { LONG: "#16a34a", SHORT: "#dc2626" }, vt = { LONG: "AL", SHORT: "SAT", FLAT: "YÖNSÜZ", PASS: "PAS" }; s.votes.forEach((v, i) => { const X = 20 + (i % 3) * 246, Y = 136 + ((i / 3) | 0) * 146; x.fillStyle = vc[v.vote] || "#3c3b2e"; x.beginPath(); x.roundRect(X, Y, 234, 132, 12); x.fill(); x.fillStyle = "#fff"; x.font = "700 22px system-ui,sans-serif"; x.fillText(v.name, X + 16, Y + 38); x.font = "800 42px 'Big Shoulders',system-ui,sans-serif"; x.fillText(vt[v.vote] || v.vote, X + 16, Y + 98); }); }
  else if (id === "risk" && s.checks) { big(s.headline, M3_COL[s.status], 98, 32); let y = 146; [...s.checks.fails.map((t) => [0, t]), ...s.checks.passes.map((t) => [1, t])].slice(0, 7).forEach(([ok, t]) => { x.fillStyle = ok ? "#22c55e" : "#ef4444"; x.font = "800 24px 'Big Shoulders',system-ui,sans-serif"; x.fillText(ok ? "✔" : "✖", 24, y); x.fillStyle = "#e6e3db"; x.font = "500 23px system-ui,sans-serif"; x.fillText(t, 62, y, W - 90); y += 41; }); }
  else if (id === "broker" && s.ticket) { const t = s.ticket; x.fillStyle = "#f2efe6"; x.beginPath(); x.roundRect(110, 74, W - 220, 350, 8); x.fill(); x.fillStyle = "#292820"; x.font = "800 27px ui-monospace,Menlo,monospace"; x.fillText("SANAL EMİR BİLETİ", 140, 120); x.fillStyle = "#15803d"; x.font = "800 38px 'Big Shoulders',system-ui,sans-serif"; x.fillText(`AL ${t.symbol}`, 140, 176, 480); x.font = "600 23px ui-monospace,Menlo,monospace"; [["Adet", num(t.qty, t.qty % 1 ? 4 : 0)], ["Giriş", m3P(t.entry)], ["Stop", m3P(t.stop)], ["Hedef", m3P(t.target)], ["En çok kayıp", `${num(t.max_loss)} ${t.currency}`]].forEach(([k, v], i) => { x.fillStyle = "#605d53"; x.fillText(k, 140, 220 + i * 34); x.textAlign = "right"; x.fillStyle = "#201f17"; x.fillText(v, W - 140, 220 + i * 34); x.textAlign = "left"; }); x.fillStyle = R.can_approve ? "#b45309" : "#7a7871"; x.font = "800 23px 'Big Shoulders',system-ui,sans-serif"; x.fillText(M3.opened ? "AÇILDI (sanal hesap)" : R.can_approve ? "ONAY BEKLİYOR" : "ONAYLANAMAZ", 140, 402); }
  else if (id === "analyst" && s.quarters) { big(s.headline, "#f7f6f3", 92, 26); const Q = [...s.quarters].reverse(), mx = Math.max(...Q.map((q) => q.revenue || 0)) || 1; Q.forEach((q, i) => { const X = 40 + i * 142, h = ((q.revenue || 0) / mx) * 210, n = (Math.max(0, q.net_income || 0) / mx) * 210; x.fillStyle = "#5a5737"; x.fillRect(X, 390 - h, 96, h); x.fillStyle = "#38bdf8"; x.fillRect(X, 390 - n, 96, n); x.fillStyle = "#bdb8ab"; x.font = "600 18px system-ui,sans-serif"; x.fillText(q.fiscal, X, 418); x.fillText(num((q.revenue || 0) / 1e9, 1) + " mr$", X, 380 - h); }); x.fillStyle = "#969182"; x.fillText("koyu: gelir, açık: net kâr", W - 250, 150); }
  else { let y = big(s.headline, s.status === "off" ? "#aeaa9e" : "#f7f6f3", 112, 34) + 10; s.lines.forEach((l) => { if (y < 430) { x.fillStyle = c; x.fillRect(24, y - 15, 5, 18); x.fillStyle = "#d8d4ca"; x.font = "500 22px system-ui,sans-serif"; y = m3Wrap(x, l, 42, y, W - 70, 29, 2) + 9; } }); }
  // dikey ekran: iş akışında neredeyiz
  const z = u.cv2.getContext("2d"); z.fillStyle = "#0f0f0a"; z.fillRect(0, 0, 320, 528); z.fillStyle = c; z.fillRect(0, 0, 320, 4); z.fillStyle = "#b0ab9c"; z.font = "700 19px system-ui,sans-serif"; z.fillText(R ? R.symbol : "İş akışı", 16, 34); M3.ros.agents.forEach((g, i) => { const q = m3Stat(g.id), y = 68 + i * 38; if (g.id === id) { z.fillStyle = "rgba(255,255,255,.09)"; z.fillRect(6, y - 25, 308, 35); } z.fillStyle = M3_COL[q]; z.beginPath(); z.arc(24, y - 7, 7, 0, 7); z.fill(); z.fillStyle = g.id === id ? "#fff" : "#c5c0b3"; z.font = `${g.id === id ? 700 : 500} 20px system-ui,sans-serif`; z.fillText(g.name, 44, y); });
  M3.eng.screens(id);
}
function m3Wall() {
  const e = M3.eng; if (!e) return; const x = e.wallCv.getContext("2d"), W = 1792, H = 704, R = M3.run && Object.values(M3.shown).some((v) => v === "done") ? M3.run : null; x.fillStyle = "#0e0e09"; x.fillRect(0, 0, W, H); x.textAlign = "left";
  if (!R) { x.textAlign = "center"; x.fillStyle = "#f1ece0"; x.font = "900 250px 'Big Shoulders',system-ui,sans-serif"; x.fillText("CRAZZYGORİLLA", W / 2, 390); x.fillStyle = "#bdb8ab"; x.font = "500 46px system-ui,sans-serif"; x.fillText("12 ajan masada, 4 ekip arka ofiste. Plan burada görünür.", W / 2, 480); x.textAlign = "left"; }
  else {
    const fin = M3.shown.alerts === "done", v = fin ? R.verdict : null, vc = v ? M3_COL[M3_V[v.code]] : "#eceae6", pl = M3.shown.exit === "done" && R.plan; x.fillStyle = "#f4f2eb"; x.font = "800 58px 'Big Shoulders',system-ui,sans-serif"; x.fillText(R.symbol, 40, 78); const sw = x.measureText(R.symbol).width; x.fillStyle = "#b0ab9c"; x.font = "500 32px system-ui,sans-serif"; x.fillText(`${R.name}, ${R.market_name}, ${R.day.split("-").reverse().join(".")}`, 64 + sw, 76, 640); if (R.sim) { x.fillStyle = "#f59e0b"; x.font = "800 30px 'Big Shoulders',system-ui,sans-serif"; x.fillText("SİMÜLASYON VERİSİ", 40, 122); }
    m3Candles(x, R, 40, 146, 1130, 520, { plan: pl, mark: M3.shown.entry === "done", axis: true, fs: 26 }); x.fillStyle = "#1b1a12"; x.beginPath(); x.roundRect(1210, 34, 546, 636, 18); x.fill(); x.fillStyle = vc; x.font = "900 74px 'Big Shoulders',system-ui,sans-serif"; x.fillText(v ? v.code : "Çalışıyor", 1244, 122, 480); x.fillStyle = "#d8d4ca"; x.font = "500 25px system-ui,sans-serif"; if (v) m3Wrap(x, v.text, 1244, 162, 480, 32, 3);
    M3.ros.agents.forEach((g, i) => { const q = m3Stat(g.id), y = 288 + i * 32; x.fillStyle = M3_COL[q]; x.beginPath(); x.arc(1254, y - 8, 8, 0, 7); x.fill(); x.fillStyle = "#e6e3db"; x.font = "600 23px system-ui,sans-serif"; x.fillText(g.name, 1276, y); x.textAlign = "right"; x.fillStyle = M3_COL[q]; x.fillText(M3_ST[q], 1726, y); x.textAlign = "left"; });
  }
  e.wallTx.needsUpdate = true;
}

/* ---------- panel ---------- */
const m3Badge = (st, id) => `<span class="m3-st" style="--c:${M3_COL[st]}">${st === "wait" && id?.startsWith("b-") ? (id === "b-ara" ? "Yolda" : "Kararsız") : M3_ST[st]}</span>`;
const m3Phone = () => innerWidth <= 1100;
/* bir ajanın ya da arka ofis ekibinin kartı: raporu ve sayfaları. Telefonda alttan açılan panelde, geniş ekranda yan sütunda durur. */
function m3Card(id) {
  const b = id.startsWith("b-") && m3Back(id), a = b || m3Agent(id), s = m3Stn(id), g = b ? [] : M3.groups.find((x) => x.includes(id)), pg = deskPages(id), st = m3Stat(id);
  return `<div class="m3-ch"><span class="m3-ic" style="--t:${b ? b.color : m3Team(a.team).color}">${ik(M3_IC[id])}</span><div><h2>${esc(a.name)}</h2><small>${b ? `Arka ofis, ${b.count} ajan` : esc(m3Team(a.team).name) + " ekibi"}</small></div>${m3Badge(st, id)}<button type="button" class="m3-x" id="m3-close" data-x aria-label="Kapat">✕</button></div>
  ${s ? `<p class="m3-hl">${esc(s.headline)}</p>${s.lines.length ? `<ul>${s.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}` : `<p class="m3-rl">${esc(a.role)}. ${st === "work" ? "Şu an çalışıyor." : "Raporu birazdan burada görünür."}</p>`}
  ${s?.share ? `<button type="button" class="btn primary m3-wide" id="m3-share">Özeti paylaş</button>` : ""}
  ${pg.length ? `<div class="m3-pgs">${pg.map((o) => `<a class="ap-set" data-x href="${o[0]}">${ik(o[1])}<span><b>${esc(o[2])}</b></span>${ik("caret-right")}</a>`).join("")}</div>` : ""}
  ${b ? "" : `<div class="m3-row"><button type="button" class="btn small" data-x id="m3-over">Ekranına yaklaş</button>${g.length > 1 ? `<button type="button" class="btn small" data-x id="m3-split">Masasını ayır</button>` : ""}<button type="button" class="btn small" data-x id="m3-join">Masaları birleştir</button></div>`}`;
}
function m3CardBind(root, id) {
  const on = (q, f) => { const b = root.querySelector(q); if (b) b.onclick = f; };
  on("#m3-over", () => setTimeout(() => { M3.eng?.focus(id, true); $("#m3-stage")?.scrollIntoView({ block: "start", behavior: "smooth" }); })); on("#m3-split", () => setTimeout(() => m3Groups(M3.groups.flatMap((g) => (g.includes(id) ? [g.filter((x) => x !== id), [id]] : [g]))))); on("#m3-join", () => setTimeout(() => m3PickStart([id])));
  on("#m3-share", async () => { const t = m3Stn(id).share; try { if (navigator.share) await navigator.share({ text: t }); else { await navigator.clipboard.writeText(t); toast("Özet kopyalandı", "ok"); } } catch (e) { if (e.name !== "AbortError") toast("Paylaşılamadı", "bad"); } });
}
function m3Sheet(id) {      // panel açıkken masa çalışırsa içindeki rapor da yenilenir
  const live = M3.sh?.id === id && document.body.contains(M3.sh.el); if (live) { M3.sh.el.firstChild.innerHTML = m3Card(id); return m3CardBind(M3.sh.el, id); }
  const s = sheet(m3Card(id), () => { M3.sh = null; if (M3.sel === id && m3Here()) m3Select(null); }); s.el.classList.add("m3", "m3s"); document.fullscreenElement?.append(s.el); M3.sh = { ...s, id }; m3CardBind(s.el, id);
}
function m3Rail() {
  const h = $("#m3-rail"); if (!h) return; h.hidden = !(M3.pick || !M3.eng); /* yalnız birleştirirken ya da 3D yokken gerekli */
  h.innerHTML = M3.ros.agents.map((a, i) => { const st = m3Stat(a.id); return `<button type="button" class="m3-step ${M3.sel === a.id ? "sel" : ""} ${st === "work" ? "work" : ""} ${M3.pick?.includes(a.id) ? "pick" : ""}" data-id="${a.id}" style="--c:${M3_COL[st]};--t:${m3Team(a.team).color}" title="${esc(a.role)}"><i>${i + 1}</i><span>${esc(a.name)}</span></button>`; }).join("");
}
function m3Side() {
  const h = $("#m3-side"); if (!h) return; const R = M3.run, fin = M3.shown.alerts === "done"; let html = "";
  if (M3.busy && !fin) html += `<div class="m3-verd" style="--c:#e8953a"><img src="goril-dusun.jpg" alt="" width="104" height="104"><b>İlk tur</b><span>Ajanlar sonuçlarını sıradaki masaya veriyor.</span></div>`;
  else if (R && fin) html += `<div class="m3-verd" style="--c:${M3_COL[M3_V[R.verdict.code]]}"><img src="goril-karar.jpg" alt="" width="104" height="104"><b>${esc(R.verdict.code)}</b><span>${esc(R.verdict.text)}</span></div>`;
  else html += `<div class="m3-verd" style="--c:#e8953a"><img src="goril-dusun.jpg" alt="" width="104" height="104"><b>Masa açılıyor</b><span>${M3.err ? "Sunucuya ulaşılamadı. Kendiliğinden yeniden deneniyor." : "Ajanlar yerine geçiyor, ilk tur birazdan başlar."}</span></div>`;
  if (R && fin && R.ticket) { const t = R.ticket; html += `<div class="m3-tick"><div class="m3-tt"><b>AL ${esc(t.symbol)}</b><span>sanal hesap</span></div><dl><dt>Adet</dt><dd>${num(t.qty, t.qty % 1 ? 4 : 0)}</dd><dt>Giriş</dt><dd>${price(t.entry)}</dd><dt>Stop</dt><dd class="down">${price(t.stop)}</dd><dt>Hedef</dt><dd class="up">${price(t.target)}</dd><dt>En çok kayıp</dt><dd>${num(t.max_loss)} ${esc(t.currency)}</dd><dt>Son saat</dt><dd>${esc(R.flat_by)}</dd></dl>${M3.opened ? `<div class="m3-okd">Sanal pozisyon açıldı. <a href="#/trades">Açık işlemlere git</a></div>` : R.can_approve ? `<button type="button" class="btn primary m3-wide" id="m3-ok">Sanal alışı onayla</button>` : `<button type="button" class="btn m3-wide" disabled>Bu bilet onaylanamaz</button>`}</div>`; }
  if (M3.sel && !m3Phone()) html += `<div class="m3-card">${m3Card(M3.sel)}</div>`;
  else {
    html += `<h2 class="m3-gh">İş akışı</h2>${flowHtml()}
    <h2 class="m3-gh">Arka ofis</h2><div class="m3-off">${M3.ros.back.map((b) => { const s = m3Stn(b.id), st = m3Stat(b.id); return `<button type="button" class="m3-l" data-id="${b.id}" style="--c:${M3_COL[st]};--t:${b.color}"><span>${ik(M3_IC[b.id])}<em>${b.count}</em></span><b>${esc(b.name)}</b><small>${esc(s ? s.headline : st === "work" ? "Çalışıyor…" : b.role)}</small></button>`; }).join("")}</div>`;
  }
  const rank = { block: 5, warn: 4, work: 3, wait: 2, off: 1, ok: 0, idle: 0 };
  if (R && fin) html += `<details class="m3-rep" ${M3.rep ? "open" : ""}><summary>12 ajanın raporu</summary>` + M3.groups.map((g, i) => { const w = g.map(m3Stat).sort((a, b) => rank[b] - rank[a])[0]; return `<details class="m3-g" data-i="${i}" ${M3.open?.has(i) || M3.groups.length === 1 ? "open" : ""}><summary><b>${esc(m3GroupName(g))}</b>${m3Badge(w)}</summary>${g.map((id) => { const s = m3Stn(id); return `<button type="button" class="m3-l r" data-id="${id}" style="--c:${M3_COL[m3Stat(id)]}"><i></i><span><b>${esc(m3Agent(id).name)}</b>${esc(s ? s.headline : m3Agent(id).role)}</span></button>`; }).join("")}</details>`; }).join("") + `</details>`;
  if (R) html += `<div class="m3-note">${esc(R.disclaimer)}</div>`;
  h.innerHTML = html;
  const on = (q, f) => { const b = $(q); if (b) b.onclick = f; };
  on("#m3-ok", m3Approve); if (M3.sel && !m3Phone()) { on("#m3-close", () => m3Select(null)); m3CardBind(h, M3.sel); } if (M3.sh) m3Sheet(M3.sh.id);
  h.querySelectorAll(".m3-l").forEach((b) => (b.onclick = () => m3Select(b.dataset.id))); const rp = h.querySelector(".m3-rep"); if (rp) rp.ontoggle = () => { M3.rep = rp.open; }; h.querySelectorAll(".m3-g").forEach((d) => (d.ontoggle = () => { M3.open = M3.open || new Set(); d.open ? M3.open.add(+d.dataset.i) : M3.open.delete(+d.dataset.i); }));
}
function m3Bar() {
  const k = JSON.stringify(M3.groups), cur = ["ayri", "ekip", "tek"].find((p) => JSON.stringify(m3Preset(p)) === k), c = $("#m3-lay"); if (!c) return; c.value = M3.pick || !cur ? "ozel" : cur; c.options[3].text = cur || M3.pick ? "Kendin birleştir…" : "Kendi düzenim"; const p = $("#m3-pick"); p.hidden = !M3.pick; if (M3.pick) p.innerHTML = `<span>${M3.pick.length ? esc(M3.pick.map((id) => m3Agent(id).name).join(" + ")) : "Birleştirmek istediğin ajanlara dokun"}</span><button type="button" class="btn small primary" id="m3-do" ${M3.pick.length > 1 ? "" : "disabled"}>Masaları birleştir</button><button type="button" class="btn small" id="m3-cancel">Vazgeç</button>`;
  if (M3.pick) { $("#m3-do").onclick = () => { const s = M3.pick; M3.pick = null; m3Groups([s, ...M3.groups.map((g) => g.filter((id) => !s.includes(id)))]); }; $("#m3-cancel").onclick = () => { M3.pick = null; m3Paint(); }; }
  M3.eng?.units.forEach((u) => u.lab.classList.toggle("pick", !!M3.pick?.includes(u.a.id)));
}
const m3Paint = () => { m3Rail(); m3Side(); m3Bar(); };
function m3PickStart(ids) { M3.pick = ids; M3.sel = null; M3.eng?.home(); m3Paint(); }
function m3Groups(gs) { const ord = M3.ros.agents.map((a) => a.id); M3.groups = gs.map((g) => [...g].sort((a, b) => ord.indexOf(a) - ord.indexOf(b))).filter((g) => g.length).sort((a, b) => ord.indexOf(a[0]) - ord.indexOf(b[0])); M3.open = null; M3.sel = null; m3Save(); M3.eng?.layout(M3.groups); M3.eng?.home(); m3Paint(); }
function m3Select(id) { if (M3.pick && id) { if (id.startsWith("b-")) return; M3.pick = M3.pick.includes(id) ? M3.pick.filter((x) => x !== id) : [...M3.pick, id]; return m3Paint(); } M3.sel = id; id ? M3.eng?.focus(id) : M3.eng?.home(); m3Rail(); m3Side(); if (id && m3Phone()) m3Sheet(id); }

/* ---------- çalıştırma ---------- */
const m3Wait = (ms) => new Promise((r) => setTimeout(r, ms));
const m3Here = () => state.route === "#/masa3d" && !!$("#m3-stage");
const m3Labels = (id) => { M3.eng?.setStatus(id, m3Stat(id)); M3.eng?.label(id, M3.shown[id] === "work" || M3.cur === id ? "çalışıyor…" : m3Stn(id)?.headline || ""); m3Screen(id); };
const m3BackLabel = (id) => M3.eng?.backSay(id, m3Stat(id), M3.shown[id] === "work" || M3.cur === id ? "çalışıyor…" : m3Stn(id)?.headline || "");
/* İlk tur ajan ajan açılır; sonraki turlar eski raporu silmeden arkada yenilenir. Düğme yok: masa açık kaldıkça döner. */
async function m3Run() {
  if (M3.busy) return; const my = ++M3.play, alive = () => m3Here() && my === M3.play, ids = M3.ros.agents.map((a) => a.id), bk = M3.ros.back.map((b) => b.id);
  const first = !M3.run, old = M3.run; M3.busy = true; M3.cur = null; const t0 = Date.now();
  if (first) { M3.shown = {}; M3.opened = null; M3.shown.scanner = "work"; bk.forEach((id) => { M3.shown[id] = "work"; m3BackLabel(id); }); ids.forEach(m3Labels); m3Wall(); M3.eng?.setActive("scanner"); m3Paint(); }
  m3Live();
  try {
    const R = await api("/workdesk/run", { method: "POST", body: M3.f }); if (!alive()) return;
    if (M3.appr) return;                                             // onay sürerken bilet değiştirilmez
    M3.run = R; M3.err = ""; M3.n++; M3.at = Date.now(); M3.took = M3.at - t0; M3.side = null;
    if (!first) { if (M3.opened && (M3.opened.symbol !== R.symbol || R.can_approve)) M3.opened = null; m3Wall(); m3Side(); if (R.can_approve && !old.can_approve) toast(`Yeni plan hazır: AL ${R.symbol}. Karar senin.`, "ok"); }
    for (let i = 0; i < ids.length; i++) {
      const id = ids[i], was = old?.stations.find((x) => x.id === id)?.headline;
      (M3_TO[id] || []).forEach((b) => { M3.shown[b] = "done"; m3BackLabel(b); M3.eng?.pass(b, id); });
      M3.cur = id; if (first) M3.shown[id] = "work"; m3Labels(id); M3.eng?.setActive(id); if (M3.follow && !M3.sel) M3.eng?.focus(id); m3Rail(); m3Dot(); m3Live();
      await m3Wait(first ? 500 : 1000); if (!alive()) return;
      M3.cur = null; M3.shown[id] = "done"; m3Labels(id); const s = m3Stn(id);
      if (VOICE.on && s.status !== "off" && s.headline !== was) VOICE.feed([{ t: Date.now() / 1000, agent: id, label: m3Agent(id).name, text: s.headline, kind: "" }]);
      if (first) m3Wall(); if (ids[i + 1]) M3.eng?.pass(id, ids[i + 1]);
    }
    M3.shown["b-yayin"] = "done"; bk.forEach(m3BackLabel); ids.forEach(m3Labels);
  } catch (e) { if (alive()) { M3.err = e.message || "bağlantı yok"; if (first) { M3.shown = {}; ids.forEach(m3Labels); bk.forEach(m3BackLabel); } } }
  finally {
    if (my === M3.play) {                                            // sunucu ağır kaldıysa ara kendiliğinden uzar
      M3.busy = false; M3.cur = null; M3.next = M3.err ? Date.now() + 15000 : Math.max(Date.now() + 3000, t0 + Math.min(120000, Math.max(30000, (M3.took || 0) * 6)));
      M3.eng?.setActive(null); if (m3Here()) { if (M3.follow && !M3.sel) M3.eng?.home(); if (first) m3Paint(); else m3Dot(); m3Live(); }
    }
  }
}
/* ajan düğmelerinin renkleri; liste baştan çizilmez ki dokunuş ve kaydırma bozulmasın */
function m3Dot() { flowDot(); document.querySelectorAll("#m3-side .wf-r, #m3-side .m3-off .m3-l").forEach((b) => { const st = m3Stat(b.dataset.id); b.style.setProperty("--c", M3_COL[st]); b.classList.toggle("now", st === "work"); }); }
/* her saniye: son fiyat planın seviyeleriyle karşılaştırılır; biri aşılırsa tam tur beklemeden başlar */
function m3Price() {
  const R = M3.run; if (!R || M3.shown.alerts !== "done") return null; const q = DOCK.px[R.market + ":" + R.symbol], live = q && q[0] > 0, px = live ? q[0] : R.bars.at(-1)?.[4]; if (!(px > 0)) return null;
  const lv = R.plan ? [["Stop", R.plan.stop], ["Giriş", R.plan.entry], ["Hedef", R.plan.target]] : [["Aralık tepesi", R.or?.high], ["Aralık dibi", R.or?.low]], L = lv.filter((x) => x[1] > 0), side = L.map((x) => px >= x[1]);
  const hit = live && M3.side && M3.side.length === side.length ? side.findIndex((v, i) => v !== M3.side[i]) : -1; M3.side = live ? side : null;
  return { R, px, live, L, hit: hit < 0 ? null : L[hit][0] };
}
function m3Tick() {
  if (!m3Here()) { clearInterval(M3.tm); M3.tm = 0; return; } if (document.hidden) return;
  const p = m3Price(); if (p?.hit && !M3.busy) { M3.next = Math.min(M3.next, M3.at + 10000); }
  if (!M3.busy && !M3.pick && !M3.appr && Date.now() >= M3.next) m3Run(); m3Live(p);
}
function m3Live(p = m3Price()) {
  const h = $("#m3-live"); if (!h) return; const left = Math.max(0, Math.ceil((M3.next - Date.now()) / 1000)), off = !navigator.onLine || M3.err;
  if (!h.firstChild) h.innerHTML = `<div class="m3-lt"><i></i><b></b><span></span></div><p></p><dl></dl>`; h.classList.toggle("off", !!off);
  const put = (q, t) => { const e = h.querySelector(q); if (e.textContent !== t) e.textContent = t; };
  put(".m3-lt b", off ? "Bağlantı bekleniyor" : "Sürekli çalışıyor"); put(".m3-lt span", M3.n ? `${M3.n}. tur` : "İlk tur");
  put("p", off ? `${left} sn sonra yeniden denenecek` : M3.pick ? "Masaları birleştirirken bekliyor" : M3.cur ? `${m3Agent(M3.cur).name} kontrol ediyor` : M3.busy ? "Yeni veriler alınıyor" : p?.live ? `Fiyat ${p.R.market === "crypto" && hatDirect() ? "her saniye " : ""}izleniyor. Yeni tur ${left} sn sonra` : `Yeni tur ${left} sn sonra`);
  const d = p ? `<div><dt>${esc(p.R.symbol)}</dt><dd>${price(p.px)}</dd></div>` + p.L.map(([k, v]) => { const f = (v / p.px - 1) * 100; return `<div><dt>${k}</dt><dd>${f >= 0 ? "+" : "−"}%${num(Math.abs(f), 2)}</dd></div>`; }).join("") : ""; const dl = h.querySelector("dl"); if (dl.dataset.h !== d) { dl.dataset.h = d; dl.innerHTML = d; }
}
async function m3Approve() {
  const b = $("#m3-ok"), id = M3.run?.run_id; if (!id) return; b.disabled = true; M3.appr = true;
  try { const r = await api("/workdesk/approve", { method: "POST", body: { run_id: id } }); M3.opened = r.opened; toast(`Sanal alış açıldı: ${r.opened.symbol}. Stop ve hedef alarmı kuruldu.`, "ok"); m3Screen("broker"); } catch (e) { toast(e.message, "bad"); M3.run.can_approve = false; }
  M3.appr = false;
  if (m3Here()) m3Side();
}
async function m3Init() {
  const ros = M3.ros || (M3.ros = await api("/workdesk/roster"));
  if (!M3.groups) { let s = {}; try { s = JSON.parse(localStorage.getItem("gat-masa3d") || "{}"); } catch { /* bozuk kayıt */ } const all = ros.agents.map((a) => a.id).sort().join(); M3.groups = Array.isArray(s.groups) && s.groups.flat().sort().join() === all ? s.groups : m3Preset("ekip"); if (s.f) Object.keys(M3.f).forEach((k) => { if (typeof s.f[k] === typeof M3.f[k]) M3.f[k] = s.f[k]; }); M3.follow = s.fol === true; }
  return ros;
}
async function m3Engine() {      // sahne bir kez kurulur; Bugün ve Masa sayfaları aynı ofisi gösterir
  const ros = await m3Init(); if (M3.eng) return M3.eng;
  return (M3.making = M3.making || (async () => { await Promise.race([document.fonts?.load("900 40px 'Big Shoulders'", "Gİ"), new Promise((r) => setTimeout(r, 2500))]).catch(() => {}); const mod = await import("./masa_sahne.js"); return (M3.eng = new mod.Sahne(ros.agents, ros.teams, { onPick: m3Select, onFocus: m3Focus, onTick: (n) => { Object.keys(M3.shown).forEach((id) => m3Stat(id) === "work" && m3Screen(id, n)); if (n % 60 === 0) M3.eng.clocks(); } }, ros.back)); })().finally(() => { M3.making = null; }));
}
function m3Dress() {      // ekranlar, tabelalar ve durum ışıkları son rapordan
  const ros = M3.ros; M3.eng.layout(M3.groups, true); ros.agents.forEach((a) => { M3.eng.setStatus(a.id, m3Stat(a.id)); M3.eng.label(a.id, m3Stn(a.id)?.headline || ""); m3Screen(a.id); }); ros.back.forEach((b) => M3.eng.backSay(b.id, m3Stat(b.id), m3Stn(b.id)?.headline || "")); M3.eng.setActive(null); m3Wall(); M3.eng.clocks();
}
/* odak karesi: kamera bir ajana netleyince köşeli çerçeve ve ışık simgesi belirir */
function m3Focus(u) {
  const st = M3.eng?.el.parentElement; if (!st) return; st.querySelector(".fsq")?.remove(); const cap = st.querySelector(".hero-c"); if (cap) cap.innerHTML = u ? `<b>${esc(u.a.name)}</b> ${esc(m3Stn(u.a.id)?.headline || u.a.role)}` : ""; if (!u || M3.eng.reduced) return;
  const q = document.createElement("i"); q.className = "fsq"; q.innerHTML = "<b></b>"; st.append(q); const t0 = performance.now(), go = () => { const v = q.isConnected && M3.eng.screen(u); if (!v || performance.now() - t0 > 1900) return q.remove(); q.style.transform = `translate(${v.x}px,${v.y}px)`; requestAnimationFrame(go); }; go();
}
async function pageMasa3d() {
  clearInterval(M3.tm); M3.tm = 0; M3.play++; M3.busy = M3.appr = false; M3.cur = null; M3.side = null; M3.pick = null;
  const ros = await m3Init(); if (state.route !== "#/masa3d") return;
  if (!state.markets.some((m) => m.id === M3.f.market)) M3.f.market = state.markets[0]?.id || "crypto";
  const f = M3.f, opt = (v, t, c) => `<option value="${esc(v)}" ${String(v) === String(c) ? "selected" : ""}>${esc(t)}</option>`;
  setMain(`<div class="m3">
  <h1 class="m3-h1">Çalışma Masası</h1>
  <div class="m3-pick" id="m3-pick" hidden></div>
  <form class="m3-form" id="m3-form"><label>Piyasa<select name="market">${state.markets.map((m) => opt(m.id, m.name, f.market)).join("")}</select></label><button type="button" class="btn" id="m3-advb" aria-expanded="false" aria-controls="m3-adv">Masa ayarları</button><div class="m3-adv" id="m3-adv" hidden><label class="m3-layl">Masa düzeni<select id="m3-lay"><option value="ayri">Ayrı masalar</option><option value="ekip">Ekip adaları</option><option value="tek">Tek masa</option><option value="ozel">Kendin birleştir…</option></select></label><label>Enstrüman<select name="symbol"></select></label><label>Bütçe<input name="account" type="number" min="100" step="any" value="${f.account}"></label><label>İşlem başı en çok kayıp<input name="max_loss" type="number" min="1" step="any" value="${f.max_loss}"></label><label>Açılış aralığı<select name="or_bars">${[1, 2, 3, 4].map((n) => opt(n, n * 15 + " dk", f.or_bars)).join("")}</select></label><label>Stop<select name="stop_rule">${opt("or_mid", "Aralık ortası", f.stop_rule)}${opt("or_low", "Aralık dibi", f.stop_rule)}</select></label><label>Hedef<select name="target_r">${[1, 1.5, 2, 3].map((n) => opt(n, String(n).replace(".", ",") + "R", f.target_r)).join("")}</select></label></div></form>
  <div class="m3-body"><div class="m3-stage" id="m3-stage"><div class="m3-labs" id="m3-labs"></div><div class="m3-load" id="m3-load">Ofis hazırlanıyor…</div><div class="m3-cam"><button type="button" id="m3-home">Genel görünüm</button><button type="button" id="m3-ofis">Arka ofis</button><button type="button" class="x" id="m3-wall">Duvar ekranı</button><button type="button" id="m3-full">Tam ekran</button><button type="button" id="m3-more" aria-expanded="false">Diğer</button><button type="button" class="x" id="m3-fol" aria-pressed="${M3.follow}">Ajanı takip et</button><button type="button" class="x" id="m3-lab" aria-pressed="true">Etiketler</button><button type="button" class="voice-btn x" id="m3-voice">${VOICE.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"}</button></div></div><section class="m3-live" id="m3-live" aria-label="Masanın durumu"></section><div class="m3-side" id="m3-side"></div></div>
  <div class="m3-rail" id="m3-rail" aria-label="İş akışı"></div></div>`);
  const F = $("#m3-form"), syms = () => { const m = state.markets.find((x) => x.id === f.market); if (f.symbol && !m.instruments.some((i) => i.symbol === f.symbol)) f.symbol = ""; F.symbol.innerHTML = opt("", "Tarayıcı seçsin", f.symbol) + m.instruments.map((i) => opt(i.symbol, i.symbol === i.name ? i.symbol : `${i.symbol} · ${i.name}`, f.symbol)).join(""); }; syms();
  const read = () => { ["account", "max_loss", "or_bars", "target_r"].forEach((k) => (f[k] = +F[k].value)); f.market = F.market.value; f.symbol = F.symbol.value; f.stop_rule = F.stop_rule.value; m3Save(); };
  F.onchange = (e) => { read(); if (e.target.name === "market") { f.symbol = ""; syms(); m3Save(); } M3.play++; M3.busy = false; M3.run = null; M3.side = null; M3.n = 0; m3Run(); }; F.onsubmit = (e) => e.preventDefault();
  $("#m3-lay").onchange = (e) => { e.stopPropagation(); const v = e.target.value; if (v === "ozel") return m3PickStart([]); M3.pick = null; m3Groups(m3Preset(v)); };
  $("#m3-advb").onclick = (e) => { const d = $("#m3-adv"); d.hidden = !d.hidden; e.currentTarget.setAttribute("aria-expanded", String(!d.hidden)); };
  $("#m3-rail").onclick = (e) => { const b = e.target.closest(".m3-step"); if (b) m3Select(b.dataset.id); };
  const tog = (q, fn) => ($(q).onclick = (e) => e.currentTarget.setAttribute("aria-pressed", String(fn())));
  $("#m3-home").onclick = () => m3Select(null); $("#m3-ofis").onclick = () => { M3.sel = null; M3.eng?.backView(); m3Rail(); m3Side(); }; $("#m3-wall").onclick = () => { M3.sel = null; M3.eng?.wallView(); m3Rail(); m3Side(); }; tog("#m3-fol", () => { M3.follow = !M3.follow; m3Save(); return M3.follow; }); tog("#m3-lab", () => !$("#m3-labs").classList.toggle("off")); $("#m3-voice").onclick = () => VOICE.toggle();
  $("#m3-more").onclick = (e) => e.currentTarget.setAttribute("aria-expanded", String(e.currentTarget.parentElement.classList.toggle("more")));
  $("#m3-full").onclick = () => { const s = $("#m3-stage"); document.fullscreenElement ? document.exitFullscreen() : s.requestFullscreen ? s.requestFullscreen().catch(() => s.classList.toggle("big")) : s.classList.toggle("big"); };
  if (M3.run && M3.shown.alerts !== "done") { M3.shown = {}; M3.run = null; } m3Paint();
  try {
    await m3Engine(); if (!m3Here()) return; M3.eng.setCine(false); m3Dress(); M3.eng.mount($("#m3-stage"), $("#m3-labs")); M3.eng.home(true); m3Bar(); m3Rail(); $("#m3-load").remove();
  } catch (e) { console.warn("3D sahne açılamadı:", e); const l = $("#m3-load"); if (l) l.textContent = "Bu cihazda 3D açılamadı (WebGL gerekli). Ajanlar yine çalışır; sonuçlar yandaki listede."; }
  if (!m3Here()) return; if (!M3.run) M3.n = 0; M3.next = 0; M3.tm = setInterval(m3Tick, 1000); m3Tick();   // düğmesiz: sayfa açılınca başlar
}
