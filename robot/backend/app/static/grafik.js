/* Varlık sayfası ve canlı grafik. Varsayılan sade: mum, iki ortalama, hacim, canlı fiyat, plan ve kendi işlemlerin.
   Diğer katmanlar "Katmanlar" panelinden açılır. Kriptoda mum, alıcı/satıcı ve emir defteri telefona doğrudan borsadan akar;
   hat yoksa sunucunun fiyatı ve kapanan mumlar kullanılır. Simülasyonda gerçek borsa verisi karıştırılmaz. */
const GT = [["15m", "15 dk", 900], ["1h", "1 sa", 3600], ["4h", "4 sa", 14400], ["1d", "1 gün", 86400]];
const GL = [["plan", "İşlem planı", "Giriş, stop ve hedef çizgileri", 1], ["mine", "İşlemlerim", "Aldığın ve sattığın yerler", 1], ["avg", "Ortalamalar", "Son 20 ve 50 mumun ortalaması", 1], ["sr", "Destek ve direnç", "Fiyata en yakın iki seviye", 0], ["e200", "Uzun ortalama", "Son 200 mumun ortalaması", 0], ["bb", "Bollinger bandı", "Fiyatın olağan oynama aralığı", 0], ["fib", "Fibonacci", "Son büyük hareketin geri çekilme seviyeleri", 0], ["pat", "Formasyon okları", "Güçlü mum formasyonları", 0]];
const GC = { up: "#0ecb81", dn: "#f6465d", e20: "#e8963a", e50: "#6db3f2", e200: "#b79cf5", txt: "#a8a497", grid: "rgba(255,250,230,.055)", ink: "#f2efe6", bg: "#12120d" };
const glOn = (k) => { const v = store.get("gat_gl_" + k); return v == null ? !!GL.find((x) => x[0] === k)[3] : v === "1"; };
const gTf = () => GT.find((t) => t[0] === (state.chart?.tf || store.get("gat_tf"))) || GT[1];
const kisa = (v) => { const a = Math.abs(v); return a >= 1e9 ? num(v / 1e9, 2) + " Mr" : a >= 1e6 ? num(v / 1e6, 2) + " Mn" : a >= 1e4 ? num(v / 1e3, 1) + " bin" : num(v, a >= 100 ? 0 : 2); };

/* ---------- Fibonacci ---------- */
const FIB_R = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
const fibKey = () => "gat_fib:" + (state.chart ? state.chart.mid + ":" + state.chart.symbol : "");
function fibLoad() { try { return JSON.parse(localStorage.getItem(fibKey()) || "[]"); } catch { return []; } }
function fibSave(l) { try { localStorage.setItem(fibKey(), JSON.stringify(l)); } catch { /* depolama yok */ } }
function autoSwing(cs) { // sunucudaki fibonacci.compute ile aynı yöntem; canlı mumla birlikte güncellenir
  if (cs.length < 20) return null; let hi = 0, lo = 0; cs.forEach((k, i) => { if (k[2] > cs[hi][2]) hi = i; if (k[3] < cs[lo][3]) lo = i; });
  const H = cs[hi][2], L = cs[lo][3]; if (!(H > L) || (H - L) / L < 0.01) return null;
  return lo < hi ? { ta: cs[lo][0], a: L, tb: cs[hi][0], b: H } : { ta: cs[hi][0], a: H, tb: cs[lo][0], b: L };
}
const idxOf = (cs, ts) => { let bi = 0, bd = Infinity; cs.forEach((k, i) => { const d = Math.abs(k[0] - ts); if (d < bd) { bd = d; bi = i; } }); return bi; };

