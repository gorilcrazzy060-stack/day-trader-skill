/* DJ Stüdyosu: 80 uzman ajan DJ için ÖZGÜN müzik üretir. API anahtarı gerekmez.
   Parçayı sunucudaki kural tabanlı besteci (services/dj_studio.py) kurar; ses burada, tarayıcıda Web Audio ile SENTEZLENİR.
   Hazır örnek (sample) ya da başka sanatçının eseri yoktur. WAV ve MIDI olarak indirilebilir. */
const DJ = { maxBars: 32, cut: null, roster: null, genre: "house", mood: "enerjik", t: null, credits: [], ctx: null, G: null, playing: false, t0: 0, nextBar: 0, timer: null, raf: 0, rev: 0, auto: false, plan: null, planI: -1, route: "#/dj", busy: false };
const DJ_LCOL = ["#f59e0b", "#ef4444", "#22c55e", "#3b82f6", "#a855f7", "#06b6d4", "#ec4899", "#eab308"];
const DJ_KCOL = { intro: "#64748b", build: "#f59e0b", drop: "#ef4444", break: "#3b82f6", outro: "#64748b", verse: "#22c55e" };
const DJ_ROWS = [["kick", "Kick"], ["clap", "Clap"], ["snare", "Snare"], ["chat", "Hat"], ["ohat", "Açık"], ["perc", "Perk."], ["shaker", "Shk"], ["bass", "Bas"], ["stab", "Stab"], ["arp", "Arp"]];
const DJ_DRUMS = ["kick", "snare", "clap", "chat", "ohat", "perc", "shaker", "ride"];

/* ================= ses motoru ================= */
const djHz = (m) => 440 * Math.pow(2, (m - 69) / 12);
function djNoiseBuf(ctx) { const n = ctx.sampleRate * 2, b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0); for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1; return b; }
function djImpulse(ctx, sec) { const n = Math.floor(ctx.sampleRate * sec), b = ctx.createBuffer(2, n, ctx.sampleRate); for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 2.6); } return b; }
function djCurve(drive) { const k = 1 + drive * 8, n = 1024, c = new Float32Array(n), th = Math.tanh(k); for (let i = 0; i < n; i++) { const x = (i / (n - 1)) * 2 - 1; c[i] = Math.tanh(k * x) / th; } return c; }

