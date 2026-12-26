/* Reaktör Masası · videodaki masa düzeni (ışıklı tema): ajan şeridi, gözlü reaktör, mini grafikler, sanal hesap, mum grafiği,
   İŞLEM NOKTASI (giriş · stop · hedef · boyut · adımlar) ve olasılık / oy ısı haritası.
   Veri: /agents/desk (seçili piyasa, 10 sn) + /agents/account (sanal hesap) + SW.live (6 piyasa oyları). Gerçek emir göndermez. Yatırım tavsiyesi değildir. */
const RX = { r: null, acc: null, t: 0, raf: 0, clk: 0, busy: false };
const RX_AG = [["taker", "TAKER", "#3b82f6", "Uygulayıcı"], ["spotter", "SPOTTER", "#16a34a", "Yön"], ["kelly", "KELLY", "#8b5cf6", "Boyut"],
  ["edge", "EDGE", "#ec4899", "Avantaj"], ["closer", "CLOSER", "#f97316", "Çıkış"], ["prior", "PRIOR", "#d4a017", "Olasılık"]];
const RX_V = { LONG: "AL", SHORT: "SAT", FLAT: "NÖTR", PASS: "GEÇ" };
const rxAg = (r, id) => r && r.agents.find((a) => a.id === id);
const rxCol = (v) => (v === "LONG" ? "#16a34a" : v === "SHORT" ? "#dc2626" : v === "FLAT" ? "#807c6f" : "#aeaa9e");
const rxM = () => SW_MK[SW.sel];

function rxSpark(arr, col, h = 34) {
  const v = (arr || []).filter((x) => x != null); if (v.length < 2) return `<div class="gd-na">veri yok</div>`;
  const lo = Math.min(...v), hi = Math.max(...v), sp = hi - lo || 1, W = 200, p = v.map((x, i) => `${(i / (v.length - 1) * W).toFixed(1)},${(h - 3 - ((x - lo) / sp) * (h - 6)).toFixed(1)}`);
  return `<svg viewBox="0 0 ${W} ${h}" preserveAspectRatio="none" class="gd-sp"><polyline points="${p.join(" ")} ${W},${h} 0,${h}" fill="${col}22" stroke="none"/><polyline points="${p.join(" ")}" fill="none" stroke="${col}" stroke-width="1.6"/></svg>`;
}
function rxLG(x) { const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.001208650973866179, -0.000005395239384953]; let y = x, t = x + 5.5; t -= (x + 0.5) * Math.log(t); let s = 1.000000000190015; for (const k of c) s += k / ++y; return -t + Math.log(2.5066282746310005 * s / x); }
function rxBeta(a, b, n = 80) { const out = []; for (let i = 1; i < n; i++) { const x = i / n; out.push([x, Math.exp(rxLG(a + b) - rxLG(a) - rxLG(b) + (a - 1) * Math.log(x) + (b - 1) * Math.log(1 - x))]); } return out; }

