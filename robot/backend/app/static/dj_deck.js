/* v0.11 · DJ Standı: iki deste (canlı çalma), EQ, crossfader, otomatik geçiş, keşif listesi, klip sepeti, MP4 çıktısı.
   Parçalar dj.js'deki djGraph/djScheduleBar ile canlı zamanlanır (bekleme yok). Klip dışa aktarımı yalnızca
   kesilen bölümü çevrimdışı render eder. */
const DK = {
  ctx: null, master: null, xf: null, gA: null, gB: null, xfv: 0.5, mounted: false, auto: false,
  nextBusy: false, nextT: null, decks: {}, disc: [], basket: [], timer: null,
};
const DK_MAX_BASKET = 90;
const DK_FADE = 0.03;

function dkKey(T) { return `${T.title}|${T.seed}|${T.bpm}`; }
function dkBarSec(T) { return (4 * 60) / T.bpm; }
function dkDur(d) { const T = d.T && djCut(d.T); return T ? T.total_bars * dkBarSec(T) : 0; }
function dkSections(T) {
  const out = []; let acc = 0; const bd = dkBarSec(T);
  for (const s of T.sections || []) { out.push({ name: s.name, kind: s.kind, bar: acc, t: acc * bd, bars: s.bars }); acc += s.bars; }
  return out;
}
function dkFmt(sec) { sec = Math.max(0, sec || 0); return `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`; }

/* ---------- ses grafı ---------- */
function dkCtx() {
  if (DK.ctx && DK.ctx.state !== "closed") { if (DK.ctx.state === "suspended") DK.ctx.resume().catch(() => {}); return DK.ctx; }
  const AC = window.AudioContext || window.webkitAudioContext; if (!AC) { toast("Bu tarayıcı Web Audio desteklemiyor", "bad"); return null; }
  DK.ctx = new AC();
  DK.master = DK.ctx.createGain(); DK.master.gain.value = 0.9; DK.master.connect(DK.ctx.destination);
  DK.xf = DK.ctx.createGain(); DK.xf.connect(DK.master);
  DK.gA = DK.ctx.createGain(); DK.gB = DK.ctx.createGain(); DK.gA.connect(DK.xf); DK.gB.connect(DK.xf);
  dkSetXf(DK.xfv);
  return DK.ctx;
}
function dkDeckNode(id) {
  const ctx = DK.ctx, d = DK.decks[id];
  const lo = ctx.createBiquadFilter(); lo.type = "lowshelf"; lo.frequency.value = 200;
  const mi = ctx.createBiquadFilter(); mi.type = "peaking"; mi.frequency.value = 1000; mi.Q.value = 0.8;
  const hi = ctx.createBiquadFilter(); hi.type = "highshelf"; hi.frequency.value = 4000;
  const vol = ctx.createGain();
  lo.connect(mi); mi.connect(hi); hi.connect(vol); vol.connect(id === "A" ? DK.gA : DK.gB);
  d.eq = { lo, mi, hi }; d.vol_node = vol; d.lo = lo; dkApplyEq(id);
  return lo;
}
function dkApplyEq(id) {
  const d = DK.decks[id]; if (!d.eq) return;
  d.eq.lo.gain.value = d.eqv[0]; d.eq.mi.gain.value = d.eqv[1]; d.eq.hi.gain.value = d.eqv[2];
  d.vol_node.gain.value = d.vol;
}
function dkSetXf(x) {
  DK.xfv = Math.max(0, Math.min(1, x));
  if (DK.gA) { DK.gA.gain.value = Math.cos(DK.xfv * Math.PI / 2); DK.gB.gain.value = Math.sin(DK.xfv * Math.PI / 2); }
}