function djGraph(ctx, T, live, dest) {
  const G = { T };
  const master = ctx.createGain(); master.gain.value = 0.85;
  const sat = ctx.createWaveShaper(); sat.curve = djCurve(T.mix.drive);
  const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -12; comp.knee.value = 10; comp.ratio.value = 3.5; comp.attack.value = 0.01; comp.release.value = 0.18;
  master.connect(sat); sat.connect(comp);
  if (live) { G.ana = ctx.createAnalyser(); G.ana.fftSize = 128; G.ana.smoothingTimeConstant = 0.7; comp.connect(G.ana); G.ana.connect(dest || ctx.destination); } else comp.connect(dest || ctx.destination);
  G.master = master; G.comp = comp;
  G.drums = ctx.createGain(); G.drums.connect(master);
  G.mus = ctx.createGain(); G.mus.connect(master);                    // sidechain bu yolu kısar
  G.rev = ctx.createGain(); const cv = ctx.createConvolver(); cv.buffer = djImpulse(ctx, 1.8); const rg = ctx.createGain(); rg.gain.value = T.mix.rev; G.rev.connect(cv); cv.connect(rg); rg.connect(master);
  G.dl = ctx.createGain(); const dn = ctx.createDelay(2); dn.delayTime.value = (60 / T.bpm) * 0.75; const fb = ctx.createGain(); fb.gain.value = 0.35; const dg = ctx.createGain(); dg.gain.value = T.mix.delay;
  G.dl.connect(dn); dn.connect(fb); fb.connect(dn); dn.connect(dg); dg.connect(master);
  G.noise = djNoiseBuf(ctx);
  return G;
}
function djSend(ctx, G, src, rev, dl) {
  if (rev) { const s = ctx.createGain(); s.gain.value = rev; src.connect(s); s.connect(G.rev); }
  if (dl) { const s = ctx.createGain(); s.gain.value = dl; src.connect(s); s.connect(G.dl); }
}
function djNoise(ctx, G, t, o) {
  const s = ctx.createBufferSource(); s.buffer = G.noise; s.loop = true;
  const f = ctx.createBiquadFilter(); f.type = o.type; f.frequency.setValueAtTime(o.f, t); if (o.f2) f.frequency.exponentialRampToValueAtTime(o.f2, t + o.dur); f.Q.value = o.q || 1;
  const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(Math.max(0.0002, o.v), t + (o.a || 0.002)); g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
  s.connect(f); f.connect(g); g.connect(o.dest || G.drums); djSend(ctx, G, g, o.rev, o.dl);
  s.start(t, Math.random() * 1.2); s.stop(t + o.dur + 0.05);
}
function djTone(ctx, G, t, o) {
  const os = ctx.createOscillator(); os.type = o.type || "sine"; os.frequency.setValueAtTime(o.f, t); if (o.f2) os.frequency.exponentialRampToValueAtTime(o.f2, t + (o.fd || o.dur));
  const g = ctx.createGain(); g.gain.setValueAtTime(Math.max(0.0002, o.v), t); g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
  os.connect(g); g.connect(o.dest || G.drums); djSend(ctx, G, g, o.rev, o.dl); os.start(t); os.stop(t + o.dur + 0.05);
}
function djBass(ctx, G, T, t, midi, dur, v) {
  const f = djHz(midi), tb = T.timbre.bass;
  const o = ctx.createOscillator(); o.type = tb.wave; o.frequency.value = f; const og = ctx.createGain(); og.gain.value = 0.5;
  const sub = ctx.createOscillator(); sub.type = "sine"; sub.frequency.value = f; const sg = ctx.createGain(); sg.gain.value = 0.7;
  const fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.Q.value = 4; fl.frequency.setValueAtTime(tb.cut * 3, t); fl.frequency.exponentialRampToValueAtTime(tb.cut, t + 0.12);
  const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 0.008); g.gain.setValueAtTime(v, t + Math.max(0.02, dur - 0.04)); g.gain.linearRampToValueAtTime(0.0001, t + dur);
  o.connect(og); og.connect(fl); fl.connect(g); sub.connect(sg); sg.connect(g); g.connect(G.mus);
  o.start(t); sub.start(t); o.stop(t + dur + 0.05); sub.stop(t + dur + 0.05);
}
function djPad(ctx, G, T, t, notes, dur, v) {
  const fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.frequency.value = T.timbre.pad.cut; fl.Q.value = 0.7;
  const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 0.35); g.gain.setValueAtTime(v, t + dur - 0.2); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.4);
  fl.connect(g); g.connect(G.mus); djSend(ctx, G, g, 0.5, 0);
  for (const n of notes) for (const dt of [-7, 7]) { const o = ctx.createOscillator(); o.type = T.timbre.pad.wave; o.frequency.value = djHz(n); o.detune.value = dt; const og = ctx.createGain(); og.gain.value = 1 / (notes.length * 2); o.connect(og); og.connect(fl); o.start(t); o.stop(t + dur + 0.45); }
}
function djLead(ctx, G, T, t, midi, dur, v) {
  const tb = T.timbre.lead, fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.Q.value = 1.5; fl.frequency.setValueAtTime(tb.cut * 1.5, t); fl.frequency.exponentialRampToValueAtTime(tb.cut, t + 0.2);
  const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 0.01); g.gain.linearRampToValueAtTime(v * 0.7, t + Math.min(0.3, dur)); g.gain.setValueAtTime(v * 0.7, t + Math.max(0.05, dur - 0.08)); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.06);
  fl.connect(g); g.connect(G.mus); djSend(ctx, G, g, 0.3, 0.5);
  for (const dt of [-tb.detune, tb.detune]) { const o = ctx.createOscillator(); o.type = tb.wave; o.frequency.value = djHz(midi); o.detune.value = dt; const og = ctx.createGain(); og.gain.value = 0.5; o.connect(og); og.connect(fl); o.start(t); o.stop(t + dur + 0.1); }
}
function djArp(ctx, G, T, t, midi, dur, v, en) {
  const tb = T.timbre.arp, fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.frequency.value = tb.cut * (0.5 + 0.06 * en);
  const o = ctx.createOscillator(); o.type = tb.wave; o.frequency.value = djHz(midi);
  const g = ctx.createGain(); g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur * 0.9);
  o.connect(fl); fl.connect(g); g.connect(G.mus); djSend(ctx, G, g, 0.15, 0.35); o.start(t); o.stop(t + dur);
}
function djStab(ctx, G, T, t, notes, dur, v) {
  const fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.frequency.setValueAtTime(3600, t); fl.frequency.exponentialRampToValueAtTime(900, t + dur);
  const g = ctx.createGain(); g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  fl.connect(g); g.connect(G.mus); djSend(ctx, G, g, 0.2, 0);
  for (const n of notes) { const o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = djHz(n); const og = ctx.createGain(); og.gain.value = 1 / notes.length; o.connect(og); og.connect(fl); o.start(t); o.stop(t + dur + 0.05); }
}
function djHit(ctx, G, T, e, t, sd) {
  const gn = T.mix.gain[e.k] ?? 0.3, v = e.v * gn, tb = T.timbre;
  switch (e.k) {
    case "kick": djTone(ctx, G, t, { f: tb.kick.f0, f2: tb.kick.f1, fd: 0.1, dur: tb.kick.decay, v }); djNoise(ctx, G, t, { type: "highpass", f: 3000, dur: 0.012, v: v * 0.25 }); break;
    case "snare": djNoise(ctx, G, t, { type: "bandpass", f: 1800, q: 0.8, dur: 0.18, v: v * 0.9, rev: 0.15 }); djTone(ctx, G, t, { type: "triangle", f: 190, f2: 150, dur: 0.1, v: v * 0.5 }); break;
    case "clap": for (const dt of [0, 0.011, 0.022]) djNoise(ctx, G, t + dt, { type: "bandpass", f: 1300, q: 1.2, dur: 0.02, v: v * 0.7 }); djNoise(ctx, G, t + 0.03, { type: "bandpass", f: 1300, q: 1.2, dur: 0.16, v: v * 0.8, rev: 0.25 }); break;
    case "chat": djNoise(ctx, G, t, { type: "highpass", f: 7500, dur: 0.04, v }); break;
    case "ohat": djNoise(ctx, G, t, { type: "highpass", f: 6500, dur: 0.22, v }); break;
    case "ride": djNoise(ctx, G, t, { type: "highpass", f: 5500, dur: 0.5, v, rev: 0.1 }); break;
    case "shaker": djNoise(ctx, G, t, { type: "bandpass", f: 6500, q: 1, dur: 0.035, v }); break;
    case "perc":
      if (tb.perc === "oriental") { if (e.v >= 0.9) djTone(ctx, G, t, { f: 120, f2: 80, dur: 0.28, v: gn * 1.1 }); else { djNoise(ctx, G, t, { type: "bandpass", f: 3000, q: 1.5, dur: 0.07, v: gn * 0.9 }); djTone(ctx, G, t, { f: 700, dur: 0.04, v: gn * 0.3 }); } }
      else if (tb.perc === "conga") { djTone(ctx, G, t, { f: 300, f2: 210, dur: 0.14, v }); djNoise(ctx, G, t, { type: "bandpass", f: 1800, dur: 0.04, v: v * 0.4 }); }
      else { djTone(ctx, G, t, { f: 900, dur: 0.03, v: v * 0.6 }); djNoise(ctx, G, t, { type: "bandpass", f: 2500, dur: 0.03, v: v * 0.5 }); }
      break;
    case "bass": djBass(ctx, G, T, t, e.n, Math.max(0.06, e.l * sd * 0.95), gn); break;
    case "pad": djPad(ctx, G, T, t, e.notes, e.l * sd, gn); break;
    case "stab": djStab(ctx, G, T, t, e.notes, Math.max(0.1, e.l * sd), gn); break;
    case "lead": djLead(ctx, G, T, t, e.n, e.l * sd, gn); break;
    case "arp": djArp(ctx, G, T, t, e.n, Math.max(0.08, e.l * sd), gn, e.en); break;
  }
}
function djFx(ctx, G, T, f, t, barDur) {
  const gn = T.mix.gain.fx, dur = f.bars * barDur;
  if (f.kind === "riser") {
    const s = ctx.createBufferSource(); s.buffer = G.noise; s.loop = true; const fl = ctx.createBiquadFilter(); fl.type = "bandpass"; fl.Q.value = 2; fl.frequency.setValueAtTime(300, t); fl.frequency.exponentialRampToValueAtTime(9000, t + dur);
    const g = ctx.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(gn * 0.9, t + dur); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.03);
    s.connect(fl); fl.connect(g); g.connect(G.drums); djSend(ctx, G, g, 0.2, 0); s.start(t); s.stop(t + dur + 0.05);
  } else if (f.kind === "impact") {
    djTone(ctx, G, t, { f: 90, f2: 32, fd: 0.7, dur: 0.9, v: gn * 1.2 }); djNoise(ctx, G, t, { type: "lowpass", f: 600, dur: 0.9, v: gn * 0.6 }); djNoise(ctx, G, t, { type: "highpass", f: 4500, dur: 1.4, v: gn * 0.3, rev: 0.3 });
  } else if (f.kind === "down") {
    const s = ctx.createBufferSource(); s.buffer = G.noise; s.loop = true; const fl = ctx.createBiquadFilter(); fl.type = "bandpass"; fl.Q.value = 2; fl.frequency.setValueAtTime(6000, t); fl.frequency.exponentialRampToValueAtTime(300, t + dur);
    const g = ctx.createGain(); g.gain.setValueAtTime(gn * 0.7, t); g.gain.linearRampToValueAtTime(0.0001, t + dur);
    s.connect(fl); fl.connect(g); g.connect(G.drums); djSend(ctx, G, g, 0.3, 0); s.start(t); s.stop(t + dur + 0.05);
  }
}