/* ---------------- reaktör (canvas) ---------------- */
function rxReactor() {
  const cv = $("#gd-rc"); if (!cv) return; cancelAnimationFrame(RX.raf);
  const d = devicePixelRatio || 1, x = cv.getContext("2d"); let W = 0, H = 0;
  const loop = (ts) => {
    if (!cv.isConnected) return;
    if (cv.clientWidth !== W || cv.clientHeight !== H) { W = cv.clientWidth; H = cv.clientHeight; cv.width = W * d; cv.height = H * d; }
    const t = ts * 0.001, cx = W / 2, cy = H / 2 + 6, R = Math.min(W * 0.34, H * 0.36), r = RX.r;
    x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, W, H);
    const bg = x.createRadialGradient(cx, cy, 10, cx, cy, Math.max(W, H) * 0.6); bg.addColorStop(0, "#ffffff"); bg.addColorStop(1, "#f8f6f1"); x.fillStyle = bg; x.fillRect(0, 0, W, H);
    for (let k = 0; k < 70; k++) { const ph = k * 0.31; x.beginPath();
      for (let a = 0; a <= 72; a++) { const th = a / 72 * Math.PI * 2, rr = R * (0.9 + 0.28 * k / 70) + Math.sin(th * 3 + t * 1.1 + ph) * R * 0.06 + Math.cos(th * 5 - t * 0.8 + ph) * R * 0.04;
        const X = cx + Math.cos(th + k * 0.02) * rr * 1.25, Y = cy + Math.sin(th + k * 0.02) * rr * 0.78; a ? x.lineTo(X, Y) : x.moveTo(X, Y); }
      x.closePath(); x.strokeStyle = `hsla(${(k * 5 + t * 14) % 360},80%,58%,.42)`; x.lineWidth = 1; x.stroke(); }
    const og = x.createRadialGradient(cx - R * 0.15, cy - R * 0.2, 4, cx, cy, R * 0.6); og.addColorStop(0, "#ffffff"); og.addColorStop(1, "#f0ede4");
    x.shadowColor = "rgba(160,147,110,.35)"; x.shadowBlur = 24; x.fillStyle = og; x.beginPath(); x.ellipse(cx, cy, R * 0.62, R * 0.5, 0, 0, 7); x.fill(); x.shadowBlur = 0;
    const bl = (t % 4) > 3.85 ? 0.15 : 1, tk = r && rxAg(r, "taker"), mood = r && r.go ? 1 : 0;
    x.fillStyle = "#201f17"; [-1, 1].forEach((s) => { x.beginPath(); x.ellipse(cx + s * R * 0.17, cy - R * 0.02, R * 0.045, R * (0.1 + mood * 0.02) * bl, s * 0.08, 0, 7); x.fill(); });
    if (r && r.go) { x.strokeStyle = rxCol(r.side); x.lineWidth = 2.2; x.beginPath(); x.arc(cx, cy + R * 0.12, R * 0.1, 0.15 * Math.PI, 0.85 * Math.PI); x.stroke(); }
    RX_AG.forEach(([id, nm, col], i) => { const a = rxAg(r, id), th = t * 0.22 + i * Math.PI / 3 - Math.PI / 2, X = cx + Math.cos(th) * R * 1.32, Y = cy + Math.sin(th) * R * 0.92, on = a && a.vote !== "PASS";
      x.strokeStyle = col + "66"; x.lineWidth = 1; x.beginPath(); x.moveTo(cx, cy); x.lineTo(X, Y); x.stroke();
      if (on) { for (let q = 0; q < 2; q++) { const u = (t * 0.6 + q * 0.5 + i * 0.17) % 1; x.strokeStyle = col; x.globalAlpha = 0.5 * (1 - u); x.beginPath(); x.arc(X, Y, 13 + u * 16, 0, 7); x.stroke(); x.globalAlpha = 1; } }
      x.shadowColor = col; x.shadowBlur = on ? 18 : 6; x.fillStyle = col; x.beginPath(); x.arc(X, Y, on ? 14 : 11, 0, 7); x.fill(); x.shadowBlur = 0;
      x.fillStyle = "#fff"; x.fillRect(X - 4, Y - 4, 2.4, 8); x.fillRect(X + 1.6, Y - 4, 2.4, 8);
      const lb = `${nm} · ${a ? RX_V[a.vote] || "GEÇ" : "—"}`; x.font = "700 10px system-ui"; const tw = x.measureText(lb).width + 12, lx = Math.min(W - tw - 4, Math.max(4, X - tw / 2)), ly = Y + 20;
      x.fillStyle = "#ffffffee"; x.strokeStyle = col; x.lineWidth = 1; x.beginPath(); x.roundRect(lx, ly, tw, 16, 6); x.fill(); x.stroke(); x.fillStyle = "#2f2e25"; x.textAlign = "left"; x.fillText(lb, lx + 6, ly + 11.5); });
    RX.raf = requestAnimationFrame(loop);
  };
  RX.raf = requestAnimationFrame(loop);
}