/* ---------- canlı çalma (zamanlayıcı) ---------- */
function dkPos(id) {
  const d = DK.decks[id]; if (!d.T) return 0;
  if (!d.playing) return d.pos;
  return Math.max(0, Math.min(dkDur(d), DK.ctx.currentTime - d.t0));
}
function dkPlay(id, offset) {
  const d = DK.decks[id]; if (!d.T) return toast("Önce bu desteye bir parça yükle", "bad");
  const ctx = dkCtx(); if (!ctx) return;
  if (!d.lo) dkDeckNode(id);
  dkStopSrc(id, true);
  const T = djCut(d.T), bd = dkBarSec(T), dur = dkDur(d); d.cutT = T;
  const off = Math.max(0, Math.min(offset != null ? offset : d.pos, dur - 0.1));
  const G = djGraph(ctx, T, false, d.lo);
  const now = ctx.currentTime, m = G.master.gain.value;
  G.master.gain.setValueAtTime(0, now); G.master.gain.linearRampToValueAtTime(m, now + DK_FADE);
  d.G = G; d.t0 = now + 0.15 - off; d.nextBar = Math.floor(off / bd); d.pos = off; d.playing = true;
  dkSched(id);
  d.timer = setInterval(() => dkSched(id), 200);
  dkUiButtons(); dkEnsureTimer();
}
function dkSched(id) {
  const d = DK.decks[id]; if (!d.playing || !d.G) return;
  const T = d.cutT || d.T, bd = dkBarSec(T), ctx = DK.ctx;
  while (d.nextBar < T.total_bars && d.t0 + d.nextBar * bd < ctx.currentTime + 1.2) {
    djScheduleBar(ctx, d.G, T, d.nextBar, d.t0 + d.nextBar * bd); d.nextBar++;
  }
  if (d.nextBar >= T.total_bars && ctx.currentTime > d.t0 + T.total_bars * bd + 1.2) { dkStopSrc(id, true); d.pos = 0; dkDeckDraw(id); dkUiButtons(); }
}
function dkStopSrc(id, quick) {
  const d = DK.decks[id]; if (!d.playing && !d.G) return;
  d.pos = dkPos(id);
  clearInterval(d.timer); d.timer = null;
  const G = d.G, ctx = DK.ctx; d.G = null; d.playing = false;
  if (G && ctx) {
    const now = ctx.currentTime;
    if (!quick) { G.master.gain.cancelScheduledValues(now); G.master.gain.setValueAtTime(G.master.gain.value, now); G.master.gain.linearRampToValueAtTime(0, now + DK_FADE); }
    setTimeout(() => { try { G.master.disconnect(); if (G.comp) G.comp.disconnect(); } catch {} }, quick ? 0 : DK_FADE * 1000 + 40);
  }
}
function dkToggle(id) { const d = DK.decks[id]; if (d.playing) dkStopSrc(id, false); else dkPlay(id, d.pos); dkUiButtons(); }
function dkStopAll() { dkStopSrc("A", false); dkStopSrc("B", false); DK.auto = false; dkUiButtons(); }
function dkJump(id, sec) {
  const d = DK.decks[id]; if (!d.T) return;
  d.pos = Math.max(0, Math.min(dkDur(d) - 0.1, sec));
  if (d.playing) dkPlay(id, d.pos); else dkDeckDraw(id);
}
function dkSectionJump(id, idx) { const d = DK.decks[id]; if (!d.T) return; const s = dkSections(d.T)[idx]; if (s) dkJump(id, s.t); }

/* ---------- yükleme ---------- */
function dkLoadDeck(id, item) {
  const d = DK.decks[id];
  if (d.playing) dkStopSrc(id, false);
  d.T = item.T; d.title = item.T.title; d.status = "hazır"; d.pos = 0;
  dkDeckDraw(id); dkDiscDraw();
}