/* ---- bar olayları (ses ve MIDI aynı olay listesini kullanır) ---- */
function djPlan(T, bar) { let acc = 0; for (const s of T.sections) { if (bar < acc + s.bars) return { s, i: bar - acc, left: s.bars - (bar - acc) }; acc += s.bars; } return null; }
function djBarEvents(T, bar) {
  const P = djPlan(T, bar); if (!P) return null;
  const s = P.s, L = new Set(s.layers), tr = s.tr || 0, D = T.drums, ch = T.progression[bar % T.progression.length], ev = [];
  const roll = s.kind === "build" && P.left <= 2, fillBar = (s.kind === "drop" || s.kind === "verse") && P.left === 1;
  for (const k of DJ_DRUMS) {
    if (!L.has(k)) continue;
    if (roll && (k === "snare" || k === "clap")) continue;
    for (let st = 0; st < 16; st++) if (D[k][st] > 0) ev.push({ k, st, v: D[k][st] });
  }
  if (roll) { const step = P.left === 2 ? 2 : 1; for (let st = 0; st < 16; st += step) ev.push({ k: "snare", st, v: 0.35 + 0.6 * (st / 15) }); }
  else if (fillBar && (L.has("snare") || L.has("clap") || L.has("kick"))) for (let st = 12; st < 16; st++) ev.push({ k: "snare", st, v: 0.45 + 0.1 * (st - 12) });
  if (L.has("bass")) T.bass.pat.forEach((off, st) => { if (off !== null && off !== undefined) ev.push({ k: "bass", st, n: 36 + ch.pc + tr + off, l: T.bass.len }); });
  if (L.has("pad")) ev.push({ k: "pad", st: 0, notes: ch.voiced.map((n) => n + tr), l: 16 });
  if (L.has("stab")) for (const st of T.stab) ev.push({ k: "stab", st, notes: ch.notes.map((n) => n + tr), l: 1.5 });
  if (L.has("lead")) { const pb = (bar % 4) * 16; for (const n of T.lead) if (n.s >= pb && n.s < pb + 16) ev.push({ k: "lead", st: n.s - pb, n: n.n + tr, l: n.l }); }
  if (L.has("arp")) T.arp.forEach((idx, st) => { if (idx !== null && idx !== undefined) { const tn = ch.notes; ev.push({ k: "arp", st, n: tn[idx % tn.length] + 12 * Math.floor(idx / tn.length) + 12 + tr, l: 0.9, en: s.energy }); } });
  return { P, ev };
}
function djScheduleBar(ctx, G, T, bar, t0) {
  const E = djBarEvents(T, bar); if (!E) return;
  const sd = 60 / T.bpm / 4, barDur = sd * 16, at = (st) => t0 + st * sd + (Math.floor(st) % 2 ? T.swing * sd : 0);
  for (const e of E.ev) {
    const t = at(e.st);
    if (e.k === "kick" && T.mix.sc > 0) { G.mus.gain.setValueAtTime(1 - T.mix.sc, t); G.mus.gain.linearRampToValueAtTime(1, t + 0.18); }
    djHit(ctx, G, T, e, t, sd);
  }
  for (const f of T.fx_events) if (f.bar === bar) djFx(ctx, G, T, f, t0, barDur);
}