/* ---------------- mum grafiği + işlem noktası çizgileri ---------------- */
function rxChart(r) {
  const s = r.series, n = s.c.length, W = 800, H = 260, bw = Math.max(2, W / n * 0.6), cl = rxAg(r, "closer").metrics, side = r.side !== "FLAT", px = r.price;
  const lv = side && cl.stop != null ? [cl.stop, cl.target, px] : [px];
  const all = [...s.h, ...s.l, ...lv], hi = Math.max(...all), lo = Math.min(...all), pad = (hi - lo) * 0.06 || 1, Y = (v) => H - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * H, X = (i) => (i + 0.5) * W / n;
  let g = ""; for (let i = 0; i < n; i++) { const up = s.c[i] >= s.o[i], c = up ? "#16a34a" : "#dc2626", y1 = Y(Math.max(s.o[i], s.c[i])), y2 = Y(Math.min(s.o[i], s.c[i]));
    g += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(s.h[i])}" y2="${Y(s.l[i])}" stroke="${c}"/><rect x="${X(i) - bw / 2}" y="${y1}" width="${bw}" height="${Math.max(1, y2 - y1)}" fill="${c}"/>`; }
  let zones = "", labels = "";
  if (side && cl.stop != null) {
    const L = [[cl.target, "#16a34a", "HEDEF"], [cl.stop, "#dc2626", "STOP"], [px, "#2563eb", r.side === "LONG" ? "GİRİŞ · AL" : "GİRİŞ · SAT"]].map(([v, c, t]) => ({ v, c, t, y: Y(v) / H * 100 })).sort((a, b) => a.y - b.y);
    for (let i = 1; i < L.length; i++) if (L[i].y - L[i - 1].y < 8) L[i].y = L[i - 1].y + 8;   // etiketler üst üste binmesin (çizgiler gerçek yerinde kalır)
    const lab = (o) => `<div class="gd-lv" style="top:${o.y.toFixed(1)}%;--c:${o.c}"><b>${o.t}</b> ${price(o.v)}</div>`;
    zones = `<rect x="0" width="${W}" y="${Math.min(Y(px), Y(cl.target))}" height="${Math.abs(Y(px) - Y(cl.target))}" fill="#16a34a" opacity=".10"/><rect x="0" width="${W}" y="${Math.min(Y(px), Y(cl.stop))}" height="${Math.abs(Y(px) - Y(cl.stop))}" fill="#dc2626" opacity=".10"/>`
      + [[cl.target, "#16a34a"], [cl.stop, "#dc2626"], [px, "#2563eb"]].map(([v, c]) => `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-width="1.4" stroke-dasharray="${v === px ? "0" : "6 4"}"/>`).join("");
    labels = L.map(lab).join("");
  } else labels = `<div class="gd-lv" style="top:${(Y(px) / H * 100).toFixed(1)}%;--c:#2563eb"><b>FİYAT</b> ${price(px)}</div>`;
  const dot = side ? `<circle cx="${X(n - 1)}" cy="${Y(px)}" r="5" fill="#2563eb" stroke="#fff" stroke-width="2"/>` : "";
  return `<div class="gd-chart"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${zones}${g}${dot}</svg>${labels}</div>`;
}