/* ---------- canlı veri ---------- */
const gLive = (C) => C.mid === "crypto" && !C.cd?.simulated && !window.__DEMO && state.live?.state !== "sim" && /\/USDT$/.test(C.symbol);
const gDirect = (C) => Date.now() - (C.at || 0) < 6000;
function gOpen() {
  const C = state.chart; if (!C || C.ws || C.wt || document.hidden || !gLive(C)) return;
  const s = C.symbol.replace("/", "").toLowerCase(); let ws;
  try { ws = new WebSocket(HAT.urls[(C.wi || 0) % HAT.urls.length] + `?streams=${s}@kline_${C.tf}/${s}@depth10@1000ms`); } catch { return; }
  C.ws = ws; let last = Date.now(); const dog = setInterval(() => { if (Date.now() - last > 9000) { drop(); ws.close(); } }, 3000);
  ws.onmessage = (e) => {
    let m; try { m = JSON.parse(e.data); } catch { return; } if (C.ws !== ws || !m.data) return; last = Date.now(); C.wb = 0; const d = m.data;
    if (d.k) { const k = d.k; C.at = last; C.tk = [+k.V, +k.v]; gPut(C, [k.t / 1000, +k.o, +k.h, +k.l, +k.c, +k.v]); if (k.x) setTimeout(() => chartRefresh(), 2500); gPower(); gDraw(); }
    else if (d.bids) { C.book = d; gBook(); }
  };
  function drop() { clearInterval(dog); if (C.ws !== ws) return; C.ws = null; C.wi = (C.wi || 0) + 1; C.wb = (C.wb || 0) + 1; if (!document.hidden && state.chart === C) C.wt = setTimeout(() => { C.wt = null; if (state.chart === C) gOpen(); }, Math.min(60000, 1000 * 2 ** C.wb)); }
  ws.onclose = drop;
}
function gClose(C) { if (!C) return; clearTimeout(C.wt); C.wt = null; const w = C.ws; C.ws = null; w?.close(); }
function gPut(C, k) { // oluşan mum: aynıysa yenile, yeniyse ekle
  const cs = C.cd?.candles; if (!cs?.length) return; const l = cs[cs.length - 1];
  if (k[0] === l[0]) cs[cs.length - 1] = k; else if (k[0] > l[0]) { cs.push(k); if (C.off > 0) C.off++; }
}
function chartTick(key, px) { // sunucudan ya da canlı şeritten gelen fiyat; borsanın kendi mumu akıyorsa ona dokunulmaz
  const C = state.chart; if (!C || C.mid + ":" + C.symbol !== key || !C.cd || C.cd.simulated || !(px > 0) || gDirect(C)) return;
  const cs = C.cd.candles, l = cs[cs.length - 1]; if (!l) return; const st = gTf()[2], now = Date.now() / 1000;
  if (C.mid === "crypto" && now >= l[0] + st) gPut(C, [l[0] + Math.floor((now - l[0]) / st) * st, l[4], Math.max(l[4], px), Math.min(l[4], px), px, 0]);
  else if (now < l[0] + st) { l[4] = px; l[2] = Math.max(l[2], px); l[3] = Math.min(l[3], px); }
  else C.px = px;
  gPower(); gDraw();
}
async function chartRefresh() {
  const C = state.chart; if (!C || !$("#chart")) return; const tf = C.tf;
  try {
    const nd = await api(`/candles?market=${encodeURIComponent(C.mid)}&symbol=${encodeURIComponent(C.symbol)}&timeframe=${tf}&limit=300`); if (state.chart !== C || C.tf !== tf || !nd?.candles) return;
    const cs = C.cd?.candles, t = nd.candles[nd.candles.length - 1]?.[0]; if (cs && C.loaded === tf && !nd.simulated) nd.candles.push(...cs.filter((k) => k[0] > t)); // oluşan mum silinmesin
    C.cd = nd; C.loaded = tf; C.err = ""; gOpen(); gState(C);
  } catch (e) { if (state.chart !== C || C.tf !== tf) return; C.err = e.message || "alınamadı"; }
  gPower(); gDraw();
}
document.addEventListener("visibilitychange", () => { const C = state.chart; if (!C || !$("#chart")) return; if (document.hidden) gClose(C); else { C.wb = 0; gOpen(); chartRefresh(); } });