/* ---- çalma ---- */
function djEnsureCtx() {
  const AC = window.AudioContext || window.webkitAudioContext; if (!AC) { toast("Bu tarayıcı Web Audio desteklemiyor", "bad"); return null; }
  if (!DJ.ctx || DJ.ctx.state === "closed") DJ.ctx = new AC();
  if (DJ.ctx.state === "suspended") DJ.ctx.resume().catch(() => {});
  return DJ.ctx;
}
function djStop(keepAuto) {
  clearInterval(DJ.timer); DJ.playing = false; if (!keepAuto) DJ.auto = false;
  if (DJ.G) { try { DJ.G.master.disconnect(); } catch {} DJ.G = null; }
  cancelAnimationFrame(DJ.raf); djButtons(); djDraw(true);
}
/* Çalma uzunluğu: DJ.maxBars bar kadar çalınır (0/null = tam parça). Render değişmez, yalnızca zamanlama kesilir. */
function djCut(T) { const n = DJ.maxBars; return n && T && n < T.total_bars ? { ...T, total_bars: n, duration: n * (4 * 60) / T.bpm } : T; }
function djPlay() {
  const T0 = DJ.t; if (!T0) return toast("Önce bir parça üret", "bad"); const T = DJ.cut = djCut(T0);
  const ctx = djEnsureCtx(); if (!ctx) return;
  djStop(true);
  DJ.G = djGraph(ctx, T, true); DJ.t0 = ctx.currentTime + 0.2; DJ.nextBar = 0; DJ.playing = true;
  DJ.timer = setInterval(djTick, 200); djTick(); djButtons(); DJ.raf = requestAnimationFrame(djDraw);
}
function djTick() {
  const T = DJ.cut || DJ.t, ctx = DJ.ctx, bd = (4 * 60) / T.bpm; if (!DJ.playing || !T) return;
  while (DJ.nextBar < T.total_bars && DJ.t0 + DJ.nextBar * bd < ctx.currentTime + 1.2) { djScheduleBar(ctx, DJ.G, T, DJ.nextBar, DJ.t0 + DJ.nextBar * bd); DJ.nextBar++; }
  if (DJ.nextBar >= T.total_bars && ctx.currentTime > DJ.t0 + T.total_bars * bd + 1.2) djEnded();
}
function djEnded() {
  const auto = DJ.auto; djStop(true);
  if (auto && DJ.plan && DJ.planI + 1 < DJ.plan.items.length) djPlayPlan(DJ.planI + 1); else { DJ.auto = false; djButtons(); }
}

/* ---- dışa aktarma ---- */
function djDownload(blob, name) { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 8000); }
const djFile = (T, ext) => `${T.title.replace(/[^A-Za-z0-9ÇĞİÖŞÜçğıöşü]+/g, "_")}_${T.bpm}bpm_${T.camelot}.${ext}`;
async function djWav() {
  const T = DJ.t; if (!T) return; const OC = window.OfflineAudioContext || window.webkitOfflineAudioContext; if (!OC) return toast("Bu tarayıcı WAV üretimini desteklemiyor", "bad");
  const sr = 44100, bd = (4 * 60) / T.bpm, dur = T.total_bars * bd + 3, ctx = new OC(2, Math.ceil(sr * dur), sr), G = djGraph(ctx, T, false);
  for (let b = 0; b < T.total_bars; b++) djScheduleBar(ctx, G, T, b, 0.1 + b * bd);
  const buf = await ctx.startRendering(), n = buf.length, c0 = buf.getChannelData(0), c1 = buf.numberOfChannels > 1 ? buf.getChannelData(1) : c0;
  let peak = 0.0001; for (let i = 0; i < n; i++) peak = Math.max(peak, Math.abs(c0[i]), Math.abs(c1[i]));
  const k = 0.95 / peak, out = new DataView(new ArrayBuffer(44 + n * 4)), W = (o, s) => { for (let i = 0; i < s.length; i++) out.setUint8(o + i, s.charCodeAt(i)); };
  W(0, "RIFF"); out.setUint32(4, 36 + n * 4, true); W(8, "WAVE"); W(12, "fmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 2, true); out.setUint32(24, sr, true); out.setUint32(28, sr * 4, true); out.setUint16(32, 4, true); out.setUint16(34, 16, true); W(36, "data"); out.setUint32(40, n * 4, true);
  for (let i = 0; i < n; i++) { out.setInt16(44 + i * 4, Math.max(-1, Math.min(1, c0[i] * k)) * 32767, true); out.setInt16(46 + i * 4, Math.max(-1, Math.min(1, c1[i] * k)) * 32767, true); }
  djDownload(new Blob([out.buffer], { type: "audio/wav" }), djFile(T, "wav"));
}
function djMidi() {
  const T = DJ.t; if (!T) return; const PPQ = 480, SD = PPQ / 4, ev = [], DR = { kick: 36, snare: 38, clap: 39, chat: 42, ohat: 46, perc: 47, shaker: 70, ride: 51 }, CH = { bass: 1, pad: 2, stab: 3, lead: 4, arp: 5 };
  const clamp = (n) => Math.max(0, Math.min(127, Math.round(n)));
  const note = (ch, n, v, tick, len) => { ev.push({ tick, off: 0, b: [0x90 | ch, clamp(n), clamp(v)] }); ev.push({ tick: tick + Math.max(1, Math.round(len)), off: 1, b: [0x80 | ch, clamp(n), 0] }); };
  for (let b = 0; b < T.total_bars; b++) {
    const E = djBarEvents(T, b); if (!E) continue;
    for (const e of E.ev) {
      const tick = b * 16 * SD + Math.round(e.st * SD);
      if (DR[e.k]) note(9, e.k === "perc" && T.timbre.perc === "oriental" && e.v >= 0.9 ? 45 : DR[e.k], 40 + e.v * 80, tick, SD * 0.5);
      else if (e.k === "pad" || e.k === "stab") e.notes.forEach((n) => note(CH[e.k], n, 80, tick, e.l * SD));
      else note(CH[e.k], e.n, 96, tick, e.l * SD * 0.95);
    }
  }
  ev.sort((a, b) => a.tick - b.tick || b.off - a.off);
  const vlq = (n) => { const o = [n & 0x7f]; while ((n >>= 7) > 0) o.unshift((n & 0x7f) | 0x80); return o; };
  const us = Math.round(60e6 / T.bpm), name = Array.from(new TextEncoder().encode(T.title));
  const tr = [0, 0xff, 0x03, name.length, ...name, 0, 0xff, 0x51, 0x03, (us >> 16) & 255, (us >> 8) & 255, us & 255, 0, 0xff, 0x58, 0x04, 4, 2, 24, 8];
  let last = 0; for (const e of ev) { tr.push(...vlq(e.tick - last), ...e.b); last = e.tick; } tr.push(0, 0xff, 0x2f, 0);
  const u32 = (n) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255], ch = (s) => Array.from(s).map((c) => c.charCodeAt(0));
  const bytes = new Uint8Array([...ch("MThd"), ...u32(6), 0, 0, 0, 1, (PPQ >> 8) & 255, PPQ & 255, ...ch("MTrk"), ...u32(tr.length), ...tr]);
  djDownload(new Blob([bytes], { type: "audio/midi" }), djFile(T, "mid"));
}