/* ---------------- İŞLEM NOKTASI · detaylar ---------------- */
function rxTrade(r) {
  const m = rxM(), cl = rxAg(r, "closer").metrics, kl = rxAg(r, "kelly").metrics, tk = rxAg(r, "taker"), side = r.side, px = r.price, pb = r.playbook, eq = (RX.acc && RX.acc.equity) || 10000;
  const row = (k, v, c) => `<div class="gd-kv"><span>${k}</span><b ${c ? `style="color:${c}"` : ""}>${v}</b></div>`;
  const open = RX.acc && RX.acc.open ? RX.acc.open.find((p) => p.symbol === m.s || (p.key && String(p.key).endsWith(":" + m.s))) : null;
  let body = "", head;
  if (side === "FLAT" || cl.stop == null) {
    head = `<span class="gd-pill" style="--c:#807c6f">YÖN YOK</span>`;
    body = `<div class="gd-note">Aroon yukarı ve aşağı eşit olduğu için yön yok; <b>giriş, stop ve hedef</b> yön oluşunca burada ve grafikte çıkar.</div>`;
  } else {
    const sd = Math.abs(px - cl.stop), td = Math.abs(cl.target - px), sp = sd / px * 100, tp = td / px * 100, ex = (eq * 0.01) / sd, go = r.go;
    head = `<span class="gd-pill" style="--c:${go ? rxCol(side) : "#d97706"}">${go ? (side === "LONG" ? "AL · UYGULANABİLİR" : "SAT · UYGULANABİLİR") : (side === "LONG" ? "AL YÖNÜ · KOŞULLU" : "SAT YÖNÜ · KOŞULLU")}</span>`;
    body = `<div class="gd-kvs">${row("Yön", side === "LONG" ? "AL (uzun)" : "SAT (kısa)", rxCol(side))}${row("Giriş", price(px), "#2563eb")}${row("Stop", price(cl.stop) + ` · %${sp.toFixed(2)}`, "#dc2626")}${row("Hedef", price(cl.target) + ` · %${tp.toFixed(2)}`, "#16a34a")}${row("Risk / ödül", "1 : " + (td / sd).toFixed(1))}${row("Zaman stopu", cl.max_bars + " mum")}
      ${kl.qty > 0 ? row("Önerilen boyut", num(kl.qty, 4) + " birim · risk " + num(kl.risk_amount, 2) + " $") : row("Önerilen boyut", "önerilmez (avantaj kanıtlanmadı)", "#d97706")}${row("Örnek boyut (%1 risk)", num(ex, 4) + " birim · ≈ " + num(eq * 0.01, 2) + " $ risk")}</div>
      ${go ? "" : `<div class="gd-note warn">Şimdilik uygulanmaz: ${esc(tk.detail.replace(/^Engeller:\s*/, ""))}</div>`}`;
  }
  const opt = pb && pb.options.find((o) => o.id === pb.recommended);
  const steps = opt && opt.steps.length ? `<details class="gd-det" open><summary>Adım adım: ${esc(opt.title)}</summary><ol>${opt.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ol><div class="small">${esc(opt.risk)}</div></details>` : "";
  const exit = side !== "FLAT" ? `<details class="gd-det"><summary>Çıkış kuralları</summary><div class="small">${esc(rxAg(r, "closer").detail)}</div></details>` : "";
  const op = open ? `<details class="gd-det" open><summary>Açık sanal pozisyon</summary><div class="gd-kvs">${row("Yön", open.side > 0 ? "AL" : "SAT", open.side > 0 ? "#16a34a" : "#dc2626")}${row("Giriş", price(open.entry))}${row("Stop", price(open.stop), "#dc2626")}${row("Hedef", price(open.target), "#16a34a")}${row("Anlık K/Z", (open.pnl >= 0 ? "+" : "") + num(open.pnl, 2) + " $", open.pnl >= 0 ? "#16a34a" : "#dc2626")}</div></details>` : "";
  return `<div class="gd-h"><b>İŞLEM NOKTASI</b><span class="gd-sub">${esc(m.k)} · ${esc(m.s)}</span>${head}</div>
    <details class="gd-det main" open><summary>Detaylar</summary>${body}${op}${steps}${exit}</details>`;
}