/* ---------- otomatik geçiş ---------- */
function dkEnsureTimer() { if (!DK.timer) DK.timer = setInterval(dkTick, 250); }
function dkTick() {
  const cur = DK.decks.A.playing ? "A" : DK.decks.B.playing ? "B" : null;
  if (!cur) { clearInterval(DK.timer); DK.timer = null; return; }
  dkDeckDraw("A"); dkDeckDraw("B");
  if (!DK.auto) return;
  const d = DK.decks[cur], rem = dkDur(d) - dkPos(cur);
  if (rem < 14 && !DK.nextBusy && !DK.nextT) dkPrepareNext(d.T);
  if (rem < 8 && DK.nextT) dkCrossTo(cur);
}
async function dkPrepareNext(T) {
  DK.nextBusy = true; dkAutoDraw("Sıradaki parça hazırlanıyor…");
  try {
    const d = await api("/agents/dj/make", { method: "POST", body: { genre: T.genre, mood: T.mood, seed: (T.seed || 0) + 1, bpm: T.bpm } });
    DK.nextT = d.track; DK.nextBusy = false;
    dkAutoDraw(`Sıradaki: ${d.track.title} · ${d.track.bpm} BPM · ${d.track.camelot}`);
    dkDiscAdd(d.track, { genre: T.genre, mood: T.mood, seed: (T.seed || 0) + 1 });
  } catch (e) { DK.nextBusy = false; DK.auto = false; dkAutoDraw("Otomatik durdu: " + e.message); dkUiButtons(); }
}
function dkCrossTo(from) {
  const to = from === "A" ? "B" : "A"; const item = DK.nextT; DK.nextT = null;
  const target = DK.decks[to];
  target.T = item.track || item.T || item; target.title = target.T.title; target.status = "hazır"; target.pos = 0;
  dkPlay(to, 0);
  const secs = 8, steps = 80; let i = 0; const start = DK.xfv, end = to === "B" ? 1 : 0;
  const iv = setInterval(() => {
    i++; dkSetXf(start + (end - start) * (i / steps));
    const xf = document.getElementById("dk-xf"); if (xf) xf.value = Math.round(DK.xfv * 100);
    if (i >= steps) clearInterval(iv);
  }, secs * 1000 / steps);
  setTimeout(() => { dkStopSrc(from, false); dkDeckDraw(from); dkUiButtons(); }, secs * 1000 + 60);
  dkAutoDraw("Geçiş yapıldı · çalan: " + target.T.title);
  dkUiButtons();
}
function dkAutoDraw(msg) { const el = document.getElementById("dk-auto-info"); if (el) el.textContent = msg; }

/* ---------- keşif listesi ---------- */
function dkDiscAdd(T, params) {
  if (DK.disc.some((x) => x.T.title === T.title && x.T.seed === T.seed && x.T.bpm === T.bpm)) return;
  DK.disc.unshift({ T, params, liked: false }); if (DK.disc.length > 40) DK.disc.length = 40; dkDiscDraw();
}
function djDeckOnNew(T, params) { if (!DK.mounted || !T) return; dkDiscAdd(T, params || {}); }
function dkDiscDraw() {
  const host = document.getElementById("dk-disc"); if (!host) return;
  if (!DK.disc.length) { host.innerHTML = `<div class="muted small">Henüz parça yok. “80 ajan üretsin” ile üretilen parçalar burada birikir.</div>`; return; }
  host.innerHTML = DK.disc.map((x, i) => `<div class="dk-row" data-i="${i}">
      <div class="dk-rt"><b>${esc(x.T.title)}</b><div class="small dim">${esc(x.T.genre_name || x.T.genre || "")} · ${x.T.bpm} BPM · ${esc(x.T.camelot || "")} · ${dkFmt(x.T.duration)}</div></div>
      <button class="btn small" data-act="A" data-i="${i}">▶ A</button><button class="btn small" data-act="B" data-i="${i}">▶ B</button>
      <button class="btn small ${x.liked ? "primary" : ""}" data-act="like" data-i="${i}" title="Beğen">${x.liked ? "★" : "☆"}</button>
      <button class="btn small" data-act="clip" data-i="${i}" title="Seçili uzunlukta kesit sepete">✂ Kesit</button></div>`).join("");
}