/* ================= arayüz ================= */
function djButtons() {
  const p = $("#dj-play"), has = !!DJ.t; if (!p) return;
  p.disabled = !has; p.textContent = DJ.playing ? "⏹ Durdur" : "▶ Çal"; $("#dj-wav").disabled = !has; $("#dj-mid").disabled = !has;
  document.querySelectorAll(".dj-prow").forEach((r) => r.classList.toggle("on", DJ.auto && +r.dataset.i === DJ.planI));
}
const djRowsFor = (T) => DJ_ROWS.filter(([k]) => (k === "bass" ? T.bass.pat.some((v) => v !== null) : k === "stab" ? T.stab.length : k === "arp" ? T.arp.some((v) => v !== null) : T.drums[k].some((v) => v > 0)));
function djDraw(once) {
  const T = DJ.t, grid = $("#dj-grid"); if (!T || !grid) { if (DJ.playing) DJ.raf = requestAnimationFrame(djDraw); return; }
  let bar = 0, st = -1, P = djPlan(T, 0);
  if (DJ.playing && DJ.ctx) { const bd = (4 * 60) / T.bpm, el = Math.max(0, DJ.ctx.currentTime - DJ.t0); bar = Math.min(T.total_bars - 1, Math.floor(el / bd)); st = Math.floor(((el - bar * bd) / bd) * 16); P = djPlan(T, bar); }
  else { const di = T.sections.findIndex((x) => x.kind === "drop" || x.kind === "verse"); P = djPlan(T, T.sections.slice(0, Math.max(1, di)).reduce((a, s) => a + s.bars, 0)) || P; }
  const L = new Set(P ? P.s.layers : []), rows = djRowsFor(T), g = grid.getContext("2d"), W = grid.width, H = grid.height, lw = 52, cw = (W - lw) / 16, rh = H / rows.length;
  g.clearRect(0, 0, W, H); g.font = "11px monospace"; g.textBaseline = "middle";
  rows.forEach(([k, nm], r) => {
    const on = L.has(k === "perc" || k === "bass" || k === "stab" || k === "arp" ? k : k), pat = k === "bass" ? T.bass.pat.map((v) => (v !== null ? 1 : 0)) : k === "stab" ? Array.from({ length: 16 }, (_, i) => (T.stab.includes(i) ? 1 : 0)) : k === "arp" ? T.arp.map((v) => (v !== null ? 1 : 0)) : T.drums[k];
    g.fillStyle = on ? "#cbd5e1" : "#475569"; g.fillText(nm, 4, r * rh + rh / 2);
    for (let i = 0; i < 16; i++) {
      const x = lw + i * cw, y = r * rh, act = pat[i] > 0;
      g.fillStyle = act ? (on ? (i === st ? "#ffffff" : DJ_LCOL[r % 8]) : "#334155") : i === st ? "#1e293b" : i % 4 === 0 ? "#111827" : "#0b1220";
      g.fillRect(x + 1, y + 1, cw - 2, rh - 2);
    }
  });
  const ml = $("#dj-mel"); if (ml) {
    const m = ml.getContext("2d"), mw = ml.width, mh = ml.height, ns = T.lead.map((n) => n.n), lo = Math.min(...ns) - 1, hi = Math.max(...ns) + 1, cur = DJ.playing ? (bar % 4) * 16 + Math.max(0, st) : -1;
    m.clearRect(0, 0, mw, mh); m.fillStyle = "#0b1220"; m.fillRect(0, 0, mw, mh);
    for (const n of T.lead) { const x = (n.s / 64) * mw, w = Math.max(3, (n.l / 64) * mw - 1), y = mh - ((n.n - lo) / (hi - lo)) * (mh - 6) - 6; m.fillStyle = cur >= n.s && cur < n.s + n.l && L.has("lead") ? "#fff" : L.has("lead") ? "#a855f7" : "#475569"; m.fillRect(x, y, w, 5); }
    if (cur >= 0) { m.fillStyle = "rgba(255,255,255,.35)"; m.fillRect((cur / 64) * mw, 0, 2, mh); }
  }
  const ph = $("#dj-ph"), tl = $("#dj-time");
  if (ph) { const pos = DJ.playing ? ((DJ.ctx.currentTime - DJ.t0) / ((4 * 60) / T.bpm)) / T.total_bars : 0; ph.style.left = Math.max(0, Math.min(100, pos * 100)) + "%"; }
  if (tl) { const sec = DJ.playing ? Math.max(0, DJ.ctx.currentTime - DJ.t0) : 0; tl.textContent = `${P && DJ.playing ? P.s.name + " · bar " + (bar + 1) + "/" + T.total_bars + " · " : ""}${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")} / ${Math.floor(T.duration / 60)}:${String(Math.floor(T.duration % 60)).padStart(2, "0")}`; }
  const va = $("#dj-vis"); if (va) {
    const v = va.getContext("2d"), vw = va.width, vh = va.height; v.clearRect(0, 0, vw, vh);
    if (DJ.G && DJ.G.ana) { const d = new Uint8Array(DJ.G.ana.frequencyBinCount); DJ.G.ana.getByteFrequencyData(d); const n = 32, bw = vw / n; for (let i = 0; i < n; i++) { const h = (d[i + 1] / 255) * vh; v.fillStyle = `hsl(${200 + i * 4},80%,60%)`; v.fillRect(i * bw + 1, vh - h, bw - 2, h); } }
  }
  if (DJ.playing && once !== true) DJ.raf = requestAnimationFrame(djDraw);
}