/* ---------- çizim ---------- */
function gDraw() { const C = state.chart; if (C && !C.raf) C.raf = requestAnimationFrame(() => { C.raf = 0; const c = $("#chart"); if (c && state.chart === C) gPaint(c, C); }); }
function gPaint(c, C) {
  const w = c.clientWidth, h = c.clientHeight, dpr = Math.min(3, devicePixelRatio || 1); if (!w || !h) return;
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const x = c.getContext("2d"); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, w, h);
  const all = C.cd?.candles || [], fs = w < 500 ? 11 : 12, F = getComputedStyle(document.body).fontFamily; x.font = `500 ${fs}px ${F}`; x.textBaseline = "middle";
  const note = $("#gf-note"), nt = C.loaded !== C.tf ? (C.err ? "Grafik alınamadı: " + C.err : "Grafik yükleniyor…") : ""; if (note && note.textContent !== nt) note.textContent = nt;
  if (!all.length || C.loaded !== C.tf) return;
  const N = all.length, vis = Math.max(15, Math.min(N, C.vis)), padR = Math.ceil(Math.max(...[all[N - 1][4], all[N - 1][2]].map((v) => x.measureText(price(v)).width))) + 16, padB = 24, pw = w - padR, sp = pw / (vis + 2);
  C.off = Math.max(0, Math.min(N - vis, C.off)); const b = N - Math.floor(C.off), a = Math.max(0, b - vis - 1), cs = all.slice(a, b), L = all[N - 1], X = (i) => (i - (N - C.off - vis) + 0.5) * sp;
  const volH = Math.round(h * 0.13), top = 14, ph = h - padB - volH - top - 6;
  let lo = Infinity, hi = -Infinity; cs.forEach((k) => { if (k[3] < lo) lo = k[3]; if (k[2] > hi) hi = k[2]; });
  const S0 = hi - lo || hi * 0.001, tags = [], want = (v) => { if (v > hi && v - hi < S0 * 0.45) hi = v; if (v < lo && lo - v < S0 * 0.45) lo = v; };
  const P = glOn("plan") && C.plan, open = glOn("mine") ? C.mine.filter((t) => t.status === "open") : []; if (P) [P.entry, P.stop, P.target].forEach(want); open.forEach((t) => want(t.entry));
  const S = hi - lo || 1; lo -= S * 0.06; hi += S * 0.08; const Y = (v) => top + ((hi - v) / (hi - lo)) * ph, inY = (v) => v > lo && v < hi;
  C.geo = { sp, N, vis, pw, top, ph, lo, hi };
  // ızgara
  const raw = (hi - lo) / (h < 330 ? 4 : 5), mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((q) => q * mag).find((q) => q >= raw), grid = []; for (let v = Math.ceil(lo / step) * step; v < hi; v += step) grid.push(v);
  x.lineWidth = 1; x.strokeStyle = GC.grid; grid.forEach((v) => { x.beginPath(); x.moveTo(0, Math.round(Y(v)) + 0.5); x.lineTo(pw, Math.round(Y(v)) + 0.5); x.stroke(); });
  const day = C.tf === "1d", fmt = (t) => { const d = new Date(t * 1000); return day || d.getHours() * 3600 + d.getMinutes() * 60 < gTf()[2] ? d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" }) : d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }); };
  const every = Math.max(1, Math.ceil(74 / sp)); x.fillStyle = GC.txt; x.textAlign = "center"; for (let i = a; i < b; i++) if (i % every === 0 && X(i) > 24 && X(i) < pw - 24) x.fillText(fmt(all[i][0]), X(i), h - 9);
  x.save(); x.beginPath(); x.rect(0, 0, pw, h - padB); x.clip();
  const hl = (v, col, dash, x0 = 0, wd = 1.2) => { x.strokeStyle = col; x.lineWidth = wd; x.setLineDash(dash); x.beginPath(); x.moveTo(x0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.setLineDash([]); };
  const left = []; const lab = (v, t, col) => left.push([v, t, col]);
  // plan bölgeleri: yeşil kazanç, kırmızı risk
  if (P) { const px0 = X(N - 1) - sp * Math.min(vis * 0.3, 22), zone = (v, col) => { const y1 = Y(P.entry), y2 = Y(v); x.fillStyle = col; x.fillRect(px0, Math.min(y1, y2), pw - px0, Math.abs(y2 - y1)); }; zone(P.target, "rgba(14,203,129,.13)"); zone(P.stop, "rgba(246,70,93,.13)");
    [[P.entry, GC.ink, "Giriş"], [P.stop, GC.dn, "Stop"], [P.target, GC.up, "Hedef"]].forEach(([v, col, t]) => { if (inY(v)) hl(v, col, [5, 4], px0); tags.push({ v, col, t, pr: 3, out: !inY(v) }); }); }
  // Fibonacci: elle çizilen varsa o, yoksa son büyük hareket
  if (glOn("fib") || fibLoad().length) { const mineF = fibLoad(), fl = mineF.length ? mineF : [autoSwing(all)].filter(Boolean);
    fl.forEach((f) => { const x0 = Math.max(0, X(idxOf(all, f.ta))), lv = (r) => f.b - (f.b - f.a) * r, y1 = Y(lv(0.618)), y2 = Y(lv(0.5)); x.fillStyle = "rgba(232,150,58,.09)"; x.fillRect(x0, Math.min(y1, y2), pw - x0, Math.abs(y1 - y2));
      FIB_R.forEach((r) => { const v = lv(r); if (!inY(v)) return; const m = r === 0.5 || r === 0.618; hl(v, m ? "rgba(232,150,58,.85)" : "rgba(200,190,160,.32)", [], x0, 1); lab(v, `%${num(r * 100, (r * 100) % 1 ? 1 : 0)}`, m ? GC.e20 : GC.txt); }); }); }
  if (glOn("sr")) { const lv = [...new Set(C.cd.levels || [])], up = lv.filter((v) => v > L[4]).sort((p, q) => p - q).slice(0, 2), dn = lv.filter((v) => v < L[4]).sort((p, q) => q - p).slice(0, 2);
    [[up, "Direnç", "246,70,93"], [dn, "Destek", "14,203,129"]].forEach(([l, t, col]) => l.forEach((v) => { if (!inY(v)) return; x.fillStyle = `rgba(${col},.12)`; x.fillRect(0, Y(v) - 4, pw, 8); lab(v, t, `rgb(${col})`); })); }
  // hacim ve mumlar
  const mv = Math.max(...cs.map((k) => k[5]), 1e-9), bw = Math.max(1, Math.min(18, sp * 0.68)), vy = h - padB;
  for (let i = a; i < b; i++) { const k = all[i], u = k[4] >= k[1], cx = X(i), v = (k[5] / mv) * volH, y1 = Y(Math.max(k[1], k[4])), y2 = Y(Math.min(k[1], k[4])); x.fillStyle = u ? GC.up : GC.dn;
    x.globalAlpha = C.cur === i ? 0.7 : 0.26; x.fillRect(cx - bw / 2, vy - v, bw, v); x.globalAlpha = 1; x.fillRect(cx - 0.6, Y(k[2]), 1.2, Y(k[3]) - Y(k[2])); x.beginPath(); x.roundRect(cx - bw / 2, y1, bw, Math.max(1.4, y2 - y1), Math.min(2, bw / 4)); x.fill(); }
  const ov = C.cd.overlays || {}, line = (k, col, wd = 1.6, q = 0) => { const r = ov[k]; if (!r) return; x.strokeStyle = col; x.lineWidth = wd; x.lineJoin = "round"; x.beginPath(); let on = 0, pv = null; for (let i = 0; i < b; i++) { let v = r[i]; if (v == null && q && pv != null) v = pv + (all[i][4] - pv) * (2 / (q + 1)); if (v == null) continue; pv = v; if (i < a) continue; on ? x.lineTo(X(i), Y(v)) : x.moveTo(X(i), Y(v)); on = 1; } x.stroke(); };
  if (glOn("bb")) { line("bb_up", "rgba(190,184,165,.55)", 1.1); line("bb_lo", "rgba(190,184,165,.55)", 1.1); }
  if (glOn("e200")) line("ema200", GC.e200, 1.6, 200); if (glOn("avg")) { line("ema50", GC.e50, 1.6, 50); line("ema20", GC.e20, 1.6, 20); }
  if (glOn("pat")) { let px = -99; (C.cd.markers || []).slice().reverse().forEach((m) => { const k = all[m.i]; if (!k || m.i < a || m.i >= b || Math.abs(X(m.i) - px) < 26) return; px = X(m.i); const u = m.dir > 0, y = u ? Y(k[3]) + 9 : Y(k[2]) - 9; x.fillStyle = u ? GC.up : GC.dn; x.beginPath(); x.moveTo(px, u ? y - 5 : y + 5); x.lineTo(px - 5, u ? y + 4 : y - 4); x.lineTo(px + 5, u ? y + 4 : y - 4); x.fill(); }); }
  // kendi işlemlerin: AL / SAT rozetleri
  if (glOn("mine")) { const bad = (ts, v, t, col) => { if (ts < all[0][0]) return; const i = idxOf(all, ts); if (i < a || i >= b || !inY(v)) return; const cx = X(i), cy = Y(v), u = t === "AL", by = Math.max(12, Math.min(vy - 12, cy + (u ? 24 : -24))); x.strokeStyle = col; x.lineWidth = 1.5; x.beginPath(); x.moveTo(cx, cy); x.lineTo(cx, by); x.stroke(); x.fillStyle = col; x.beginPath(); x.arc(cx, cy, 4, 0, 7); x.fill(); x.beginPath(); x.roundRect(cx - 16, by - 9, 32, 18, 9); x.fill(); x.fillStyle = "#0b120d"; x.font = `800 11px ${F}`; x.textAlign = "center"; x.fillText(t, cx, by + 0.5); x.font = `500 ${fs}px ${F}`; };
    C.mine.forEach((t) => { const lg = t.side === "long"; bad(t.opened_ts, t.entry, lg ? "AL" : "SAT", lg ? GC.up : GC.dn); if (t.status !== "open" && t.closed_ts && t.exit) bad(t.closed_ts, t.exit, lg ? "SAT" : "AL", lg ? GC.dn : GC.up); });
    open.forEach((t) => { const col = t.side === "long" ? GC.up : GC.dn; if (inY(t.entry)) hl(t.entry, col, [2, 4], Math.max(0, t.opened_ts < all[0][0] ? 0 : X(idxOf(all, t.opened_ts)))); tags.push({ v: t.entry, col, t: t.side === "long" ? "Alışın" : "Satışın", pr: 2, out: !inY(t.entry) }); }); }
  const up = L[4] >= L[1], lc = up ? GC.up : GC.dn, lv = L[4]; if (inY(lv)) hl(lv, lc, [2, 3], 0, 1);
  if (C.off < 1 && !C.cd.simulated && (gDirect(C) || C.mid === "crypto")) { const t = (Date.now() % 1600) / 1600; x.fillStyle = lc; x.globalAlpha = 0.35 * (1 - t); x.beginPath(); x.arc(X(N - 1), Y(lv), 4 + t * 9, 0, 7); x.fill(); x.globalAlpha = 1; x.beginPath(); x.arc(X(N - 1), Y(lv), 3.4, 0, 7); x.fill(); }
  // sol etiketler: üst üste binen yazılmaz
  const ly = []; x.textAlign = "left"; left.sort((p, q) => Math.abs(p[0] - lv) - Math.abs(q[0] - lv)).forEach(([v, t, col]) => { const y = Y(v) - 8; if (y < 8 || ly.some((q) => Math.abs(q - y) < 14)) return; ly.push(y); x.lineWidth = 3; x.strokeStyle = GC.bg; const s = t + "  " + price(v); x.strokeText(s, 6, y); x.fillStyle = col; x.fillText(s, 6, y); });
  x.restore();
  // sağ eksen: önce canlı fiyat, sonra işlem ve plan; boş kalan yere ızgara fiyatları
  const box = (y, col, s, dark = 1) => { x.fillStyle = col; x.beginPath(); x.roundRect(pw + 2, y - 10, padR - 3, 20, 4); x.fill(); x.fillStyle = dark ? "#0c100c" : GC.ink; x.textAlign = "center"; x.font = `700 ${fs}px ${F}`; x.fillText(s, pw + 2 + (padR - 3) / 2, y + 0.5); x.font = `500 ${fs}px ${F}`; };
  const used = [], put = (y) => { if (used.some((q) => Math.abs(q - y) < 21)) return false; used.push(y); return true; }, cy = Math.max(10, Math.min(top + ph, Y(lv))); put(cy); box(cy, lc, price(lv));
  tags.sort((p, q) => p.pr - q.pr).forEach((t) => { const dn = t.v > hi ? 21 : -21; let y = t.out ? (dn > 0 ? 10 : top + ph) : Y(t.v), ok = put(y); for (let q = 0; t.out && !ok && q < 4; q++) { y += dn; ok = put(y); } if (ok) box(y, t.col, price(t.v));
    const s = (t.out ? (t.v > hi ? "↑ " : "↓ ") : "") + t.t; x.font = `700 ${fs}px ${F}`; const tw = x.measureText(s).width; if (!ok && t.out) return; const yy = t.out ? y : Y(t.v) - 9; x.textAlign = "right"; x.lineWidth = 3; x.strokeStyle = GC.bg; x.strokeText(s, pw - 6, yy); x.fillStyle = t.col; x.fillText(s, pw - 6, yy); x.font = `500 ${fs}px ${F}`; });
  x.fillStyle = GC.txt; x.textAlign = "center"; grid.forEach((v) => { const y = Y(v); if (y > 8 && !used.some((q) => Math.abs(q - y) < 18)) x.fillText(price(v), pw + 2 + (padR - 3) / 2, y); });
  // Fibonacci çizerken bekleyen nokta
  if (C.pend) { x.fillStyle = GC.e20; x.beginPath(); x.arc(X(idxOf(all, C.pend.t)), Y(C.pend.p), 6, 0, 7); x.fill(); }
  // parmak ya da fare ile okunan mum
  const ci = C.cur; if (ci != null && ci >= a && ci < b) { const k = all[ci], cx = X(ci), yy = Math.max(top, Math.min(top + ph, C.cy ?? Y(k[4]))); x.strokeStyle = "rgba(242,239,230,.5)"; x.lineWidth = 1; x.setLineDash([3, 3]); x.beginPath(); x.moveTo(cx, 0); x.lineTo(cx, vy); x.moveTo(0, yy); x.lineTo(pw, yy); x.stroke(); x.setLineDash([]); box(yy, "#3d3b2b", price(hi - ((yy - top) / ph) * (hi - lo)), 0); }
  gRead(C, ci != null && all[ci] ? all[ci] : L, ci != null && all[ci]); const e = $("#gf-end"); if (e) e.hidden = C.off < 1;
}
function gRead(C, k, sel) {
  const el = $("#gf-ohlc"); if (!el) return; const ch = (k[4] / k[1] - 1) * 100, st = gTf()[2]; let t;
  if (sel) t = new Date(k[0] * 1000).toLocaleString("tr-TR", C.tf === "1d" ? { day: "numeric", month: "long" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  else { const s = Math.round(k[0] + st - Date.now() / 1000); t = C.mid === "crypto" && !C.cd.simulated && s > 0 ? "Mum kapanışı " + (s >= 3600 ? Math.floor(s / 3600) + " sa " + Math.floor((s % 3600) / 60) + " dk" : Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0")) : "Son mum"; }
  const h = `<b>${esc(t)}</b><span>Açılış <i>${price(k[1])}</i></span><span>Yüksek <i>${price(k[2])}</i></span><span>Düşük <i>${price(k[3])}</i></span><span>Kapanış <i>${price(k[4])}</i></span><span>Hacim <i>${k[5] ? kisa(k[5]) : "–"}</i></span><span>Değişim <i class="${cls(ch)}">${pct(ch)}</i></span>`; if (C.rd !== h) { C.rd = h; el.innerHTML = h; el.classList.toggle("sel", !!sel); }
}

/* ---------- alıcı / satıcı, gün aralığı, emir defteri ---------- */
function gPower() {
  const C = state.chart, el = $("#gf-pow"); if (!C || !el || !C.cd?.candles?.length || C.loaded !== C.tf) return; const cs = C.cd.candles, L = cs[cs.length - 1]; let b, s, t;
  if (gDirect(C) && C.tk?.[1] > 0) { b = C.tk[0]; s = C.tk[1] - b; t = `Bu ${gTf()[1]} mumunda borsada gerçekleşen alış ve satış.`; }
  else { const l = cs.slice(-20); b = l.filter((k) => k[4] >= k[1]).reduce((q, k) => q + k[5], 0); s = l.filter((k) => k[4] < k[1]).reduce((q, k) => q + k[5], 0); t = "Son 20 mumda yükselen ve düşen mumların hacmi. Yaklaşık göstergedir."; }
  const T = b + s, p = T > 0 ? (b / T) * 100 : 50, w = C.mid === "crypto" ? cs.filter((k) => k[0] > L[0] - 86400) : cs.filter((k) => new Date(k[0] * 1000).toDateString() === new Date(L[0] * 1000).toDateString()), lo = Math.min(...w.map((k) => k[3])), hi = Math.max(...w.map((k) => k[2])), at = hi > lo ? ((L[4] - lo) / (hi - lo)) * 100 : 50;
  const lead = T > 0 ? (p >= 55 ? ["Alıcılar önde", "up"] : p <= 45 ? ["Satıcılar önde", "down"] : ["Denge var", ""]) : ["Hacim verisi yok", ""];
  if (!el.firstChild) el.innerHTML = `<h2></h2><div class="gf-bar"><i></i></div><div class="gf-bl"><b class="up"></b><b class="down"></b></div><p></p><div class="gf-rng"><span></span><u><i></i></u><span></span></div><p class="gf-rt"></p>`;
  const q = (z) => el.querySelector(z), h = q("h2"); h.textContent = lead[0]; h.className = lead[1]; q(".gf-bar i").style.width = p + "%"; q(".gf-bl .up").textContent = `Alış %${num(p, 0)}`; q(".gf-bl .down").textContent = `Satış %${num(100 - p, 0)}`; q("p").textContent = t;
  const [r1, r2] = el.querySelectorAll(".gf-rng span"); r1.textContent = price(lo); r2.textContent = price(hi); q(".gf-rng i").style.left = at + "%"; q(".gf-rt").textContent = C.mid === "crypto" ? "Son 24 saatin en düşüğü ve en yükseği" : "Son işlem gününün en düşüğü ve en yükseği";
}
function gBook() {
  const C = state.chart, el = $("#gf-book"); if (!C?.book || !el) return; const n = 6, A = C.book.asks.slice(0, n).map((r) => r.map(Number)), B = C.book.bids.slice(0, n).map((r) => r.map(Number)); if (!A.length || !B.length) return;
  const mx = Math.max(...A.map((r) => r[1]), ...B.map((r) => r[1])), sum = (l) => l.reduce((q, r) => q + r[0] * r[1], 0), row = (r, c) => `<div class="${c}"><i style="width:${((r[1] / mx) * 100).toFixed(1)}%"></i><b>${price(r[0])}</b><span>${num(r[1], r[1] >= 100 ? 1 : 4)}</span></div>`;
  el.hidden = false; el.innerHTML = `<h2>Emir defteri</h2><p>Şu an borsada bekleyen emirler. Çubuk uzadıkça emir büyür.</p><div class="gf-bk"><div><small>Almak isteyenler</small>${B.map((r) => row(r, "b")).join("")}</div><div><small>Satmak isteyenler</small>${A.map((r) => row(r, "a")).join("")}</div></div><p class="gf-rt">Bekleyen alış ${kisa(sum(B))} USDT, satış ${kisa(sum(A))} USDT</p>`;
}

/* ---------- dokunma: sürükle kaydır, iki parmakla yakınlaştır, dokun oku ---------- */
function gBind(c) {
  const C = state.chart, pt = new Map(); let sx = 0, so = 0, mv = 0, pz = 0, pv = 0;
  const pos = (e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, at = (mx) => { const g = C.geo; return Math.max(0, Math.min(g.N - 1, Math.round(mx / g.sp - 0.5 + g.N - C.off - g.vis))); }, aim = (e) => { if (!C.geo) return; const [mx, my] = pos(e); C.cur = at(mx); C.cy = my; gDraw(); };
  const gap = () => { const [p, q] = [...pt.values()]; return Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]) || 1; };
  c.onpointerdown = (e) => { pt.set(e.pointerId, pos(e)); c.setPointerCapture(e.pointerId); if (pt.size === 1) { sx = pos(e)[0]; so = C.off; mv = 0; } else if (pt.size === 2) { pz = gap(); pv = C.vis; mv = 99; } };
  c.onpointermove = (e) => { const [mx] = pos(e), g = C.geo; if (!g) return; if (!pt.has(e.pointerId)) { if (e.pointerType === "mouse") aim(e); return; } pt.set(e.pointerId, pos(e));
    if (pt.size === 2) { C.vis = Math.max(18, Math.min(g.N, Math.round((pv * pz) / gap()))); gDraw(); return; } mv = Math.max(mv, Math.abs(mx - sx)); if (mv < 6 || C.tool) return;
    if (C.pin && e.pointerType !== "mouse") aim(e); else { C.off = Math.max(0, so + (mx - sx) / g.sp); gDraw(); } };
  const end = (e) => { if (!pt.delete(e.pointerId) || e.type === "pointercancel" || mv >= 6 || !C.geo) return;
    if (C.tool) { const [mx, my] = pos(e), k = C.cd.candles[at(mx)], g = C.geo, yv = (v) => g.top + ((g.hi - v) / (g.hi - g.lo)) * g.ph; let p = g.hi - ((my - g.top) / g.ph) * (g.hi - g.lo); if (Math.abs(my - yv(k[2])) < 18) p = k[2]; else if (Math.abs(my - yv(k[3])) < 18) p = k[3];
      if (!C.pend) { C.pend = { t: k[0], p }; gHint("Şimdi hareketin bittiği yere dokun"); } else { fibSave([...fibLoad(), { ta: C.pend.t, a: C.pend.p, tb: k[0], b: p }].slice(-3)); C.pend = null; C.tool = 0; gHint(""); } gDraw(); return; }
    if (e.pointerType === "mouse") return; C.pin = !C.pin; if (C.pin) aim(e); else { C.cur = null; gDraw(); } };
  c.onpointerup = end; c.onpointercancel = end; c.onpointerleave = (e) => { if (e.pointerType === "mouse" && !pt.size) { C.cur = null; gDraw(); } };
  c.addEventListener("wheel", (e) => { if (!C.geo) return; if (e.ctrlKey || e.metaKey) { e.preventDefault(); gZoom(e.deltaY > 0 ? 1.12 : 0.89); } else if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) { e.preventDefault(); C.off = Math.max(0, C.off - e.deltaX / C.geo.sp); gDraw(); } }, { passive: false });
  new ResizeObserver(() => gDraw()).observe(c);
}
function gZoom(f) { const C = state.chart; C.vis = Math.max(18, Math.min(C.cd?.candles.length || 300, Math.round(C.vis * f))); gDraw(); }
function gHint(t) { const el = $("#gf-hint"); if (el) { el.hidden = !t; el.firstChild.textContent = t; } }
function gLayers() {
  const s = sheet(`<h2>Katmanlar</h2><p class="muted">Grafikte görmek istediklerini seç.</p><div class="gf-lay">${GL.map(([k, n, d]) => `<button type="button" role="switch" data-k="${k}" aria-checked="${glOn(k)}"><span><b>${n}</b><small>${d}</small></span><i></i></button>`).join("")}</div><div class="ap-act"><button type="button" class="btn" data-x id="gf-fd">Fibonacci çiz</button>${fibLoad().length ? `<button type="button" class="btn" data-x id="gf-fx">Çizimleri sil</button>` : `<button type="button" class="btn" data-x id="gf-rs">Sade görünüm</button>`}</div>`);
  s.el.querySelectorAll("[data-k]").forEach((b) => (b.onclick = () => { const v = b.getAttribute("aria-checked") !== "true"; store.set("gat_gl_" + b.dataset.k, v ? "1" : "0"); b.setAttribute("aria-checked", String(v)); gLegend(); gDraw(); }));
  const on = (q, f) => { const b = s.el.querySelector(q); if (b) b.onclick = f; };
  on("#gf-fd", () => { const C = state.chart; C.tool = 1; C.pend = null; C.pin = false; C.cur = null; gHint("Hareketin başladığı tepe ya da dibe dokun"); }); on("#gf-fx", () => { fibSave([]); gDraw(); });
  on("#gf-rs", () => { GL.forEach(([k, , , d]) => store.set("gat_gl_" + k, d ? "1" : "0")); gLegend(); gDraw(); });
}
function gLegend() { const el = $("#gf-leg"); if (el) el.innerHTML = [glOn("avg") && [GC.e20, "Ortalama 20"], glOn("avg") && [GC.e50, "Ortalama 50"], glOn("e200") && [GC.e200, "Ortalama 200"], glOn("bb") && ["#beb8a5", "Bollinger"]].filter(Boolean).map(([c, t]) => `<span><i style="background:${c}"></i>${t}</span>`).join(""); }

/* risk kapısının takıldığı kuralın düz Türkçesi; sayıları "Plan ve risk" bölümünde durur */
const GWHY = { directional: "Alış ve satış işaretleri birbirine yakın, net bir yön yok.", data_fresh: "Fiyat verisi güncel değil, yeni veri bekleniyor.", data_enough: "Bu varlığın geçmişi karar vermek için kısa.", market_open: "Piyasa kapalı. Açılınca yeniden bakılır.", audit: "Denetçi ajan bu işlemi durdurdu.", manipulation: "Fiyatta olağan dışı hareket var, uzak duruluyor.", liquidity: "Alıcı ve satıcı az, bu tutarda işlem açmak riskli.", confidence: "Ajanların güveni işlem açmak için düşük.", net_rr: "Beklenen kazanç, riske ve masrafa göre düşük kalıyor.", sizing: "Uygun işlem büyüklüğü hesaplanamadı.", kill_switch: "Acil durdurma açık, yeni işlem açılmıyor.", daily_loss: "Günlük zarar sınırına gelindi.", drawdown: "Toplam zarar sınırına gelindi.", max_positions: "Açık işlem sayısı sınırda.", exposure: "Bu piyasada zaten yeterince işlem var.", duplicate: "Bu varlıkta zaten açık işlemin var." };

/* ---------- sayfa ---------- */
async function pageDetail(mid, symbol) {
  const m = state.markets.find((x) => x.id === mid); if (!m) throw new Error("Bilinmeyen piyasa");
  gClose(state.chart); const ins = m.instruments?.find((i) => i.symbol === symbol), row = (APP.mk === mid && APP.rows?.find((r) => r.symbol === symbol)) || {}, key = esc(mid + ":" + symbol), bk = NAVG.find((g) => g[1][0][0] === state.from) || NAVG[1]; if (bk === NAVG[1]) APP.mk = mid;
  const C = (state.chart = { mid, symbol, tf: gTf()[0], cd: null, plan: null, mine: [], off: 0, vis: innerWidth < 700 ? 56 : 110, cur: null });
  setMain(`<div class="ap gf">
  <div class="gf-main"><div class="gf-hd"><header class="gf-top"><a class="gf-bk0" href="${bk[1][0][0]}" aria-label="${esc(bk[0])} sayfasına dön">${ik("caret-right")}</a><div><h1>${esc(symbol)}</h1><small>${esc(ins?.name || row.name || "")}, ${esc(m.name)}</small></div></header>
  <div class="gf-px"><b data-px="${key}">${row.price != null ? price(row.price) : "–"}</b><span class="chg ${row.change_pct > 0 ? "up" : row.change_pct < 0 ? "down" : "flat"}" data-ch="${key}">${row.change_pct != null ? pct(row.change_pct) : ""}</span></div><div id="gf-st" class="gf-st"></div></div>
  <div class="gf-box" id="gf-box"><div class="gf-tools"><div class="gf-tf" role="group" aria-label="Mum süresi">${GT.map(([k, n]) => `<button type="button" data-tf="${k}" aria-pressed="${k === C.tf}">${n}</button>`).join("")}</div><button type="button" class="gf-ib" id="gf-lay">Katmanlar</button><button type="button" class="gf-ib" id="gf-big" aria-pressed="false">Büyüt</button></div>
    <div class="gf-cv0"><div class="gf-ohlc" id="gf-ohlc"></div><div class="gf-cv"><canvas id="chart" role="img" aria-label="${esc(symbol)} mum grafiği"></canvas><div class="gf-note" id="gf-note"></div><div class="gf-hint" id="gf-hint" hidden><span></span><button type="button">Vazgeç</button></div><div class="gf-zm"><button type="button" id="gf-end" hidden>Son fiyata dön</button><button type="button" data-z="1.35" aria-label="Uzaklaştır">−</button><button type="button" data-z="0.74" aria-label="Yakınlaştır">+</button></div></div></div>
    <div class="gf-leg" id="gf-leg"></div></div></div>
  <div class="gf-side"><section class="gf-c" id="gf-dec">${loading}</section><div id="gf-mine"></div><section class="gf-c" id="gf-pow"></section><section class="gf-c" id="gf-book" hidden></section></div>
  <div class="gf-more" id="gf-more"></div></div>`);
  const c = $("#chart"), box = $("#gf-box"); gBind(c); gLegend();
  box.querySelectorAll("[data-tf]").forEach((b) => (b.onclick = () => { if (C.tf === b.dataset.tf) return; C.tf = b.dataset.tf; store.set("gat_tf", C.tf); C.off = 0; C.cur = null; C.pin = false; C.tk = null; C.at = 0; C.err = ""; C.wb = 0; gClose(C); box.querySelectorAll("[data-tf]").forEach((q) => q.setAttribute("aria-pressed", String(q === b))); gDraw(); chartRefresh(); }));
  box.querySelectorAll("[data-z]").forEach((b) => (b.onclick = () => gZoom(+b.dataset.z))); $("#gf-end").onclick = () => { C.off = 0; gDraw(); }; $("#gf-lay").onclick = gLayers; $("#gf-hint button").onclick = () => { C.tool = 0; C.pend = null; gHint(""); gDraw(); };
  $("#gf-big").onclick = (e) => { const v = box.classList.toggle("big"); e.currentTarget.textContent = v ? "Küçült" : "Büyüt"; e.currentTarget.setAttribute("aria-pressed", String(v)); document.documentElement.classList.toggle("gf-lock", v); };
  // saniyede bir: geri sayım, canlılık yazısı; sayfadan çıkınca hat kapanır
  let n = 0; const iv = setInterval(() => { if (!c.isConnected) { clearInterval(iv); gClose(C); document.documentElement.classList.remove("gf-lock"); if (state.chart === C) state.chart = null; return; } if (document.hidden) return; gState(C); gDraw(); if (++n % (gDirect(C) ? 60 : 15) === 0) chartRefresh(); if (n % 30 === 0) gMine(C); }, 1000);
  gState(C); gMine(C); await chartRefresh(); if (state.chart !== C) return;
  const L = C.cd?.candles?.at(-1); if (L && $(".gf-px b")?.textContent === "–") $(".gf-px b").textContent = price(L[4]);
  await gReport(C);
}
function gState(C) {
  const el = $("#gf-st"); if (!el || !C.cd) return; const d = gDirect(C), tk = state.lastTick && Date.now() / 1000 - state.lastTick < 30, op = state.markets.find((x) => x.id === C.mid)?.status?.open;
  const [k, t] = C.cd.simulated ? ["", "Simülasyon: fiyatlar gerçek değil"] : d ? ["on", "Canlı, doğrudan borsadan"] : C.mid === "crypto" ? (tk || hatDirect() ? ["on", "Canlı, birkaç saniyede bir"] : ["", "Bağlanıyor, son kapanan mum gösteriliyor"]) : op ? ["on", "Piyasa açık, veri gecikmeli olabilir"] : ["", "Piyasa kapalı, son işlem günü gösteriliyor"], h = `<span class="ap-live ${k}"><i></i>${t}</span>`; if (C.sh !== h) { C.sh = h; el.innerHTML = h; }
}
async function gMine(C) {
  try { const d = await api("/trades?market=" + encodeURIComponent(C.mid)); if (state.chart !== C) return; APP.tr = { ...d, rows: d.rows }; C.mine = d.rows.filter((r) => r.symbol === C.symbol); const op = C.mine.filter((r) => r.status === "open"), el = $("#gf-mine"); if (el && !$("#ap-sheet")) { el.innerHTML = op.map(tradeCard).join(""); bindTrades("#gf-mine"); } gDraw(); } catch { /* bir sonraki turda */ }
}
async function gReport(C) {
  let rep; try { rep = await api(`/analysis?market=${encodeURIComponent(C.mid)}&symbol=${encodeURIComponent(C.symbol)}`); if (!rep.ok) throw new Error(rep.error); } catch (e) { if (state.chart === C) fail("#gf-dec", e, () => gReport(C)); return; }
  if (state.chart !== C || !$("#gf-dec")) return; const ex = rep.action === "EXIT", p = ex ? null : rep.plan, d = rep.data, conf = Math.round(rep.confidence * 100), act = ["BUY", "SELL", "EXIT"].includes(rep.action);
  C.plan = p; gDraw(); const px = $(".gf-px b"), ch = $(".gf-px .chg"); if (px.textContent === "–") px.textContent = price(rep.price); if (!ch.textContent) { ch.textContent = pct(rep.change_pct); ch.className = "chg " + (cls(rep.change_pct) || "flat"); }
  const bad = rep.gate.checks.filter((q) => q.blocking && !q.ok), why = ex ? "Yön açık işleminin tersine döndü. Kapatıp kapatmamak senin kararın." : bad.length ? GWHY[bad[0].id] || bad[0].label : rep.reasons[0] || "", h = rep.action === "BUY" ? ["Al", "up"] : rep.action === "SELL" ? ["Sat", "down"] : rep.action === "EXIT" ? ["Pozisyonu kapat", "down"] : ["Şimdilik işlem yok", ""];
  $("#gf-dec").innerHTML = `<h2 class="${h[1]}">${h[0]}</h2><p>${esc(why)}</p>${!d.fresh ? `<p class="warn">Veri eski: ${esc(d.freshness_note)}</p>` : ""}<dl class="gf-dl"><div><dt>Eğilim</dt><dd>${esc(rep.bias_label)}</dd></div><div><dt>Güven</dt><dd>%${conf}</dd></div><div><dt>Piyasa hali</dt><dd>${esc(rep.regime.label)}</dd></div>${p ? `<div><dt>Giriş</dt><dd>${price(p.entry)}</dd></div><div><dt>Stop</dt><dd class="down">${price(p.stop)}</dd></div><div><dt>Hedef</dt><dd class="up">${price(p.target)}</dd></div>` : ""}</dl>${act ? `<button class="btn primary wide" id="approve-btn">${rep.action === "EXIT" ? "Sanal pozisyonu kapat" : "Sanal işlemi aç"}</button>` : ""}`;
  const ab = $("#approve-btn"); if (ab) ab.onclick = () => confirmApprove(rep);
  $("#gf-more").innerHTML = reportSections(rep, C.cd?.fib, C.mid).map(([ic, t, s, html], i) => `<details class="gf-acc" data-i="${i}"><summary>${ik(ic)}<span><b>${t}</b><small>${esc(s)}</small></span>${ik("caret-right")}</summary><div>${html}</div></details>`).join("");
  const of = $("#of-card")?.closest("details"); if (of) of.ontoggle = () => { if (of.open && !of.dataset.ok) { of.dataset.ok = 1; loadOrderflow(C.symbol); } };
}