/* ---------- klip sepeti ---------- */
function dkBasketTotal() { return DK.basket.reduce((s, x) => s + x.len, 0); }
function dkBasketDraw() {
  const host = document.getElementById("dk-basket"); if (!host) return;
  document.getElementById("dk-btot").textContent = `${dkFmt(dkBasketTotal())} / ${dkFmt(DK_MAX_BASKET)}`;
  host.innerHTML = DK.basket.length ? DK.basket.map((x, i) => `<div class="dk-row"><span class="dk-n">${i + 1}</span><div class="dk-rt"><b>${esc(x.title)}</b><div class="small dim">${dkFmt(x.from)} → ${dkFmt(x.from + x.len)} · ${x.len.toFixed(1)} sn</div></div>
      <button class="btn small" data-act="up" data-i="${i}" title="Yukarı">↑</button><button class="btn small" data-act="down" data-i="${i}" title="Aşağı">↓</button><button class="btn small" data-act="rm" data-i="${i}" title="Çıkar">✕</button></div>`).join("")
    : `<div class="muted small">Sepet boş. Keşif listesinde ✂ Kesit ile parça parça ekle.</div>`;
}
function dkAddClip(item, lenBars) {
  const T = item.T, bd = dkBarSec(T), len = lenBars * bd;
  const playing = ["A", "B"].find((id) => DK.decks[id].playing && DK.decks[id].T === T);
  let from;
  if (playing) from = dkPos(playing);
  else { const dr = dkSections(T).find((s) => s.kind === "drop") || { t: 0 }; from = Math.max(0, dr.t - 2 * bd); }
  from = Math.max(0, Math.min(from, T.total_bars * bd - len));
  if (dkBasketTotal() + len > DK_MAX_BASKET + 0.01) return toast("Sepet 90 sn sınırında; önce bir kesit çıkar", "bad");
  DK.basket.push({ title: T.title, T, from: +from.toFixed(2), len: +len.toFixed(2) }); dkBasketDraw();
}

/* ---------- klip render (yalnızca kesit) + MP4 ---------- */
async function dkRenderSeg(T, from, len) {
  const OC = window.OfflineAudioContext || window.webkitOfflineAudioContext; if (!OC) throw new Error("Çevrimdışı ses desteklenmiyor");
  const sr = 44100, bd = dkBarSec(T), pre = 0.05;
  const b0 = Math.floor(from / bd), b1 = Math.min(T.total_bars, Math.ceil((from + len) / bd) + 1);
  const off = pre + (from - b0 * bd), dur = pre + (b1 - b0) * bd + 0.5;
  const oc = new OC(2, Math.ceil(sr * dur), sr), G = djGraph(oc, T, false);
  for (let b = b0; b < b1; b++) djScheduleBar(oc, G, T, b, pre + (b - b0) * bd);
  return { buf: await oc.startRendering(), off };
}
function dkEncodeWav(f32, sr) {
  const n = f32.length, dv = new DataView(new ArrayBuffer(44 + n * 2)), W = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
  W(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); W(8, "WAVE"); W(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); W(36, "data"); dv.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) dv.setInt16(44 + i * 2, Math.max(-1, Math.min(1, f32[i])) * 32767, true);
  return new Uint8Array(dv.buffer);
}
function dkB64(u8) { let s = ""; const C = 0x8000; for (let i = 0; i < u8.length; i += C) s += String.fromCharCode.apply(null, u8.subarray(i, i + C)); return btoa(s); }
async function dkRenderClip() {
  if (!DK.basket.length) return toast("Sepet boş", "bad");
  const sr = 22050, total = dkBasketTotal() + 0.5;
  const OC = window.OfflineAudioContext || window.webkitOfflineAudioContext; if (!OC) return toast("Çevrimdışı ses desteklenmiyor", "bad");
  const btn = document.getElementById("dk-clip"); btn.disabled = true; btn.textContent = "Klip hazırlanıyor…";
  try {
    const oc = new OC(1, Math.ceil(sr * total), sr); let cur = 0;
    for (const x of DK.basket) {
      btn.textContent = `Kesit render ediliyor: ${x.title}`;
      const seg = await dkRenderSeg(x.T, x.from, x.len);
      const src = oc.createBufferSource(); src.buffer = seg.buf; const g = oc.createGain();
      src.connect(g); g.connect(oc.destination);
      g.gain.setValueAtTime(0, cur); g.gain.linearRampToValueAtTime(1, cur + DK_FADE);
      g.gain.setValueAtTime(1, cur + x.len - DK_FADE); g.gain.linearRampToValueAtTime(0, cur + x.len);
      src.start(cur, seg.off, x.len); cur += x.len;
    }
    btn.textContent = "Ses birleştiriliyor…";
    const out = await oc.startRendering(); const wav = dkEncodeWav(out.getChannelData(0), sr);
    btn.textContent = "Video hazırlanıyor (sunucu)…";
    const fmt = document.getElementById("dk-fmt").value; const color = "#38bdf8";
    const title = (DK.basket.length === 1 ? DK.basket[0].title : "DJ Mix") + " · " + dkFmt(total);
    const r = await api("/agents/dj/clip", { method: "POST", body: { wav_b64: dkB64(wav), title, color, format: fmt } });
    const bytes = Uint8Array.from(atob(r.mp4_b64), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "video/mp4" }));
    document.getElementById("dk-pv").innerHTML = `<video controls playsinline src="${url}" style="max-width:${fmt === "short" ? 260 : 520}px;border-radius:10px"></video>
      <div class="dp-bt"><a class="btn primary" href="${url}" download="dj-klip-${fmt}.mp4">⬇ MP4 indir (${fmt === "short" ? "TikTok / Shorts 9:16" : "YouTube 16:9"})</a></div>
      <div class="small dim">${r.seconds} sn · ${(r.bytes / 1048576).toFixed(1)} MB. Parçalar bu uygulamada sentezlenmiştir; yüklemeden önce telif ve yapay zekâ beyanını kendiniz kontrol edin.</div>`;
    toast("Klip hazır", "good");
  } catch (e) { toast(e.message, "bad"); }
  finally { btn.disabled = false; btn.textContent = "🎬 Klibi birleştir (MP4)"; }
}