function djTrackHtml(T) {
  const dj = T.dj, tot = T.total_bars;
  const tl = T.sections.map((s) => `<div class="dj-seg" style="flex:${s.bars};background:${DJ_KCOL[s.kind] || "#64748b"}" title="${esc(s.name)} · ${s.bars} bar · enerji ${s.energy}/10"><span>${esc(s.name)}</span></div>`).join("");
  const mm = (x) => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
  return `<div class="card dj-trk"><div class="dj-tt"><div><div class="dj-title">${esc(T.title)}</div><div class="small dim">${esc(T.genre_name)} · ${esc(T.mood_name)} · ${esc(T.desc)}</div></div>
      <div class="dj-chips"><span class="dj-k" style="--c:#22c55e"><b>${T.bpm}</b> BPM</span><span class="dj-k" style="--c:#3b82f6"><b>${esc(T.key_name)}</b></span><span class="dj-k" style="--c:#a855f7">Camelot <b>${esc(T.camelot)}</b></span><span class="dj-k" style="--c:#f59e0b">enerji <b>${dj.energy}</b>/10</span><span class="dj-k" style="--c:#64748b">${mm(T.duration)} · ${tot} bar</span><span class="dj-k" style="--c:#64748b">tohum <b>${T.seed}</b></span></div></div>
    <div class="dj-tlw"><div class="dj-tl">${tl}</div><i class="dj-ph" id="dj-ph"></i></div><div class="small mono dim" id="dj-time"></div>
    <div class="dj-vis-w"><canvas id="dj-vis" width="640" height="90"></canvas></div>
    <div class="small dim" style="margin-top:8px">Ritim ızgarası (bölümün aktif katmanları renkli) · akor dizisi: <b>${esc(T.progression.map((c) => c.name).join(" – "))}</b></div>
    <canvas id="dj-grid" width="640" height="${Math.max(120, djRowsFor(T).length * 18)}"></canvas>
    <div class="small dim" style="margin-top:8px">Lead melodi (4 bar döngü)</div><canvas id="dj-mel" width="640" height="70"></canvas>
    <details class="dj-dj" open><summary><b>🎚 DJ notları</b></summary><div class="small" style="display:grid;gap:4px;margin-top:6px">
      <div>Uyumlu karışım tonları (Camelot): ${dj.compat.map((c, i) => `<span class="dj-k" style="--c:${i ? "#22c55e" : "#a855f7"}">${esc(c)}</span>`).join(" ")}</div>
      <div>Beatmatch: ${T.bpm} BPM · pitch ±%6 → ${dj.pitch_range[0]}–${dj.pitch_range[1]} BPM</div><div>Önerilen geçiş: ${esc(dj.transition)}</div>
      <div>Cue: ${dj.cues.map((c) => `<span class="dj-k" style="--c:#64748b">${esc(c.name)} · ${c.bar + 1}</span>`).join(" ")}</div></div></details></div>`;
}
function djRosterHtml() {
  const R = DJ.roster; return R.layers.map((ln, li) => `<div class="dj-lay"><div class="dj-lh" style="--c:${DJ_LCOL[li]}">${esc(ln)} <span class="small dim">· 10 ajan</span></div><div class="dj-ags">${R.agents.filter((a) => a.layer_id === li).map((a) => `<div class="dj-ag" data-k="${esc(a.id)}" style="--c:${DJ_LCOL[li]}" title="${esc(a.role)}"><b>${esc(a.name)}</b><span>${esc(a.role)}</span></div>`).join("")}</div></div>`).join("");
}
function djReveal(cr) {
  const tok = ++DJ.rev, feed = $("#dj-feed"), cnt = $("#dj-cnt"); if (!feed) return; feed.innerHTML = ""; document.querySelectorAll(".dj-ag").forEach((e) => e.classList.remove("on", "done"));
  let i = 0;
  (function step() {
    if (tok !== DJ.rev || !$("#dj-feed")) return;
    const batch = cr.slice(i, i + 2);
    for (const a of batch) {
      const el = document.querySelector(`.dj-ag[data-k="${a.id}"]`); if (el) { el.classList.add("done"); el.title = a.text; }
      const ln = document.createElement("div"); ln.className = "dj-ln"; ln.style.setProperty("--c", DJ_LCOL[a.layer_id]); ln.innerHTML = `<b>${esc(a.name)}</b> <span class="small dim">· ${esc(a.role)}</span><div>${esc(a.text)}</div>`; feed.appendChild(ln);
    }
    feed.scrollTop = feed.scrollHeight; i += 2; if (cnt) cnt.textContent = `${Math.min(i, cr.length)}/${cr.length} ajan katkısını verdi`;
    if (i < cr.length) setTimeout(step, 70); else if (cnt) cnt.textContent = `✓ ${cr.length}/${cr.length} ajan tamamladı`;
  })();
}
async function djMake(params, play) {
  if (DJ.busy) return; DJ.busy = true; const b = $("#dj-make"); if (b) b.disabled = true;
  if (play) djEnsureCtx();                                   // kullanıcı dokunuşunda ses bağlamını aç (otomatik çalma izni)
  try {
    const d = await api("/agents/dj/make", { method: "POST", body: params });
    DJ.t = d.track; DJ.credits = d.credits; djDeckOnNew(DJ.t, params); const host = $("#dj-track"); if (host) { host.innerHTML = djTrackHtml(DJ.t); djDraw(true); }
    djButtons(); djReveal(DJ.credits); if (play) djPlay();
  } catch (e) { toast(e.message, "bad"); } finally { DJ.busy = false; const b2 = $("#dj-make"); if (b2) b2.disabled = false; }
}
function djParams() {
  const bpm = $("#dj-bpm").value.trim(), key = $("#dj-key").value, sc = $("#dj-scale").value, seed = $("#dj-seed").value.trim();
  return { genre: DJ.genre, mood: DJ.mood, bpm: bpm || null, key: key === "" ? null : +key, scale: sc || null, seed: seed || null };
}
async function djPlayPlan(i) {
  const it = DJ.plan && DJ.plan.items[i]; if (!it) return; DJ.planI = i; DJ.auto = true; DJ.genre = it.genre; DJ.mood = it.mood;
  await djMake({ genre: it.genre, mood: it.mood, bpm: it.bpm, key: it.key, scale: it.scale, seed: it.seed }, true); djButtons();
}
function djPlanHtml(p) {
  return `<div class="small dim" style="margin:6px 0">${esc(p.note)} Toplam ${Math.floor(p.total / 60)} dk.</div>` + p.items.map((it, i) => `<div class="dj-prow" data-i="${i}"><b>${it.i}</b><div class="dj-pm"><div><b>${esc(it.title)}</b> <span class="small dim">${esc(it.genre)} · ${esc(it.key_name)}</span></div><div class="small dim">${it.transition_in ? esc(it.transition_in) : "Açılış parçası"}</div></div>
    <span class="dj-k" style="--c:#a855f7">${esc(it.camelot)}</span><span class="dj-k" style="--c:#22c55e">${it.bpm}</span><span class="dj-k" style="--c:#f59e0b">E${it.energy}</span><button class="btn small" data-p="${i}">▶</button></div>`).join("");
}
async function pageDJ() {
  clearInterval(state.djP); DJ.route = "#/dj"; DJ.rev++;
  setMain(`<div class="page-h"><h1>🎧 DJ Stüdyosu · 80 Uzman Ajan</h1><div class="small muted">80 ajan (ritim, bas, armoni, melodi, aranjman, FX, miks, DJ seti) DJ için <b>özgün</b> parçalar üretir. Müzik kural tabanlı olarak bestelenir ve tarayıcıda sentezlenir; <b>API anahtarı gerekmez</b>, hazır örnek ya da başka sanatçının eseri kullanılmaz. Ajanlar LLM değildir; her satır parçadaki gerçek bir kararı anlatır. Aynı tohum aynı parçayı verir. Sesi açmak için bir yere dokunman gerekir.</div></div>
    <div class="card dj-ctl"><div class="small dim">Tür</div><div class="chips" id="dj-genre"></div><div class="small dim">Ruh hali</div><div class="chips" id="dj-mood"></div>
      <div class="dj-row"><label>BPM<input id="dj-bpm" type="number" min="60" max="200" placeholder="otomatik"></label><label>Ton<select id="dj-key"><option value="">otomatik</option></select></label><label>Gam<select id="dj-scale"><option value="">otomatik</option></select></label><label>Tohum<input id="dj-seed" placeholder="rastgele"></label></div>
      <div class="dp-bt"><button class="btn primary" id="dj-make">🎼 80 ajan üretsin</button><label class="small dim">Uzunluk <select id="dj-len"><option value="16">16 bar</option><option value="32" selected>32 bar</option><option value="64">64 bar</option><option value="0">Tam parça</option></select></label><button class="btn" id="dj-play" disabled>▶ Çal</button><button class="btn" id="dj-wav" disabled>⬇ WAV</button><button class="btn" id="dj-mid" disabled>⬇ MIDI</button></div></div>
    <div id="dj-track"></div>
    <div class="fl-wrap"><div class="card"><div class="sec" style="margin-top:0">Canlı üretim kaydı <span class="small dim" id="dj-cnt"></span></div><div id="dj-feed" class="dj-feed"><div class="muted small">Bir tür ve ruh hali seç, “80 ajan üretsin”e bas.</div></div></div>
      <div class="card"><div class="sec" style="margin-top:0">80 ajan <span class="small dim">· üzerine gel: ajanın gerekçesi</span></div><div id="dj-ros" class="dj-ros">Yükleniyor…</div></div></div>
    <div class="card" style="margin-top:14px"><div class="sec" style="margin-top:0">🎚 DJ seti planı <span class="small dim">· Camelot uyumlu, enerji yükselip inen set</span></div>
      <div class="dp-bt"><button class="btn" id="dj-set4">4 parça</button><button class="btn primary" id="dj-set6">6 parça</button><button class="btn" id="dj-set8">8 parça</button><button class="btn" id="dj-setgo" disabled>▶ Seti baştan çal</button></div><div id="dj-plan"></div></div>`);
  if (!DJ.roster) { try { DJ.roster = await api("/agents/dj/roster"); } catch (e) { toast(e.message, "bad"); return; } }
  if (state.route !== DJ.route) return;
  const R = DJ.roster, chip = (id, nm, on, a) => `<span class="cp ${on ? "on" : ""}" data-${a}="${id}">${esc(nm)}</span>`;
  const drawChips = () => { $("#dj-genre").innerHTML = R.genres.map((g) => chip(g.id, g.name, DJ.genre === g.id, "g")).join(""); $("#dj-mood").innerHTML = R.moods.map((m) => chip(m.id, m.name, DJ.mood === m.id, "m")).join("");
    $("#dj-genre").querySelectorAll("[data-g]").forEach((e) => (e.onclick = () => { DJ.genre = e.dataset.g; drawChips(); })); $("#dj-mood").querySelectorAll("[data-m]").forEach((e) => (e.onclick = () => { DJ.mood = e.dataset.m; drawChips(); })); };
  drawChips();
  $("#dj-key").innerHTML += R.keys.map((k, i) => `<option value="${i}">${esc(k)}</option>`).join(""); $("#dj-scale").innerHTML += R.scales.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  $("#dj-ros").innerHTML = djRosterHtml();
  $("#dj-make").onclick = () => { DJ.auto = false; djMake(djParams(), true); };
  $("#dj-play").onclick = () => (DJ.playing ? djStop() : djPlay());
  $("#dj-len").value = String(DJ.maxBars || 0);
  $("#dj-len").onchange = (e) => { DJ.maxBars = +e.target.value || 0; const m = document.getElementById("dk-maxbars"); if (m) m.value = String(DJ.maxBars); toast(DJ.playing ? "Yeni uzunluk bir sonraki çalmada geçerli" : "Çalma uzunluğu ayarlandı", "good"); };
  $("#dj-wav").onclick = async () => { const b = $("#dj-wav"); b.disabled = true; b.textContent = "Hazırlanıyor…"; try { await djWav(); } catch (e) { toast("WAV üretilemedi: " + e.message, "bad"); } b.textContent = "⬇ WAV"; b.disabled = !DJ.t; };
  $("#dj-mid").onclick = () => { try { djMidi(); } catch (e) { toast("MIDI üretilemedi: " + e.message, "bad"); } };
  const planBtn = async (n) => { try { DJ.plan = await api("/agents/dj/set", { method: "POST", body: { n, genre: DJ.genre, mood: null, seed: $("#dj-seed").value.trim() || null } }); DJ.planI = -1; const h = $("#dj-plan"); h.innerHTML = djPlanHtml(DJ.plan); $("#dj-setgo").disabled = false;
    h.querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => { DJ.auto = false; djPlayPlan(+b.dataset.p); DJ.auto = false; })); } catch (e) { toast(e.message, "bad"); } };
  $("#dj-set4").onclick = () => planBtn(4); $("#dj-set6").onclick = () => planBtn(6); $("#dj-set8").onclick = () => planBtn(8);
  $("#dj-setgo").onclick = () => { if (DJ.plan) djPlayPlan(0); };
  if (!$("#dj-pub")) $("#dj-setgo").closest(".card").insertAdjacentHTML("afterend", PUB_HTML);
  $("#pub-make").onclick = () => pubMake();
  $("#pub-copy").onclick = async () => { try { await navigator.clipboard.writeText(DJ.pub.publish.description); toast("Açıklama kopyalandı", "good"); } catch (e) { toast("Kopyalanamadı: " + e.message, "bad"); } };
  if (DJ.pub) { $("#pub-out").innerHTML = pubHtml(DJ.pub); $("#pub-copy").disabled = false; }
  if (DJ.t) { $("#dj-track").innerHTML = djTrackHtml(DJ.t); djDraw(true); if (DJ.credits.length) { $("#dj-feed").innerHTML = DJ.credits.map((a) => `<div class="dj-ln" style="--c:${DJ_LCOL[a.layer_id]}"><b>${esc(a.name)}</b> <span class="small dim">· ${esc(a.role)}</span><div>${esc(a.text)}</div></div>`).join(""); $("#dj-cnt").textContent = `✓ ${DJ.credits.length}/${DJ.credits.length} ajan tamamladı`; document.querySelectorAll(".dj-ag").forEach((e) => e.classList.add("done")); } }
  if (DJ.plan) { $("#dj-plan").innerHTML = djPlanHtml(DJ.plan); $("#dj-setgo").disabled = false; $("#dj-plan").querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => { DJ.auto = false; djPlayPlan(+b.dataset.p); DJ.auto = false; })); }
  djButtons(); if (DJ.playing) DJ.raf = requestAnimationFrame(djDraw);
  djDeckMount();
}

/* ================= v0.9 · Yayın ekibi (8 ajan) ================= */
const PUB_HTML = `<div class="card dj-pub" id="dj-pub" style="margin-top:14px"><div class="sec" style="margin-top:0">🎬 Yayın ekibi <span class="small dim">· 8 ajan: Short kırpıcı, kapak, başlık, bölüm, etiket, telif, QC, dağıtım</span></div>
  <div class="dp-bt"><button class="btn primary" id="pub-make">📦 Yayın paketini hazırla</button><button class="btn" id="pub-copy" disabled>📋 Açıklamayı kopyala</button></div>
  <div id="pub-out"><div class="muted small">Önce bir parça üret (yukarıdaki düğme). Bu parçanın Short penceresi, YouTube başlığı, bölüm damgaları ve etiketleri burada hazırlanır. Video dosyası henüz üretilmez.</div></div></div>`;
const pubMM = (s) => { s = Math.round(s); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
function pubHtml(d) {
  const P = d.publish;
  return `<div class="dj-pub-grid">
    <div><div class="small dim">YouTube başlığı</div><b>${esc(P.titles.youtube)}</b>
      <div class="small dim" style="margin-top:8px">Short başlığı</div>${esc(P.titles.short)}
      <div class="small dim" style="margin-top:8px">Short penceresi</div>${pubMM(P.short.start)} – ${pubMM(P.short.start + P.short.length)} (${P.short.length} sn · «${esc(P.short.drop)}» girişi)</div>
    <div><div class="small dim">Bölüm damgaları</div>${P.chapters.map((c) => `<div>${c.time} · ${esc(c.name)}</div>`).join("")}</div></div>
    <div class="small dim" style="margin-top:8px">Etiketler</div><div class="chips">${P.tags.map((t) => `<span class="cp">${esc(t)}</span>`).join("")}</div>
    <div class="small dim" style="margin-top:8px">Açıklama</div><pre class="dj-desc">${esc(P.description)}</pre>
    <div class="sec">Yayın ekibinin kararları</div>${P.agents.map((a) => `<div class="dj-ln" style="--c:#38bdf8"><b>${esc(a.name)}</b> <span class="small dim">· ${esc(a.role)}</span><div>${esc(a.line)}</div></div>`).join("")}`;
}
async function pubMake() {
  const b = $("#pub-make"); b.disabled = true;
  const p = DJ.t ? { genre: DJ.t.genre, mood: DJ.t.mood, bpm: DJ.t.bpm, key: DJ.t.root, scale: DJ.t.scale, seed: DJ.t.seed } : djParams();
  try { DJ.pub = await api("/agents/dj/publish", { method: "POST", body: p }); $("#pub-out").innerHTML = pubHtml(DJ.pub); $("#pub-copy").disabled = false; }
  catch (e) { toast(e.message, "bad"); } finally { b.disabled = false; }
}
