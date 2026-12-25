/* 3D Robot Ordusu · 100 robot (Ajan Ordusu verisi) · CSS 3D + canvas parçacık. Hareket görsel; karar verisi gerçek (Karar katmanı).
   swarm.js'teki SW_AG / SW_LY / SW_MK / SW.live / swLoad / swVerdict kullanılır. Emir göndermez. */
const RB = { raf: 0, spin: 0, vel: 9, drag: null, sel: 0, fl: "Tümü", fm: "Tümü", feedI: 0, T: 0, F: 0 };
function rb3(c, o = {}) {
  return `<div class="rb ${o.go ? "go" : ""} ${o.scan ? "scan" : ""}" style="--c:${c};--d:${o.d || 0}s"><div class="rb-f"><div class="rb-hd"><i class="rb-a"></i><div class="rb-fc fr"><b class="rb-e"></b><b class="rb-e"></b><u></u></div><div class="rb-fc bk"></div><div class="rb-fc lf"></div><div class="rb-fc rt"></div><div class="rb-fc tp"></div></div><div class="rb-bd"><div class="rb-fc fr"><s></s></div><div class="rb-fc lf"></div><div class="rb-fc rt"></div></div><span class="rb-hand l"></span><span class="rb-hand r"></span><div class="rb-sh"></div></div></div>`;
}
const rbLive = (g) => { const r = SW.live[g]; return r ? { r, v: swVerdict(r) } : null; };
function rbPaintStage() {
  const ring = $("#rb-ring"); if (!ring) return;
  ring.innerHTML = SW_MK.map((m, i) => {
    const L = rbLive(m.k), col = L ? (L.r.go ? AG_COL[L.r.side] : m.c) : "#64748b", txt = L ? L.v.t : "veri yok";
    return `<div class="rb-slot ${L && L.r.go ? "go" : ""}" style="--a:${i * 60};--hc:${col}"><div class="rb-holo"><b>${esc(m.k)}</b><span class="dim">${esc(m.s)}${L ? " · " + price(L.r.price) : ""}</span><br><em>${esc(txt)}</em></div>${rb3(col, { go: L && L.r.go, scan: true, d: -i * 0.5 })}</div>`;
  }).join("");
  const any = Object.values(SW.live).some(Boolean), sim = Object.values(SW.live).some((r) => r && r.simulated), bd = $("#rb-badge");
  if (bd) { bd.className = "rb-badge" + (sim || !any ? " sim" : ""); bd.textContent = !any ? (RB.loaded ? "karar verisi yok" : "yükleniyor…") : sim ? "SİMÜLASYON verisi" : "canlı karar verisi"; }
}
function rbPaintGrid() {
  const g = $("#rb-grid"); if (!g) return;
  const rows = SW_AG.filter((a) => (RB.fl === "Tümü" || String(a.l) === RB.fl) && (RB.fm === "Tümü" || a.g === RB.fm));
  $("#rb-n").textContent = rows.length + " robot";
  g.innerHTML = rows.map((a) => {
    const y = SW_LY[a.l]; let lv = "";
    if (a.l === 4 && a.g !== "Küresel") { const L = rbLive(a.g); lv = L ? `<div class="lv" style="color:${L.v.c}">${esc(L.v.t)}</div>` : `<div class="lv dim">veri yok</div>`; }
    const go = a.l === 4 && a.g !== "Küresel" && rbLive(a.g) && rbLive(a.g).r.go;
    return `<div class="rb-cell ${RB.sel === a.id ? "sel" : ""}" data-id="${a.id}" style="--c:${y.c}">${rb3(y.c, { go, scan: a.l === 0 || a.l === 1, d: -((a.id * 0.37) % 3) })}<div class="nm">${esc(a.name)}</div><div class="sub">K${a.l + 1} ${esc(y.n)} · ${esc(a.g)}</div>${lv}</div>`;
  }).join("");
}
function rbHeat() { const h = $("#rb-heat"); if (h) h.innerHTML = vzHeat(); }
function rbDetail() {
  const d = $("#rb-det"); if (!d) return; const a = SW_AG.find((x) => x.id === RB.sel);
  if (!a) { d.innerHTML = `<span class="dim">Bir robota tıkla: görevini ve (Karar katmanıysa) canlı kararını gör.</span>`; return; }
  const y = SW_LY[a.l], L = a.l === 4 && a.g !== "Küresel" ? rbLive(a.g) : null;
  const pb = L && L.r.playbook ? L.r.playbook : null, rec = pb && pb.options.find((o) => o.id === pb.recommended);
  d.innerHTML = `<div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><div style="--s:12px">${rb3(y.c, { scan: true })}</div><div style="flex:1;min-width:220px"><div class="small dim">#${String(a.id).padStart(3, "0")} · <b style="color:${y.c}">K${a.l + 1} ${esc(y.f)}</b> · ${esc(a.g)}</div><div style="font-size:17px;font-weight:800">${esc(a.name)}</div><div class="small muted">${esc(y.d)}</div>${L ? `<div style="margin-top:6px;font-weight:800;color:${L.v.c}">${esc(L.v.t)}${rec ? ` <span class="small dim">· önerilen: ${esc(rec.title)}</span>` : ""}</div>` : a.l === 4 ? "" : `<div class="small dim" style="margin-top:6px">Bu robotun hareketi görseldir; canlı karar yalnız Karar katmanında gösterilir.</div>`}</div></div>`;
}
function rbFeed() {
  const f = $("#rb-feed"); if (!f) return;
  const ms = SW_MK.filter((m) => SW.live[m.k]); if (!ms.length) { f.innerHTML = `<div class="dim">Karar verisi bekleniyor…</div>`; return; }
  const m = ms[RB.feedI % ms.length], r = SW.live[m.k], ag = r.agents && r.agents.length ? r.agents[Math.floor(RB.feedI / ms.length) % r.agents.length] : null;
  RB.feedI++;
  const sd = { LONG: "AL", SHORT: "SAT", FLAT: "yönsüz", PASS: "pas" };
  const line = ag ? `<span style="color:${m.c}">${esc(m.k)}</span> · ${esc(ag.name)} → <b style="color:${AG_COL[ag.vote] || AG_COL.PASS}">${sd[ag.vote] || esc(ag.vote)}</b>` : `<span style="color:${m.c}">${esc(m.k)}</span> · ${price(r.price)}`;
  f.insertAdjacentHTML("afterbegin", `<div>${new Date().toLocaleTimeString("tr")} ${line}${r.simulated ? ` <span class="dim">(sim)</span>` : ""}</div>`);
  while (f.children.length > 8) f.lastChild.remove();
}
function rbLoop(ts) {
  const st = $("#rb-stage"); if (!st || !st.isConnected) return;
  const dt = Math.min(0.05, (ts - (RB.T || ts)) / 1000); RB.T = ts;
  if (!RB.drag) { RB.vel += ((matchMedia("(prefers-reduced-motion:reduce)").matches ? 0 : 9) - RB.vel) * Math.min(1, dt * 1.5); RB.spin += RB.vel * dt; }
  $("#rb-wrap").style.setProperty("--spin", RB.spin.toFixed(2));
  st.querySelectorAll(".rb-slot").forEach((el) => { const dp = Math.cos(((+el.style.getPropertyValue("--a") + RB.spin) * Math.PI) / 180); el.style.opacity = (0.28 + 0.72 * (dp + 1) / 2).toFixed(2); el.style.zIndex = Math.round(dp * 10) + 10; });
  const cv = $("#rb-cv"), d = devicePixelRatio || 1, W = st.clientWidth, H = st.clientHeight;
  if (cv.width !== W * d) { cv.width = W * d; cv.height = H * d; RB.P = Array.from({ length: 70 }, () => ({ x: Math.random(), y: Math.random(), z: Math.random(), s: 0.02 + Math.random() * 0.05 })); }
  const x = cv.getContext("2d"); x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, W, H);
  (RB.P || []).forEach((p) => { p.y -= p.s * dt * (0.4 + p.z); if (p.y < 0) { p.y = 1; p.x = Math.random(); }
    x.fillStyle = `rgba(150,200,255,${0.15 + p.z * 0.5})`; x.beginPath(); x.arc(p.x * W + Math.sin(ts / 1400 + p.x * 9) * 8, p.y * H, 0.6 + p.z * 1.6, 0, 7); x.fill(); });
  RB.raf = requestAnimationFrame(rbLoop);
}
async function rbRefresh() {
  try { await swLoad(); } catch (e) { /* veri yoksa robotlar yine görünür */ }
  RB.loaded = true;
  if (state.route !== "#/robo3d" || !$("#rb-ring")) return;
  rbPaintStage(); rbPaintGrid(); rbDetail(); rbHeat();
  state.rbT = setTimeout(rbRefresh, 10000);
}
function pageRobo3d() {
  clearTimeout(state.rbT); clearTimeout(RB.F); cancelAnimationFrame(RB.raf); RB.drag = null; RB.T = 0; RB.loaded = false;
  setMain(`<div id="rb-wrap" class="rb-wrap"><div class="page-h"><h1>🤖 3D Robot Ordusu</h1><div class="small muted">100 ajan, 3 boyutlu robot olarak. Sahneyi <b>sürükleyerek döndür</b>; robotların başı imlecini izler. Üstteki holograflar 6 piyasanın <b>canlı karar</b> robotlarıdır. Hareketler görsel; sinyal tavsiye değil, sanal hesap.</div></div>
  <div class="rb-stage" id="rb-stage"><canvas id="rb-cv"></canvas><div class="rb-floor"></div><div class="rb-core"></div><div class="rb-ring" id="rb-ring"></div><span class="rb-badge sim" id="rb-badge">yükleniyor…</span><span class="rb-hint">sürükle · imleci hareket ettir</span></div>
  <div id="rb-heat"></div><div class="rb-bar" id="rb-lyr"></div><div class="rb-bar" id="rb-mkt"></div><div class="small dim" id="rb-n" style="margin-bottom:6px"></div>
  <div class="rb-grid" id="rb-grid"></div><div class="rb-det" id="rb-det"></div>
  <div class="sec">Canlı akış <span class="small dim">· gerçek karar verisinden (Ajan Ordusu)</span></div><div class="rb-feed" id="rb-feed"></div></div>`);
  const chip = (id, label, on, c) => `<button class="rb-chip ${on ? "on" : ""}" data-v="${esc(id)}" style="--c:${c || "#4c9aff"}">${esc(label)}</button>`;
  $("#rb-lyr").innerHTML = chip("Tümü", "Tüm katmanlar", true) + SW_LY.map((y, i) => chip(String(i), `K${i + 1} ${y.n}`, false, y.c)).join("");
  $("#rb-mkt").innerHTML = chip("Tümü", "Tüm piyasalar", true) + [...SW_MK.map((m) => m.k), "Küresel"].map((k) => chip(k, k, false)).join("");
  const wire = (id, key) => { $(id).onclick = (e) => { const b = e.target.closest(".rb-chip"); if (!b) return; RB[key] = b.dataset.v; $(id).querySelectorAll(".rb-chip").forEach((x) => x.classList.toggle("on", x === b)); rbPaintGrid(); }; };
  wire("#rb-lyr", "fl"); wire("#rb-mkt", "fm");
  $("#rb-grid").onclick = (e) => { const c = e.target.closest(".rb-cell"); if (!c) return; RB.sel = +c.dataset.id; $("#rb-grid").querySelectorAll(".rb-cell").forEach((x) => x.classList.toggle("sel", x === c)); rbDetail(); };
  const st = $("#rb-stage"), wrap = $("#rb-wrap");
  st.addEventListener("pointermove", (e) => { const r = st.getBoundingClientRect(); wrap.style.setProperty("--mx", (((e.clientX - r.left) / r.width) * 2 - 1).toFixed(3)); wrap.style.setProperty("--my", (((e.clientY - r.top) / r.height) * 2 - 1).toFixed(3));
    if (RB.drag) { const dx = e.clientX - RB.drag.x; RB.drag.x = e.clientX; RB.spin += dx * 0.35; RB.vel = (dx * 0.35) / Math.max(0.016, (e.timeStamp - RB.drag.t) / 1000); RB.drag.t = e.timeStamp; RB.vel = Math.max(-240, Math.min(240, RB.vel)); } });
  st.addEventListener("pointerdown", (e) => { RB.drag = { x: e.clientX, t: e.timeStamp }; st.classList.add("drag"); st.setPointerCapture(e.pointerId); });
  const up = () => { RB.drag = null; st.classList.remove("drag"); }; st.addEventListener("pointerup", up); st.addEventListener("pointercancel", up);
  wrap.style.setProperty("--spin", "0");
  rbPaintStage(); rbPaintGrid(); rbDetail(); rbFeed();
  RB.raf = requestAnimationFrame(rbLoop);
  const tick = () => { if (!$("#rb-feed")) return; rbFeed(); RB.F = setTimeout(tick, 2600); }; RB.F = setTimeout(tick, 2600);
  rbRefresh();
}
