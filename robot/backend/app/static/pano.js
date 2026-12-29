/* Akıcı ekranlar: gelen son veri telefonda tutulur, sekme değişince ekran boşalmadan açılır, yenisi arkadan gelir.
   Ayrıca Bugün'ün hesap grafiği, piyasa nabzı, ekonomik takvimi ve robotların son hareketleri burada çizilir. */
const PANO = { c: {}, top: {}, q: {} };
/* önce eldeki veri çizilir (yalnız ekran boşsa), sonra yenisi istenir; yeni veri gelmezse eldeki ekranda kalır */
async function swr(key, sel, get, draw, retry) {
  const r = state.route, u = state.user, k = u + key, old = PANO.c[k];
  if (old && $(sel)?.querySelector(".ap-load")) draw(old);
  try { const d = await get(); if (state.user !== u) return; PANO.c[k] = d; if (here(r)) draw(d); } catch (e) { if (here(r) && !PANO.c[k]) fail(sel, e, retry); }
}
/* aynı içerik ikinci kez basılmaz: dokunuş, kaydırma ve resimler bozulmaz */
function put(sel, html) { const el = typeof sel === "string" ? $(sel) : sel; if (!el || (el._h === html && !el.querySelector(".ap-err"))) return false; el._h = html; el.innerHTML = html; return true; }
const calm = matchMedia("(prefers-reduced-motion: reduce)");
/* sayı eskisinden yenisine akar */
function roll(el, to, f) {
  if (!el) return; const from = el._v; el._v = to; cancelAnimationFrame(el._r);
  if (from == null || from === to || calm.matches || document.hidden) { el.textContent = f(to); return; }
  const t0 = performance.now(), step = (t) => { const k = Math.min(1, Math.max(0, (t - t0) / 420)), e = 1 - (1 - k) ** 3; el.textContent = f(from + (to - from) * e); if (k < 1 && el.isConnected) el._r = requestAnimationFrame(step); }; el._r = requestAnimationFrame(step);
}
/* aynı fiyat listesi birkaç bölüme birden lazım: tek istek yeter */
function quotes(mk) { const q = PANO.q[mk]; if (q && Date.now() - q.t < 6000) return q.p; const p = api("/app/quotes?market=" + encodeURIComponent(mk)); PANO.q[mk] = { t: Date.now(), p }; p.catch(() => delete PANO.q[mk]); return p; }

/* ---------- hesap seyri: kapanan işlemlerden gerçek eğri, son nokta şu anki değer ---------- */
function eqCurve(d) {
  const a = d.account, c = d.cum || []; if (c.length < 3) return "";
  const base = a.balance - c[c.length - 1][1]; let p = c.map(([t, v]) => [t, base + v]); p.unshift([p[0][0] - 1, base]); p.push([Math.max(Date.now() / 1000, p[p.length - 1][0] + 1), a.equity]);
  if (p.length > 180) { const s = p.length / 180, z = p[p.length - 1]; p = Array.from({ length: 180 }, (_, i) => p[Math.floor(i * s)]); p.push(z); }
  PANO.eq = p; PANO.eqN = d.stats?.closed || c.length; const v = p.map((x) => x[1]), lo = Math.min(...v), hi = Math.max(...v), k = hi - lo || 1, W = 360, H = 110, X = (i) => (i / (p.length - 1)) * W, Y = (y) => H - 6 - ((y - lo) / k) * (H - 12), up = a.equity >= base;
  const pts = p.map((x, i) => X(i).toFixed(1) + "," + Y(x[1]).toFixed(1)).join(" ");
  return `<figure class="eq ${up ? "up" : "down"}" id="eq"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="${W}" y1="${Y(base).toFixed(1)}" y2="${Y(base).toFixed(1)}"/><polygon points="0,${H} ${pts} ${W},${H}"/><polyline points="${pts}"/></svg><i hidden></i><figcaption>${eqCap(null)}</figcaption></figure>`;
}
const eqCap = (x) => x ? `<span>${dt(x[0])}</span><b>${num(x[1])}</b>` : `<span>Kapanan ${PANO.eqN} işlem boyunca hesabın</span><span>Dokun, değeri gör</span>`;
function eqBind() {
  const f = $("#eq"); if (!f) return; const svg = f.querySelector("svg"), ln = f.querySelector("i"), cap = f.querySelector("figcaption");
  const at = (e) => { const r = svg.getBoundingClientRect(), i = Math.round(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (PANO.eq.length - 1)); ln.hidden = false; ln.style.left = (i / (PANO.eq.length - 1)) * 100 + "%"; cap.innerHTML = eqCap(PANO.eq[i]); };
  const off = () => { ln.hidden = true; cap.innerHTML = eqCap(null); };
  svg.onpointerdown = svg.onpointermove = at; svg.onpointerup = (e) => { if (e.pointerType !== "mouse") off(); }; svg.onpointerleave = svg.onpointercancel = off;
}