/* ---------- arayüz ---------- */
function dkDeckDraw(id) {
  const d = DK.decks[id], el = document.getElementById("dk-" + id); if (!el) return;
  const dur = dkDur(d), pos = dkPos(id);
  el.querySelector(".dk-t").textContent = d.title || "— parça yok —";
  el.querySelector(".dk-st").textContent = d.playing ? "çalıyor" : (d.T ? "hazır" : "boş");
  el.querySelector(".dk-time").textContent = `${dkFmt(pos)} / ${dkFmt(dur)}`;
  el.querySelector(".dk-bar").style.width = dur ? (pos / dur * 100).toFixed(2) + "%" : "0%";
  el.querySelector(".dk-pp").textContent = d.playing ? "⏸ Duraklat" : "▶ Çal";
  if (d._secT !== d.T) { d._secT = d.T; el.querySelector(".dk-secs").innerHTML = d.T ? dkSections(d.T).map((s, i) => `<button class="dk-chip" data-sec="${i}" style="--c:${DJ_KCOL[s.kind] || "#64748b"}" title="${esc(s.name)} · ${dkFmt(s.t)}">${i + 1} ${esc(s.name)}</button>`).join("") : ""; }
}
function dkUiButtons() {
  const b = document.getElementById("dk-auto"); if (b) { b.classList.toggle("primary", DK.auto); b.textContent = DK.auto ? "🔁 Otomatik: AÇIK" : "🔁 Otomatik: kapalı"; }
  ["A", "B"].forEach((id) => dkDeckDraw(id));
  const stop = document.getElementById("dk-stopall"); if (stop) stop.disabled = !(DK.decks.A.playing || DK.decks.B.playing);
}
function dkMountCard(id, title) {
  return `<div class="dk-deck" id="dk-${id}">
    <div class="dk-head"><b>${title}</b> <span class="small dim dk-st">boş</span></div>
    <div class="dk-t small">— parça yok —</div>
    <div class="dk-prog"><div class="dk-bar"></div></div><div class="small dim dk-time">0:00 / 0:00</div>
    <div class="dp-bt"><button class="btn primary dk-pp" data-deck="${id}" data-do="pp">▶ Çal</button><button class="btn" data-deck="${id}" data-do="cue">⏮ Başa</button><button class="btn" data-deck="${id}" data-do="stop">⏹ Durdur</button></div>
    <div class="dk-secs"></div>
    <div class="dk-eq">
      <label>Bas<input type="range" min="-12" max="12" value="0" data-eq="${id}" data-band="0"></label>
      <label>Orta<input type="range" min="-12" max="12" value="0" data-eq="${id}" data-band="1"></label>
      <label>Tiz<input type="range" min="-12" max="12" value="0" data-eq="${id}" data-band="2"></label>
      <label>Ses<input type="range" min="0" max="1" step="0.01" value="1" data-vol="${id}"></label>
    </div></div>`;
}
function djDeckMount() {
  const main = document.getElementById("main"); if (!main || !main.querySelector("#dj-setgo")) return;
  if (document.getElementById("dk-root")) return;
  const mk = () => ({ T: null, title: "", playing: false, pos: 0, t0: 0, nextBar: 0, G: null, timer: null, vol: 1, eqv: [0, 0, 0], status: "", eq: null, lo: null });
  DK.decks = { A: mk(), B: mk() }; const mx = document.getElementById("dj-len"); void mx; DK.xfv = 0.5; DK.mounted = true; DK.auto = false;
  const root = document.createElement("div"); root.id = "dk-root"; root.className = "card dk-root";
  root.innerHTML = `<div class="sec" style="margin-top:0">🎛 DJ Standı <span class="small dim">· iki deste, EQ, crossfader, otomatik geçiş</span></div>
    <div class="small dim" style="margin-bottom:8px">Kısayollar: <b>Boşluk</b> A çal/durdur · <b>Enter</b> B çal/durdur · <b>← →</b> crossfader · <b>1–8</b> bölüm atla (A) · <b>S</b> hepsini durdur · <b>O</b> otomatik aç/kapat</div>
    <div class="dk-grid">${dkMountCard("A", "Deste A")}${dkMountCard("B", "Deste B")}</div>
    <div class="dk-xf"><span class="small dim">A</span><input id="dk-xf" type="range" min="0" max="100" value="50"><span class="small dim">B</span></div>
    <div class="dp-bt"><label class="small dim">Çalma uzunluğu <select id="dk-maxbars"><option value="16">16 bar</option><option value="32">32 bar</option><option value="64">64 bar</option><option value="0">Tam parça</option></select></label><button class="btn" id="dk-auto">🔁 Otomatik: kapalı</button><button class="btn" id="dk-stopall" disabled>⏹ Hepsini durdur</button></div>
    <div class="dk-auto-box"><div class="small dim">Otomatik mod sıradaki parçayı önceden hazırlar; bitimden 8 sn önce crossfade ile geçer.</div><div id="dk-auto-info" class="small">Kapalı.</div></div>
    <div class="sec">Keşif listesi <span class="small dim">· ajanların ürettiği parçalar; kesit alıp klibe ekle</span></div>
    <div id="dk-disc" class="dk-list"></div>
    <div class="sec">Klip sepeti <span class="small dim" id="dk-btot"></span></div>
    <div class="dp-bt"><select id="dk-len" class="small"><option value="4">4 bar</option><option value="8" selected>8 bar</option><option value="16">16 bar</option></select>
      <select id="dk-fmt"><option value="short">Short / TikTok 9:16</option><option value="youtube">YouTube 16:9</option></select></div>
    <div id="dk-basket" class="dk-list"></div>
    <div class="dp-bt"><button class="btn primary" id="dk-clip">🎬 Klibi birleştir (MP4)</button><button class="btn" id="dk-clear">Sepeti temizle</button></div>
    <div id="dk-pv"></div>`;
  const anchor = document.getElementById("dj-plan") ? document.getElementById("dj-plan").parentElement : main.lastElementChild;
  anchor.insertAdjacentElement("afterend", root);
  dkBindUi(root);
  root.querySelector("#dk-maxbars").value = String(DJ.maxBars || 0);
  dkDiscDraw(); dkBasketDraw(); dkUiButtons();
  if (DJ.t) dkDiscAdd(DJ.t, {});
}
function dkBindUi(root) {
  root.addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.deck) {
      const id = b.dataset.deck, act = b.dataset.do;
      if (act === "pp") { if (!DK.decks[id].T) return toast("Önce keşif listesinden bu desteye yükle", "bad"); dkToggle(id); }
      if (act === "cue") dkJump(id, 0);
      if (act === "stop") { dkStopSrc(id, false); dkUiButtons(); }
      return;
    }
    if (b.dataset.sec !== undefined) { const id = b.closest(".dk-deck").id.slice(3); dkSectionJump(id, +b.dataset.sec); return; }
    if (b.id === "dk-auto") { DK.auto = !DK.auto; dkAutoDraw(DK.auto ? "Açık." : "Kapalı."); if (DK.auto && (DK.decks.A.playing || DK.decks.B.playing)) dkEnsureTimer(); dkUiButtons(); return; }
    if (b.id === "dk-stopall") return dkStopAll();
    if (b.id === "dk-clip") return dkRenderClip();
    if (b.id === "dk-clear") { DK.basket = []; dkBasketDraw(); return; }
    const i = +b.dataset.i, act = b.dataset.act; if (act === undefined) return;
    if (act === "A" || act === "B") { if (DK.disc[i]) dkLoadDeck(act, DK.disc[i]); }
    else if (act === "like") { if (DK.disc[i]) { DK.disc[i].liked = !DK.disc[i].liked; dkDiscDraw(); } }
    else if (act === "clip") { const len = +document.getElementById("dk-len").value; if (DK.disc[i]) dkAddClip(DK.disc[i], len); }
    else if (act === "rm") { DK.basket.splice(i, 1); dkBasketDraw(); }
    else if (act === "up" && i > 0) { [DK.basket[i - 1], DK.basket[i]] = [DK.basket[i], DK.basket[i - 1]]; dkBasketDraw(); }
    else if (act === "down" && i < DK.basket.length - 1) { [DK.basket[i + 1], DK.basket[i]] = [DK.basket[i], DK.basket[i + 1]]; dkBasketDraw(); }
  });
  root.addEventListener("change", (ev) => { if (ev.target.id === "dk-maxbars") { DJ.maxBars = +ev.target.value || 0; const m = document.getElementById("dj-len"); if (m) m.value = String(DJ.maxBars); } });
  root.addEventListener("input", (ev) => {
    const t = ev.target;
    if (t.id === "dk-xf") { dkCtx(); dkSetXf(+t.value / 100); return; }
    if (t.dataset.eq) { const id = t.dataset.eq, d = DK.decks[id]; d.eqv[+t.dataset.band] = +t.value; if (dkCtx() && !d.eq) dkDeckNode(id); dkApplyEq(id); return; }
    if (t.dataset.vol) { const id = t.dataset.vol, d = DK.decks[id]; d.vol = +t.value; if (dkCtx() && !d.eq) dkDeckNode(id); dkApplyEq(id); }
  });
}
function dkIsTyping(e) { const t = e.target; return t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable); }
document.addEventListener("keydown", (e) => {
  if (!DK.mounted || dkIsTyping(e) || e.ctrlKey || e.metaKey || e.altKey) return;
  if (!document.getElementById("dk-root")) return;
  const k = e.key;
  if (k === " ") { e.preventDefault(); if (DK.decks.A.T) dkToggle("A"); }
  else if (k === "Enter") { e.preventDefault(); if (DK.decks.B.T) dkToggle("B"); }
  else if (k === "ArrowLeft" || k === "ArrowRight") {
    e.preventDefault(); dkCtx(); dkSetXf(DK.xfv + (k === "ArrowRight" ? 0.05 : -0.05));
    const xf = document.getElementById("dk-xf"); if (xf) xf.value = Math.round(DK.xfv * 100);
  }
  else if (/^[1-8]$/.test(k)) dkSectionJump("A", +k - 1);
  else if (k === "s" || k === "S") dkStopAll();
  else if (k === "o" || k === "O") document.getElementById("dk-auto").click();
});
window.addEventListener("hashchange", () => {
  if (location.hash !== "#/dj" && DK.mounted) { dkStopAll(); DK.mounted = false; }
});