/* ---------------- sayfa ---------------- */
function rxPaint() {
  const r = RX.r, host = $("#rx-host"); if (!host || !r) return;
  const m = rxM(), tk = rxAg(r, "taker"), a = RX.acc, s = r.series, osc = s.aroon_up.map((u, i) => (u == null || s.aroon_down[i] == null ? null : u - s.aroon_down[i]));
  const vc = RX_AG.map(([id]) => rxAg(r, id)).filter(Boolean);
  const tabs = SW_MK.map((x, i) => `<button class="gd-tab ${i === SW.sel ? "on" : ""}" data-i="${i}" style="--c:${x.c}">${esc(x.k)}</button>`).join("");
  const strip = RX_AG.map(([id, nm, col, role]) => { const g = rxAg(r, id); if (!g) return ""; return `<div class="gd-ag" style="--c:${col}"><span class="gd-av" style="background:${col}">▾▾</span><div><b>${nm}</b><div class="gd-sub">${role}</div></div><span class="gd-v" style="color:${rxCol(g.vote)}">${RX_V[g.vote] || "GEÇ"}</span><div class="gd-hl">${esc(g.headline)}</div></div>`; }).join("");
  const bars = RX_AG.map(([id, nm, col]) => { const g = rxAg(r, id); return `<div class="gd-bar"><span>${nm}</span><i><u style="width:${Math.round((g ? g.score : 0) * 100)}%;background:${col}"></u></i><em>${g ? Math.round(g.score * 100) : 0}</em></div>`; }).join("");
  const pr = rxAg(r, "prior").metrics, ed = rxAg(r, "edge").metrics; let prob = `<div class="gd-na">Yön yok ya da geçmiş örnek yok: olasılık dağılımı çizilmedi.</div>`;
  if (r.side !== "FLAT" && pr.n > 0 && pr.win != null) {
    const A = pr.win * (pr.n + 2), B = pr.n + 2 - A, pts = rxBeta(A, B), mx = Math.max(...pts.map((p) => p[1])), P = pts.map(([x, y]) => `${(x * 300).toFixed(1)},${(90 - (y / mx) * 80).toFixed(1)}`).join(" ");
    prob = `<svg viewBox="0 0 300 100" preserveAspectRatio="none" class="gd-pr"><polyline points="${P} 300,90 0,90" fill="#f59e0b33" stroke="none"/><polyline points="${P}" fill="none" stroke="#d97706" stroke-width="1.6"/><line x1="${ed.breakeven_win * 300}" x2="${ed.breakeven_win * 300}" y1="0" y2="90" stroke="#dc2626" stroke-dasharray="4 3"/><line x1="${pr.win * 300}" x2="${pr.win * 300}" y1="0" y2="90" stroke="#16a34a"/></svg>
      <div class="gd-leg"><span style="color:#16a34a">● kazanma %${Math.round(pr.win * 100)}</span><span style="color:#dc2626">┆ başa baş %${Math.round(ed.breakeven_win * 100)}</span><span>${pr.n} benzer geçmiş durum${pr.n < 30 ? " · örnek az, güvenme" : ""}</span></div>`;
  }
  const heat = `<div class="gd-heat"><div></div>${RX_AG.map(([, nm]) => `<small>${nm.slice(0, 3)}</small>`).join("")}${SW_MK.map((x) => { const L = SW.live[x.k]; return `<small class="hm">${esc(x.k)}</small>` + RX_AG.map(([id]) => { const g = L && L.agents && L.agents.find((q) => q.id === id); return `<i title="${esc(x.k + " · " + id)}" style="background:${g ? rxCol(g.vote) : "#e9e9e7"};opacity:${g && g.vote === "PASS" ? 0.35 : 1}"></i>`; }).join(""); }).join("")}</div>`;
  const eqc = a && a.curve && a.curve.length > 1 ? rxSpark(a.curve, "#16a34a", 54) : `<div class="gd-na">henüz kapanmış sanal işlem yok</div>`;
  const acc = a ? `<div class="gd-big">$${num(a.equity, 2)}</div><div class="gd-kvs c2"><div class="gd-kv"><span>Başlangıç</span><b>$${num(a.start, 0)}</b></div><div class="gd-kv"><span>Gerçekleşen</span><b style="color:${a.realized >= 0 ? "#16a34a" : "#dc2626"}">${num(a.realized, 2)}</b></div><div class="gd-kv"><span>Açık K/Z</span><b>${num(a.unrealized, 2)}</b></div><div class="gd-kv"><span>İşlem</span><b>${a.stats.n} · kazanma ${a.stats.win_rate == null ? "—" : Math.round(a.stats.win_rate * 100) + "%"}</b></div></div>${eqc}<div class="gd-sub">SANAL hesap · gerçek para yok${a.stats.reliable ? "" : " · 100 işlemden önce kanıt sayılmaz"}</div>` : `<div class="gd-na">Sanal hesap alınamadı.</div>`;
  host.innerHTML = `<div class="gd">
   <div class="gd-top"><div class="gd-logo">AJAN MASASI</div><div class="gd-sub">6 AJAN · 1 REAKTÖR · SANAL</div><div class="gd-tabs">${tabs}</div><div class="gd-clock" id="gd-clk"></div></div>
   <div class="gd-strip">${strip}</div>
   <div class="gd-mid"><div class="gd-col"><div class="gd-t">SİNYAL ŞERİDİ</div>${[["Fiyat", s.c.slice(-60), "#2563eb"], ["Aroon yukarı", s.aroon_up.slice(-60), "#16a34a"], ["Aroon aşağı", s.aroon_down.slice(-60), "#dc2626"], ["Osilatör", osc.slice(-60), "#8b5cf6"]].map(([k, v, c]) => `<div class="gd-sc"><span>${k}</span>${rxSpark(v, c)}</div>`).join("")}</div>
    <div class="gd-rc"><canvas id="gd-rc"></canvas><div class="gd-cap">${esc(m.k)} · ${esc(m.s)} · ${price(r.price)} · ${esc(r.state)}${r.live ? " · canlı" : ""}</div></div>
    <div class="gd-col"><div class="gd-t">KARAR</div><div class="gd-dec" style="color:${r.go ? rxCol(r.side) : "#807c6f"}">${esc(tk.headline)}</div>${bars}<div class="gd-sub" style="margin-top:6px">${esc(tk.say || "")}</div></div></div>
   <div class="gd-row"><div class="gd-card"><div class="gd-t">SANAL HESAP</div>${acc}</div>
    <div class="gd-card wide"><div class="gd-t">FİYAT · İŞLEM NOKTASI ${esc(m.s)}</div>${rxChart(r)}</div></div>
   <div class="gd-row r3"><div class="gd-card trade">${rxTrade(r)}</div><div class="gd-card"><div class="gd-t">OLASILIK · KAZANMA ORANI DAĞILIMI</div>${prob}</div><div class="gd-card"><div class="gd-t">OY ISI HARİTASI · 6 PİYASA × 6 AJAN</div>${heat}<div class="gd-leg"><span style="color:#16a34a">■ AL</span><span style="color:#dc2626">■ SAT</span><span style="color:#807c6f">■ NÖTR</span><span>■ GEÇ</span></div></div></div>
   ${(r.warnings || []).map((w) => `<div class="gd-warn">⚠ ${esc(w)}</div>`).join("")}<div class="gd-sub" style="padding:6px 2px">${esc(r.note)}</div></div>`;
  host.querySelectorAll(".gd-tab").forEach((b) => (b.onclick = () => { SW.sel = +b.dataset.i; swPaintLive(); swPaintChain(); swPaintPlan(); rxLoad(); }));
  rxReactor(); rxClock();
}
function rxClock() { clearInterval(RX.clk); const f = () => { const e = $("#gd-clk"); if (!e) return clearInterval(RX.clk); e.textContent = new Date().toLocaleTimeString("tr-TR"); }; f(); RX.clk = setInterval(f, 1000); }
async function rxLoad() {
  const host = $("#rx-host"); if (!host || state.route !== "#/swarm" || RX.busy) return; RX.busy = true; clearTimeout(RX.t); const m = rxM();
  try {
    const [r, a] = await Promise.all([api(`/agents/desk?market=${encodeURIComponent(m.m)}&symbol=${encodeURIComponent(m.s)}&tf=1h`), api("/agents/account?after=0").catch(() => null)]);
    RX.r = r; RX.acc = a; rxPaint();
  } catch (e) { if ($("#rx-host") && !RX.r) $("#rx-host").innerHTML = `<div class="card muted">Reaktör Masası verisi alınamadı: ${esc(e.message)}</div>`; }
  RX.busy = false; if ($("#rx-host") && state.route === "#/swarm") RX.t = setTimeout(rxLoad, 10000);
}
function rxMount() { RX.r = null; RX.busy = false; $("#rx-host").innerHTML = `<div class="card muted">Reaktör Masası yükleniyor…</div>`; rxLoad(); }