/* ---------- piyasa nabzı ---------- */
const breadth = (rows) => { const r = rows.filter((x) => x.change_pct != null), up = r.filter((x) => x.change_pct > 0.005).length, dn = r.filter((x) => x.change_pct < -0.005).length; return { n: r.length, up, dn, eq: r.length - up - dn }; };
const breadthBar = (b) => `<span class="nb-bar" aria-hidden="true"><i class="u" style="flex:${b.up}"></i><i class="e" style="flex:${b.eq}"></i><i class="d" style="flex:${b.dn}"></i></span>`;
function bugunPulse() {
  const ms = ["crypto", "bist", "us_equities"].map((id) => state.markets.find((m) => m.id === id)).filter(Boolean);
  return swr("pulse", "#ap-nb", async () => { const r = await Promise.allSettled(ms.map((m) => quotes(m.id))); if (r.every((x) => x.status === "rejected")) throw r[0].reason; return r.map((x) => (x.status === "fulfilled" ? x.value.rows : [])); }, (d) => {
    if (!put("#ap-nb", ms.map((m, i) => { const b = breadth(d[i]); return `<a class="nb" href="#/piyasa" data-m="${esc(m.id)}"><span><b>${esc(m.short || m.name)}</b><small>${m.status?.open ? "Açık" : "Kapalı"}</small></span>${b.n ? breadthBar(b) + `<span class="nb-t"><b class="up">${b.up} yükselen</b><b class="down">${b.dn} düşen</b></span>` : `<small class="nb-w">Fiyat bekleniyor</small>`}</a>`; }).join(""))) return;
    document.querySelectorAll("#ap-nb .nb").forEach((a) => (a.onclick = () => { APP.mk = a.dataset.m; APP.q = ""; APP.rows = null; }));
  }, bugunPulse);
}

