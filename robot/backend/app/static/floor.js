/* Canlı Borsa Katı + ortak SES motoru (tarayıcı konuşma sentezi, ek paket/anahtar gerekmez).
   Ajanlar gerçek veriye tepki vererek konuşur; her ajanın sabit bir sesi (perde/hız) vardır. Yatırım tavsiyesi değildir. */
const VOICE = {
  on: false, q: [], busy: false, cur: null,
  hv(key) { let h = 0; for (const c of String(key)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return { pitch: 0.8 + ((h & 255) / 255) * 0.6, rate: 0.95 + (((h >> 8) & 255) / 255) * 0.2, v: (h >> 16) & 3 }; },
  voices() { try { const all = speechSynthesis.getVoices(), tr = all.filter((v) => /^tr/i.test(v.lang)); return tr.length ? tr : all; } catch { return []; } },
  supported() { return typeof speechSynthesis !== "undefined" && typeof SpeechSynthesisUtterance !== "undefined"; },
  toggle() {
    if (!this.supported()) { toast("Bu tarayıcı sesli okumayı desteklemiyor", "bad"); return false; }
    this.on = !this.on; this.q = []; try { speechSynthesis.cancel(); } catch {}
    this.busy = false;
    if (this.on) { const u = new SpeechSynthesisUtterance("Ses açık."); u.lang = "tr-TR"; try { speechSynthesis.speak(u); } catch {} }   // tarayıcı kilidini kullanıcı dokunuşuyla açar
    document.querySelectorAll(".voice-btn").forEach((b) => (b.textContent = this.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"));
    try { localStorage.setItem("gat-voice", this.on ? "1" : "0"); } catch {}
    return this.on;
  },
  arm() {   // tarayıcılar sesi kullanıcı dokunuşu olmadan başlatmaz: tercih açıksa ilk dokunuşta sesi kendisi açar
    let want = false; try { want = localStorage.getItem("gat-voice") === "1"; } catch {}
    if (!want || !this.supported()) return;
    const go = () => { removeEventListener("pointerdown", go, true); removeEventListener("keydown", go, true); if (!this.on) this.toggle(); };
    addEventListener("pointerdown", go, true); addEventListener("keydown", go, true);
  },
  feed(msgs) {
    if (!this.on) return;
    const now = Date.now();
    for (const m of msgs) { if (m.t * 1000 < now - 25000) continue; this.q.push(m); }
    while (this.q.length > 5) { const i = this.q.findIndex((x) => x.kind !== "decision" && x.kind !== "alert"); this.q.splice(i < 0 ? 0 : i, 1); }   // geride kalma: eski sıradan satırları at
    this.pump();
  },
  pump() {
    if (!this.on || this.busy || !this.q.length) return;
    const m = this.q.shift(), vs = this.voices(), p = m.voice || this.hv(m.agent || m.label), u = new SpeechSynthesisUtterance(m.text.replace(/%/g, " yüzde ").replace(/\bRSI\b/g, "R S I").replace(/\bATR\b/g, "A T R"));
    u.lang = "tr-TR"; u.pitch = Math.min(2, p.pitch); u.rate = Math.min(1.6, p.rate * 1.05); if (vs.length) u.voice = vs[p.v % vs.length];
    this.busy = true; this.cur = m.agent || null;
    const done = () => { this.busy = false; this.cur = null; document.querySelectorAll(".fl-ag.sp-v").forEach((e) => e.classList.remove("sp-v")); this.pump(); };
    u.onstart = () => { if (m.agent) { const e = document.querySelector(`[data-fa="${m.agent}"]`); if (e) e.classList.add("sp-v"); } };
    u.onend = done; u.onerror = done;
    try { speechSynthesis.speak(u); } catch { this.busy = false; }
  },
};
VOICE.arm();
const FL = { after: 0, st: null, mk: "", t: null, route: "#/floor" };
const flLayerCol = { Veri: "#3b82f6", Uzman: "#22c55e", Sentez: "#a78bfa", Risk: "#ef4444", Karar: "#f59e0b" };
const flHi = (t) => esc(t).replace(/([+-]?\d[\d.,]*\s?%|%\s?[+-]?\d[\d.,]*)/g, (x) => `<b class="fl-n ${/-/.test(x) ? "dn" : /\+/.test(x) ? "up" : ""}">${x}</b>`).replace(/\b(AL|SAT|BEKLE|BUY|SELL|LONG|SHORT)\b/g, (x) => `<b class="fl-s ${/AL|BUY|LONG/.test(x) ? "up" : /SAT|SELL|SHORT/.test(x) ? "dn" : ""}">${x}</b>`).replace(/(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\b\d+[.,]\d{2,}\b)/g, (x) => `<span class="fl-p">${x}</span>`);
const flMsg = (m) => { const c = flLayerCol[m.layer] || "#64748b", ini = String(m.label || "?").trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase(), tag = m.kind === "decision" ? "KARAR" : m.kind === "alert" ? "ALARM" : m.kind === "veto" ? "UYUM VETOSU" : "";
  return `<div class="fl-m ${esc(m.kind)}" style="--c:${c}" data-mk="${esc(m.market)}"><div class="fl-av" style="background:${c}">${esc(ini)}</div><div class="fl-bub"><div class="h"><b>${esc(m.label)}</b>${m.num ? `<span class="dim">#${String(m.num).padStart(3, "0")}</span>` : ""}<span class="dim">${esc(m.layer)}</span>${m.to ? `<span class="fl-to">→ ${esc(m.to)}</span>` : ""}${tag ? `<span class="fl-tag">${tag}</span>` : ""}<span class="am dim" style="margin-left:auto">${agT(m.t)}</span></div><div class="t">${flHi(m.text)}</div></div></div>`; };
async function flPoll() {
  if (state.route !== FL.route) return;
  try {
    const d = (FL.st = await api(`/floor/state?after=${FL.after}`)); if (!$("#fl-feed")) return;
    const feed = $("#fl-feed"), atEnd = feed.scrollTop + feed.clientHeight >= feed.scrollHeight - 50;
    if (d.messages.length) {
      const msgs = FL.mk ? d.messages.filter((m) => m.market === FL.mk || m.market === "global") : d.messages;
      feed.insertAdjacentHTML("beforeend", msgs.map(flMsg).join("")); FL.after = d.messages[d.messages.length - 1].id;
      while (feed.children.length > 120) feed.firstChild.remove(); if (atEnd) feed.scrollTop = feed.scrollHeight; VOICE.feed(msgs);
    }
    d.agents.forEach((a) => { const el = document.querySelector(`[data-fa="${a.key}"]`); if (el) { el.classList.toggle("sp", !!a.speaking); if (a.last) el.title = a.last; }
      if (a.num && typeof SW !== "undefined") { if (a.last) SW.say[a.num] = a.last; const c = document.querySelector(`.sw-ag[data-fn="${a.num}"]`); if (c) { c.classList.toggle("sp", !!a.speaking); if (a.last) { const q = c.querySelector(".sw-say"); if (q) q.textContent = a.last; } } } });
    if (d.messages.length) { const l = d.messages[d.messages.length - 1], nw = $("#sw-now"); if (nw) nw.textContent = `${l.label}${l.to ? " → " + l.to : ""}: ${l.text}`; }
    const s = d.stats, mode = s.mode, up = Math.round((Date.now() / 1000 - s.started) / 60), ok = mode === "canlı";
    $("#fl-top").innerHTML = `<span class="fl-chip" style="border-color:${ok ? "#22c55e" : "#f59e0b"}">${d.running ? "●" : "○"} <b>${esc(mode)}</b></span><span class="fl-chip">canlı fiyat <b>${s.live ?? 0}</b> / ${s.rows ?? 0}</span><span class="fl-chip">taban <b>${s.ready ?? 0}</b> / ${s.total ?? "?"}</span><span class="fl-chip">tepki <b>${s.react_ms_avg ?? "—"}</b> ms</span><span class="fl-chip">mesaj <b>${s.msgs}</b></span><span class="fl-chip">tartışma <b>${s.debates}</b> · tepki <b>${s.reactions}</b> · nöbet <b>${s.pulses}</b></span><span class="fl-chip">veto <b>${s.vetoes}</b></span><span class="fl-chip">açık ${up} dk</span>${s.errors ? `<span class="fl-chip warn">hata ${s.errors}</span>` : ""}`;
    $("#fl-why").innerHTML = ok ? "" : `<div class="banner sim">${mode === "veri bekleniyor" ? "Taban verisi yükleniyor; ajanlar veri gelince tartışmaya başlar." : mode.startsWith("son kapanış") ? "Canlı fiyat akışı yok (seanslar kapalı ya da kaynağa erişilemiyor). Ajanlar gerçek son kapanışla konuşuyor ve her cümlede bunu belirtiyor." : "Veri SİMÜLASYON: gerçek piyasa sonucu değildir."}</div>`;
  } catch (e) { const t = $("#fl-top"); if (t) t.innerHTML = `<span class="warn">Bağlantı hatası: ${esc(e.message)}</span>`; }
}
async function pageFloor() {
  clearInterval(state.flP); FL.after = 0; FL.mk = ""; FL.route = "#/floor";
  setMain(`<div class="page-h"><h1>🎙 Canlı Borsa Katı</h1><div class="small muted">Piyasa ajanları gerçek veriye <b>tepki vererek</b> konuşur: sinyal değişince tam tartışma (veri → uzman → boğa → ayı → risk → karar), ani harekette kısa tepki, sessizlikte nöbet okuması. Ajanlar <b>kural tabanlıdır (LLM değil)</b>; cümleler şablon, rakamlar gerçek terminal verisidir. Canlı olmayan veri her cümlede etiketlenir. Gerçek emir yok, yatırım tavsiyesi değildir.</div></div>
  <div id="fl-why"></div><div class="card"><div id="fl-top" class="fl-top">Bağlanıyor…</div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px"><button class="btn voice-btn" id="fl-voice">${VOICE.on ? "🔇 Sesi kapat" : "🔊 Sesi aç"}</button><button class="btn" id="fl-pause">⏸ Duraklat</button><select class="inp" id="fl-mk"><option value="">Tüm piyasalar</option></select><button class="btn" id="fl-js">⬇ Kaydı indir</button></div></div>
  <div class="fl-wrap"><div class="card"><div class="sec" style="margin-top:0">Canlı konuşma</div><div id="fl-feed" class="fl-feed"></div></div>
  <div class="card"><div class="sec" style="margin-top:0">Ajanlar (konuşan yeşil yanar)</div><div id="fl-ros" class="fl-ros"></div></div></div>`);
  const d = await api("/floor/state?after=0").catch((e) => { toast(e.message, "bad"); return null; }); if (!d) return; FL.st = d;
  const sel = $("#fl-mk"); Object.entries(d.markets).forEach(([k, v]) => sel.insertAdjacentHTML("beforeend", `<option value="${esc(k)}">${esc(v)}</option>`));
  let lastM = "", html = "";
  d.agents.forEach((a) => { if (a.market !== lastM) { lastM = a.market; html += `<div class="fl-mk">${esc(d.markets[a.market] || "Küresel")}</div>`; } html += `<div class="fl-ag" data-fa="${esc(a.key)}" style="border-left:3px solid ${flLayerCol[a.layer] || "#64748b"}"><div class="n">${esc(a.label)}</div><div class="r">${esc(a.role)}</div></div>`; });
  $("#fl-ros").innerHTML = html;
  sel.onchange = () => { FL.mk = sel.value; $("#fl-feed").innerHTML = ""; FL.after = 0; flPoll(); };
  $("#fl-voice").onclick = () => VOICE.toggle();
  const pb = $("#fl-pause"); pb.onclick = async () => { const p = !(FL.st && FL.st.paused); await api("/floor/pause", { method: "POST", body: { paused: p } }); pb.textContent = p ? "▶ Sürdür" : "⏸ Duraklat"; flPoll(); };
  $("#fl-js").onclick = async () => { const j = await api("/floor/journal?limit=3000"), blob = new Blob([JSON.stringify(j.items, null, 1)], { type: "application/json" }), a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "borsa-kati-kayit.json"; a.click(); toast(`${j.items.length} kayıt indirildi`); };
  await flPoll(); state.flP = setInterval(() => { if (state.route !== FL.route) return clearInterval(state.flP); flPoll(); }, 1000);
}

/* Ajan Ordusu sayfasına gömülen canlı akış (aynı kaynak: /floor/state, 1 sn) */
async function flEmbed() {
  clearInterval(state.flP); FL.after = 0; FL.mk = ""; FL.route = "#/swarm";
  await flPoll(); state.flP = setInterval(() => { if (state.route !== FL.route) return clearInterval(state.flP); flPoll(); }, 1000);
}