/* ---------- ekonomik takvim ---------- */
const TR_EV = [[/fomc meeting minutes/i, "Fed tutanakları"], [/fomc|federal funds/i, "Fed faiz kararı"], [/unemployment claims/i, "İşsizlik başvuruları"], [/unemployment rate/i, "İşsizlik oranı"], [/adp.*employment/i, "ADP özel istihdam"], [/non-?farm/i, "Tarım dışı istihdam"], [/core cpi/i, "Çekirdek enflasyon (TÜFE)"], [/cpi/i, "Enflasyon (TÜFE)"], [/core ppi/i, "Çekirdek üretici enflasyonu"], [/ppi/i, "Üretici enflasyonu (ÜFE)"], [/core pce/i, "Çekirdek PCE enflasyonu"], [/core retail/i, "Çekirdek perakende satışlar"], [/retail sales/i, "Perakende satışlar"], [/chicago pmi/i, "Chicago PMI"], [/ism manufacturing pmi/i, "ISM imalat PMI"], [/ism services pmi/i, "ISM hizmet PMI"], [/manufacturing pmi/i, "İmalat PMI"], [/services pmi/i, "Hizmet PMI"], [/pending home/i, "Bekleyen konut satışları"], [/new home/i, "Yeni konut satışları"], [/existing home/i, "İkinci el konut satışları"], [/crude oil inv/i, "Ham petrol stokları"], [/natural gas/i, "Doğal gaz stokları"], [/consumer confidence/i, "Tüketici güveni"], [/consumer sentiment/i, "Tüketici güveni (Michigan)"], [/jolts/i, "Açık iş sayısı (JOLTS)"], [/average hourly/i, "Saatlik kazançlar"], [/durable goods/i, "Dayanıklı mal siparişleri"], [/\bgdp\b/i, "Büyüme (GSYH)"], [/trade balance/i, "Dış ticaret dengesi"], [/refinancing rate|cash rate|official bank rate|policy rate|overnight rate/i, "Faiz kararı"]];
const evName = (e) => (TR_EV.find(([r]) => r.test(e.title)) || [0, e.title])[1];
const trTime = (ts, o) => new Date(ts * 1000).toLocaleString("tr-TR", { timeZone: "Europe/Istanbul", ...o });
const evLeft = (s) => (s <= 0 ? "Şimdi" : s < 3600 ? Math.max(1, Math.round(s / 60)) + " dk sonra" : s < 86400 ? Math.floor(s / 3600) + " sa " + Math.floor((s % 3600) / 60) + " dk sonra" : Math.floor(s / 86400) + " gün sonra");
function calDraw(d) {
  const now = Date.now() / 1000, ev = d.events.filter((e) => e.ts > now - 14400), day = (t) => trTime(t, { day: "numeric", month: "long", weekday: "short" }), next = ev.find((e) => e.ts > now);
  const pick = ev.length > 5 ? [...ev].sort((a, b) => (b.impact === "High") - (a.impact === "High") || a.ts - b.ts).slice(0, 5).concat(next || []).filter((x, i, a) => a.indexOf(x) === i).sort((a, b) => a.ts - b.ts) : ev; let last = "";
  put("#ap-cal", pick.length ? `<div class="cal">` + pick.map((e) => { const g = day(e.ts), h = g !== last ? `<h3>${g === day(now) ? "Bugün" : esc(g)}</h3>` : ""; last = g;
    return h + `<div class="ev ${e === next ? "nx" : ""} ${e.ts <= now ? "past" : ""}"><time>${trTime(e.ts, { hour: "2-digit", minute: "2-digit" })}</time><span class="ev-n"><b>${esc(evName(e))}</b><small>${esc(e.ctry)}${e.impact === "High" ? `, <em>etkisi yüksek</em>` : ""}${e === next ? `, ${evLeft(e.ts - now)}` : ""}</small></span><span class="ev-v">${e.actual ? `<b>${esc(e.actual)}</b><small>açıklandı</small>` : `<b>${esc(e.forecast || "–")}</b><small>beklenti</small>`}</span><span class="ev-v p"><b>${esc(e.previous || "–")}</b><small>önceki</small></span></div>`; }).join("") + `</div>` : `<div class="ap-empty">${d.error ? "Takvim kaynağına şu an ulaşılamıyor. Kendiliğinden yeniden denenecek." : "Önümüzdeki günlerde önemli bir veri yok."}</div>`);
}
const bugunCal = () => swr("cal", "#ap-cal", async () => { const k = state.user + "cal", o = PANO.c[k]; if (o && o.events.length && Date.now() - PANO.calT < 300000) return o; const d = await api("/newsroom/calendar?limit=14"); PANO.calT = Date.now(); return d; }, calDraw, bugunCal);

/* ---------- robotların son hareketleri ---------- */
const flowRow = (x) => `<div class="fl ${x.kind === "open" ? "ok" : x.kind === "close" ? "wait" : ""}"><i></i><span><b>${esc(x.msg)}</b><small>${esc(x.who)}, ${ago(x.ts)}</small></span></div>`;

/* ---------- Çalışma Masası: işin elden ele geçişi ---------- */
const flowTxt = (id) => { const s = m3Stn(id), a = m3Agent(id); return m3Stat(id) === "work" && !s ? "Çalışıyor" : s ? s.headline : a.role; };
function flowHtml() {
  return `<div class="wf" id="wf">${M3.ros.teams.map((t) => `<section style="--t:${t.color}"><h3>${esc(t.name)}</h3>${M3.ros.agents.filter((a) => a.team === t.id).map((a) => { const st = m3Stat(a.id); return `<button type="button" class="m3-l wf-r ${st === "work" ? "now" : ""}" data-id="${a.id}" style="--c:${M3_COL[st]}"><span class="wf-i">${ik(M3_IC[a.id])}</span><span class="wf-t"><b>${esc(a.name)}</b><small>${esc(flowTxt(a.id))}</small></span><em>${M3_ST[st]}</em></button>`; }).join("")}</section>`).join("")}</div>`;
}
/* satırlar yerinde güncellenir; liste baştan çizilmez */
function flowDot() {
  document.querySelectorAll("#wf .wf-r").forEach((b) => { const id = b.dataset.id, st = m3Stat(id), s = b.querySelector("small"), e = b.querySelector("em"), t = flowTxt(id); if (s.textContent !== t) s.textContent = t; if (e.textContent !== M3_ST[st]) e.textContent = M3_ST[st]; });
}
