"use strict";
const API = "/v1/terminal";
const $ = (s, r = document) => r.querySelector(s);
// Sayfa değiştirilince, eski sayfanın geç dönen isteği artık olmayan elemana yazmaya çalışabilir; zararsızdır, konsolu kirletmesin.
window.addEventListener("unhandledrejection", (e) => { if (/of null/.test(String(e.reason?.message || e.reason))) e.preventDefault(); });
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 2) => (v == null || Number.isNaN(+v) ? "—" : (+v).toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d }));
const price = (v) => { if (v == null) return "—"; const a = Math.abs(v); return num(v, a >= 1000 ? 2 : a >= 10 ? 2 : a >= 1 ? 3 : 5); };
const pct = (v, d = 2) => (v == null ? "—" : (v > 0 ? "+" : "") + num(v, d) + "%");
const cls = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
const ago = (ts) => { const s = Math.max(0, Date.now() / 1000 - ts); return s < 90 ? "az önce" : s < 5400 ? Math.round(s / 60) + " dk önce" : s < 172800 ? Math.round(s / 3600) + " sa önce" : Math.round(s / 86400) + " gün önce"; };
const dt = (ts) => new Date(ts * 1000).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const ACT = { BUY: "AL", SELL: "SAT", HOLD: "BEKLE", NO_TRADE: "İŞLEM YOK", EXIT: "ÇIKIŞ" };
const chip = (a, l) => `<span class="chip ${esc(a)}">${esc(l || ACT[a] || a)}</span>`;
const mem = {};
/* Ana ekrandan açılınca iPhone oturumu her kapanışta siler; kurulu uygulamada giriş, süresi dolana ya da "Çıkış"a kadar telefonda saklanır. */
const box = (() => { try { return navigator.standalone === true || matchMedia("(display-mode: standalone)").matches ? localStorage : sessionStorage; } catch { return null; } })();
const store = { get(k) { try { return box.getItem(k); } catch { return mem[k] ?? null; } }, set(k, v) { try { box.setItem(k, v); } catch { mem[k] = v; } }, del(k) { try { box.removeItem(k); } catch { delete mem[k]; } } };
const go = (h) => { state.vh = h; route(); try { history.pushState(null, "", h); } catch { /* sandboxed */ } };
window.go = go;
const state = { token: store.get("gat_token"), user: null, markets: [], overview: null, timer: null, route: "" };

async function api(path, opts = {}) {
  const nav = state.inPage;      // sayfanın açılış isteği: kullanıcı bu arada başka sayfaya geçtiyse geç gelen cevap yeni sayfanın üstüne yazmasın
  const gone = () => nav && nav !== state.nav, never = new Promise(() => {});
  let r; try { r = await fetch(API + path, { method: opts.method || "GET", headers: { "Content-Type": "application/json", ...(state.token ? { Authorization: "Bearer " + state.token } : {}) }, body: opts.body ? JSON.stringify(opts.body) : undefined }); } catch (e) { if (gone()) return never; throw e; }
  let j = null; try { j = await r.json(); } catch { /* empty */ }
  if (r.status === 401 && state.token) { logout(true); throw new Error("Oturum süresi doldu"); }
  if (gone()) return never;
  if (!r.ok) throw new Error((j && j.error) || "İstek başarısız (" + r.status + ")");
  return j;
}
function toast(msg, kind = "") { const t = $("#toast"); t.textContent = msg; t.className = "toast " + kind; clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), kind === "ok" ? 2600 : 5000); }
function modal(html) { $("#modal-card").innerHTML = html; $("#modal").classList.remove("hidden"); $("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); }; }
function closeModal() { $("#modal").classList.add("hidden"); }

/* ---------------------------------------------------------------- auth */
async function boot() {
  try {
    const st = await (await fetch(API + "/auth/status")).json();
    state.setup = st.setup_required; state.dataMode = st.data_mode;
    if (!state.token && window.__DEMO) state.token = "demo";
    if (state.token) { try { state.user = (await api("/me")).username; return start(); } catch { state.token = null; } }
    showLogin(st.setup_required);
  } catch { showLogin(false); $("#lf-err").textContent = "Sunucuya ulaşılamadı."; }
}
function showLogin(setup) {
  $("#app").classList.add("hidden"); $("#login").classList.remove("hidden");
  $("#login-title").textContent = setup ? "İlk kurulum" : "Giriş"; $("#login-sub").textContent = setup ? "Yönetici hesabını oluştur." : "Hesabınla oturum aç.";
  $("#lf-hint").classList.toggle("hidden", !setup); $("#lf-btn").textContent = setup ? "Hesabı oluştur ve gir" : "Giriş yap";
  $("#lf-pass").autocomplete = setup ? "new-password" : "current-password";
  $("#login-form").onsubmit = async (e) => {
    e.preventDefault(); $("#lf-err").textContent = ""; $("#lf-btn").disabled = true;
    try {
      const j = await api(setup ? "/auth/register" : "/auth/login", { method: "POST", body: { username: $("#lf-user").value, password: $("#lf-pass").value } });
      state.token = j.token; state.user = j.username; store.set("gat_token", j.token); $("#lf-pass").value = ""; start();
    } catch (er) { $("#lf-err").textContent = er.message; } finally { $("#lf-btn").disabled = false; }
  };
}
function logout(expired) { store.del("gat_token"); state.token = null; clearInterval(state.timer); showLogin(false); if (expired) $("#lf-err").textContent = "Oturum süresi doldu, tekrar giriş yapın."; }

async function start() {
  $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
  $("#whoami").textContent = state.user; $("#logout").onclick = () => logout(false);
  $("#menu-btn").onclick = () => $("#side").classList.toggle("open");
  state.markets = (await api("/markets")).markets;
  renderNav(); tickClock(); setInterval(tickClock, 1000);
  window.addEventListener("hashchange", () => { state.vh = null; route(); }); window.addEventListener("popstate", () => { state.vh = location.hash || null; route(); });
  document.addEventListener("click", (e) => { const a = e.target.closest && e.target.closest("a[href^=\"#/\"]"); if (a) { e.preventDefault(); go(a.getAttribute("href")); } });
  route();
  clearInterval(state.timer); state.timer = setInterval(refreshBadges, 30000); refreshBadges(); startStream(); dockInit(); briefInit(); chatInit();
}
function tickClock() { const n = new Date(); $("#clock").textContent = "UTC " + n.toISOString().slice(11, 19) + " · yerel " + n.toLocaleTimeString("tr-TR"); }
async function refreshBadges() {
  try {
    const [o, lv] = await Promise.all([api("/overview"), api("/app/live")]); state.overview = o; state.live = lv;
    clearTimeout(state.lvT); if (lv.state === "wait") state.lvT = setTimeout(refreshBadges, 8000);   // fiyat gelince etiket hemen düzelsin
    const apLv = $("#ap-lv"); if (apLv && typeof stateNote === "function") apLv.innerHTML = stateNote(lv);
    if (typeof hatShow === "function") hatShow();
    $("#top-badges").innerHTML = `<span class="pill paper">PAPER</span>` +
      (lv.state === "sim" ? `<span class="pill sim" title="Veri gerçek piyasa verisi değildir">SİMÜLASYON<span class="wd"> VERİSİ</span></span>` : lv.state === "live" ? `<span class="pill live stream" title="${lv.fresh} varlığın fiyatı canlı">● CANLI</span>` : `<span class="pill sim" title="${esc(lv.error || "Fiyat kaynağından yanıt bekleniyor")}">FİYAT BEKLENİYOR</span>`) +
      (o.kill_switch.active ? `<span class="pill kill-on">KILL SWITCH AKTİF</span>` : "") + streamPill();
    renderNav();
  } catch { /* ignore */ }
}

/* ---------------------------------------------------------------- nav + router */
/* Uygulama sekmeleri: Bugün, Piyasa, Masa, Robotlar, İşlemler + Ayarlar. Diğer sayfalar masadaki bir ajana bağlıdır: [ajan kimliği, ajan adı, sayfaları]. */
const NAVG = [
  ["Bugün", [["#/bugun", "sun", "Bugün"]]],
  ["Piyasa", [["#/piyasa", "chart-bar", "Piyasa"]]],
  ["Masa", [["#/masa3d", "desktop", "3D Masa"]]],
  ["Robotlar", [["#/robotlar", "robot", "Robotlar"]]],
  ["İşlemler", [["#/islemler", "swap", "İşlemler"], ["#/portfolio", "briefcase", "Portföy"], ["#/history", "notebook", "Geçmiş"], ["#/overview", "house-line", "Radar"]]],
  ["Ayarlar", [["#/ayarlar", "gear-six", "Ayarlar"], ["#/phone", "device-mobile", "Telefona Kur"], ["#/risk", "shield-check", "Risk & Kurallar"], ["#/notify", "bell-ringing", "Bildirimler"]]],
];
const DESKG = [
  ["scanner", "Tarayıcı", [["#/markets", "chart-bar", "Piyasalar"], ["#/screener", "funnel", "Tarama Filtresi"], ["#/signals", "flag-banner", "Sinyaller"], ["#/dip", "parachute", "Dip Avcısı"]]],
  ["news", "Haberci", [["#/news", "newspaper", "Canlı Haberler"], ["#/bulletin", "article", "Günlük Bülten"], ["#/intel", "envelope-simple-open", "Haber & Analist"], ["#/tv", "television-simple", "TradingView"]]],
  ["analyst", "Bilançocu", [["#/co/amd", "cpu", "AMD Robotu"], ["#/co/nvda", "graphics-card", "NVIDIA Robotu"], ["#/global", "circuitry", "Yarı İletken"]]],
  ["congress", "Kongre Takipçisi", [["#/context", "globe-hemisphere-west", "Küresel Veri"], ["#/countries", "map-trifold", "Ülkeler"]]],
  ["entry", "Giriş Zamanlayıcı", [["#/daytrader", "crosshair", "Day Trader"], ["#/intraday", "timer", "Gün İçi"], ["#/ind", "wave-sine", "İndikatörler"], ["#/updown", "arrows-down-up", "Yön Olasılığı"]]],
  ["council", "Karar Kurulu", [["#/ai", "detective", "AI Analist"], ["#/swarm", "brain", "Ajan Ordusu"], ["#/agents", "users-three", "Ajan Masası"], ["#/robo3d", "robot", "3D Robotlar"]]],
  ["exit", "Çıkış Planlayıcı", [["#/strategies", "trophy", "Stratejiler"]]],
  ["timemachine", "Time Machine", [["#/backtest", "clock-counter-clockwise", "Backtest"], ["#/replay", "rewind", "Replay"]]],
  ["budget", "Bütçeci", [], ["#/portfolio", "#/overview"]],
  ["risk", "Risk Müdürü", [["#/ready", "graduation-cap", "Hazırlık Karnesi"]], ["#/risk"]],
  ["broker", "Emir Masası", [["#/auto", "arrows-clockwise", "Otomatik Al/Sat"], ["#/crypto", "currency-btc", "Kripto Robotu"], ["#/desk", "terminal-window", "Terminal"], ["#/trades", "trend-up", "İşlem Tablosu"]]],
  ["alerts", "Alarmcı", [["#/critical", "lightning", "Kritik Veri"], ["#/floor", "microphone-stage", "Borsa Katı"], ["#/newsroom", "broadcast", "Yayın Odası"], ["#/studio", "video-camera", "İçerik Stüdyosu"], ["#/dj", "headphones", "DJ Stüdyosu"]], ["#/notify"]],
];
const navHit = (r, h) => h === r || h.startsWith(r + "/");
const inGroup = (its, h) => its.some((i) => navHit(i[0], h));
const deskGroup = (h) => (h.startsWith("#/market/") ? DESKG[0] : DESKG.find((d) => inGroup(d[2], h)));
const navGroup = (h) => NAVG.find(([, its]) => inGroup(its, h)) || (deskGroup(h) ? NAVG.find((g) => g[1][0][0] === state.from) || NAVG[2] : undefined);
/* ajanın kendi sayfaları + menüde duran ilgili sayfalar */
const deskPages = (id) => { const d = DESKG.find((x) => x[0] === id); return d ? [...d[2], ...(d[3] || []).map((r) => NAVG.flatMap((g) => g[1]).find((i) => i[0] === r))] : []; };
const deskLink = (o) => `<a class="dk-pg" href="${o[0]}"><span class="ic">${ik(o[1])}</span>${esc(o[2])}${o[0] === "#/news" && state.newsUnread ? `<span class="ct">+${state.newsUnread}</span>` : ""}</a>`;
function renderNav() {
  const h = state.route || "", g = navGroup(h), face = '<img src="goril-mini.jpg" alt="" width="44" height="44">';
  $("#nav").innerHTML = NAVG.map((x) => `<a class="nav-m ${g === x ? "on active" : ""}" ${g === x ? 'aria-current="page"' : ""} href="${x[1][0][0]}"><span class="ic">${ik(x[1][0][1])}</span>${esc(x[0])}</a>`).join("") + `<a class="nav-all ${h === "#/hub" ? "active" : ""}" href="#/hub">Tüm sayfalarda ara</a>`;
  $("#nav").onclick = (e) => { if (e.target.closest("a")) $("#side").classList.remove("open"); };
  const bn = $("#bnav"); if (bn) bn.innerHTML = NAVG.slice(0, 5).map((x) => `<a href="${x[1][0][0]}" class="${g === x ? "on" : ""} ${x[0] === "Masa" ? "mid" : ""}" ${g === x ? 'aria-current="page"' : ""}><span class="ic">${x[0] === "Masa" ? face : ik(x[1][0][1])}</span>${esc(x[0])}</a>`).join("");
}
async function route() {
  const h = decodeURIComponent(state.vh || location.hash || "#/bugun"); state.route = h; if (NAVG.slice(0, 5).some((g) => g[1][0][0] === h)) state.from = h; renderNav(); if (typeof hatShow === "function") hatShow(); clearTimeout(state.pageTimer); clearTimeout(state.lvTimer);
  const main = $("#main"); main.innerHTML = `<div class="skeleton"></div>`; main.scrollTop = 0;
  const nav = (state.nav = (state.nav || 0) + 1), run = (f) => { state.inPage = nav; try { return f(); } finally { state.inPage = 0; } };
  try {
    if (h.startsWith("#/co/")) return await run(() => pageCompany(h.split("/")[2]));
    if (h.startsWith("#/market/")) { const [, , mid, ...rest] = h.split("/"); return await run(() => (rest.length ? pageDetail(mid, rest.join("/")) : pageMarket(mid))); }
    await run({ "#/bugun": pageBugun, "#/piyasa": pagePiyasa, "#/robotlar": pageRobotlar, "#/islemler": pageIslemler, "#/ayarlar": pageAyarlar, "#/hub": pageHub, "#/bulletin": pageBulletin, "#/overview": pageHome, "#/dj": pageDJ, "#/markets": pageMarkets, "#/crypto": pageCrypto, "#/tv": pageTV, "#/ready": pageReady, "#/replay": pageReplay, "#/screener": pageScreener, "#/dip": pageDip, "#/desk": pageDesk, "#/agents": pageAgents, "#/swarm": pageSwarm, "#/robo3d": pageRobo3d, "#/masa3d": pageMasa3d, "#/studio": pageStudio, "#/newsroom": pageNewsroom, "#/floor": pageFloor, "#/updown": pageUpDown, "#/intraday": pageIntraday, "#/daytrader": pageDayTrader, "#/countries": pageCountries, "#/ind": pageInd, "#/portfolio": pagePortfolio, "#/backtest": pageBacktest, "#/strategies": pageStrategies, "#/signals": pageSignals, "#/auto": pageAuto, "#/global": pageGlobal, "#/critical": pageCritical, "#/phone": pagePhone, "#/trades": pageOpenTrades, "#/history": pageHistory, "#/context": pageContext, "#/ai": pageAI, "#/notify": pageNotify, "#/news": pageNews, "#/intel": pageIntel, "#/risk": pageRisk }[h] || pageOverview);
  } catch (e) { if (nav === state.nav) main.innerHTML = `<div class="banner crit">${esc(e.message)}</div>`; }
}
const setMain = (html) => { $("#main").innerHTML = (navGroup(state.route || "") && state.route !== "#/masa3d" && hubBarHtml() ? `<div id="hubbar" class="hubbar">${hubBarHtml()}</div>` : "") + html; hubBarBind(); hubBarShow(); };
/* açık sekme telefonda şeridin dışında kalmasın */
const hubBarShow = () => { const c = $("#hubbar .hb-chips"), o = c?.querySelector(".on"); if (o) c.scrollLeft = o.offsetLeft - (c.clientWidth - o.offsetWidth) / 2; };
/* ---- Merkez: tek sayfada tüm seçenekler + her seçeneğin ajanı ---- */
const HUB = { data: null, t: 0 };
function hubOptions() { return [...NAVG, ...DESKG.map((d) => [d[1], d[2]])].flatMap(([g, its]) => its.map((i) => ({ route: i[0], icon: ik(i[1]), name: i[2], group: g }))); }
function hubKey(r) { const opts = HUB.data?.options || {}; if (opts[r]) return r; const k = Object.keys(opts).find((x) => r.startsWith(x) && x !== "#/overview"); return k || r; }
/* Üst şerit: masaya bağlı sayfada "Masaya dön" + o ajanın sayfaları; Hesabım ve Ayarlar'da bölümün sekmeleri; masanın kendisinde boş. */
const TAB_MAX = 4;
function hubBarHtml() {
  const cur = state.route || "", d = deskGroup(cur), its = d ? d[2] : cur === "#/masa3d" ? [] : navGroup(cur)?.[1] || [], on = (o) => navHit(o[0], cur);
  if (!its.length || (!d && its.length < 2)) return "";
  const bk = NAVG.find((g) => g[1][0][0] === state.from) || NAVG[2];
  const top = its.length > TAB_MAX ? its.slice(0, TAB_MAX) : its, rest = its.slice(top.length), act = rest.find(on);
  const a = (o) => `<a class="hb-c ${on(o) ? "on" : ""}" ${on(o) ? 'aria-current="page"' : ""} href="${o[0]}">${esc(o[2])}</a>`;
  return `${d ? `<div class="hb-back"><a class="btn small" href="${bk[1][0][0]}">← ${bk[0] === "Masa" ? "Masaya dön" : esc(bk[0])}</a><span>${esc(d[1])}</span></div>` : ""}<nav class="hb-row" aria-label="Bölüm sayfaları"><div class="hb-chips">${top.map(a).join("")}${act ? a(act) : ""}</div>${rest.length ? `<button type="button" class="hb-c hb-more" id="hb-more" aria-expanded="false" aria-controls="hb-rest">Diğer ▾</button>` : ""}</nav>${rest.length ? `<div class="hb-rest" id="hb-rest" hidden>${rest.map((o) => `<a href="${o[0]}" ${on(o) ? 'aria-current="page"' : ""}><span class="ic">${ik(o[1])}</span>${esc(o[2])}</a>`).join("")}</div>` : ""}`;
}
function hubBarBind() { const m = $("#hb-more"), r = $("#hb-rest"); if (m) m.onclick = () => { r.hidden = !r.hidden; m.setAttribute("aria-expanded", String(!r.hidden)); }; }
document.addEventListener("click", (e) => { const r = $("#hb-rest"); if (r && !r.hidden && !e.target.closest("#hb-rest,#hb-more")) { r.hidden = true; $("#hb-more").setAttribute("aria-expanded", "false"); } });
async function hubLoad(force) { if (!state.token || (!force && Date.now() - HUB.t < 30000)) return; HUB.t = Date.now(); try { HUB.data = await api("/hub/agents"); if ($("#hub-grid")) hubPaint(); } catch { /* sessiz */ } }
function hubPaint() {
  const host = $("#hub-grid"); if (!host) return; const q = ($("#hub-q")?.value || "").toLowerCase(), opts = HUB.data?.options || {}, groups = {};
  hubOptions().filter((o) => !q || (o.name + " " + (opts[o.route]?.role || "") + " " + (opts[o.route]?.status || "")).toLowerCase().includes(q)).forEach((o) => (groups[o.group] = groups[o.group] || []).push(o));
  host.innerHTML = Object.entries(groups).map(([g, its]) => `<div class="sec">${esc(g)}</div><div class="hub-tiles">${its.map((o) => { const a = opts[hubKey(o.route)]; return `<a class="hub-t ${a?.level || ""}" href="${o.route}"><div class="hub-h"><span class="hub-ic">${o.icon}</span><b>${esc(o.name)}</b>${a?.ideas?.length ? `<span class="hub-b" title="${esc(a.ideas.join(" | "))}">💡${a.ideas.length}</span>` : ""}</div>${a ? `<div class="hub-a">🤖 ${esc(a.agent)} · ${esc(a.role)}</div><div class="hub-s">${esc(a.status)}</div>` : `<div class="hub-s dim">ajan yükleniyor…</div>`}</a>`; }).join("")}</div>`).join("") || `<div class="dim">Eşleşen seçenek yok.</div>`;
}
/* ---- Günlük ekonomi bülteni ---- */
async function pageBulletin() {
  const dl = (name, text, type) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
  setMain(`<div class="page-head"><div><h2>Günlük Ekonomi Bülteni</h2><div class="muted">Takvime göre bugünün işlem senaryoları: kısa vade, uzun vade ve beklentiler. Her gün dosya olarak da kaydedilir. Tahmin değil; sanal hesap.</div></div></div><div id="bl-bar" class="bl-bar"></div><div id="bl-body"><div class="muted" style="padding:14px">Bülten hazırlanıyor…</div></div>`);
  let L = { days: [] }; try { L = await api("/bulletin/list"); } catch (e) { /* liste yoksa bugünü iste */ }
  const load = async (day, make) => {
    $("#bl-body").innerHTML = `<div class="muted" style="padding:14px">${make ? "Takvim yenileniyor…" : "Yükleniyor…"}</div>`;
    let b; try { b = make ? await api("/bulletin/make", { method: "POST", body: {} }) : await api(`/bulletin/get${day ? "?date=" + day : ""}`); } catch (e) { $("#bl-body").innerHTML = `<div class="warnbox">${esc(e.message)}</div>`; return; }
    if (!$("#bl-body")) return;
    if (!L.days.includes(b.date)) L.days.unshift(b.date);
    $("#bl-bar").innerHTML = `<select id="bl-d">${L.days.map((d) => `<option ${d === b.date ? "selected" : ""}>${d}</option>`).join("")}</select><button class="btn" id="bl-r">Takvimi yenile</button><button class="btn pri" id="bl-pdf">PDF indir</button><button class="btn" id="bl-sl">Slayt görünümü</button><button class="btn" id="bl-md">⬇ .md</button><button class="btn" id="bl-html">⬇ .html</button><button class="btn" id="bl-json">⬇ .json</button>`;
    $("#bl-d").onchange = (e) => load(e.target.value); $("#bl-r").onclick = () => load(null, true);
    const nm = `${b.date}_gunluk-bulten`; $("#bl-md").onclick = () => dl(nm + ".md", b.md, "text/markdown"); $("#bl-html").onclick = () => dl(nm + ".html", b.html, "text/html"); $("#bl-json").onclick = () => dl(nm + ".json", JSON.stringify(b, null, 1), "application/json");
    $("#bl-sl").onclick = () => { const u = URL.createObjectURL(new Blob([b.slides], { type: "text/html" })); window.open(u, "_blank"); setTimeout(() => URL.revokeObjectURL(u), 60000); };
    $("#bl-pdf").onclick = async (ev) => { const bt = ev.target; bt.disabled = true; bt.textContent = "PDF hazırlanıyor…"; try { const r = await api(`/bulletin/pdf?date=${b.date}`);
      if (r.ok) { const bin = atob(r.b64), u8 = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i); dl(r.name, u8, "application/pdf"); }
      else { const w = window.open(URL.createObjectURL(new Blob([b.slides], { type: "text/html" })), "_blank"); if (w) setTimeout(() => w.print(), 900); alert(r.msg); } } catch (e) { alert(e.message); } bt.disabled = false; bt.textContent = "📄 PDF indir"; };
    const AR = { "↑": ["up", "▲ güçlenir"], "↓": ["dn", "▼ baskı"], "↔": ["dim", "↔ karışık"] };
    const imp = (i) => (i === "High" ? `<span class="bl-hi">YÜKSEK</span>` : `<span class="bl-md">orta</span>`);
    $("#bl-body").innerHTML = `${b.error ? `<div class="warnbox">⚠ Takvim: ${esc(b.error)}${b.events.length ? "" : " — son başarılı kayıt da yok; internet/ForexFactory erişimini kontrol edin."}</div>` : ""}${b.demo ? `<div class="warnbox">DEMO olaylar (ECON_DEMO=1): gerçek takvim değildir.</div>` : ""}
    <div class="mh-card"><h3>Gün özeti</h3><div>${esc(b.summary)}</div><div class="small dim" style="margin-top:6px">${esc(b.note)}</div></div>
    <div class="mh-card"><h3>Canlı Bülten Ajanı <span class="mh-live"></span></h3><div class="small dim">7/24 nöbette: takvimi sürekli izler, veri açıklanınca bülteni ve AL/SAT planını kendisi günceller.</div><div id="bl-live" class="dk-feed" style="max-height:150px;margin-top:6px"><span class="dim">ajan bağlanıyor…</span></div></div>
    ${b.trades?.length ? `<div class="mh-card"><h3>🟢🔴 Piyasaya göre sanal AL / SAT planı</h3><table class="tbl"><thead><tr><th>Piyasa</th><th>Veriye göre (üstü / altı gelirse)</th><th>Şimdiki net</th></tr></thead><tbody>${b.trades.map((t) => { const c = (a) => `<b class="${a === "AL" ? "up" : a === "SAT" ? "dn" : "dim"}">${a}</b>`; return `<tr><td><b>${esc(t.market)}</b></td><td>${t.items.map((i) => `<div class="small">${esc(i.time)} ${esc(i.title)}: üstü ${c(i.if_up)} · altı ${c(i.if_dn)} <span class="dim">${i.state === "açıklandı" ? "· açıklandı" + (i.now ? " → şimdi " + i.now : "") : "· bekleniyor"}</span></div>`).join("")}</td><td>${c(t.net)}${t.live ? "" : ` <small class="dim">veri bekleniyor</small>`}</td></tr>`; }).join("")}</tbody></table><div class="small dim" style="margin-top:6px">Emir değil, koşullu senaryo. Veri saatinde ilk 15 dk işlem açma. Sanal hesap.</div></div>` : ""}
    <div class="mh-card"><h3>Bugünün takvimi</h3>${b.events.length ? `<table class="tbl"><thead><tr><th>Saat</th><th>Ülke</th><th>Olay</th><th>Etki</th><th>Beklenti</th><th>Önceki</th><th>Gerçekleşen</th></tr></thead><tbody>${b.events.map((r) => `<tr class="${r.released ? "" : ""}"><td><b>${esc(r.time)}</b></td><td>${esc(r.ctry)}</td><td>${esc(r.title)}<br><small class="dim">${esc(r.cat)}</small></td><td>${imp(r.impact)}</td><td>${esc(r.forecast || "—")}</td><td>${esc(r.previous || "—")}</td><td>${r.actual ? `<b class="${r.surprise === "üstünde" ? "up" : r.surprise === "altında" ? "dn" : ""}">${esc(r.actual)}</b>` : `<span class="dim">bekleniyor</span>`}</td></tr>`).join("")}</tbody></table>` : `<div class="dim">Bugün Yüksek/Orta etkili olay yok ya da takvim alınamadı.</div>`}</div>
    <div class="bl-cols"><div class="mh-card"><h3>Kısa vadeli plan (bugün / gün içi)</h3>${b.short_plan.length ? b.short_plan.map((x) => `<div class="bl-ln ${x.startsWith("  ") ? "sub" : ""}">${esc(x.trim())}</div>`).join("") : `<div class="dim">Bugün için işlem planı gerektiren olay yok.</div>`}</div>
    <div class="mh-card"><h3>Uzun vadeli bakış (hafta / ay)</h3><div class="bl-ln"><b>${esc(b.long.bias)}</b></div>${b.long.themes.map((t) => `<div class="bl-ln">• ${esc(t)}</div>`).join("")}${b.long.ahead.length ? `<h4 style="margin:12px 0 4px">Önümüzdeki 7 gün · yüksek etkili</h4>${b.long.ahead.map((a) => `<div class="bl-ln sub">${esc(a.date)} ${esc(a.time)} · ${esc(a.ctry)} · ${esc(a.title)} <span class="dim">(beklenti ${esc(a.forecast || "—")}, önceki ${esc(a.previous || "—")})</span></div>`).join("")}` : ""}</div></div>
    ${b.plan.length ? `<div class="mh-card"><h3>Piyasa bazında senaryo</h3><div class="bl-mk">${b.plan.map((p) => `<div class="bl-m"><b>${esc(p.market)}</b><div class="small">${esc(p.short)}</div><div class="small dim">${esc(p.long)}</div></div>`).join("")}</div></div>` : ""}
    ${b.events.filter((r) => r.scen_up && Object.keys(r.scen_up).length).slice(0, 8).map((r) => `<div class="mh-card"><h3>${esc(r.time)} · ${esc(r.ctry)} · ${esc(r.title)}</h3><div class="bl-sc"><div><b>Beklenti ÜSTÜ gelirse</b>${Object.entries(r.scen_up).map(([m, v]) => `<span class="${AR[v][0]}">${esc(m)} ${AR[v][1]}</span>`).join("")}</div><div><b>Beklenti ALTI gelirse</b>${Object.entries(r.scen_dn).map(([m, v]) => `<span class="${AR[v][0]}">${esc(m)} ${AR[v][1]}</span>`).join("")}</div></div></div>`).join("")}
    ${b.crew ? `<div class="mh-card"><h3>Bülten ajanları (${b.crew.agents.length})</h3><div class="bl-mk">${b.crew.agents.map((a) => `<div class="bl-m"><b>${esc(a.name)}</b><div class="small dim">${esc(a.job)}</div><div class="small">${esc(a.says)}</div></div>`).join("")}</div></div>
    <div class="mh-card"><h3>Çalışan sistem</h3>${b.crew.system.map((x) => `<div class="bl-ln"><b>${esc(x.k)}:</b> ${esc(x.v)}</div>`).join("")}</div>` : ""}
    <div class="small dim" style="margin:8px 2px">Dosyalar sunucuda <code>backend/bulletins/</code> klasörüne her gün otomatik yazılır (${esc(nm)}.md/.html/.json/.pdf + slayt). Son güncelleme: ${new Date(b.generated * 1000).toLocaleTimeString("tr-TR")}</div>`;
  };
  const poll = async () => { if (!$("#bl-body")) return clearInterval(state.blT);
    const f = $("#bl-live"), cur = $("#bl-d")?.value; let r; try { r = await api(`/bulletin/live?after=${state.blN || 0}`); } catch (e) { return; }
    if (f) { if (!state.blN) f.innerHTML = ""; (r.msgs || []).forEach((m) => { state.blN = Math.max(state.blN || 0, m.id); f.insertAdjacentHTML("beforeend", `<div class="dk-msg2"><b>${new Date(m.t * 1000).toLocaleTimeString("tr-TR")}</b> ${esc(m.text)}</div>`); }); if (!f.children.length) f.innerHTML = `<span class="dim">Nöbette — şimdilik yeni gelişme yok (her ${r.every} sn kontrol).</span>`; f.scrollTop = f.scrollHeight; }
    if (r.sig && state.blSig && r.sig !== state.blSig && cur === $("#bl-d")?.options[0]?.value) { state.blSig = r.sig; state.blN = 0; load(null).then(poll); } else if (r.sig && !state.blSig) state.blSig = r.sig; };
  state.blN = 0; state.blSig = null; clearInterval(state.blT); load(null).then(() => { poll(); state.blT = setInterval(poll, 5000); });
}
async function pageHub() {
  setMain(`<div class="mh"><div class="mh-top" id="dk-top"><span class="dim">canlı fiyat bekleniyor…</span></div>
  <div class="mh-hero"><div><h1>Tüm sayfalar</h1><p>Tüm seçenekler tek yerde. Karta tıkla, aç; ajan ve önerileri sağda gör.</p></div><div class="mh-stats" id="mh-stats"></div><input id="mh-q" class="mh-q" placeholder="Seçenek ara…"></div>
  <div class="mh-body"><div class="mh-opts" id="mh-opts"><div class="dim" style="padding:20px">ajanlar yükleniyor…</div></div>
  <aside class="mh-side"><div id="dk-side"></div><div class="mh-card"><h3><span class="mh-live"></span>Ajanlar canlı konuşuyor</h3><div id="dk-feed" class="dk-feed"><span class="dim">ajanlar yükleniyor…</span></div></div>
  <div class="mh-card"><h3>En güçlü sinyaller</h3><div id="dk-sig" class="dk-sig"><span class="dim">yükleniyor…</span></div></div></aside></div></div>`);
  const D = { sel: "#/overview", after: 0, q: "" }, ACC = ["#38bdf8", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#fb7185", "#60a5fa"];
  const lvl = { ok: "Sağlıklı", warn: "Dikkat", bad: "Sorun", info: "Bilgi", "": "" };
  const nav = () => { const opts = HUB.data?.options || {}, gs = {}, q = D.q.toLowerCase();
    hubOptions().filter((o) => !q || (o.name + " " + (opts[hubKey(o.route)]?.agent || "") + " " + (opts[hubKey(o.route)]?.status || "")).toLowerCase().includes(q)).forEach((o) => (gs[o.group] = gs[o.group] || []).push(o));
    const tot = Object.keys(opts).length, ideas = Object.values(opts).reduce((n, a) => n + (a.ideas?.length || 0), 0), bad = Object.values(opts).filter((a) => a.level === "bad" || a.level === "warn").length;
    const st = $("#mh-stats"); if (st) st.innerHTML = `<div><b>${tot}</b><span>seçenek</span></div><div><b>${tot}</b><span>ajan</span></div><div><b>${ideas}</b><span>öneri</span></div><div><b>${bad}</b><span>dikkat</span></div>`;
    const host = $("#mh-opts"); if (!host) return;
    host.innerHTML = Object.entries(gs).map(([g, its], gi) => { const ac = ACC[gi % ACC.length]; return `<section class="mh-g" style="--ac:${ac}"><div class="mh-gh"><i></i><b>${esc(g)}</b><span>${its.length}</span></div><div class="mh-grid">${its.map((o) => { const a = opts[hubKey(o.route)]; return `<a class="mh-c ${a?.level || ""} ${D.sel === o.route ? "on" : ""}" href="${o.route}" data-r="${o.route}"><div class="mh-ic">${o.icon}</div><div class="mh-t"><b>${esc(o.name)}</b><small>${a ? "🤖 " + esc(a.agent) + " · " + esc(a.role) : "ajan hazırlanıyor"}</small></div><p>${a ? esc(a.status) : ""}</p><div class="mh-f"><span class="mh-d ${a?.level || ""}">${lvl[a?.level || ""] || "—"}</span>${a?.ideas?.length ? `<span class="mh-i">💡 ${a.ideas.length}</span>` : ""}<em>→</em></div></a>`; }).join("")}</div></section>`; }).join("") || `<div class="dim" style="padding:20px">Eşleşen seçenek yok.</div>`;
    host.querySelectorAll(".mh-c").forEach((el) => (el.onmouseenter = () => { if (D.sel !== el.dataset.r) { D.sel = el.dataset.r; host.querySelectorAll(".mh-c.on").forEach((x) => x.classList.remove("on")); el.classList.add("on"); side(); } })); };
  const side = () => { const a = HUB.data?.options?.[hubKey(D.sel)], o = hubOptions().find((x) => x.route === D.sel); if (!$("#dk-side")) return;
    $("#dk-side").innerHTML = a ? `<div class="mh-card mh-sel"><div class="mh-sh"><span class="mh-ic">${o?.icon || ""}</span><div><h3>${o ? esc(o.name) : ""}</h3><div class="dk-ag">🤖 <b>${esc(a.agent)}</b> · ${esc(a.role)}</div></div></div><div class="dk-st">${esc(a.status)}</div>${a.ideas?.length ? `<div class="dk-id"><b>💡 Geliştirme önerileri</b>${a.ideas.map((x) => `<div>• ${esc(x)}</div>`).join("")}</div>` : `<div class="hb-ok">✔ öneri yok</div>`}${a.team ? `<div class="dk-tm">${a.team.map((t) => `<div><b>${esc(t.name)}</b> <span class="dim">${esc(t.title)}</span><br><small>${esc(t.status)}</small></div>`).join("")}</div>` : ""}<a class="btn" href="${D.sel}">Aç →</a></div>` : `<div class="mh-card dim">Bir kartın üstüne gelin: ajanı ve önerileri burada görünür.</div>`; };
  const tick = async () => { if (!$("#dk-feed")) return clearInterval(state.hubT);
    const [q, f, sg] = await Promise.all([api("/live-quotes").catch(() => null), api(`/floor/state?after=${D.after}`).catch(() => null), api("/signals").catch(() => null)]);
    if (!$("#dk-feed")) return;
    const tk = q?.ticks ? Object.entries(q.ticks).slice(0, 14) : [];
    $("#dk-top").innerHTML = tk.length ? tk.map(([k, v]) => `<span class="dk-t ${v.change_pct >= 0 ? "up" : "dn"}"><b>${esc(k.split(":")[1])}</b> ${Number(v.price).toLocaleString("tr-TR", { maximumFractionDigits: 4 })} <i>${v.change_pct >= 0 ? "▲" : "▼"}${Math.abs(v.change_pct || 0).toFixed(2)}%</i></span>`).join("") : `<span class="dim">Canlı fiyat gelmiyor — Finnhub/Twelve Data anahtarı ya da internet gerekli (Ayarlar).</span>`;
    if (f) { const feed = $("#dk-feed"); if (!D.after) feed.innerHTML = ""; (f.messages || []).forEach((m) => { D.after = Math.max(D.after, m.id); feed.insertAdjacentHTML("beforeend", `<div class="dk-msg2"><b>${esc(m.label)}</b>${m.to ? ` → ${esc(m.to)}` : ""}: ${esc(m.text)}</div>`); }); while (feed.children.length > 40) feed.firstChild.remove(); feed.scrollTop = feed.scrollHeight; if (!feed.children.length) feed.innerHTML = `<span class="dim">Ajanlar veri bekliyor (kural: gerçek veri olmadan konuşmazlar).</span>`; }
    const rows = (sg?.signals || []).slice(0, 6);
    $("#dk-sig").innerHTML = rows.length ? rows.map((r) => `<a class="dk-s ${r.action === "AL" ? "up" : "dn"}" href="#/signals"><b>${esc(r.symbol)}</b> ${esc(r.action)} <span class="dim">güven %${Math.round((r.confidence || 0) * (r.confidence <= 1 ? 100 : 1))}</span></a>`).join("") : `<span class="dim">Şu an aktif sinyal yok.</span>`; };
  $("#mh-q").oninput = (e) => { D.q = e.target.value; nav(); };
  await hubLoad(true); nav(); side(); tick(); clearInterval(state.hubT); state.hubT = setInterval(() => { if (!$("#dk-feed")) return clearInterval(state.hubT); tick(); }, 3000);
  clearInterval(state.hubN); state.hubN = setInterval(() => { if (!$("#mh-opts")) return clearInterval(state.hubN); hubLoad(true).then(() => { if (!D.q) nav(); side(); }); }, 30000);
}



/* ---------------------------------------------------------------- İndikatörler (tüm piyasalar) + Kripto Robotu + Kaynaklar */
const IND_GROUPS = [["ma", "Hareketli ortalamalar"], ["osc", "Osilatörler"], ["trend", "Trend"], ["vol", "Volatilite"], ["volume", "Hacim"]];
const sigPill = (l) => `<span class="chg ${l === "AL" || l === "GÜÇLÜ AL" ? "up" : l === "SAT" || l === "GÜÇLÜ SAT" ? "down" : "flat"}">${esc(l)}</span>`;
const fv = (v) => (v == null ? "—" : Math.abs(v) >= 1000 ? num(v, 2) : Math.abs(v) >= 1 ? num(v, 3) : Math.abs(v) >= 0.001 ? num(v, 5) : (+v).toPrecision(3));
function gaugeCard(title, s) {
  if (!s) return `<div class="card"><div class="muted small">${esc(title)}</div><div class="muted">veri yok</div></div>`;
  const t = Math.max(s.total, 1), w = (n) => (n / t * 100).toFixed(1) + "%";
  return `<div class="card"><div class="muted small">${esc(title)}</div><div style="margin:6px 0 10px">${sigPill(s.verdict)}</div>
  <div style="display:flex;height:6px;border-radius:3px;overflow:hidden;background:var(--line)"><i style="width:${w(s.sell)};background:var(--red)"></i><i style="width:${w(s.neutral)};background:var(--muted);opacity:.5"></i><i style="width:${w(s.buy)};background:var(--green)"></i></div>
  <div class="small muted" style="display:flex;justify-content:space-between;margin-top:6px"><span class="down">SAT ${s.sell}</span><span>NÖTR ${s.neutral}</span><span class="up">AL ${s.buy}</span></div></div>`;
}
async function indView(host, market, symbol, tf) {
  host.innerHTML = `<div class="muted" style="padding:14px">Göstergeler hesaplanıyor…</div>`;
  let r; try { r = await api(`/ind?market=${encodeURIComponent(market)}&symbol=${encodeURIComponent(symbol)}&tf=${tf}`); } catch (e) { host.innerHTML = `<div class="card warn">Gerçek veri alınamadığı için göstergeler hesaplanamadı: ${esc(e.message)}</div>`; return; }
  if (!r.ok) { host.innerHTML = `<div class="card warn">${esc(r.reason)}</div>`; return; }
  const S = r.summary, lv = r.levels || {}, pv = lv.pivot || {};
  host.innerHTML = `
  <div class="small muted" style="margin-bottom:8px">${esc(symbol)} · ${tf} · son fiyat <b>${price(r.price)}</b> · kaynak ${esc(r.source)}${r.delayed ? " (gecikmeli/eski)" : ""}${r.simulated ? " · <b class='warn'>SİMÜLASYON</b>" : ""} · ${r.bars} mum</div>
  <div class="grid g4">${gaugeCard("GENEL ÖZET", S.all)}${gaugeCard("Hareketli ortalamalar", S.ma)}${gaugeCard("Osilatörler", S.osc)}${gaugeCard("Trend + Hacim", { buy: S.trend.buy + S.volume.buy, sell: S.trend.sell + S.volume.sell, neutral: S.trend.neutral + S.volume.neutral, total: S.trend.total + S.volume.total, verdict: S.trend.score + S.volume.score > 0.3 ? "AL" : S.trend.score + S.volume.score < -0.3 ? "SAT" : "NÖTR" })}</div>
  ${IND_GROUPS.map(([g, n]) => { const its = r.items.filter((i) => i.group === g); return its.length ? `<div class="sec">${n}</div><div class="card" style="padding:0"><table class="tbl"><tbody>${its.map((i) => `<tr><td style="width:34%"><b>${esc(i.name)}</b></td><td class="mono r" style="width:18%">${fv(i.value)}</td><td style="width:14%">${sigPill(i.label)}</td><td class="small muted">${esc(i.note || "")}</td></tr>`).join("")}</tbody></table></div>` : ""; }).join("")}
  ${Object.keys(pv).length ? `<div class="sec">Pivot seviyeleri (klasik)</div><div class="card"><div class="grid g4">${["S3", "S2", "S1", "P", "R1", "R2", "R3"].map((k) => `<div><div class="muted small">${k}</div><div class="mono ${k[0] === "S" ? "down" : k[0] === "R" ? "up" : ""}">${price(pv[k])}</div></div>`).join("")}</div></div>` : ""}
  ${lv.fib && lv.fib.levels ? `<div class="sec">Fibonacci (${esc(lv.fib.direction === "up" ? "yükseliş" : "düşüş")} dalgası)</div><div class="card"><div class="grid g4">${Object.entries(lv.fib.levels).map(([k, v]) => `<div><div class="muted small">${esc(k)}</div><div class="mono">${price(v)}</div></div>`).join("")}</div></div>` : ""}
  <div class="small muted" style="margin-top:10px">Sinyaller geçmiş fiyattan türetilen matematiksel kurallardır; yatırım tavsiyesi değildir.</div>`;
}


/* ---- Canlı indikatör grafikleri (SVG, bağımlılıksız) ---- */
const CH_COL = { up: "#22c55e", dn: "#ef4444", ema20: "#38bdf8", ema50: "#f59e0b", ema200: "#a78bfa", bb: "#aeaa9e", line: "#38bdf8", sig: "#f59e0b" };
function chScale(vals, h, pad = 6, lo, hi) {
  const xs = vals.filter((x) => x != null); lo = lo ?? Math.min(...xs); hi = hi ?? Math.max(...xs); if (hi === lo) { hi += 1; lo -= 1; }
  return (v) => pad + (1 - (v - lo) / (hi - lo)) * (h - 2 * pad);
}
function chPath(arr, X, Y) { let d = "", on = false; arr.forEach((v, i) => { if (v == null) { on = false; return; } d += (on ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1); on = true; }); return d; }
function chPanel(title, h, body, note) { return `<div class="chp"><div class="chp-t"><b>${title}</b><span class="muted small">${note || ""}</span></div><svg viewBox="0 0 800 ${h}" preserveAspectRatio="none" style="width:100%;height:${h}px;display:block">${body}</svg></div>`; }
function chGrid(h, ys) { return ys.map((y) => `<line x1="0" x2="800" y1="${y}" y2="${y}" stroke="currentColor" opacity=".08"/>`).join(""); }
function chBuild(d) {
  const n = d.c.length, W = 800, bw = Math.max(1.5, W / n * 0.62), X = (i) => (i + 0.5) * W / n;
  const S = d.series, last = (a) => { for (let i = a.length - 1; i >= 0; i--) if (a[i] != null) return a[i]; return null; };
  // fiyat
  const pv = [...d.h, ...d.l, ...(S.bb_up || []), ...(S.bb_lo || [])].filter((x) => x != null), H1 = 300, Y = chScale(pv, H1, 10);
  let candles = ""; for (let i = 0; i < n; i++) { const up = d.c[i] >= d.o[i], c = up ? CH_COL.up : CH_COL.dn; candles += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(d.h[i])}" y2="${Y(d.l[i])}" stroke="${c}"/><rect x="${X(i) - bw / 2}" y="${Math.min(Y(d.o[i]), Y(d.c[i]))}" width="${bw}" height="${Math.max(1, Math.abs(Y(d.o[i]) - Y(d.c[i])))}" fill="${c}"/>`; }
  const bbFill = S.bb_up ? `<path d="${chPath(S.bb_up, X, Y)}" fill="none" stroke="${CH_COL.bb}" stroke-dasharray="4 3" opacity=".7"/><path d="${chPath(S.bb_lo, X, Y)}" fill="none" stroke="${CH_COL.bb}" stroke-dasharray="4 3" opacity=".7"/>` : "";
  const lastP = d.c[n - 1], ly = Y(lastP);
  const price1 = chPanel(`Fiyat · EMA20/50/200 · Bollinger`, H1, `${chGrid(H1, [75, 150, 225])}${bbFill}<path d="${chPath(S.ema200, X, Y)}" fill="none" stroke="${CH_COL.ema200}" stroke-width="1.6"/><path d="${chPath(S.ema50, X, Y)}" fill="none" stroke="${CH_COL.ema50}" stroke-width="1.6"/><path d="${chPath(S.ema20, X, Y)}" fill="none" stroke="${CH_COL.ema20}" stroke-width="1.6"/>${candles}<line x1="0" x2="800" y1="${ly}" y2="${ly}" stroke="${lastP >= d.o[n - 1] ? CH_COL.up : CH_COL.dn}" stroke-dasharray="3 3"/>`, `<span style="color:${CH_COL.ema20}">EMA20</span> <span style="color:${CH_COL.ema50}">EMA50</span> <span style="color:${CH_COL.ema200}">EMA200</span> · son ${price(lastP)}`);
  // hacim
  const vmax = Math.max(...d.v.filter((x) => x != null), 1), H2 = 70;
  const vol = chPanel("Hacim", H2, d.v.map((v, i) => v == null ? "" : `<rect x="${X(i) - bw / 2}" y="${H2 - (v / vmax) * (H2 - 4)}" width="${bw}" height="${(v / vmax) * (H2 - 4)}" fill="${d.c[i] >= d.o[i] ? CH_COL.up : CH_COL.dn}" opacity=".6"/>`).join(""), "");
  // RSI
  const H3 = 110, Yr = chScale([0, 100], H3, 6, 0, 100), rl = last(S.rsi);
  const rsi = chPanel("RSI (14)", H3, `<rect x="0" y="${Yr(100)}" width="800" height="${Yr(70) - Yr(100)}" fill="${CH_COL.dn}" opacity=".08"/><rect x="0" y="${Yr(30)}" width="800" height="${Yr(0) - Yr(30)}" fill="${CH_COL.up}" opacity=".08"/>${chGrid(H3, [Yr(70), Yr(50), Yr(30)])}<path d="${chPath(S.rsi, X, Yr)}" fill="none" stroke="${CH_COL.line}" stroke-width="1.8"/>`, rl == null ? "" : `${num(rl, 1)} · ${rl >= 70 ? "aşırı alım" : rl <= 30 ? "aşırı satım" : "nötr"}`);
  // MACD
  const mv = [...S.macd, ...S.macd_signal, ...S.macd_hist].filter((x) => x != null), H4 = 110, Ym = chScale(mv, H4, 6), y0 = Ym(0);
  const macd = chPanel("MACD (12,26,9)", H4, `${chGrid(H4, [y0])}${S.macd_hist.map((v, i) => v == null ? "" : `<rect x="${X(i) - bw / 2}" y="${Math.min(y0, Ym(v))}" width="${bw}" height="${Math.max(1, Math.abs(Ym(v) - y0))}" fill="${v >= 0 ? CH_COL.up : CH_COL.dn}" opacity=".55"/>`).join("")}<path d="${chPath(S.macd, X, Ym)}" fill="none" stroke="${CH_COL.line}" stroke-width="1.6"/><path d="${chPath(S.macd_signal, X, Ym)}" fill="none" stroke="${CH_COL.sig}" stroke-width="1.6"/>`, last(S.macd_hist) == null ? "" : last(S.macd_hist) >= 0 ? "histogram +" : "histogram −");
  // Stoch
  const Ys = chScale([0, 100], H3, 6, 0, 100), sk = last(S.stoch_k);
  const stoch = chPanel("Stokastik (14,3)", H3, `${chGrid(H3, [Ys(80), Ys(50), Ys(20)])}<path d="${chPath(S.stoch_k, X, Ys)}" fill="none" stroke="${CH_COL.line}" stroke-width="1.6"/><path d="${chPath(S.stoch_d, X, Ys)}" fill="none" stroke="${CH_COL.sig}" stroke-width="1.6"/>`, sk == null ? "" : `%K ${num(sk, 1)}`);
  // ADX
  const av = [...S.adx, ...S.pdi, ...S.mdi].filter((x) => x != null), Ya = chScale(av, H3, 6, 0, Math.max(50, ...av)), ad = last(S.adx);
  const adx = chPanel("ADX / DMI (trend gücü)", H3, `${chGrid(H3, [Ya(25)])}<path d="${chPath(S.pdi, X, Ya)}" fill="none" stroke="${CH_COL.up}"/><path d="${chPath(S.mdi, X, Ya)}" fill="none" stroke="${CH_COL.dn}"/><path d="${chPath(S.adx, X, Ya)}" fill="none" stroke="#eceae6" stroke-width="2"/>`, ad == null ? "" : `ADX ${num(ad, 1)} · ${ad >= 25 ? "güçlü trend" : "zayıf/yatay"}`);
  return price1 + vol + rsi + macd + stoch + adx;
}
async function indCharts(host, market, symbol, tf) {
  host.innerHTML = `<div class="muted" style="padding:10px">Grafikler yükleniyor…</div>`;
  try { const d = await api(`/ind/chart?market=${encodeURIComponent(market)}&symbol=${encodeURIComponent(symbol)}&tf=${tf}&n=120`); if (!host.isConnected) return;
    host.innerHTML = `<div class="sec">Canlı grafikler <span class="muted small">· ${esc(d.source)}${d.delayed ? " (gecikmeli)" : ""}${d.simulated ? " · SİMÜLASYON" : ""} · 20 sn'de bir yenilenir</span></div><div class="card chwrap">${chBuild(d)}</div>`;
  } catch (e) { host.innerHTML = `<div class="card warn">Grafik verisi alınamadı: ${esc(e.message)}</div>`; }
}

/* ---- İndikatör Ajanları: her indikatör bir ajan; canlı çizgi + AL/SAT oyu + ajanlar arası konuşma (2 sn'de bir) ---- */
const IA = { tk: [], key: "", last: {}, tab: "Tümü" };
function iaSpark(a, price) {
  const W = 150, H = 38, L = a.line.filter((x) => x != null); if (L.length < 2) return "";
  const col = a.v > 0 ? "#22c55e" : a.v < 0 ? "#ef4444" : "#aeaa9e", n = a.line.length, X = (i) => (i / (n - 1)) * W;
  const sc = (arr, extra) => { const vals = arr.filter((x) => x != null).concat(extra || []); let lo = Math.min(...vals), hi = Math.max(...vals); if (hi === lo) { hi += 1; lo -= 1; } const pad = (hi - lo) * 0.08; lo -= pad; hi += pad; return (v) => H - ((v - lo) / (hi - lo)) * H; };
  const path = (arr, Y) => arr.map((v, i) => (v == null ? "" : (arr.slice(0, i).some((q) => q != null) && arr[i - 1] != null ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1))).join("");
  let g = "";
  if (a.overlay && price) { const Y = sc(a.line.concat(price)); g += `<path d="${path(price, Y)}" fill="none" stroke="#807c6f" stroke-width="1.2" opacity=".8"/><path d="${path(a.line, Y)}" fill="none" stroke="${col}" stroke-width="1.8"/>`; const ly = Y(a.line[n - 1]); g += `<circle cx="${W}" cy="${ly.toFixed(1)}" r="2.6" fill="${col}"/>`; }
  else { const Y = sc(a.line, a.levels); (a.levels || []).forEach((lv) => (g += `<line x1="0" x2="${W}" y1="${Y(lv).toFixed(1)}" y2="${Y(lv).toFixed(1)}" stroke="#aeaa9e" stroke-dasharray="3 3" opacity=".45"/>`)); g += `<path d="${path(a.line, Y)}" fill="none" stroke="${col}" stroke-width="1.8"/>`; const ly = Y(a.line[n - 1]); g += `<circle cx="${W}" cy="${ly.toFixed(1)}" r="2.6" fill="${col}"/>`; }
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="width:100%;height:${H}px;display:block">${g}</svg>`;
}
function iaLive(cv, d) {
  if (!cv) return; const ctx = cv.getContext("2d"), dpr = Math.min(2, devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight; if (cv.width !== W * dpr) { cv.width = W * dpr; cv.height = H * dpr; } ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const base = d.price_line, tk = IA.tk, all = base.concat(tk.map((x) => x.p)); let lo = Math.min(...all), hi = Math.max(...all); if (hi === lo) { hi += 1; lo -= 1; } const pad = (hi - lo) * 0.1; lo -= pad; hi += pad; const Y = (v) => H - 18 - ((v - lo) / (hi - lo)) * (H - 30);
  const nb = base.length, nt = tk.length, tot = nb + nt, X = (i) => 8 + (i / Math.max(1, tot - 1)) * (W - 110);
  ctx.strokeStyle = "rgba(174,170,158,.15)"; for (let k = 0; k < 4; k++) { const y = 8 + (k * (H - 30)) / 3; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
  ctx.lineWidth = 1.6; ctx.strokeStyle = "#807c6f"; ctx.beginPath(); base.forEach((v, i) => (i ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v)))); ctx.stroke();
  const up = tk.length < 2 || tk[tk.length - 1].p >= tk[0].p, col = up ? "#22c55e" : "#ef4444"; ctx.lineWidth = 2.2; ctx.strokeStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 8; ctx.beginPath(); ctx.moveTo(X(nb - 1), Y(base[nb - 1])); tk.forEach((q, i) => ctx.lineTo(X(nb + i), Y(q.p))); ctx.stroke(); ctx.shadowBlur = 0;
  const lx = X(tot - 1), ly = Y(all[all.length - 1]), pulse = 3 + 2 * Math.abs(Math.sin(Date.now() / 300)); ctx.fillStyle = col; ctx.beginPath(); ctx.arc(lx, ly, pulse, 0, 7); ctx.fill();
  ctx.fillStyle = "#eceae6"; ctx.font = "bold 13px monospace"; ctx.textAlign = "left"; ctx.fillText(num(all[all.length - 1], all[all.length - 1] < 10 ? 4 : 2), Math.min(lx + 8, W - 92), Math.max(14, ly - 6));
  ctx.fillStyle = "#aeaa9e"; ctx.font = "11px sans-serif"; ctx.fillText("◀ son mumlar", 8, H - 4); ctx.textAlign = "right"; ctx.fillText(`canlı akış ▶ ${nt} nokta`, W - 6, H - 4);
}
async function indAgents(host, st) {
  const key = `${st.market}|${st.symbol}|${st.tf}`; if (IA.key !== key) { IA.key = key; IA.tk = []; IA.last = {}; }
  if (!$("#ia-grid")) host.innerHTML = `<div class="sec" style="margin-top:0">🤖 İndikatör Ajanları <span class="muted small" id="ia-src"></span></div>
    <div class="card"><div id="ia-top" class="small"></div><canvas id="ia-cv" style="width:100%;height:150px;display:block;margin:6px 0"></canvas><div id="ia-bar" class="ia-bar"></div></div>
    <div class="ia-cols"><div class="card"><div class="chips" id="ia-tabs" style="margin-bottom:8px"></div><div id="ia-grid" class="ia-grid"></div></div>
    <div class="card"><div class="sec" style="margin-top:0">💬 Ajanlar konuşuyor</div><div id="ia-talk" class="ia-talk"></div></div></div>`;
  let d; try { d = await api(`/ind/agents?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}&n=60`); } catch (e) { $("#ia-top") && ($("#ia-top").innerHTML = `<span class="warn">Ajanlar çalışamadı: ${esc(e.message)}</span>`); return; }
  if (!$("#ia-grid") || IA.key !== key) return;
  const last = IA.tk[IA.tk.length - 1]; if (!last || last.p !== d.price) IA.tk.push({ p: d.price, t: Date.now() }); if (IA.tk.length > 90) IA.tk.shift();
  const t = d.tally, vc = t.verdict.includes("AL") ? "up" : t.verdict.includes("SAT") ? "down" : "flat";
  $("#ia-src").textContent = `· ${d.source}${d.simulated ? " · SİMÜLASYON" : ""}${d.live_px ? " · canlı fiyat" : " · canlı fiyat yok (son mum)"} · 2 sn'de bir`;
  $("#ia-top").innerHTML = `<b>${esc(d.symbol)}</b> <span class="mono">${num(d.price, d.price < 10 ? 4 : 2)}</span> · kurul: <b class="${vc}">${esc(t.verdict)}</b> · ${t.total} ajan: <b class="up">${t.buy} AL</b> · <b class="down">${t.sell} SAT</b> · <b>${t.hold} BEKLE</b>`;
  $("#ia-bar").innerHTML = `<i class="b" style="width:${(t.buy / t.total) * 100}%"></i><i class="h" style="width:${(t.hold / t.total) * 100}%"></i><i class="s" style="width:${(t.sell / t.total) * 100}%"></i>`;
  iaLive($("#ia-cv"), d);
  const groups = ["Tümü", ...new Set(d.agents.map((a) => a.group))]; $("#ia-tabs").innerHTML = groups.map((g) => `<span class="cp ${g === IA.tab ? "on" : ""}" data-g="${esc(g)}">${esc(g)}</span>`).join(""); $("#ia-tabs").querySelectorAll("[data-g]").forEach((c) => (c.onclick = () => { IA.tab = c.dataset.g; indAgents(host, st); }));
  $("#ia-grid").innerHTML = d.agents.filter((a) => IA.tab === "Tümü" || a.group === IA.tab).map((a) => { const ch = IA.last[a.id] != null && IA.last[a.id] !== a.v;
    return `<div class="ia-c ${a.v > 0 ? "b" : a.v < 0 ? "s" : "h"} ${ch || a.flip ? "fl" : ""}" title="${esc(a.say)}"><div class="ia-h"><b>${esc(a.name)}</b><span class="ia-v">${a.vote}</span></div>${iaSpark(a, d.price_line)}<div class="ia-s">${esc(a.say)}</div><div class="ia-m">${a.streak} mumdur ${a.vote}</div></div>`; }).join("");
  d.agents.forEach((a) => (IA.last[a.id] = a.v));
  const tk = $("#ia-talk"), vcol = { AL: "up", SAT: "down", BEKLE: "flat" }; tk.innerHTML = d.talk.map((m) => `<div class="ia-m2 ${m.agent === "KURUL" ? "k" : ""}"><b class="${vcol[m.vote] || (m.vote.includes("AL") ? "up" : m.vote.includes("SAT") ? "down" : "flat")}">${esc(m.agent)} · ${esc(m.vote)}</b><div>${esc(m.text)}</div></div>`).join("");
}
async function pageInd() {
  const st = (state.indSel = state.indSel || { market: "crypto", symbol: "BTC/USDT", tf: "1h" });
  const mk = state.markets.find((m) => m.id === st.market) || state.markets[0];
  const insList = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === mk.id)?.instruments || []).catch(() => []);
  setMain(`<div class="page-head"><div><h2>İndikatörler · tüm piyasalar</h2><div class="muted">95+ gösterge, hepsi ücretsiz: hareketli ortalamalar (DEMA, TEMA, KAMA, ALMA…), osilatörler (TSI, KST, Connors RSI, Fisher…), trend (ADX/DMI, Vortex, Chandelier…), volatilite, hacim (Klinger, CVD, NVI…), pivot ve Fibonacci</div></div></div>
  <div class="chips">${state.markets.map((m) => `<span class="cp ${m.id === st.market ? "on" : ""}" data-m="${esc(m.id)}">${esc(m.short || m.name)}</span>`).join("")}</div>
  <div style="display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 12px"><select id="ind-sym" class="inp" style="min-width:200px">${insList.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)} — ${esc(i.name)}</option>`).join("")}</select>
  <div class="chips" style="margin:0">${["15m", "1h", "4h", "1d"].map((t) => `<span class="cp ${t === st.tf ? "on" : ""}" data-tf="${t}">${t}</span>`).join("")}</div></div><div id="ind-ag"></div><div id="ind-charts"></div><div id="ind-host"></div>`);
  if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) st.symbol = insList[0].symbol;
  document.querySelectorAll("[data-m]").forEach((c) => (c.onclick = () => { st.market = c.dataset.m; st.symbol = ""; pageInd(); }));
  document.querySelectorAll("[data-tf]").forEach((c) => (c.onclick = () => { st.tf = c.dataset.tf; pageInd(); }));
  $("#ind-sym").onchange = (e) => { st.symbol = e.target.value; indCharts($("#ind-charts"), st.market, st.symbol, st.tf); indView($("#ind-host"), st.market, st.symbol, st.tf); };
  indAgents($("#ind-ag"), st); clearInterval(state.indA); state.indA = setInterval(() => { if (state.route !== "#/ind") return clearInterval(state.indA); indAgents($("#ind-ag"), st); }, 2000);
  indCharts($("#ind-charts"), st.market, st.symbol, st.tf);
  indView($("#ind-host"), st.market, st.symbol, st.tf);
  clearInterval(state.indT); state.indT = setInterval(() => { if (state.route !== "#/ind") return clearInterval(state.indT); indCharts($("#ind-charts"), st.market, st.symbol, st.tf); }, 20000);
}

const CRY_TABS = [["genel", "Genel"], ["boga", "🐂 Boğa / Ayı 🐻"], ["ind", "İndikatörler"], ["turev", "Türev & Zincir"], ["robot", "Robot"], ["kaynak", "Veri kaynakları"]];
async function pageCrypto() {
  const tab = (state.cryTab = state.cryTab || "genel");
  setMain(`<div class="page-head"><div><h2>Kripto Robotu <span class="bdg warn">SANAL · paper</span></h2><div class="muted">İndikatör + türev (fonlama, long/short, taker) + duygu (Korku/Açgözlülük) → AL / SAT / BEKLE. Gerçek emir yok.</div></div>
  <div><button class="btn" id="cr-scan">Şimdi tara</button></div></div>
  <div class="tabs">${CRY_TABS.map(([k, n]) => `<a class="tab ${tab === k ? "active" : ""}" href="#" data-t="${k}" style="text-decoration:none">${n}</a>`).join("")}</div><div id="cr-body"><div class="muted" style="padding:14px">Yükleniyor…</div></div>`);
  document.querySelectorAll("[data-t]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); state.cryTab = a.dataset.t; pageCrypto(); }));
  $("#cr-scan").onclick = async () => { $("#cr-scan").disabled = true; try { await api("/crypto/scan", { method: "POST", body: {} }); toast("Tarama tamamlandı", "ok"); } catch (e) { toast(e.message, "err"); } pageCrypto(); };
  const body = $("#cr-body");
  clearInterval(state.arenaT);
  try { await ({ genel: cryGenel, boga: cryArena, ind: cryInd, turev: cryTurev, robot: cryRobot, kaynak: crySources }[tab])(body); } catch (e) { body.innerHTML = `<div class="card warn">${esc(e.message)}</div>`; }
  clearTimeout(state.pageTimer);
  if (tab !== "kaynak") state.pageTimer = setTimeout(() => state.route === "#/crypto" && state.cryTab === tab && tab !== "boga" && !document.activeElement?.closest?.("#cr-body input,#cr-body select") && pageCrypto(), 30000);
}
function cryRow(r) {
  const d = r.derivs || {};
  return `<tr class="row" data-sym="${esc(r.symbol)}"><td><b>${esc(r.symbol.replace("/USDT", ""))}</b><div class="small muted">${esc(r.name)}</div></td>
   <td class="mono r" data-px="crypto:${esc(r.symbol)}">${price(r.price)}</td><td class="r">${r.change_24h == null ? "—" : `<span class="chg ${cls(r.change_24h) === "up" ? "up" : cls(r.change_24h) === "down" ? "down" : "flat"}">${pct(r.change_24h)}</span>`}</td>
   <td>${r.signal === "AL" || r.signal === "SAT" ? sigPill(r.signal) : `<span class="chg flat">${esc(r.signal)}</span>`}</td><td class="mono r">${r.confidence ? "%" + r.confidence : "—"}</td>
   <td>${r.ind?.h1 ? sigPill(r.ind.h1.verdict) : "—"}</td><td>${r.ind?.d1 ? sigPill(r.ind.d1.verdict) : "—"}</td>
   <td class="mono r">${d.funding_pct != null ? num(d.funding_pct, 4) + "%" : "—"}</td><td class="mono r">${d.long_short != null ? num(d.long_short, 2) : "—"}</td></tr>`;
}
async function cryGenel(body) {
  const [g, s] = await Promise.all([api("/crypto/global"), api("/crypto/status")]);
  const fg = g.fear_greed, m = g.market, fc = fg ? (fg.value <= 25 ? "down" : fg.value >= 75 ? "up" : "") : "";
  const big = (v) => (v == null ? "—" : v >= 1e12 ? num(v / 1e12, 2) + " T$" : v >= 1e9 ? num(v / 1e9, 1) + " Mr$" : num(v / 1e6, 0) + " Mn$");
  body.innerHTML = `
  <div class="grid g4">
   <div class="card"><div class="muted small">Korku / Açgözlülük</div><div style="font-size:30px;font-weight:700" class="${fc}">${fg ? fg.value : "—"}</div><div class="small muted">${fg ? esc(fg.label) + (fg.prev != null ? " · dün " + fg.prev : "") : esc(g.errors?.fng || "veri yok")}</div></div>
   <div class="card"><div class="muted small">Toplam piyasa değeri</div><div style="font-size:22px;font-weight:700">${m ? big(m.market_cap) : "—"}</div><div class="small ${cls(m?.mcap_change_24h)}">${m ? pct(m.mcap_change_24h) + " (24s)" : esc(g.errors?.paprika || "")}</div></div>
   <div class="card"><div class="muted small">BTC dominansı</div><div style="font-size:22px;font-weight:700">${m?.btc_dominance != null ? "%" + num(m.btc_dominance, 1) : "—"}</div><div class="small muted">24s hacim ${m ? big(m.volume_24h) : "—"}</div></div>
   <div class="card"><div class="muted small">BTC ağ ücreti (mempool)</div><div style="font-size:22px;font-weight:700">${g.mempool ? g.mempool.fastestFee + " sat/vB" : "—"}</div><div class="small muted">${g.mempool ? "yarım saat " + g.mempool.halfHourFee + " · saat " + g.mempool.hourFee : esc(g.errors?.mempool || "")}</div></div></div>
  <div class="sec">Robot kararı · ${s.counts.AL} AL · ${s.counts.SAT} SAT · ${s.counts.BEKLE} BEKLE${s.counts["VERİ YOK"] ? " · " + s.counts["VERİ YOK"] + " veri yok" : ""}</div>
  <div class="card" style="padding:0;overflow:auto"><table class="tbl"><thead><tr><th>Coin</th><th class="r">Fiyat</th><th class="r">24s</th><th>Karar</th><th class="r">Güven</th><th>1s ind.</th><th>1g ind.</th><th class="r">Fonlama</th><th class="r">L/S</th></tr></thead>
   <tbody>${s.rows.length ? s.rows.map(cryRow).join("") : `<tr><td colspan="9" class="muted" style="padding:16px">İlk tarama bekleniyor (≈${s.stats.scan_sec} sn)…</td></tr>`}</tbody></table></div>
  ${s.rows.some((r) => r.error) ? `<div class="small warn" style="margin-top:8px">Bazı coinlerde gerçek veri alınamadı: ${esc(s.rows.find((r) => r.error).error)}</div>` : ""}
  ${g.chains?.length ? `<div class="sec">DeFi · en yüksek TVL zincirleri (DefiLlama)</div><div class="card"><div class="grid g4">${g.chains.slice(0, 8).map((c) => `<div><div class="muted small">${esc(c.name)}</div><div class="mono">${big(c.tvl)}</div></div>`).join("")}</div></div>` : ""}
  <div class="small muted" style="margin-top:10px">Satıra dokun → o coinin tüm göstergeleri. Puan = indikatör (%60) + türev (%25) + duygu (%15); veri gelmeyen bileşen puandan çıkar.</div>`;
  body.querySelectorAll("tr[data-sym]").forEach((tr) => (tr.onclick = () => { state.cryInd = tr.dataset.sym; state.cryTab = "ind"; pageCrypto(); }));
}
/* 🐂 Boğa / Ayı arenası: 3D akışlı iki seçenek + sanal AL/SAT */
const ARENA = { sym: "BTC/USDT", usdt: 500 };
async function cryArena(body) {
  const coins = (await api("/markets").then((x) => (x.markets || x).find((m) => m.id === "crypto").instruments)).map((i) => i.symbol);
  body.innerHTML = `<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;align-items:center"><select id="ar-sym" class="inp" style="min-width:160px">${coins.map((s) => `<option ${s === ARENA.sym ? "selected" : ""}>${esc(s)}</option>`).join("")}</select><span class="small dim" id="ar-t"></span></div><div id="ar-host"><div class="muted" style="padding:14px">Boğa/Ayı hesaplanıyor…</div></div>`;
  const sy = $("#ar-sym"); if (!sy) return; sy.onchange = (e) => { ARENA.sym = e.target.value; arenaLoad(); };
  arenaLoad(); state.arenaT = setInterval(() => (state.route === "#/crypto" && state.cryTab === "boga" ? arenaLoad() : clearInterval(state.arenaT)), 20000);
}
async function arenaLoad() {
  const h = $("#ar-host"); if (!h) return;
  if (h.querySelector(".ar-card") && (h.matches(":hover") || h.contains(document.activeElement))) return; // kullanıcı etkileşirken yeniden çizme
  let a; try { a = await api("/crypto/arena?symbol=" + encodeURIComponent(ARENA.sym)); } catch (e) { h.innerHTML = `<div class="card warn">${esc(e.message)}</div>`; return; }
  const bp = Math.round(a.power * 100), kc = a.kind;
  const arrows = (c, n) => Array.from({ length: n }, (_, i) => `<i class="ar-p ${c}" style="left:${8 + i * (84 / n)}%;animation-delay:${(i * 0.37) % 2}s"></i>`).join("");
  const li = (arr, e) => (arr.length ? arr.map((x) => `<li>${esc(x)}</li>`).join("") : `<li class="dim">${e}</li>`);
  h.innerHTML = `${a.simulated ? `<div class="banner sim" style="margin-bottom:8px">SİMÜLASYON verisi — gerçek piyasa verisi değil; işlem yine de yalnız sanal.</div>` : ""}
  <div class="ar-top"><div class="ar-v ${kc}">${esc(a.verdict)}</div><div class="small muted">${esc(a.symbol)} · güncel ${price(a.price)} · analiz: <b>${esc(a.action || "—")}</b>${a.confidence != null ? " · güven %" + Math.round(a.confidence * (a.confidence <= 1 ? 100 : 1)) : ""}</div></div>
  <div class="ar-meter"><div class="ar-bull" style="width:${bp}%">🐂 %${bp}</div><div class="ar-bear" style="width:${100 - bp}%">%${100 - bp} 🐻</div></div>
  <div class="ar-scene"><div class="ar-3d">
   <div class="ar-card bull ${a.winner === "bull" ? "win" : ""}"><div class="ar-h">🐂 BOĞA <small>yükseliş tezi</small></div><div class="ar-flow">${arrows("up", 7)}</div><ul>${li(a.bull, "Boğa lehine güçlü motor yok")}</ul>
     <button class="btn ar-btn up" id="ar-buy">▲ BOĞA: AL (sanal)</button></div>
   <div class="ar-card bear ${a.winner === "bear" ? "win" : ""}"><div class="ar-h">🐻 AYI <small>düşüş tezi</small></div><div class="ar-flow">${arrows("down", 7)}</div><ul>${li(a.bear, "Ayı lehine güçlü motor yok")}</ul>
     <button class="btn ar-btn down" id="ar-sell">▼ AYI: SAT / POZİSYONU KAPAT</button></div></div></div>
  <div class="card" style="margin-top:12px"><label class="small muted">İşlem tutarı (USDT, sanal)<input class="inp" id="ar-amt" type="number" min="10" step="10" value="${ARENA.usdt}" style="max-width:160px;display:block"></label>
   <div class="small dim" style="margin-top:6px">AL: analiz planındaki stop/hedefle sanal long açar (plan yoksa %2 stop / %4 hedef). SAT: o coindeki açık sanal pozisyonu kapatır. Gerçek emir gönderilmez, açığa satış yoktur.</div><div id="ar-msg" class="small" style="margin-top:6px"></div></div>
  <div class="sec">Canlı Türkçe yorum</div><div class="card">${a.commentary.map((x) => `<div class="find"><span class="tag info">yorum</span><div>${esc(x)}</div></div>`).join("")}${a.devil.length ? `<div class="small muted" style="margin-top:6px"><b>Şeytanın avukatı:</b> ${a.devil.map(esc).join(" · ")}</div>` : ""}</div>
  <div class="small dim" style="margin-top:8px">${esc(a.note)} · ${new Date(a.ts * 1000).toLocaleTimeString("tr-TR")} · 20 sn'de bir yenilenir</div>`;
  const arT = $("#ar-t"); if (arT) arT.textContent = "canlı · " + new Date().toLocaleTimeString("tr-TR");
  const go = async (side) => { ARENA.usdt = +$("#ar-amt").value; const m = $("#ar-msg"); m.textContent = "Gönderiliyor…"; try { const r = await api("/crypto/trade", { method: "POST", body: { symbol: ARENA.sym, side, usdt: ARENA.usdt } }); m.innerHTML = `<span class="up">${esc(r.msg)}</span>${r.warn ? `<div class="warn">${esc(r.warn)}</div>` : ""}`; toast(r.msg, "ok"); } catch (e) { m.innerHTML = `<span class="down">${esc(e.message)}</span>`; toast(e.message, "err"); } };
  $("#ar-buy").onclick = () => go("BUY"); $("#ar-sell").onclick = () => go("SELL");
}
async function cryInd(body) {
  const sel = (state.cryIndSel = state.cryIndSel || { symbol: state.cryInd || "BTC/USDT", tf: "1h" }); if (state.cryInd) { sel.symbol = state.cryInd; state.cryInd = null; }
  const coins = state.markets.find((m) => m.id === "crypto") ? (await api("/markets").then((x) => (x.markets || x).find((m) => m.id === "crypto").instruments)) : [];
  body.innerHTML = `<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:12px"><select id="cri-sym" class="inp" style="min-width:180px">${coins.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === sel.symbol ? "selected" : ""}>${esc(i.symbol)}</option>`).join("")}</select>
  <div class="chips" style="margin:0">${["15m", "1h", "4h", "1d"].map((t) => `<span class="cp ${t === sel.tf ? "on" : ""}" data-tf="${t}">${t}</span>`).join("")}</div></div><div id="cri-host"></div>`;
  const draw = () => indView($("#cri-host"), "crypto", sel.symbol, sel.tf);
  $("#cri-sym").onchange = (e) => { sel.symbol = e.target.value; draw(); };
  body.querySelectorAll("[data-tf]").forEach((c) => (c.onclick = () => { sel.tf = c.dataset.tf; body.querySelectorAll("[data-tf]").forEach((x) => x.classList.toggle("on", x === c)); draw(); }));
  draw();
}
async function cryTurev(body) {
  const s = await api("/crypto/status"), rows = s.rows.filter((r) => r.derivs);
  const fn = (v, d = 2, suf = "") => (v == null ? "—" : num(v, d) + suf);
  body.innerHTML = `<div class="card" style="padding:0;overflow:auto"><table class="tbl"><thead><tr><th>Coin</th><th class="r">Fonlama (8s)</th><th class="r">Baz (vadeli−spot)</th><th class="r">Açık pozisyon Δ (${rows[0]?.derivs?.oi_window_h || 24}s)</th><th class="r">Long/Short</th><th class="r">Long hesap %</th><th class="r">Taker al/sat</th><th>Yorum</th></tr></thead><tbody>
  ${rows.map((r) => { const d = r.derivs, note = d.funding > 0.0005 ? "kalabalık long → düzeltme riski" : d.funding < -0.0002 ? "kalabalık short → sıkışma ihtimali" : "dengeli"; return `<tr><td><b>${esc(r.symbol.replace("/USDT", ""))}</b></td><td class="mono r ${d.funding > 0.0005 ? "down" : d.funding < -0.0002 ? "up" : ""}">${fn(d.funding_pct, 4, "%")}</td><td class="mono r">${fn(d.basis_pct, 3, "%")}</td><td class="mono r ${cls(d.oi_change_pct)}">${fn(d.oi_change_pct, 2, "%")}</td><td class="mono r">${fn(d.long_short, 2)}</td><td class="mono r">${fn(d.long_pct, 1)}</td><td class="mono r ${d.taker_ratio > 1.1 ? "up" : d.taker_ratio < 0.9 ? "down" : ""}">${fn(d.taker_ratio, 2)}</td><td class="small muted">${note}</td></tr>`; }).join("") || `<tr><td colspan="8" class="muted" style="padding:16px">Türev verisi alınamadı${s.errors?.["derivs:last"] ? ": " + esc(s.errors["derivs:last"]) : ""}. Binance Futures'a bağlanılamıyor olabilir (bazı ülke/ağlarda kapalı).</td></tr>`}</tbody></table></div>
  <div class="small muted" style="margin-top:10px">Fonlama yüksekse long'lar short'lara ödeme yapar (aşırı iyimserlik); negatifse tersi. Açık pozisyon artışı + fiyat artışı trendi doğrular. Bunlar karşıt göstergelerdir, tek başına işlem nedeni değildir.</div>`;
}
async function cryRobot(body) {
  const s = await api("/crypto/status"), c = s.config, st = s.stats;
  body.innerHTML = `
  <div class="grid g2">
   <div class="card"><h3>Robot ayarları (yalnız sanal)</h3>
    <label class="row" style="display:flex;gap:10px;align-items:center;margin:8px 0"><input type="checkbox" id="cf-en" ${c.enabled ? "checked" : ""}> <b>Otomatik sanal işlem açık</b></label>
    <div class="grid g2"><label class="small muted">Bütçe (USDT)<input class="inp" id="cf-bud" type="number" min="100" value="${c.budget}"></label>
    <label class="small muted">Min. güven %<input class="inp" id="cf-conf" type="number" min="50" max="95" value="${c.min_conf}"></label>
    <label class="small muted">En çok açık pozisyon<input class="inp" id="cf-max" type="number" min="1" max="10" value="${c.max_open}"></label>
    <label class="small muted">Zaman dilimi<select class="inp" id="cf-tf">${["15m", "1h", "4h", "1d"].map((t) => `<option ${t === c.tf ? "selected" : ""}>${t}</option>`).join("")}</select></label>
    <label class="small muted">Aynı coine bekleme (dk)<input class="inp" id="cf-cd" type="number" min="5" value="${c.cooldown_min}"></label></div>
    <div style="display:flex;gap:16px;margin:10px 0"><label><input type="checkbox" id="cf-dv" ${c.use_derivs ? "checked" : ""}> türev verisi</label><label><input type="checkbox" id="cf-se" ${c.use_sentiment ? "checked" : ""}> duygu endeksi</label></div>
    <button class="btn primary" id="cf-save">Kaydet</button>
    <div class="small muted" style="margin-top:10px">Robot AL derse bile işlem, ana analiz motorunun risk kapılarından (kill switch, veri tazeliği, stop/hedef planı, pozisyon büyüklüğü) geçerse açılır. Stop/hedef paper hesapta otomatik uygulanır. Güçlü SAT sinyalinde robotun kendi pozisyonu kapanır. Gerçek emir gönderilmez.</div></div>
   <div class="card"><h3>Durum</h3><dl class="kv"><dt>Otomatik işlem</dt><dd>${c.enabled ? '<span class="up">AÇIK</span>' : "kapalı (yalnız sinyal)"}</dd><dt>Tarama</dt><dd>${st.cycles} tur · son ${st.age_s != null ? Math.round(st.age_s) + " sn önce" : "—"} · ${st.last_ms} ms</dd><dt>Kullanılan bütçe</dt><dd>${num(s.used_budget, 2)} / ${num(c.budget, 0)}</dd><dt>Açık robot pozisyonu</dt><dd>${s.positions.length}</dd>${st.last_err ? `<dt>Hata</dt><dd class="warn">${esc(st.last_err)}</dd>` : ""}</dl>
    ${s.positions.length ? `<table class="tbl" style="margin-top:8px"><tbody>${s.positions.map((p) => `<tr><td><b>${esc(p.symbol)}</b></td><td class="mono r">${fv(p.qty)}</td><td class="mono r">${price(p.entry)}</td><td class="small muted">stop ${price(p.stop)} · hedef ${price(p.target)}</td></tr>`).join("")}</tbody></table>` : ""}</div></div>
  <div class="sec">Sinyal gerekçeleri</div>
  ${s.rows.filter((r) => r.signal === "AL" || r.signal === "SAT").map((r) => `<details class="more" open><summary>${esc(r.symbol)} · ${sigPill(r.signal)} güven %${r.confidence} · puan ${num(r.score, 2)}</summary><div class="inner"><ul style="margin:6px 0 0 18px">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>${r.plan ? `<div class="small muted" style="margin-top:6px">Plan: giriş ${price(r.plan.entry)} · stop ${price(r.plan.stop)} (1,5×ATR) · hedef ${price(r.plan.target)} (3×ATR) · R/R ${r.plan.rr}</div>` : ""}</div></details>`).join("") || `<div class="card muted">Şu an AL/SAT çıkaran coin yok — hepsi BEKLE.</div>`}
  <div class="sec">Robot günlüğü</div><div class="card">${s.log.length ? s.log.map((l) => `<div class="find"><span class="tag ${l.kind === "open" ? "info" : l.kind === "error" ? "block" : "warn"}">${esc(l.kind)}</span><div>${esc(l.msg)}<div class="small dim">${ago(l.ts)}</div></div></div>`).join("") : `<div class="muted">Henüz kayıt yok.</div>`}</div>`;
  $("#cf-save").onclick = async () => {
    try { await api("/crypto/config", { method: "POST", body: { enabled: $("#cf-en").checked, budget: +$("#cf-bud").value, min_conf: +$("#cf-conf").value, max_open: +$("#cf-max").value, tf: $("#cf-tf").value, cooldown_min: +$("#cf-cd").value, use_derivs: $("#cf-dv").checked, use_sentiment: $("#cf-se").checked } }); toast("Kripto robotu ayarları kaydedildi", "ok"); pageCrypto(); } catch (e) { toast(e.message, "err"); }
  };
}
const SRC_ST = { reachable: ["on", "ulaşılıyor"], unreachable: ["off", "ulaşılamadı"], http_error: ["warn", "HTTP hata"], manual_review: ["off", "elle kontrol"], key_set: ["on", "anahtar tanımlı"], key_missing: ["warn", "anahtar yok"] };
const SRC_CAT = { crypto_exchange: "Kripto borsaları", crypto_exchange_country: "Kripto borsaları · ülke", crypto_derivatives: "Kripto türev", crypto_market: "Kripto piyasa", crypto_onchain: "Zincir / DeFi", central_bank: "Merkez bankaları", fx_rates: "Döviz kurları", macro: "Makro", government: "Devlet", derivatives_positioning: "Pozisyon (COT)", countries: "Ülkeler", calendar: "Takvim / tatiller", key_free: "🔑 Ücretsiz anahtar gerekenler", news: "Haber", equity_fx: "Hisse / FX", regulation: "Mevzuat", regulation_filings: "SEC / bildirim", statistics: "İstatistik", geopolitics: "Jeopolitik" };
async function crySources(body) {
  const cat = await api("/sources/catalog"), chk = state.srcCheck || {}, f = state.srcCat || "";
  const rows = cat.global_sources.filter((x) => !f || x.category === f);
  body.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap"><div class="chips" style="margin:0"><span class="cp ${!f ? "on" : ""}" data-c="">Tümü (${cat.global_sources.length})</span>${cat.categories.map((c) => `<span class="cp ${f === c ? "on" : ""}" data-c="${esc(c)}">${esc(SRC_CAT[c] || c)}</span>`).join("")}</div><button class="btn" id="src-chk">Bağlantıyı kontrol et</button></div>
  <div class="card" style="padding:0;overflow:auto;margin-top:10px"><table class="tbl"><thead><tr><th>Kaynak</th><th>Bölge</th><th>Erişim</th><th>Durum / anahtar</th><th>Not</th></tr></thead><tbody>${rows.map((x) => { const c = chk[x.id], s = c ? SRC_ST[c.status] || ["off", c.status] : null; return `<tr><td><b>${esc(x.name)}</b><div class="small muted">${esc(SRC_CAT[x.category] || x.category)}</div></td><td class="small">${esc(x.region)}</td><td class="small">${esc(x.free_status)}</td><td>${x.key_required ? `${bdg(x.key_status === "tanımlı" ? "on" : "warn", "anahtar " + x.key_status)}<div class="small" style="margin-top:4px"><a href="${esc(x.signup_url)}" target="_blank" rel="noopener">ücretsiz anahtar al ↗</a><br><span class="mono muted">.env: ${esc(x.env_key)}</span></div>` : ""}${s ? bdg(s[0], s[1] + (c.ms ? " · " + c.ms + " ms" : "")) : (x.key_required ? "" : `<span class="muted small">${x.api_url ? "denenmedi" : "portal"}</span>`)}</td><td class="small muted">${esc(x.notes)}${x.portal_url ? ` <a href="${esc(x.portal_url)}" target="_blank" rel="noopener">portal</a>` : ""}</td></tr>`; }).join("")}</tbody></table></div>
  <div class="small muted" style="margin-top:10px">Tüm ülkeler (200+) için canlı liste ve ekonomi göstergeleri: <a href="#/countries">Dünya Ülkeleri</a>.</div><details class="more"><summary>Ülke açık veri portalları (${cat.country_portals.length}) — yalnız liste, API doğrulanmadı</summary><div class="inner"><div class="grid g4">${cat.country_portals.map((c) => `<a href="${esc(c.portal_url)}" target="_blank" rel="noopener" class="small">${esc(c.country_code)} · ${esc(c.country)}</a>`).join("")}</div></div></details>
  <div class="small muted" style="margin-top:10px">${esc(cat.warning)}</div>`;
  body.querySelectorAll("[data-c]").forEach((c) => (c.onclick = () => { state.srcCat = c.dataset.c; crySources(body); }));
  $("#src-chk").onclick = async () => { $("#src-chk").disabled = true; $("#src-chk").textContent = "Kontrol ediliyor…"; try { const r = await api("/sources/check", { method: "POST", body: {} }); state.srcCheck = Object.fromEntries(r.results.map((x) => [x.id, x])); toast(`${r.summary.reachable} ulaşılıyor · ${r.summary.unreachable} ulaşılamadı · ${r.summary.http_error} HTTP hata · ${r.summary.key_set} anahtar tanımlı · ${r.summary.key_missing} anahtar yok`, "ok"); } catch (e) { toast(e.message, "err"); } crySources(body); };
}


/* ---------------------------------------------------------------- Dünya Ülkeleri (World Bank · tüm ekonomiler) */
const fmtInd = (i) => (i.value == null ? "—" : i.kind === "pct" ? num(i.value, 2) + "%" : i.kind === "usd" ? (i.value >= 1e12 ? num(i.value / 1e12, 2) + " Tr$" : i.value >= 1e9 ? num(i.value / 1e9, 1) + " Mr$" : i.value >= 1e6 ? num(i.value / 1e6, 1) + " Mn$" : num(i.value, 0) + " $") : i.kind === "int" ? (i.value >= 1e9 ? num(i.value / 1e9, 2) + " Mr" : i.value >= 1e6 ? num(i.value / 1e6, 1) + " Mn" : num(i.value, 0)) : num(i.value, 3));
async function pageCountries() {
  const st = (state.ctry = state.ctry || { q: "", region: "", sel: "TR" });
  setMain(`<div class="page-head"><div><h2>Dünya Ülkeleri</h2><div class="muted">Tüm ekonomiler · World Bank (ücretsiz, anahtarsız) · makro göstergeler, resmî tatiller, açık veri portalı</div></div></div><div class="muted" style="padding:14px">Ülke listesi yükleniyor…</div>`);
  let r; try { r = await api("/countries"); } catch (e) { setMain(`<div class="page-head"><div><h2>Dünya Ülkeleri</h2></div></div><div class="card warn">${esc(e.message)}</div>`); return; }
  const regions = [...new Set(r.countries.map((c) => c.region))].sort();
  setMain(`<div class="page-head"><div><h2>Dünya Ülkeleri <span class="bdg on">${r.count} ülke/ekonomi</span></h2><div class="muted">${esc(r.source)} · satıra dokun → göstergeler ve tatiller</div></div></div>
  <div class="grid g2" style="align-items:start">
   <div><div class="search"><span>🔍</span><input id="ct-q" placeholder="Ülke, başkent veya kod ara" value="${esc(st.q)}" autocomplete="off"></div>
   <div class="chips"><span class="cp ${!st.region ? "on" : ""}" data-r="">Tümü</span>${regions.map((x) => `<span class="cp ${st.region === x ? "on" : ""}" data-r="${esc(x)}">${esc(x)}</span>`).join("")}</div>
   <div class="mlist" id="ct-list" style="max-height:640px;overflow:auto"></div></div>
   <div id="ct-prof"><div class="card muted">Bir ülke seç.</div></div></div>`);
  const draw = () => { const q = $("#ct-q").value.toLowerCase(); st.q = $("#ct-q").value;
    const rows = r.countries.filter((c) => (!st.region || c.region === st.region) && (!q || (c.name + " " + c.iso2 + " " + c.iso3 + " " + c.capital).toLowerCase().includes(q)));
    $("#ct-list").innerHTML = rows.map((c) => `<a class="mrow ${c.iso2 === st.sel ? "sel" : ""}" href="#" data-i="${c.iso2}"><div><div class="sym">${esc(c.name)}</div><div class="nm">${esc(c.capital || "—")} · ${esc(c.region)}</div></div><div class="px mono">${c.iso2}</div><div class="act small muted">${esc((c.income || "").replace(" income", ""))}</div></a>`).join("") || `<div class="muted" style="padding:16px">Sonuç yok.</div>`;
    $("#ct-list").querySelectorAll("[data-i]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); st.sel = a.dataset.i; draw(); prof(); })); };
  const prof = async () => {
    const host = $("#ct-prof"); host.innerHTML = `<div class="card muted">Göstergeler alınıyor…</div>`;
    try {
      const p = await api("/countries/profile?iso=" + st.sel), c = p.country;
      host.innerHTML = `<div class="card"><h3>${esc(c.name)} <span class="muted small">${c.iso2} · ${c.iso3}</span></h3><div class="small muted">Başkent ${esc(c.capital || "—")} · ${esc(c.region)} · ${esc(c.income)}</div></div>
      <div class="card" style="padding:0;margin-top:10px"><table class="tbl"><tbody>${p.indicators.map((i) => `<tr><td>${esc(i.label)}</td><td class="mono r"><b>${fmtInd(i)}</b></td><td class="small muted r">${i.date ? esc(i.date) : ""}</td></tr>`).join("")}</tbody></table></div>
      <div class="sec">Resmî tatiller (${new Date().getFullYear()})</div><div class="card">${p.holidays && p.holidays.length ? p.holidays.map((h) => `<div class="find"><span class="mono small">${esc(h.date)}</span><div>${esc(h.name)}${h.en && h.en !== h.name ? `<span class="muted small"> · ${esc(h.en)}</span>` : ""}</div></div>`).join("") : `<div class="muted small">Bu ülke için tatil verisi alınamadı.</div>`}</div>
      <div class="small" style="margin-top:10px"><a href="${esc(c.wb_page)}" target="_blank" rel="noopener">World Bank ülke sayfası ↗</a>${c.open_data_portal ? ` · <a href="${esc(c.open_data_portal)}" target="_blank" rel="noopener">Ulusal açık veri portalı ↗</a>` : ""}</div>
      <div class="small muted" style="margin-top:8px">${esc(p.note)}</div>`;
    } catch (e) { host.innerHTML = `<div class="card warn">${esc(e.message)}</div>`; }
  };
  $("#ct-q").oninput = draw; document.querySelectorAll("[data-r]").forEach((c) => (c.onclick = () => { st.region = c.dataset.r; pageCountries(); }));
  draw(); prof();
}

/* ---------------------------------------------------------------- Binance tarzı Ana Sayfa + Piyasalar listesi */
const scanCache = {};
async function scanRows(mid) {
  const c = scanCache[mid]; if (c && Date.now() - c.t < 20000) return c.rows;
  const sc = await api("/scan?market=" + encodeURIComponent(mid)); scanCache[mid] = { t: Date.now(), rows: sc.rows.map((r) => ({ ...r, market: mid })), open: sc.status.open }; return scanCache[mid].rows;
}
const px = (v) => (v == null ? "—" : price(v));
const chgPill = (mid, sym, v) => `<span class="chg ${v > 0 ? "up" : v < 0 ? "down" : "flat"}" data-ch="${esc(mid)}:${esc(sym)}">${pct(v)}</span>`;
function mrow(r, mid) {
  if (r.error && !r.price) return "";
  return `<a class="mrow" href="#/market/${esc(mid)}/${encodeURIComponent(r.symbol)}"><div style="min-width:0"><div class="sym">${esc(r.symbol)}</div><div class="nm">${esc(r.name || "")}${r.simulated ? " · simülasyon" : ""}</div>${r.action ? `<div class="small" style="margin-top:2px">${chip(r.action, r.action_label)} <span class="muted">güven %${Math.round((r.confidence || 0) * 100)}${r.regime ? " · " + esc(r.regime) : ""}${r.risk_label ? " · risk " + esc(r.risk_label) : ""}</span></div>` : ""}</div>
   <div class="px" data-px="${esc(mid)}:${esc(r.symbol)}">${price(r.price)}</div><div class="act">${chgPill(mid, r.symbol, r.change_pct)}</div></a>`;
}
/* ---------------------------------------------------------------- canlı radar (4D akış) */
function holoHTML(msg, sub) {
  return `<div class="holo"><div class="holo-stage"><i class="r1"></i><i class="r2"></i><i class="r3"></i><div class="holo-core"></div><div class="holo-scan"></div></div>
  <div class="holo-t">${esc(msg || "Piyasa analiz ediliyor…")}</div><div class="holo-s">${esc(sub || "Fiyat · hacim · indikatör · haber · risk kapısı taranıyor")}</div>
  <div class="holo-bars"><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div></div>`;
}
const VST = { VERIFIED: ["ok", "✔ DOĞRULANDI"], WARN: ["warn", "⚠ ÇELİŞKİ"], SIM: ["sim", "SİMÜLASYON"], PENDING: ["pend", "⏳ doğrulanıyor"], REJECTED: ["bad", "✖ ESKİ VERİ"] };
function vBadge(v) { if (!v) return ""; const s = VST[v.status] || VST.PENDING; return `<span class="vb ${s[0]}">${s[1]}${v.total ? ` ${v.passed}/${v.total}` : ""}</span>`; }
function vPanel(v) {
  if (!v) return "";
  const s = VST[v.status] || VST.PENDING, pc = Math.round((v.score || 0) * 100);
  return `<h4>Sinyal doğrulama · hologram tarama</h4><div class="vp"><div class="vring ${s[0]}" style="--p:${pc}"><span>${pc}<small>%</small></span></div>
   <div class="vlist"><div class="vstat ${s[0]}">${s[1]}</div>${v.checks.map((c) => `<div class="vrow"><span class="vi ${c.ok === true ? "ok" : c.ok === false ? "bad" : "na"}">${c.ok === true ? "✔" : c.ok === false ? "✖" : "—"}</span><span class="vl">${esc(c.label)}</span><span class="vd">${esc(c.detail)}</span></div>`).join("")}</div></div>
   <div class="small dim">“—” = o kontrol şu an yapılamadı (veri yok); başarısız sayılmaz ama güveni de artırmaz. Doğrulama kesinlik değil, tutarlılık kontrolüdür.</div>`;
}
function radarCard(x, i) {
  const c = x.side === "AL" ? "buy" : x.side === "SAT" ? "sell" : "info";
  const tag = x.side === "AL" || x.side === "SAT" ? x.side : x.kind === "news" ? "HABER" : "UYARI";
  return `<button type="button" class="rcard ${c} ${i === 0 ? "top" : ""}" data-ri="${i}" style="--d:${Math.min(i, 8)}"><span class="rface"><span class="rtag">${tag}</span>
    <span class="rbody"><b>${esc(x.title)}</b><span class="rsub">${esc(x.sub || "")} · ${ago(x.ts)}${x.price != null ? ` · <span class="mono">${px(x.price)}</span>` : ""}</span>${vBadge(x.verify) ? `<span>${vBadge(x.verify)}</span>` : ""}</span><span class="rgo">Neden? ›</span></span></button>`;
}
async function radarOpen(x) {
  const side = x.side === "AL" ? "up" : x.side === "SAT" ? "down" : "";
  const head = `<div class="rm-head"><span class="rm-tag ${side}">${esc(x.side === "AL" || x.side === "SAT" ? x.side : x.kind === "news" ? "HABER" : "UYARI")}</span><div><div class="rm-title">${esc(x.title)}</div><div class="small muted">${esc(x.sub || "")} · ${ago(x.ts)}</div></div><button class="btn small" onclick="closeModal()">Kapat ✕</button></div>`;
  if (x.kind === "news" || !x.symbol) {
    modal(`<div class="rm">${head}${x.summary ? `<p>${esc(x.summary)}</p>` : ""}
      ${x.why && x.why.length ? `<h4>Neden ${esc(x.side)} etiketi?</h4>${x.why.map((w) => `<div class="rm-li">• ${esc(w)}</div>`).join("")}<div class="small dim">Etiket yalnızca başlık/özetteki anahtar kelimelere dayanır; piyasa etkisi doğrulanmış değildir.</div>` : `<div class="small dim">Bu kayıt tek başına yön etiketi taşımıyor.</div>`}
      <div class="rm-act">${x.href ? `<a class="btn primary" href="${esc(x.href)}" target="_blank" rel="noopener noreferrer">Haberi aç ↗</a>` : ""}<a class="btn" href="#/news" onclick="closeModal()">Tüm haberler</a></div></div>`);
    return;
  }
  modal(`<div class="rm">${head}${holoHTML("Alt analiz hazırlanıyor…", x.symbol)}</div>`);
  try {
    const d = await api(`/radar/detail?market=${encodeURIComponent(x.market)}&symbol=${encodeURIComponent(x.symbol)}`);
    const pl = d.plan, conf = Math.round((d.confidence || 0) * 100);
    const dirc = (v) => (v > 0 ? "up" : v < 0 ? "down" : "muted");
    modal(`<div class="rm">${head}
      ${d.simulated ? `<div class="banner sim">Veri SİMÜLASYON — aşağıdaki analiz gerçek piyasa değil.</div>` : ""}
      <div class="rm-grid"><div class="rm-box"><div class="l">Karar</div><div class="v ${d.action === "BUY" ? "up" : d.action === "SELL" ? "down" : ""}">${esc(d.action_label || d.action || "—")}</div></div>
      <div class="rm-box"><div class="l">Güven</div><div class="v">%${conf}</div></div><div class="rm-box"><div class="l">Rejim</div><div class="v sm">${esc(d.regime || "—")}</div></div><div class="rm-box"><div class="l">Zaman</div><div class="v sm">${esc(d.timeframe || "—")}</div></div></div>
      ${vPanel(d.verify)}
      <h4>Neden bu sinyal?</h4>${(d.reasons || []).map((r) => `<div class="rm-li">• ${esc(r)}</div>`).join("") || `<div class="muted small">Gerekçe üretilemedi.</div>`}
      ${d.council && d.council.summary ? `<h4>AI kurulu</h4><div class="rm-li">${esc(d.council.summary)}</div><div class="rm-chips">${(d.council.agents || []).map((g) => `<span class="rm-chip ${g.vote === "BUY" ? "up" : g.vote === "SELL" ? "down" : ""}">${esc(g.name)} · ${esc(g.vote)}</span>`).join("")}</div>` : ""}
      <h4>Göstergeler (alt analiz)</h4><div class="rm-tbl">${(d.checks || []).map((c) => `<div><span>${esc(c.name)}</span><span class="mono">${esc(c.value)}</span><span class="${dirc(c.dir)}">${esc(c.read)}</span></div>`).join("") || `<div class="muted small">Gösterge yok.</div>`}</div>
      ${d.smart_money ? `<div class="rm-li" style="margin-top:6px">Akıllı para vekili: <b>${esc(d.smart_money)}</b></div>` : ""}
      ${pl ? `<h4>Plan (sanal)</h4><div class="rm-grid"><div class="rm-box"><div class="l">Giriş</div><div class="v sm mono">${px(pl.entry)}</div></div><div class="rm-box"><div class="l">Stop</div><div class="v sm mono down">${px(pl.stop)}</div></div><div class="rm-box"><div class="l">Hedef</div><div class="v sm mono up">${px(pl.target)}</div></div><div class="rm-box"><div class="l">Net R/R</div><div class="v sm mono">${num(pl.net_rr)}</div></div></div>` : ""}
      ${d.scenarios ? `<h4>Senaryolar · ${esc(d.horizon_text || "")}</h4><div class="rm-chips">${d.scenarios.map((s) => `<span class="rm-chip ${s.move_pct > 0 ? "up" : s.move_pct < 0 ? "down" : ""}">${esc(s.label)} %${Math.round(s.probability * 100)} (${pct(s.move_pct, 1)})</span>`).join("")}</div>` : ""}
      <h4>Karşı tez (şeytanın avukatı)</h4>${(d.devil.args || []).map((t) => `<div class="rm-li">• ${esc(t)}</div>`).join("") || `<div class="muted small">Güçlü karşı argüman bulunamadı.</div>`}${d.devil.invalidation ? `<div class="rm-li warn">⚠ ${esc(d.devil.invalidation)}</div>` : ""}
      ${(d.blockers || []).length ? `<h4>Engeller</h4>${d.blockers.map((b) => `<div class="rm-li warn">• ${esc(b)}</div>`).join("")}` : ""}
      <div class="small dim" style="margin-top:10px">Bilgi amaçlı sanal analizdir; gerçek emir göndermez, yatırım tavsiyesi değildir.</div>
      <div class="rm-act"><a class="btn primary" href="#/market/${esc(x.market)}/${encodeURIComponent(x.symbol)}" onclick="closeModal()">Tam analiz ve grafik ›</a></div></div>`);
  } catch (e) { modal(`<div class="rm">${head}<div class="banner crit">Alt analiz alınamadı: ${esc(e.message)}</div></div>`); }
}

/* ---- Yuvarlak radar + sağdan kayan haber/sinyal akışı ---- */
function hashN(str) { let h = 2166136261; for (const ch of String(str)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return (h >>> 0) / 4294967295; }
function radarRound(items) {
  const R = 120, C = 130, bl = items.slice(0, 40).map((x, i) => {
    const a = hashN(x.kind + x.title) * Math.PI * 2, rr = 18 + (1 - Math.min(1, (x.score || 40) / 100)) * (R - 26), cx = C + Math.cos(a) * rr, cy = C + Math.sin(a) * rr;
    const col = x.side === "AL" ? "#22c55e" : x.side === "SAT" ? "#ef4444" : x.kind === "news" ? "#38bdf8" : "#f59e0b";
    return `<g class="blip" data-ri="${i}" style="animation-delay:${(hashN(x.title) * 3).toFixed(2)}s"><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="9" fill="${col}" opacity=".12"/><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="3.6" fill="${col}"><title>${esc(x.title)}</title></circle></g>`;
  }).join("");
  return `<div class="rround"><div class="rdisc"><div class="rsweep"></div><svg viewBox="0 0 260 260" width="260" height="260">
    ${[30, 60, 90, 120].map((r) => `<circle cx="${C}" cy="${C}" r="${r}" fill="none" stroke="#38bdf8" opacity=".18"/>`).join("")}<line x1="${C}" x2="${C}" y1="10" y2="250" stroke="#38bdf8" opacity=".15"/><line y1="${C}" y2="${C}" x1="10" x2="250" stroke="#38bdf8" opacity=".15"/>${bl}</svg></div>
    <div class="rleg small muted"><span class="up">●</span> AL <span class="down">●</span> SAT <span style="color:#38bdf8">●</span> haber <span style="color:#f59e0b">●</span> uyarı<br>merkeze yakın = daha önemli</div></div>`;
}
function radarFeedStart() {
  clearInterval(state.radarFeedT); const box = $("#rfeed"); if (!box) return; let k = 0;
  const feed = () => (state.radarItems || []).slice().sort((a, b) => (b.kind === "news") - (a.kind === "news") || b.ts - a.ts);
  const push = () => { const b = $("#rfeed"); if (!b) return clearInterval(state.radarFeedT); const f = feed(); if (!f.length) return; const x = f[k++ % f.length], tag = x.side === "AL" || x.side === "SAT" ? x.side : x.kind === "news" ? "HABER" : "UYARI";
    const el = document.createElement("div"); el.className = "rfi " + (x.side === "AL" ? "buy" : x.side === "SAT" ? "sell" : "info"); el.innerHTML = `<span class="rtag">${tag}</span><span><b>${esc(x.title)}</b><span class="rsub">${esc(x.sub || "")} · ${ago(x.ts)}</span></span>`;
    el.onclick = () => radarOpen(x); b.prepend(el); while (b.children.length > 5) b.lastChild.remove(); };
  box.innerHTML = ""; push(); state.radarFeedT = setInterval(push, 3500);
}
async function radarPaint() {
  const box = $("#radar"); if (!box) return;
  try {
    const d = await api("/radar");
    state.radarItems = d.items; const al = d.items.filter((x) => x.side === "AL").length, sat = d.items.filter((x) => x.side === "SAT").length;
    box.innerHTML = `<div class="rhead"><span class="rlive"><i></i>CANLI RADAR</span><span class="small muted">${al} AL · ${sat} SAT · ${d.items.length} öne çıkan · her sinyal doğrulanır · 10 sn'de bir yenilenir</span></div>
      <div class="rwrap">${radarRound(d.items)}<div class="rfeedbox"><div class="small muted" style="margin-bottom:6px">📡 Canlı akış — yeni haber ve sinyaller sağdan düşer</div><div id="rfeed" class="rfeed"></div></div></div>
      <div class="rstage">${d.items.length ? d.items.slice(0, 6).map(radarCard).join("") : holoHTML("Radar tarıyor…", "Onaylı sinyal, haber ve kritik uyarı bekleniyor")}</div>
      ${d.hidden_unverified ? `<div class="small warn" style="margin-top:8px">🛡 ${d.hidden_unverified} sinyal eski veri nedeniyle gizlendi.</div>` : ""}${d.data_issues ? `<div class="small dim" style="margin-top:8px">⚠ ${d.data_issues} varlıkta veri alınamadı (ör. endeks sembolleri) — radardan gizlendi. <a href="#/critical">Durum</a></div>` : ""}`;
    box.querySelectorAll("[data-ri]").forEach((b) => (b.onclick = () => radarOpen(state.radarItems[+b.dataset.ri])));
    radarFeedStart();
  } catch (e) { box.innerHTML = `<div class="small warn">Radar alınamadı: ${esc(e.message)}</div>`; }
  clearTimeout(state.radarTimer);
  state.radarTimer = setTimeout(() => ($("#radar") ? radarPaint() : 0), 10000);
}

/* ---------------------------------------------------------------- KOMUTA MERKEZİ: 3D fiyat kulesi + 4D (zaman izi) + tüm işlem akışı */
const CMD = { hist: {}, tiles: [], trades: [], on: false };
const cmdSpark = (h, up) => { const s = (h || []).slice(-40); if (s.length < 3) return ""; const mn = Math.min(...s), mx = Math.max(...s), r = mx - mn || 1; return `<svg viewBox="0 0 100 26" preserveAspectRatio="none"><polyline fill="none" stroke="${up ? "#0ecb81" : "#f6465d"}" stroke-width="1.6" points="${s.map((v, i) => `${(i / (s.length - 1) * 100).toFixed(1)},${(24 - (v - mn) / r * 22).toFixed(1)}`).join(" ")}"/></svg>`; };
function cmdTradeRow(r) {
  const open = r.status === "open", up = (r.pnl || 0) >= 0, long = r.side === "long";
  return `<a class="ct-r ${open ? "open" : "closed"}" href="#/market/${esc(r.market)}/${encodeURIComponent(r.symbol)}"><span class="ct-s ${long ? "up" : "down"}">${long ? "AL" : "SAT"}</span><b>${esc(r.symbol)}</b><span class="dim small">${open ? "AÇIK" : "KAPANDI"} · ${esc(r.source || "")}</span><span class="mono small dim">${price(r.entry)}${open ? "" : " → " + price(r.exit)}</span><span class="ct-p mono ${up ? "up" : "down"}">${(r.pnl || 0) >= 0 ? "+" : ""}${num(r.pnl || 0, 2)}</span><span class="dim small ct-t">${ago(r.ts)}</span></a>`;
}
function cmdTradesPaint() { const b = $("#ct-list"); if (b) b.innerHTML = CMD.trades.length ? CMD.trades.slice(0, 14).map(cmdTradeRow).join("") : `<div class="small dim" style="padding:10px">Henüz işlem yok. Robotları başlat veya Kripto → Boğa/Ayı'dan sanal AL ver; tüm işlemler burada canlı görünür.</div>`; }
function cmdTrade(d) { if (!$("#ct-list")) return; const f = $("#ct-live"); if (f) { f.insertAdjacentHTML("afterbegin", `<div class="ct-ev ${d.kind}">${new Date().toLocaleTimeString("tr-TR")} · ${esc(d.msg)}</div>`); while (f.children.length > 5) f.lastElementChild.remove(); } clearTimeout(CMD.rt); CMD.rt = setTimeout(cmdLoadTrades, 1200); }
async function cmdLoadTrades() { try { const r = await api("/trades?status=all"); CMD.trades = r.rows || []; cmdTradesPaint(); const s = r.stats || {}, e = $("#ct-stats"); if (e) e.innerHTML = `<span><b>${s.open ?? 0}</b> açık</span><span><b>${s.closed ?? 0}</b> kapalı</span><span class="${(s.realized || 0) >= 0 ? "up" : "down"}">gerçekleşen <b>${num(s.realized || 0, 2)}</b></span><span class="${(s.unrealized || 0) >= 0 ? "up" : "down"}">açık K/Z <b>${num(s.unrealized || 0, 2)}</b></span><span>başarı <b>${s.win_rate == null ? "—" : "%" + Math.round(s.win_rate)}</b></span>`; } catch { /* sessiz */ } }
function cmdTick(prices) {
  Object.entries(prices || {}).forEach(([k, v]) => { const h = (CMD.hist[k] = CMD.hist[k] || []); h.push(v[0]); if (h.length > 120) h.shift(); });
  if (!$("#cmd-tiles")) return;
  CMD.tiles.forEach((k) => { const v = prices[k]; if (!v) return; const t = document.querySelector(`.ctile[data-k="${CSS.escape(k)}"]`); if (!t) return; const up = v[1] >= 0; t.classList.toggle("dn", !up); const sp = t.querySelector(".ct-sp"); if (sp) sp.innerHTML = cmdSpark(CMD.hist[k], up); t.classList.remove("pulse"); void t.offsetWidth; t.classList.add("pulse"); });
}
async function cmdInit() {
  const host = $("#cmd"); if (!host) return;
  host.innerHTML = `<div class="cmd-h"><b>🛰 Komuta Merkezi</b><span class="small dim">fiyat hareketi + tüm işlemler · canlı akış (SSE) · imleçle 3D çevir</span></div>
  <div class="cmd-g"><div class="cmd-l"><div class="sec" style="margin:0 0 6px">3D fiyat kulesi <span class="dim small">· 4D zaman izi: her kutuda son hareketin çizgisi</span></div><div class="ctiles" id="cmd-tiles"><div class="muted small" style="padding:12px">Fiyatlar yükleniyor…</div></div></div>
  <div class="cmd-r"><div class="sec" style="margin:0 0 6px">İşlem akışı <span class="dim small">· robot + elle, açık ve kapalı</span></div><div class="ct-stats" id="ct-stats"></div><div id="ct-live" class="ct-live"></div><div class="ct-list" id="ct-list"><div class="muted small" style="padding:10px">Yükleniyor…</div></div><a class="small" href="#/trades">Tüm işlemler ›</a></div></div>`;
  cmdLoadTrades();
  const mids = state.markets.slice(0, 5).map((m) => m.id); let rows = [];
  try { const res = await Promise.allSettled(mids.map((m) => scanRows(m))); res.forEach((r) => { if (r.status === "fulfilled") rows = rows.concat(r.value.filter((x) => x.price != null && x.change_pct != null).sort((a, b) => Math.abs(b.change_pct) - Math.abs(a.change_pct)).slice(0, 3)); }); } catch { /* sessiz */ }
  const box = $("#cmd-tiles"); if (!box) return;
  rows = rows.slice(0, 12); CMD.tiles = rows.map((r) => r.market + ":" + r.symbol);
  rows.forEach((r) => { const k = r.market + ":" + r.symbol; CMD.hist[k] = CMD.hist[k] || [r.price * (1 - (r.change_pct || 0) / 100), r.price]; });
  box.innerHTML = rows.length ? rows.map((r, i) => { const k = r.market + ":" + r.symbol, up = r.change_pct >= 0; return `<a class="ctile ${up ? "" : "dn"}" data-k="${esc(k)}" href="#/market/${esc(r.market)}/${encodeURIComponent(r.symbol)}" style="--d:${i * 0.15}s"><div class="ct-top"><b>${esc(r.symbol)}</b><span class="chg ${up ? "up" : "down"}" data-ch="${esc(k)}">${pct(r.change_pct)}</span></div><div class="ct-px mono" data-px="${esc(k)}">${price(r.price)}</div><div class="ct-sp">${cmdSpark(CMD.hist[k], up)}</div><div class="ct-nm dim small">${esc((state.markets.find((m) => m.id === r.market) || {}).short || r.market)}${r.simulated ? " · SİM" : ""}</div></a>`; }).join("") : `<div class="muted small" style="padding:12px">Fiyat alınamadı (veri kaynağı yanıt vermedi). <a href="#/critical">Durum</a></div>`;
  box.onpointermove = (e) => { const t = e.target.closest(".ctile"); if (!t) return; const b = t.getBoundingClientRect(), x = (e.clientX - b.left) / b.width - 0.5, y = (e.clientY - b.top) / b.height - 0.5; t.style.transform = `rotateY(${x * 22}deg) rotateX(${-y * 22}deg) translateZ(14px)`; };
  box.onpointerleave = () => box.querySelectorAll(".ctile").forEach((t) => (t.style.transform = ""));
  box.addEventListener("pointerout", (e) => { const t = e.target.closest(".ctile"); if (t && !t.contains(e.relatedTarget)) t.style.transform = ""; });
}
async function pageHome() {
  const o = state.overview = await api("/overview"); const a = o.account;
  const sim = (o.macro && o.macro.data_source === "simulated") || o.data_mode === "simulated";
  const chipsM = state.markets.slice(0, 6);
  const cur = state.homeM || chipsM[0].id;
  setMain(`
  ${o.kill_switch.active ? `<div class="alertbar red"><b>KILL SWITCH AKTİF</b> · yeni pozisyon açılmaz — ${esc(o.kill_switch.reason)}</div>` : ""}
  ${sim ? `<div class="alertbar">⚠ <span><b>Simülasyon verisi</b> — fiyatlar gerçek değil. Gerçek veri için <a href="#/phone">kurulum</a>/.env anahtarlarını kontrol edin.</span></div>` : ""}
  <div class="hero"><div><div class="lbl">Paper toplam varlık</div><div class="big">${num(a.equity)}</div><div class="sub ${cls(a.day_pnl)}">Bugün ${a.day_pnl >= 0 ? "+" : ""}${num(a.day_pnl)} (${pct(a.day_pnl_pct)}) · toplam ${pct(a.total_return_pct)}</div></div>
   <div style="display:flex;gap:22px;flex-wrap:wrap"><div><div class="lbl">Açık pozisyon</div><div style="font-size:20px;font-weight:700">${a.open_count}</div></div><div><div class="lbl">Düşüş</div><div style="font-size:20px;font-weight:700" class="${a.drawdown_pct > 5 ? "warn" : ""}">%${num(a.drawdown_pct)}</div></div><div><div class="lbl">Brüt maruziyet</div><div style="font-size:20px;font-weight:700">${num(a.gross_exposure, 0)}</div></div></div></div>
  <div id="cmd" class="cmd"></div>
  <div id="radar" class="radar">${holoHTML("Radar yükleniyor…")}</div>
  <div class="rbot" id="hm-rb"><div class="card muted">Robotlar yükleniyor…</div></div>
  <div class="sec">Piyasa</div>
  <div class="chips">${chipsM.map((m) => `<span class="cp ${m.id === cur ? "on" : ""}" data-hm="${esc(m.id)}">${esc(m.short || m.name)}</span>`).join("")}<a class="cp" href="#/markets">Tümü ›</a></div>
  <div class="mlist"><div class="mhead"><span>Varlık</span><span>Son fiyat</span><span>24s / gün</span></div><div id="hm-rows">${holoHTML("Fiyatlar yükleniyor…")}</div></div>
  <div class="sec">Öne çıkan sinyaller</div>
  <div class="mlist">${(o.top_signals || []).length ? (o.top_signals || []).slice(0, 6).map((s) => `<a class="mrow" href="#/market/${esc(s.market)}/${encodeURIComponent(s.symbol)}"><div><div class="sym">${esc(s.symbol)}</div><div class="nm">${esc((state.markets.find((m) => m.id === s.market) || {}).name || s.market)}</div></div><div class="px">${chip(s.action, s.action_label)}</div><div class="act small muted">güven %${Math.round((s.confidence || 0) * 100)}</div></a>`).join("") : `<div class="muted" style="padding:16px">Şu an onaylı sinyal yok.</div>`}</div>
  <div class="sec">Uyarılar</div>
  <div class="card">${(o.alerts || []).filter((x) => x.kind !== "no_data").slice(0, 6).map((x) => `<div class="find"><span class="tag ${x.level === "critical" ? "block" : x.level === "warn" ? "warn" : "info"}">${esc(x.kind)}</span><div>${esc(x.message)}<div class="small dim">${esc(x.symbol || "")} ${ago(x.ts)}</div></div></div>`).join("") || `<div class="muted small">Bu piyasa uyarısı yok.</div>`}<div class="hm-glob small muted" style="margin-top:6px">Küresel uyarılar yükleniyor…</div></div>
  <details class="more"><summary>Makro rejim · sistem durumu · canlı akış</summary><div class="inner"><div id="home-more"></div><div class="sec">Canlı sinyal akışı</div><div id="lv-box"><div class="card muted">Akış başlıyor…</div></div></div></details>`);
  const RB = (c, m) => `<a href="#/co/${c}"><div style="display:flex;justify-content:space-between;align-items:center"><span class="rn" style="color:${c === "amd" ? "#ed1c24" : "#76b900"}">${CO_NAME[c]} Robotu</span><span class="bdg ${m.status === "CANLI" ? "on" : m.status === "SİMÜLASYON" ? "warn" : "off"}">${esc(m.status)}</span></div><div class="rp">${m.price == null ? "—" : px(m.price)}</div><div style="display:flex;justify-content:space-between;align-items:center"><span class="small muted">${fAge(m.age_s)}</span>${chgPill("us_equities", m.symbol || c.toUpperCase(), m.change_pct)}</div></a>`;
  Promise.all(["amd", "nvda"].map((c) => api("/co/" + c + "/market").then((m) => RB(c, m)).catch(() => `<a href="#/co/${c}"><span class="rn">${CO_NAME[c]} Robotu</span><div class="rp">—</div></a>`))).then((x) => { const el = $("#hm-rb"); if (el) el.innerHTML = x.join(""); });
  scanRows(cur).then((rows) => { const el = $("#hm-rows"); if (el) el.innerHTML = rows.slice(0, 8).map((r) => mrow(r, cur)).join("") || `<div class="warn" style="padding:16px">Bu piyasa için gerçek veri alınamadı. ${esc(Object.values(o.feed_errors || {})[0] || "Sağlayıcı yanıt vermedi")} · <a href="#/critical">Durum</a></div>`; }).catch((e) => { const el = $("#hm-rows"); if (el) el.innerHTML = `<div class="warn" style="padding:16px">Fiyatlar alınamadı: ${esc(e.message || e)} <a href="#/markets">Piyasalar</a></div>`; });
  document.querySelectorAll("[data-hm]").forEach((c) => (c.onclick = () => { state.homeM = c.dataset.hm; pageHome(); }));
  const mac = o.macro || {}, f = mac.factors || {};
  $("#home-more").innerHTML = `<div class="grid g2"><div class="card"><h3>Makro rejim · ${esc(mac.regime_label || "—")}</h3><dl class="kv">${["spx", "vix", "dxy", "us10y", "gold", "oil"].filter((k) => f[k]).map((k) => `<dt>${esc(f[k].label)}</dt><dd>${price(f[k].value)} <span class="${cls(f[k].z20)}">(${num(f[k].z20, 1)}σ)</span></dd>`).join("") || `<dt>Veri</dt><dd>bekleniyor</dd>`}</dl>${macMissing(mac)}</div>
   <div class="card"><h3>Sistem</h3><dl class="kv"><dt>İzleyici</dt><dd>${o.monitor?.running ? "çalışıyor" : "durdu"}</dd><dt>Tarama aralığı</dt><dd>${o.monitor?.interval_s ?? "—"} sn</dd><dt>Son tarama</dt><dd>${o.monitor?.last_scan_ts ? ago(o.monitor.last_scan_ts) : "—"}</dd></dl>${Object.keys(o.feed_errors || {}).length ? `<div class="small warn" style="margin-top:8px">Canlı veri hatası: ${esc(Object.values(o.feed_errors)[0])}</div>` : ""}</div></div>`;
  homeTabs(); lvStart(); cmdInit(); radarPaint(); homeGlobal();
  state.pageTimer = setTimeout(() => state.route === "#/overview" && pageHome(), 90000);
}
function homeTabs() {
  const hero = $("#main .hero"); if (!hero) return;
  const A = [$("#radar"), $("#hm-rb")], B = [$("#cmd")], C = []; let n = $("#hm-rb")?.nextElementSibling;
  while (n) { C.push(n); n = n.nextElementSibling; }
  const G = { radar: A, prices: B, world: C }; let cur = "radar";
  try { cur = localStorage.getItem("gat.homeTab") || "radar"; } catch (e) { /* özel pencere */ }
  if (!G[cur]) cur = "radar";
  const bar = document.createElement("div"); bar.className = "htabs";
  bar.innerHTML = [["radar", "Radar & Robotlar"], ["prices", "Fiyatlar & İşlemler"], ["world", "Piyasa özeti"]].map(([k, l]) => `<button class="ht ${k === cur ? "on" : ""}" data-k="${k}">${l}</button>`).join("");
  hero.after(bar);
  const show = (k) => { Object.entries(G).forEach(([g, els]) => els.forEach((e) => e && e.classList.toggle("ht-hide", g !== k))); bar.querySelectorAll(".ht").forEach((b) => b.classList.toggle("on", b.dataset.k === k)); try { localStorage.setItem("gat.homeTab", k); } catch (e) { /* yok say */ } };
  bar.onclick = (e) => { const b = e.target.closest(".ht"); if (b) show(b.dataset.k); };
  show(cur);
}
function macMissing(mac) {
  const m = mac.missing || {}, ks = Object.keys(m);
  if (!ks.length) return "";
  return `<div class="small warn" style="margin-top:8px">${mac.sources_ok ?? 0}/${mac.sources_total ?? ks.length} makro gösterge alındı. Eksik: ${ks.map((k) => esc(m[k].label)).join(", ")}. Yahoo ve Stooq yedeği denendi; birkaç dakika içinde otomatik yeniden denenecek. <span class="muted">${esc(m[ks[0]].error.slice(0, 90))}</span></div>`;
}
async function homeGlobal() {
  try { const g = await api("/global/signals"), els = document.querySelectorAll(".hm-glob"); if (!els.length) return;
    const top = g.signals.slice(0, 4).map((x) => `<div class="find"><span class="tag ${x.side === "SAT" ? "block" : x.side === "AL" ? "info" : "warn"}">${esc(x.side)}</span><div>${esc(x.title)}<div class="small dim">${esc(x.reason)}</div></div></div>`).join("");
    els.forEach((e) => (e.innerHTML = `<div class="small muted" style="margin:4px 0">🌍 Küresel rejim: <b>${esc(g.regime || "—")}</b> · <a href="#/signals">tüm küresel sinyaller ›</a></div>${top}`));
  } catch (e) { document.querySelectorAll(".hm-glob").forEach((x) => (x.textContent = "Küresel veri alınamadı: " + e.message)); }
}
async function pageMarkets() {
  const mid = state.listM || state.markets[0].id; const sort = state.listSort || "name";
  setMain(`<div class="page-head"><div><h2>Piyasalar</h2><div class="muted">Fiyat, günlük değişim ve yapay zekâ kararı · satıra dokunun → detay, grafik, plan</div></div></div>
  <div id="mk-ribbon" class="ribbon small muted">Küresel göstergeler yükleniyor…</div>
  <div class="search"><span>🔍</span><input id="mk-q" placeholder="Sembol veya isim ara" autocomplete="off"></div>
  <div class="chips">${state.markets.map((m) => `<span class="cp ${m.id === mid ? "on" : ""}" data-lm="${esc(m.id)}"><span class="dot ${m.status.open ? "on" : ""}"></span> ${esc(m.short || m.name)}</span>`).join("")}</div>
  <div class="chips"><span class="cp ${sort === "name" ? "on" : ""}" data-ls="name">A–Z</span><span class="cp ${sort === "up" ? "on" : ""}" data-ls="up">Yükselenler</span><span class="cp ${sort === "down" ? "on" : ""}" data-ls="down">Düşenler</span><span class="cp ${sort === "conf" ? "on" : ""}" data-ls="conf">AI güveni</span><a class="cp" href="#/market/${esc(mid)}">Ayrıntılı tablo ›</a></div>
  <div class="mlist"><div class="mhead"><span>Varlık</span><span>Son fiyat</span><span>Değişim</span></div><div id="mk-rows">${holoHTML("Piyasa taranıyor…", "Canlı fiyatlar ve AI kararları paralel alınıyor")}</div></div>`);
  api("/global/signals").then((g) => { const el = $("#mk-ribbon"); if (el) el.innerHTML = g.markets.filter((m) => m.price != null).map((m) => `<span class="rb-i"><span class="muted">${esc(m.label.replace(/\s*\(.*\)/, ""))}</span> <b class="mono">${price(m.price)}</b> <span class="${cls(m.chg_pct)}">${pct(m.chg_pct)}</span></span>`).join("") + (g.signals[0] ? `<span class="rb-i">🌍 <b>${esc(g.signals[0].title)}</b> (${esc(g.signals[0].side)})</span>` : ""); }).catch(() => { const el = $("#mk-ribbon"); if (el) el.textContent = ""; });
  const rows = await Promise.race([scanRows(mid), new Promise((_, rj) => setTimeout(() => rj(new Error("Zaman aşımı: sağlayıcılar yavaş yanıt veriyor")), 40000))]).catch((e) => { const el = $("#mk-rows"); if (el) { el.innerHTML = `<div class="warn" style="padding:16px">${esc(e.message)} <button class="btn small" id="mk-retry">Yeniden dene</button></div>`; $("#mk-retry").onclick = () => pageMarkets(); } return null; }); if (!rows) return;
  const draw = () => { const q = ($("#mk-q").value || "").toLowerCase(); let r = rows.filter((x) => !q || (x.symbol + " " + (x.name || "")).toLowerCase().includes(q));
    r = r.slice().sort((x, y) => sort === "up" ? (y.change_pct ?? -9e9) - (x.change_pct ?? -9e9) : sort === "down" ? (x.change_pct ?? 9e9) - (y.change_pct ?? 9e9) : sort === "conf" ? (y.confidence ?? 0) - (x.confidence ?? 0) : x.symbol.localeCompare(y.symbol));
    $("#mk-rows").innerHTML = r.map((x) => mrow(x, mid)).join("") || `<div class="warn" style="padding:16px">${rows.length ? "Sonuç yok." : "Bu piyasa için gerçek veri alınamadı (sağlayıcı yanıt vermedi). Birkaç saniye sonra yenilenir."}</div>`; };
  draw(); $("#mk-q").oninput = draw;
  document.querySelectorAll("[data-lm]").forEach((c) => (c.onclick = () => { state.listM = c.dataset.lm; pageMarkets(); }));
  document.querySelectorAll("[data-ls]").forEach((c) => (c.onclick = () => { state.listSort = c.dataset.ls; pageMarkets(); }));
  state.pageTimer = setTimeout(() => state.route === "#/markets" && document.activeElement?.id !== "mk-q" && pageMarkets(), 30000);
}

/* ---------------------------------------------------------------- overview (eski, yedek) */
async function pageOverview() {
  const o = state.overview = await api("/overview"); const a = o.account, mac = o.macro, f = mac.factors || {};
  const riskPct = Math.round(((mac.risk ?? 0) + 1) / 2 * 100);
  const sim = mac.data_source === "simulated";
  setMain(`
  <div class="page-head"><div><h2>Genel Bakış</h2><div class="muted">Tüm piyasaların 7/24 özeti · son tarama: ${o.monitor?.last_scan_ts ? ago(o.monitor.last_scan_ts) : "henüz yok"}</div></div></div>
  ${sim ? `<div class="banner sim"><b>Simülasyon verisi:</b> Şu an gösterilen fiyatlar ve sinyaller gerçek piyasadan gelmiyor. Gerçek veri için .env içinde <code>DATA_MODE=auto</code> veya <code>live</code> kullanın; lisanslı sağlayıcı önerilir.</div>` : ""}
  ${o.kill_switch.active ? `<div class="banner crit"><b>KILL SWITCH AKTİF</b> — yeni pozisyon açılmaz. Neden: ${esc(o.kill_switch.reason)}</div>` : ""}
  <div id="radar" class="radar">${holoHTML("Radar yükleniyor…")}</div>
  <div class="grid g4" style="margin-top:14px">
    <div class="card kpi"><div class="l">Paper özsermaye</div><div class="v mono">${num(a.equity)}</div><div class="small ${cls(a.total_return_pct)}">${pct(a.total_return_pct)} toplam</div></div>
    <div class="card kpi"><div class="l">Bugünkü K/Z</div><div class="v mono ${cls(a.day_pnl)}">${num(a.day_pnl)}</div><div class="small ${cls(a.day_pnl_pct)}">${pct(a.day_pnl_pct)}</div></div>
    <div class="card kpi"><div class="l">Zirveden düşüş</div><div class="v mono ${a.drawdown_pct > 5 ? "warn" : ""}">${num(a.drawdown_pct)}%</div><div class="small muted">limit %${esc(state.limits?.max_drawdown_pct ?? 10)}</div></div>
    <div class="card kpi"><div class="l">Açık pozisyon</div><div class="v mono">${a.open_count}</div><div class="small muted">brüt maruziyet ${num(a.gross_exposure, 0)}</div></div>
  </div>

  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>Makro rejim · ${esc(mac.regime_label || "—")}</h3>
      <div class="sbar" style="margin:6px 0 10px"><i style="left:${mac.risk >= 0 ? 50 : riskPct}%;width:${Math.abs(riskPct - 50)}%;background:${mac.risk >= 0 ? "var(--green)" : "var(--red)"}"></i></div>
      <div class="small muted" style="display:flex;justify-content:space-between"><span>Riskten kaçış</span><span>Risk iştahı</span></div>
      <dl class="kv" style="margin-top:12px">
        ${["spx", "vix", "dxy", "us10y", "gold", "oil"].filter((k) => f[k]).map((k) => `<dt>${esc(f[k].label)}</dt><dd>${price(f[k].value)} <span class="${cls(f[k].z20)}">(${num(f[k].z20, 1)}σ 20g)</span></dd>`).join("") || `<dt>Veri</dt><dd>alınamadı</dd>`}
      </dl>
      <div class="small dim" style="margin-top:10px">Ekonomik takvim / merkez bankası verisi henüz bağlı değil.</div></div>
    <div class="card"><h3>Öne çıkan sinyaller</h3>${o.top_signals.length ? `<table class="tbl"><tbody>${o.top_signals.map((s) => `<tr class="row" onclick=\"go('#/market/${esc(s.market)}/${encodeURIComponent(s.symbol)}')\"><td><b>${esc(s.symbol)}</b><div class="small muted">${esc(s.name)}</div></td><td>${chip(s.action, s.action_label)}</td><td class="small mono">${planCell(s)}</td><td class="r mono">%${Math.round((s.confidence || 0) * 100)}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Kurallardan geçen sinyal yok. Bu normaldir: robot çoğu zaman BEKLE / İŞLEM YOK der.</div>`}</div>
  </div>
  <h3 style="margin-top:22px">Piyasalar</h3>
  <div class="grid g4">${o.markets.map((m) => `<a class="card" style="text-decoration:none;color:inherit" href="#/market/${esc(m.id)}"><div style="display:flex;gap:8px;align-items:center"><span class="dot ${m.open ? "on" : ""}"></span><b>${esc(m.name)}</b></div>
      <div class="small muted" style="margin-top:6px">${m.open ? "Seans açık" : "Seans kapalı"} · ${m.count} varlık</div><div class="small" style="margin-top:6px"><span class="up">${m.buy} AL</span> · <span class="down">${m.sell} SAT</span></div></a>`).join("")}</div>
  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>Uyarılar</h3>${o.alerts.filter((x) => x.kind !== "no_data").length ? o.alerts.filter((x) => x.kind !== "no_data").map((x) => `<div class="find"><span class="tag ${x.level === "critical" ? "block" : x.level === "warn" ? "warn" : "info"}">${esc(x.kind)}</span><div>${esc(x.message)}<div class="small dim">${ago(x.ts)}</div></div></div>`).join("") : `<div class="muted">Uyarı yok.</div>`}</div>
    <div class="card"><h3>Sistem</h3><dl class="kv"><dt>İzleyici</dt><dd>${o.monitor?.running ? "çalışıyor" : "durdu"}</dd><dt>Tarama aralığı</dt><dd>${o.monitor?.interval_s ?? "—"} sn</dd><dt>Son tarama süresi</dt><dd>${o.monitor?.last_duration_s ? num(o.monitor.last_duration_s, 1) + " sn" : "—"}</dd><dt>Taranan varlık</dt><dd>${o.monitor?.analyzed ?? "—"}</dd><dt>Veri modu</dt><dd>${esc(o.data_mode)}</dd><dt>Mod</dt><dd>PAPER (gerçek emir yok)</dd></dl>
      ${Object.keys(o.feed_errors || {}).length ? `<div class="small warn" style="margin-top:8px">Canlı veri hatası: ${esc(Object.values(o.feed_errors)[0])}</div>` : ""}</div>
  </div>
  <div class="sec">Canlı sinyal akışı · tüm piyasalar</div>
  <div id="lv-box"><div class="card muted">Akış başlıyor…</div></div>`);
  lvStart();
  state.pageTimer = setTimeout(() => state.route === "#/overview" && pageOverview(), 120000);
}

/* ---------------------------------------------------------------- canlı sinyal akışı (Genel Bakış, en alt)
   Kaynaklar: sunucu akışı (tüm piyasalar), tarayıcıdan doğrudan Binance WebSocket (kripto, milisaniye),
   isteğe bağlı Finnhub WebSocket (ABD hisseleri, anahtar yalnızca bu tarayıcıda saklanır) ve window.pushPrice(market, symbol, fiyat).
   Anlık sinyal: 1 sn örnekten EMA8/21 + RSI14 + 30 sn momentum. Kısa/orta/uzun vade: sunucunun sürekli taraması. */
const HZN = { "15m": "Kısa · 15d", "1h": "Orta · 1sa", "1d": "Uzun · 1gün" };
const LV = { A: {}, ws: null, wsState: "bekliyor", fh: null, fhState: "kapalı", tick: 0, tps: 0, lat: null, feed: [], seenSrv: 0, filter: "", tier: "", pend: {}, rows: [], on: false, bm: {} };
const lvEma = (a, n) => { const k = 2 / (n + 1); let e = a[0]; for (let i = 1; i < a.length; i++) e = a[i] * k + e * (1 - k); return e; };
function lvRsi(a, n = 14) {
  if (a.length < n + 1) return null; let g = 0, l = 0; const s = a.slice(-(n + 1));
  for (let i = 1; i < s.length; i++) { const d = s[i] - s[i - 1]; d > 0 ? (g += d) : (l -= d); }
  return l === 0 ? 100 : 100 - 100 / (1 + g / l);
}
function lvVerdict(h) {
  if (h.length < 30) return null;
  const f = lvEma(h.slice(-40), 8), sl = lvEma(h.slice(-80), 21), r = lvRsi(h, 14), mom = (h[h.length - 1] - h[h.length - 31]) / h[h.length - 31] * 100;
  let sc = 0; const w = [];
  if (f > sl * 1.0002) { sc++; w.push("EMA8>EMA21"); } else if (f < sl * 0.9998) { sc--; w.push("EMA8<EMA21"); }
  if (r != null) { if (r < 35) { sc++; w.push("RSI " + r.toFixed(0) + " düşük"); } else if (r > 65) { sc--; w.push("RSI " + r.toFixed(0) + " yüksek"); } }
  if (mom > 0.15) { sc++; w.push("30sn +" + mom.toFixed(2) + "%"); } else if (mom < -0.15) { sc--; w.push("30sn " + mom.toFixed(2) + "%"); }
  return { s: sc >= 2 ? "AL" : sc <= -2 ? "SAT" : "BEKLE", c: Math.round(Math.abs(sc) / 3 * 100), why: w.join(", ") || "yatay" };
}
const lvBadge = (v) => v ? bdg(v.s === "AL" ? "up" : v.s === "SAT" ? "down" : "off", v.s) + `<div class="small dim" title="${esc(v.why)}">%${v.c}</div>` : `<span class="dim small">ısınıyor</span>`;
function lvAt(key) { return LV.A[key] || (LV.A[key] = { px: null, chg: null, t: 0, wsT: 0, hist: [], inst: null }); }
function lvPut(key, px, chg, viaWs) {
  const a = lvAt(key); a.px = px; if (chg != null) a.chg = chg; a.t = Date.now(); if (viaWs) a.wsT = a.t; LV.tick++;
}
/* sunucu 'tick' olayı buraya uğrar; WS'ten taze (3 sn) gelen kripto fiyatı ezilmesin diye süzülür */
function lvIngest(prices) {
  const out = {};
  Object.entries(prices || {}).forEach(([k, v]) => { const a = lvAt(k); if (Date.now() - a.wsT < 3000) return; lvPut(k, v[0], v[1], false); out[k] = v; });
  return out;
}
window.pushPrice = (m, sym, px) => { const k = m + ":" + sym; if (isFinite(px)) { lvPut(k, +px, null, true); LV.pend[k] = true; } };
function lvLog(key, text, kind) {
  LV.feed.unshift({ ts: Date.now(), key, text, kind }); LV.feed.length = Math.min(LV.feed.length, 80); lvPaintFeed();
}
function lvPaintFeed() {
  const el = $("#lv-feed"); if (!el) return;
  el.innerHTML = LV.feed.length ? LV.feed.slice(0, 40).map((e) => { const d = new Date(e.ts); return `<div class="chk w"><span class="dim mono small">${d.toLocaleTimeString("tr-TR")}.${String(d.getMilliseconds()).padStart(3, "0")}</span><div>${e.text}</div></div>`; }).join("") : `<div class="muted small">Henüz sinyal değişikliği yok. Bir sinyal değiştiği anda burada görünür.</div>`;
}
/* --- tarayıcıdan Binance (kripto, milisaniye) */
function lvConnectBinance(rows) {
  if (LV.ws || window.__DEMO) return;
  const syms = rows.filter((r) => r.market === "crypto" && /\/USDT$/.test(r.symbol)).map((r) => r.symbol);
  if (!syms.length) return;
  LV.bm = {}; syms.forEach((s) => { LV.bm[s.replace("/", "")] = "crypto:" + s; });
  const st = Object.keys(LV.bm).flatMap((s) => [s.toLowerCase() + "@trade", s.toLowerCase() + "@miniTicker"]).join("/");
  let ws; try { ws = new WebSocket("wss://stream.binance.com:9443/stream?streams=" + st); } catch { LV.wsState = "hata"; return; }
  LV.ws = ws; LV.wsTry = LV.wsTry || 0;
  ws.onopen = () => { LV.wsState = "bağlı"; LV.wsTry = 0; };
  ws.onmessage = (e) => {
    let m; try { m = JSON.parse(e.data).data; } catch { return; } if (!m) return;
    const key = LV.bm[m.s]; if (!key) return; const a = lvAt(key);
    if (m.e === "trade") { lvPut(key, +m.p, null, true); LV.pend[key] = true; LV.lat = Math.max(0, Date.now() - m.E); }
    else if (m.e === "24hrMiniTicker") { a.chg = (+m.c - +m.o) / +m.o * 100; LV.pend[key] = true; }
  };
  ws.onclose = () => { LV.ws = null; LV.wsState = "koptu, yeniden deniyor"; setTimeout(() => lvConnectBinance(LV.rows), Math.min(10000, 1000 * ++LV.wsTry)); };
  ws.onerror = () => { try { ws.close(); } catch {} };
}
/* --- isteğe bağlı Finnhub (ABD hisseleri) */
function lvConnectFinnhub(rows) {
  let key = ""; try { key = localStorage.getItem("finnhubKey") || ""; } catch {}
  if (!key || LV.fh || window.__DEMO) { if (!key) LV.fhState = "kapalı"; return; }
  const syms = rows.filter((r) => r.market === "us_equities").map((r) => r.symbol);
  const w = new WebSocket("wss://ws.finnhub.io?token=" + encodeURIComponent(key)); LV.fh = w;
  w.onopen = () => { LV.fhState = "bağlı"; syms.forEach((s) => w.send(JSON.stringify({ type: "subscribe", symbol: s }))); };
  w.onmessage = (e) => { let m; try { m = JSON.parse(e.data); } catch { return; } if (m.type === "trade") (m.data || []).forEach((t) => { const k = "us_equities:" + t.s; if (LV.A[k] !== undefined || syms.includes(t.s)) { lvPut(k, t.p, null, true); LV.pend[k] = true; } }); };
  w.onclose = () => { LV.fh = null; LV.fhState = "koptu"; setTimeout(() => lvConnectFinnhub(LV.rows), 5000); };
  w.onerror = () => { try { w.close(); } catch {} };
}
function lvSetKey() { const k = prompt("Finnhub API anahtarı (yalnızca bu tarayıcıda saklanır, ABD hisseleri için canlı akış):"); if (k) { try { localStorage.setItem("finnhubKey", k.trim()); } catch {} LV.fh = null; lvConnectFinnhub(LV.rows); lvSnap(true); } }
/* --- zamanlayıcılar (bir kez kurulur) */
function lvBoot() {
  if (LV.on) return; LV.on = true;
  setInterval(() => { // 1 sn örnekleme + sayaç
    for (const k in LV.A) { const a = LV.A[k]; if (a.px != null) { a.hist.push(a.px); if (a.hist.length > 300) a.hist.shift(); } }
    LV.tps = LV.tick; LV.tick = 0; lvPaintStrip();
  }, 1000);
  setInterval(() => { // WS fiyatlarını DOM'a 150 ms'de bir yaz
    const keys = Object.keys(LV.pend); if (!keys.length) return; const p = {};
    keys.forEach((k) => { const a = LV.A[k]; if (a && a.px != null) p[k] = [a.px, a.chg]; }); LV.pend = {};
    if ($("#lv-box")) patchPrices(p);
  }, 150);
  setInterval(() => { // anlık sinyaller 500 ms'de bir
    if (!$("#lv-box")) return;
    for (const k in LV.A) {
      const a = LV.A[k], v = lvVerdict(a.hist); if (!v) continue;
      if (a.inst && a.inst.s !== v.s) lvLog(k, `<b>${esc(k.split(":")[1])}</b> · anlık · ${a.inst.s} → <b class="${v.s === "AL" ? "up" : v.s === "SAT" ? "down" : "warn"}">${v.s}</b> @ ${price(a.px)} <span class="dim">(%${v.c}) ${esc(v.why)}</span>`, "inst");
      a.inst = v; const html = lvBadge(v);
      if (a.html !== html) { a.html = html; document.querySelectorAll(`[data-inst="${CSS.escape(k)}"]`).forEach((el) => { el.innerHTML = html; }); }
    }
  }, 500);
}
function lvStart() {
  lvBoot(); state.lv = state.lv || {}; LV.filter = LV.filter || ""; lvSnap(true);
}
function lvSpark(h) {
  const s = h.slice(-60); if (s.length < 3) return "";
  const mn = Math.min(...s), mx = Math.max(...s), r = mx - mn || 1;
  const pts = s.map((v, i) => `${(i / (s.length - 1) * 80).toFixed(1)},${(20 - (v - mn) / r * 18).toFixed(1)}`).join(" ");
  return `<svg width="80" height="22"><polyline fill="none" stroke="${s[s.length - 1] >= s[0] ? "#22c55e" : "#ef4444"}" stroke-width="1.5" points="${pts}"/></svg>`;
}
function hzCell(h) {
  if (!h) return `<span class="dim">—</span>`;
  const k = h.bias === "BUY" ? "up" : h.bias === "SELL" ? "down" : "off", t = h.bias === "BUY" ? "AL" : h.bias === "SELL" ? "SAT" : "BEKLE";
  const tier = h.tier === "confirmed" ? "ONAYLI" : h.tier === "candidate" ? "aday" : "";
  const st = h.state ? " · " + ({ ENTER: "giriş bölgesi", WAIT: "bekle", CHASE: "kaçmış", TARGET: "hedefte", STOP: "stopta" }[h.state] || h.state) : "";
  return `<div title="${esc(h.why)}">${bdg(k, t)}<div class="small ${h.tier === "confirmed" ? "" : "dim"}">%${Math.round(h.conf * 100)} ${tier}${st}</div></div>`;
}
function hzPlan(r) {
  let best = null;
  for (const tf of ["15m", "1h", "1d"]) { const h = r.h[tf]; if (h && h.plan && h.tier !== "wait" && (!best || (h.tier === "confirmed" && best.h.tier !== "confirmed"))) best = { tf, h }; }
  if (!best) return `<span class="dim small">plan yok</span>`;
  const p = best.h.plan, L = p.side === "long";
  return `<div class="small mono"><span class="${L ? "up" : "down"}">${L ? "AL" : "SAT"}</span> ${price(p.entry)}<br><span class="down">Stop ${price(p.stop)}</span> · <span class="up">Hedef ${price(p.target)}</span><div class="dim">${HZN[best.tf]}</div></div>`;
}
function lvPaintStrip() {
  const el = $("#lv-strip"); if (!el) return;
  const srvAge = state.lastTick ? Math.round(Date.now() / 1000 - state.lastTick) : null;
  const ln = (on, t) => `<div class="small" style="line-height:1.7"><span class="dot ${on ? "on" : ""}"></span> ${t}</div>`;
  el.innerHTML = `<div class="tile"><div class="t-l">Akış hızı</div><div class="t-v">${LV.tps}<span class="t-s"> güncelleme/sn</span></div><div class="t-s">gecikme ${LV.lat != null ? LV.lat + " ms (Binance)" : state.latMs != null ? state.latMs + " ms (sunucu)" : "—"}</div></div>
  <div class="tile"><div class="t-l">Bağlantılar</div>${ln(LV.wsState === "bağlı", "Binance WS · " + LV.wsState)}${ln(srvAge != null && srvAge < 20, "Sunucu akışı · " + (srvAge != null && srvAge < 20 ? "bağlı" : "bekliyor"))}${ln(LV.fhState === "bağlı", "Finnhub WS · " + LV.fhState + ` <a href="#" id="lv-key">anahtar gir</a>`)}</div>
  <div class="tile"><div class="t-l">Sunucu taraması</div><div class="t-v">${LV.rows.length}<span class="t-s"> ürün</span></div><div class="t-s">${LV.stat ? "tur #" + LV.stat.cycles + " · " + (LV.stat.last_cycle_s ?? "…") + " sn" : "…"}</div></div>
  <div class="tile"><div class="t-l">Genel piyasa yönü</div><div class="t-v" style="font-size:15px">${LV.breadth || "—"}</div><div class="sbar" style="margin-top:8px">${LV.bar || ""}</div></div>`;
  const kb = $("#lv-key"); if (kb) kb.onclick = (e) => { e.preventDefault(); lvSetKey(); };
}
async function lvSnap(first) {
  const box = $("#lv-box"); if (!box || state.route !== "#/overview") return;
  clearTimeout(state.lvTimer);
  try {
    const d = await api("/horizons" + (LV.tier ? "?tier=" + LV.tier : ""));
    LV.rows = d.rows; LV.stat = d.status; LV.kill = d.kill;
    lvConnectBinance(d.rows); lvConnectFinnhub(d.rows);
    d.rows.forEach((r) => { const a = lvAt(r.market + ":" + r.symbol); if (a.px == null && r.price != null) { a.px = r.live ?? r.price; a.chg = r.chg; } });
    (d.changes || []).slice().reverse().forEach((c) => { if (c.ts > LV.seenSrv) { LV.seenSrv = c.ts; if (!first) lvLog(c.symbol, `<b>${esc(c.symbol)}</b> · ${esc(HZN[c.tf] || c.tf)} · ${esc(c.from)} → <b>${esc(c.to)}</b> <span class="dim">(sunucu taraması)</span>`, "srv"); } });
    if (first) LV.seenSrv = Math.max(LV.seenSrv, ...(d.changes || []).map((c) => c.ts), 0);
    let al = 0, sat = 0, bk = 0;
    d.rows.forEach((r) => { let sc = 0; Object.values(r.h).forEach((h) => { if (h.bias === "BUY") sc++; else if (h.bias === "SELL") sc--; }); sc > 0 ? al++ : sc < 0 ? sat++ : bk++; });
    const tot = d.rows.length || 1, bal = (al - sat) / tot;
    LV.breadth = `<span class="up">${al} AL</span> · <span class="down">${sat} SAT</span> · ${bk} bekle`;
    LV.bar = `<i style="left:${bal >= 0 ? 50 : 50 + bal * 50}%;width:${Math.abs(bal) * 50}%;background:${bal >= 0 ? "var(--green)" : "var(--red)"}"></i>`;
    const mk = state.overview?.markets || [];
    let rows = d.rows.filter((r) => !LV.filter || r.market === LV.filter);
    const nC = d.rows.filter((r) => Object.values(r.h).some((h) => h.tier === "confirmed")).length;
    box.innerHTML = `${d.kill ? `<div class="banner sim"><b>Kill switch aktif:</b> sinyaller bilgi amaçlıdır, yeni pozisyon açılmaz. "Risk &amp; Kurallar" sayfasından sıfırlayabilirsin.</div>` : ""}
      <div class="tiles" id="lv-strip"></div>
      <div class="card"><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
        ${[["", "Hepsi"], ...mk.map((m) => [m.id, m.name])].map(([id, n]) => `<button class="tab ${LV.filter === id ? "active" : ""}" data-f="${esc(id)}">${esc(n)}</button>`).join("")}
        <button class="tab ${LV.tier === "confirmed" ? "active" : ""}" id="lv-conf">Yalnız onaylı (${nC})</button></div>
      ${rows.length ? `<div class="scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th class="r">Canlı fiyat</th><th class="r">Günlük</th><th>Anlık · saniye</th><th>${HZN["15m"]}</th><th>${HZN["1h"]}</th><th>${HZN["1d"]}</th><th>Plan (giriş · stop · hedef)</th><th>Akış</th></tr></thead><tbody>${rows.slice(0, 120).map((r) => { const k = r.market + ":" + r.symbol, a = lvAt(k);
        return `<tr class="row" onclick="go('#/market/${esc(r.market)}/${encodeURIComponent(r.symbol)}')"><td><b>${esc(r.symbol)}</b><div class="small dim">${esc(r.market_name)}${r.open ? "" : " · seans kapalı"}</div></td><td class="r mono"><b data-px="${esc(k)}">${a.px == null ? "—" : price(a.px)}</b></td><td class="r mono ${cls(a.chg)}" data-ch="${esc(k)}">${a.chg == null ? "" : pct(a.chg)}</td><td data-inst="${esc(k)}">${a.html || lvBadge(a.inst)}</td><td>${hzCell(r.h["15m"])}</td><td>${hzCell(r.h["1h"])}</td><td>${hzCell(r.h["1d"])}</td><td>${hzPlan(r)}</td><td>${lvSpark(a.hist)}</td></tr>`; }).join("")}</tbody></table></div>` : `<div class="muted">Tarama ilk turunu tamamlıyor…</div>`}</div>
      <div class="sec">Sinyal olayları · bir sinyal değiştiği anda düşer</div>
      <div class="card" id="lv-feed" style="max-height:340px;overflow:auto"></div>
      <div class="small dim" style="margin-top:10px">Anlık sinyal 1 sn örnekten (EMA, RSI, momentum) üretilir; kısa/orta/uzun vade sunucunun kapanmış mumlarla yaptığı sürekli taramadır. Bilgi amaçlıdır, yatırım tavsiyesi değildir. Kill switch aktifken yeni pozisyon açılmaz.</div>`;
    lvPaintStrip(); lvPaintFeed();
    box.querySelectorAll("[data-f]").forEach((b) => { b.onclick = () => { LV.filter = b.dataset.f; lvSnap(); }; });
    $("#lv-conf").onclick = () => { LV.tier = LV.tier === "confirmed" ? "" : "confirmed"; lvSnap(); };
  } catch (e) { box.innerHTML = `<div class="card muted">Akış verisi alınamadı: ${esc(e.message)}</div>`; }
  state.lvTimer = setTimeout(lvSnap, 2000);
}

/* ---------------------------------------------------------------- market */
async function pageMarket(mid) {
  const m = state.markets.find((x) => x.id === mid); if (!m) throw new Error("Bilinmeyen piyasa");
  const sc = await api("/scan?market=" + encodeURIComponent(mid)); const open = sc.status.open;
  const sim = sc.rows.some((r) => r.simulated);
  setMain(`
  <div class="page-head"><div><h2>${esc(m.name)}</h2><div class="muted"><span class="dot ${open ? "on" : ""}"></span> ${open ? "Seans açık" : "Seans kapalı — analiz üretilir, yeni işlem sinyali verilmez"} · ${Object.entries(sc.status.venues).map(([k, v]) => `${esc(k)} ${v ? "açık" : "kapalı"}`).join(" · ")}</div></div></div>
  <div class="tabs">${state.markets.map((x) => `<a class="tab ${x.id === mid ? "active" : ""}" href="#/market/${esc(x.id)}" style="text-decoration:none"><span class="dot ${x.status.open ? "on" : ""}"></span>${esc(x.short)}</a>`).join("")}</div>
  ${sim ? `<div class="banner sim">Bu piyasadaki veri <b>simülasyon</b>dur.</div>` : ""}
  <div class="card scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th class="r">Fiyat</th><th class="r">Son gün</th><th>Rejim</th><th>Karar</th><th>Giriş · Stop · Hedef</th><th>Güven</th><th>Motor skorları</th><th>Denetçi</th><th>Risk</th></tr></thead><tbody>
  ${sc.rows.map((r) => r.error && !r.price ? `<tr><td><b>${esc(r.symbol)}</b></td><td colspan="9" class="warn">${esc(r.error)}</td></tr>` : `<tr class="row" onclick=\"go('#/market/${esc(mid)}/${encodeURIComponent(r.symbol)}')\">
    <td><b>${esc(r.symbol)}</b><div class="small muted">${esc(r.name)}</div></td><td class="r mono" data-px="${esc(mid)}:${esc(r.symbol)}">${price(r.price)}</td><td class="r mono ${cls(r.change_pct)}" data-ch="${esc(mid)}:${esc(r.symbol)}">${pct(r.change_pct)}</td>
    <td class="small">${esc(r.regime || "—")}</td><td>${chip(r.action, r.action_label)}${r.action === "NO_TRADE" && r.bias && r.bias !== "HOLD" ? `<div class="small dim" style="margin-top:3px">eğilim: ${esc(ACT[r.bias])}</div>` : ""}</td>
    <td class="small mono">${planCell(r)}</td>
    <td style="min-width:90px"><div class="small mono">%${Math.round((r.confidence || 0) * 100)}</div><div class="bar"><i style="left:0;width:${Math.round((r.confidence || 0) * 100)}%;background:var(--blue)"></i></div></td>
    <td>${miniScores(r.engine_scores)}</td><td><span class="tag ${r.audit === "block" ? "block" : r.audit === "caution" ? "warn" : "ok"}">${esc(r.audit === "block" ? "ENGEL" : r.audit === "caution" ? "DİKKAT" : "TEMİZ")}</span></td><td class="small">${esc(r.risk_label || "—")}</td></tr>`).join("")}
  </tbody></table></div>
  <div class="small dim" style="margin-top:10px">Motorlar: H=haber, G=grafik, T=temel, M=makro, A=akış, D=duyarlılık, N=analist. Yeşil yukarı, kırmızı aşağı; soluk = veri yok.</div>`);
  state.pageTimer = setTimeout(() => state.route === "#/market/" + mid && pageMarket(mid), 60000);
}
function miniScores(es) {
  const L = { news: "H", chart: "G", fundamental: "T", macro: "M", flow: "A", sentiment: "D", analyst: "N" };
  return `<div style="display:flex;gap:3px">${Object.entries(L).map(([k, l]) => { const v = es?.[k]; const c = v == null ? "#292920" : v > 0.15 ? "var(--green)" : v < -0.15 ? "var(--red)" : "#69655c"; return `<span title="${l}: ${v == null ? "veri yok" : num(v)}" style="width:18px;height:18px;border-radius:4px;background:${c};opacity:${v == null ? 0.7 : Math.min(1, 0.45 + Math.abs(v))};font-size:10px;display:grid;place-items:center;color:#06100a;font-weight:700">${l}</span>`; }).join("")}</div>`;
}

/* ---------------------------------------------------------------- detail */
async function pageDetail(mid, symbol) {
  const [rep, cd] = await Promise.all([api(`/analysis?market=${encodeURIComponent(mid)}&symbol=${encodeURIComponent(symbol)}`), api(`/candles?market=${encodeURIComponent(mid)}&symbol=${encodeURIComponent(symbol)}`).catch(() => null)]);
  if (!rep.ok) { setMain(`<a href="#/market/${esc(mid)}">← ${esc(mid)}</a><div class="banner crit" style="margin-top:12px">${esc(rep.error)}</div>`); return; }
  const d = rep.data, col = rep.action === "BUY" ? "var(--green)" : rep.action === "SELL" ? "var(--red)" : "var(--blue)";
  const conf = Math.round(rep.confidence * 100);
  const canAct = ["BUY", "SELL", "EXIT"].includes(rep.action);
  setMain(`
  <a href="#/market/${esc(mid)}" class="small">← ${esc(state.markets.find((m) => m.id === mid)?.name)}</a>
  <div class="detail-top" style="margin-top:8px">
    <div><h2>${esc(rep.symbol)} <span class="muted" style="font-weight:400">${esc(rep.name)}</span></h2><div class="price-big mono"><span data-px="${esc(mid)}:${esc(rep.symbol)}">${price(rep.price)}</span> <span class="small muted">${esc(rep.currency)}</span> <span class="small ${cls(rep.change_pct)}">${pct(rep.change_pct)} son gün</span></div></div>
    <div style="margin-left:auto;display:flex;gap:16px;align-items:center;flex-wrap:wrap">
      <div style="text-align:right">${chip(rep.action, rep.action_label)}<div class="small muted" style="margin-top:4px">Analiz eğilimi: <b>${esc(rep.bias_label)}</b> (skor ${num(rep.score)})</div></div>
      <div class="ring" style="--p:${conf};--c:${col}" title="Güven"><span>%${conf}</span></div>
    </div></div>
  ${d.is_simulated ? `<div class="banner sim"><b>${esc(d.note || "SİMÜLASYON verisi")}</b> Karar mantığını denemek içindir; gerçek piyasayı yansıtmaz.</div>` : d.delayed ? `<div class="banner info">Veri kaynağı: ${esc(d.source)} (gecikmeli / resmî olmayan). Hızlı strateji için uygun değildir.</div>` : ""}
  ${!d.fresh ? `<div class="banner crit"><b>Veri eski</b> — ${esc(d.freshness_note)}. Kural 1 gereği sinyal üretilmez.</div>` : ""}
  ${!d.market_open ? `<div class="banner info">Piyasa kapalı: analiz son seans verisiyle yapıldı; yeni işlem sinyali verilmez.</div>` : ""}
  <div class="card"><div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px"><h3>Grafik · ${esc(rep.timeframe)} · ${esc(d.source)}</h3><div class="small muted">Rejim: <b>${esc(rep.regime.label)}</b> · ADX ${num(rep.regime.adx, 0)} · volatilite %${Math.round(rep.regime.vol_percentile * 100)}</div></div>
    <div class="fibbar"><button type="button" id="fib-draw" class="btn sm">✎ Fibonacci çiz</button><button type="button" id="fib-clear" class="btn sm">Çizimleri sil</button>
      <label class="small muted"><input type="checkbox" id="fib-auto"> Otomatik fib (çizim yokken)</label><label class="small muted"><input type="checkbox" id="fib-ext"> Hedef uzatmaları</label><span class="small" id="fib-hint" style="color:#fbbf24"></span><span id="fib-list"></span></div>
    <canvas id="chart" height="360" aria-label="Mum grafiği"></canvas>
    <div class="legend"><span><i style="background:#f59e0b"></i>EMA20</span><span><i style="background:#4c9aff"></i>EMA50</span><span><i style="background:#a78bfa"></i>EMA200</span><span><i style="background:#6e6a5f"></i>Bollinger</span><span><i style="background:#2dd4bf;opacity:.7"></i>Destek/direnç</span><span>▲▼ güçlü formasyon</span><span><i style="background:#f59e0b"></i>Fibonacci</span>${rep.plan ? `<span><i style="background:var(--red)"></i>Stop</span><span><i style="background:var(--green)"></i>Hedef</span>` : ""}</div></div>

  ${cd && cd.fib ? fibCard(cd.fib, rep) : ""}
  ${mid === "crypto" ? `<div class="card" id="of-card" style="margin-top:14px"><h3>Emir defteri & akış (Order Flow)</h3><div class="muted small">Yükleniyor…</div></div>` : ""}
  ${councilCard(rep)}
  <h3 style="margin-top:20px">Yapay zekâ motorları</h3>
  <div class="grid g3">${rep.engines.map(engineCard).join("")}</div>


  <div class="card" style="margin-top:14px"><h3>Fiyat hareketi (price action) · son 30 mum ${rep.price_action.active ? `· skor <span class="${cls(rep.price_action.score)}">${num(rep.price_action.score)}</span>` : ""}</h3>
    ${rep.price_action.events.length ? `<div class="scroll-x"><table class="tbl"><thead><tr><th>Formasyon</th><th>Yön</th><th class="r">Güç</th><th>Durum</th><th>Ne zaman</th><th>Not</th></tr></thead><tbody>${rep.price_action.events.map((e) => `<tr><td><b>${esc(e.name)}</b><div class="small dim">${e.kind === "candle" ? "mum formasyonu" : e.kind === "structure" ? "piyasa yapısı" : "grafik formasyonu"}</div></td><td>${e.dir > 0 ? `<span class="up">▲ yükseliş</span>` : e.dir < 0 ? `<span class="down">▼ düşüş</span>` : `<span class="muted">● nötr</span>`}</td><td class="r mono">%${Math.round(e.strength * 100)}</td><td class="small">${e.status === "confirmed" ? "onaylı" : e.status === "forming" ? "oluşuyor" : "mevcut yapı"}</td><td class="small">${e.bars_ago === 0 ? "son mum" : e.bars_ago + " mum önce"}</td><td class="small">${esc(e.note)}${e.target ? ` · ölçülen hedef ${price(e.target)}` : ""}</td></tr>`).join("")}</tbody></table></div>` : `<div class="muted">Son 30 mumda belirgin formasyon yok.</div>`}
    <div class="small dim" style="margin-top:8px">${esc(rep.price_action.note)}</div></div>

  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>AI 7 · Bağımsız Denetçi — <span class="${rep.audit.verdict === "block" ? "down" : rep.audit.verdict === "caution" ? "warn" : "up"}">${rep.audit.verdict === "block" ? "ENGEL" : rep.audit.verdict === "caution" ? "DİKKAT" : "TEMİZ"}</span></h3>
      <div class="small muted" style="margin-bottom:8px">Bağımsız kanıt sayısı: <b>${rep.audit.independent_clusters}</b> (${esc((rep.audit.evidence_lineages || []).join(", ") || "—")}) · güven üst sınırı %${Math.round(rep.audit.confidence_cap * 100)}</div>
      ${rep.audit.findings.map((f) => `<div class="find"><span class="tag ${f.level}">${f.level === "block" ? "ENGEL" : f.level === "warn" ? "UYARI" : "BİLGİ"}</span><div>${esc(f.text)}</div></div>`).join("") || `<div class="muted">Bulgu yok.</div>`}</div>
    <div class="card"><h3>Devil's Advocate · karşı tez ${rep.devil.applies ? `<span class="${rep.devil.verdict === "strong" ? "down" : rep.devil.verdict === "moderate" ? "warn" : "up"}">${Math.round(rep.devil.counter_score * 100)}%</span>` : ""}</h3>
      <div class="small muted" style="margin-bottom:8px">${esc(rep.devil.thesis)}</div>
      ${(rep.devil.arguments || []).map((a) => `<div class="find"><span class="tag warn">${Math.round(a.strength * 100)}</span><div>${esc(a.text)}</div></div>`).join("")}
      ${rep.devil.invalidation ? `<div class="banner info" style="margin:10px 0 0">${esc(rep.devil.invalidation.text)}</div>` : ""}
      ${rep.devil.watch?.length ? `<details style="margin-top:8px"><summary>İzlenecekler</summary><ul class="ev">${rep.devil.watch.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}</div>
  </div>

  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>İşlem planı & maliyet</h3>${rep.plan ? `<dl class="kv"><dt>Yön</dt><dd>${rep.plan.side === "long" ? "AL (long)" : "SAT (short)"}</dd><dt>Giriş</dt><dd>${price(rep.plan.entry)}</dd><dt>Stop-loss</dt><dd class="down">${price(rep.plan.stop)}</dd><dt>Hedef</dt><dd class="up">${price(rep.plan.target)}</dd><dt>Brüt ödül/risk</dt><dd>${num(rep.plan.gross_rr)}</dd><dt>Maliyet sonrası ödül/risk</dt><dd>${num(rep.plan.net_rr)}</dd><dt>Gidiş-dönüş maliyet</dt><dd>${num(rep.plan.costs.round_trip_bps, 1)} bp</dd>
      ${rep.sizing ? `<dt>Önerilen miktar</dt><dd>${num(rep.sizing.qty, 4)}</dd><dt>Tutar</dt><dd>${num(rep.sizing.notional, 0)}</dd><dt>Risk (özsermaye)</dt><dd>%${num(rep.sizing.risk_pct_of_equity)}</dd>` : ""}</dl>${rep.plan.note ? `<div class="small warn" style="margin-top:8px">${esc(rep.plan.note)}</div>` : ""}` : `<div class="muted">Net yön olmadığı için işlem planı üretilmedi.</div>`}
      ${rep.scenarios.plan_odds ? `<div class="small muted" style="margin-top:10px">Tarafsız rastgele yürüyüşte hedefe önce ulaşma ${Math.round(rep.scenarios.plan_odds.p_target_first * 100)}%, stop'a önce ${Math.round(rep.scenarios.plan_odds.p_stop_first * 100)}%. ${esc(rep.scenarios.plan_odds.note)}</div>` : ""}</div>
    <div class="card"><h3>Risk kapısı · ${rep.gate.passed ? `<span class="up">GEÇTİ</span>` : `<span class="down">ENGELLİ</span>`}</h3>
      ${rep.gate.checks.map((c) => `<div class="chk"><span class="${c.ok ? "up" : c.blocking ? "down" : "warn"}">${c.ok ? "✔" : "✖"}</span><div>${esc(c.label)}<div class="d">${esc(c.detail)}</div></div></div>`).join("")}</div>
  </div>

  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>Senaryolar · ${esc(rep.scenarios.horizon_text)} ufku</h3>
      ${rep.scenarios.scenarios.map((s) => `<div style="margin:8px 0"><div style="display:flex;justify-content:space-between"><span>${esc(s.label)}</span><span class="mono">${price(s.price)} <span class="${cls(s.move_pct)}">(${pct(s.move_pct, 1)})</span> · %${Math.round(s.probability * 100)}</span></div><div class="bar"><i style="left:0;width:${Math.round(s.probability * 100)}%;background:${s.id === "bull" ? "var(--green)" : s.id === "bear" ? "var(--red)" : "var(--gray)"}"></i></div></div>`).join("")}
      <div class="small dim">${esc(rep.scenarios.method)}</div></div>
    <div class="card"><h3>Karar gerekçesi & kayıt</h3><ul class="ev" style="margin:0">${rep.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      ${rep.blockers.length ? `<div class="small" style="margin-top:10px"><b class="warn">İşlem neden yok:</b><ul class="ev">${rep.blockers.map((b) => `<li>${esc(b)}</li>`).join("")}</ul></div>` : ""}
      <div class="small dim" style="margin-top:10px">Karar #${rep.id} saklandı: motor çıktıları, kullanılan veri ve limitler kayıt altında (Kural 8).</div>
      ${canAct ? `<button class="btn primary wide" style="margin-top:12px" id="approve-btn">${rep.action === "EXIT" ? "Paper pozisyonu kapat" : "Paper işlemi onayla"} (kararı sen verirsin)</button>` : ""}</div>
  </div>

  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h3>Teknik göstergeler</h3><dl class="kv">${Object.entries(rep.indicators).map(([k, v]) => `<dt>${esc(k.toUpperCase())}</dt><dd>${v == null ? "—" : price(v)}</dd>`).join("")}</dl></div>
    <div class="card"><h3>Likidite · Manipülasyon · Korelasyon</h3>
      <div class="small">Spread tahmini <b class="mono">${num(rep.liquidity.spread_bps, 1)} bp</b> · ${esc(rep.liquidity.note)}</div>
      <div style="margin-top:8px"><span class="tag ${rep.manipulation.level === "high" ? "block" : rep.manipulation.level === "watch" ? "warn" : "ok"}">${rep.manipulation.level === "high" ? "ALARM" : rep.manipulation.level === "watch" ? "İZLEME" : "TEMİZ"}</span> ${rep.manipulation.findings.map((f) => `<div class="small" style="margin-top:4px">${esc(f.text)}</div>`).join("")}<div class="small dim" style="margin-top:4px">${esc(rep.manipulation.note)}</div></div>
      ${rep.cross_market.length ? `<table class="tbl" style="margin-top:10px"><thead><tr><th>Referans</th><th class="r">60g</th><th class="r">Uzun</th></tr></thead><tbody>${rep.cross_market.map((c) => `<tr><td>${esc(c.label)} ${c.regime_change ? `<span class="tag warn">DEĞİŞTİ</span>` : ""}</td><td class="r mono">${num(c.corr60)}</td><td class="r mono">${num(c.corr_long)}</td></tr>`).join("")}</tbody></table>` : ""}</div>
  </div>`);
  if (mid === "crypto") loadOrderflow(symbol);
  if (cd) { chartInit(mid, symbol, cd, rep.plan); state.pageTimer = setTimeout(function loop() { chartRefresh(); state.pageTimer = setTimeout(loop, 15000); }, 15000); }
  window.onresize = () => { const c = $("#chart"); if (cd && c) { fitCanvas(c); chartRedraw(); } };
  const ab = $("#approve-btn"); if (ab) ab.onclick = () => confirmApprove(rep);
}
function fibCard(f, rep) {
  const up = f.direction === "up", rows = f.levels.filter((l) => l.kind === "retr" && l.ratio !== 0.65), ex = f.levels.filter((l) => l.kind === "ext");
  const px = rep.price;
  return `<div class="card" style="margin-top:14px"><h3>Fibonacci · son ${up ? "yükseliş" : "düşüş"} bacağı <span class="small muted">${price(f.low)} ↔ ${price(f.high)}</span></h3>
    <div class="small" style="margin-bottom:8px">Fiyat şu an bacağın <b>%${(f.retrace_now * 100).toFixed(1)}</b> geri çekilme noktasında. En yakın seviye: <b>%${(f.nearest.ratio * 100).toFixed(1)}</b> (${price(f.nearest.price)}, uzaklık %${f.nearest.dist_pct.toFixed(2)}).
    ${f.in_golden ? `<span class="tag warn">ALTIN BÖLGE 0.618–0.65 İÇİNDE</span>` : ""}</div>
    <div class="scroll-x"><table class="tbl"><thead><tr><th>Seviye</th><th class="r">Fiyat</th><th class="r">Uzaklık</th><th>Not</th></tr></thead><tbody>
    ${rows.map((l) => `<tr><td>%${(l.ratio * 100).toFixed(1)}</td><td class="r mono">${price(l.price)}</td><td class="r mono ${cls(l.price - px)}">${pct((l.price - px) / px * 100)}</td><td class="small muted">${l.ratio === 0.618 ? "altın oran" : l.ratio === 0.5 ? "yarı yol" : l.ratio === 0.382 ? "sığ geri çekilme" : l.ratio === 0.786 ? "derin geri çekilme" : l.ratio === 0 ? (up ? "bacağın tepesi" : "bacağın dibi") : l.ratio === 1 ? (up ? "bacağın dibi" : "bacağın tepesi") : ""}</td></tr>`).join("")}
    ${ex.map((l) => `<tr><td>uzatma ×${l.ratio}</td><td class="r mono">${price(l.price)}</td><td class="r mono ${cls(l.price - px)}">${pct((l.price - px) / px * 100)}</td><td class="small muted">hedef adayı</td></tr>`).join("")}</tbody></table></div>
    <div class="small dim" style="margin-top:8px">${esc(f.note)}</div></div>`;
}
function engineCard(e) {
  const nd = !e.directional; const s = e.score;
  const barHtml = nd ? `<div class="bar"><i style="left:0;width:${Math.round((e.metrics.risk_level || 0) * 100)}%;background:${(e.metrics.risk_level || 0) > 0.55 ? "var(--red)" : "var(--amber)"}"></i></div>`
    : `<div class="sbar"><i style="left:${s >= 0 ? 50 : 50 + s * 50}%;width:${Math.abs(s || 0) * 50}%;background:${s >= 0 ? "var(--green)" : "var(--red)"}"></i></div>`;
  return `<div class="card eng ${e.abstain ? "abst" : ""}"><div class="hd"><span class="nm">${esc(e.label)}</span><span class="sc ${nd ? "" : cls(s)}">${e.abstain ? "veri yok" : nd ? esc(e.metrics.risk_label) : (s > 0 ? "+" : "") + num(s)}</span></div>
    ${e.abstain ? "" : barHtml}<div class="small">${esc(e.summary)}</div>${e.abstain ? "" : `<div class="small dim">güven %${Math.round(e.confidence * 100)} · veri: ${esc(e.lineage.join(", "))}</div>`}
    ${e.evidence.length ? `<details><summary>Kanıtlar (${e.evidence.length})</summary><ul class="ev">${e.evidence.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}</div>`;
}
function confirmApprove(rep) {
  const exit = rep.action === "EXIT";
  modal(`<h2>${exit ? "Pozisyonu kapat" : "Paper işlemi onayla"}</h2><p class="muted">Bu bir <b>simülasyon</b> işlemidir; gerçek emir gönderilmez. Onaydan hemen önce analiz güncel durumla yeniden doğrulanır.</p>
    ${exit ? "" : `<dl class="kv"><dt>Varlık</dt><dd>${esc(rep.symbol)}</dd><dt>Yön</dt><dd>${rep.plan.side === "long" ? "AL" : "SAT"}</dd><dt>Miktar</dt><dd>${num(rep.sizing.qty, 4)}</dd><dt>Stop / Hedef</dt><dd>${price(rep.plan.stop)} / ${price(rep.plan.target)}</dd><dt>Risk</dt><dd>%${num(rep.sizing.risk_pct_of_equity)} özsermaye</dd></dl>`}
    <div class="err" id="ap-err" style="margin-top:10px"></div><div style="display:flex;gap:10px;margin-top:14px"><button class="btn primary" id="ap-ok">Onayla</button><button class="btn" id="ap-no">Vazgeç</button></div>`);
  $("#ap-no").onclick = closeModal;
  $("#ap-ok").onclick = async () => { $("#ap-ok").disabled = true; try { await api(`/decisions/${rep.id}/approve`, { method: "POST" }); closeModal(); toast("Paper işlemi kaydedildi", "ok"); go("#/portfolio"); } catch (e) { $("#ap-err").textContent = e.message; $("#ap-ok").disabled = false; } };
}

/* ---------------------------------------------------------------- charts */
function sizeCanvas(c) { const dpr = window.devicePixelRatio || 1; if (!c._h) c._h = +c.getAttribute("height") || 300; const h = c._h; if (!c._w) c._w = Math.floor(c.parentElement.clientWidth - (parseFloat(getComputedStyle(c.parentElement).paddingLeft) || 0) - (parseFloat(getComputedStyle(c.parentElement).paddingRight) || 0)) || 600; const w = c._w; c.style.width = w + "px"; c.style.height = h + "px"; const bw = Math.round(w * dpr), bh = Math.round(h * dpr); if (c.width !== bw) c.width = bw; if (c.height !== bh) c.height = bh; const x = c.getContext("2d"); x.setTransform(bw / w, 0, 0, bh / h, 0, 0); return { x, w, h }; }
function fitCanvas(c) { c._w = 0; c.style.width = "100%"; }
const VOTE = { BUY: ["AL", "up"], SELL: ["SAT", "down"], HOLD: ["BEKLE", "muted"], ABSTAIN: ["çekimser", "dim"], VETO: ["VETO", "down"], CAUTION: ["DİKKAT", "warn"], OK: ["ONAY", "up"] };
function councilCard(rep) {
  const c = rep.council; if (!c) return "";
  const sm = rep.smart_money, d = c.debate;
  return `<div class="card" style="margin-top:14px"><h3>Çoklu ajan kurulu · ${esc(c.summary)}</h3>
  <div class="grid g2" style="align-items:start"><div><div class="small muted" style="margin-bottom:6px">Her ajan bağımsız oy verir; karar kuralı değişmez (füzyon + risk kapısı).</div>
  ${c.agents.map((a) => { const v = VOTE[a.vote] || [a.vote, ""]; return `<div class="chk"><span class="${v[1]}" style="min-width:58px;font-weight:700">${v[0]}</span><div>${esc(a.name)}${a.note ? `<div class="d">${esc(a.note)}</div>` : ""}</div></div>`; }).join("")}</div>
  <div><div class="small" style="margin-bottom:6px"><b>Boğa vs Ayı</b> · boğa gücü %${Math.round(d.bull_power * 100)} · ${d.winner === "bull" ? "<span class=up>boğa önde</span>" : d.winner === "bear" ? "<span class=down>ayı önde</span>" : "berabere"}</div>
  <div class="small up">${d.bull.map((x) => "▲ " + esc(x.label) + " (" + num(x.score) + ")").join("<br>") || "—"}</div><div class="small down" style="margin-top:6px">${d.bear.map((x) => "▼ " + esc(x.label) + " (" + num(x.score) + ")").join("<br>") || "—"}</div>
  ${sm && sm.available ? `<div class="small" style="margin-top:12px"><b>Akıllı para (vekil):</b> <span class="${cls(sm.score)}">${esc(sm.label)} (${num(sm.score)})</span> · CMF ${num(sm.cmf, 2)}<ul class="ev">${sm.events.slice(0, 3).map((e) => `<li>${e.bars_ago ? e.bars_ago + " mum önce" : "son mum"}: ${esc(e.text)}</li>`).join("")}</ul><div class="dim">${esc(sm.note)}</div></div>` : ""}</div></div></div>`;
}
async function loadOrderflow(symbol) {
  const el = $("#of-card"); if (!el) return;
  try { const o = await api("/orderflow?symbol=" + encodeURIComponent(symbol)); const tag = { BUY: "up", SELL: "down" }[o.signal] || "warn";
    el.innerHTML = o.signal === "NO_SIGNAL" || o.signal === "NO_DATA" ? `<h3>Emir defteri & akış</h3><div class="muted">Sinyal yok: ${esc(o.reason || o.signal)}</div>` : `<h3>Emir defteri & akış · <span class="${tag}">${o.signal === "BUY" ? "ALIŞ BASKISI" : o.signal === "SELL" ? "SATIŞ BASKISI" : "DENGELİ"}</span> <span class="small muted">skor ${num(o.score)}</span></h3>
    <dl class="kv"><dt>Emir defteri dengesi (±%1)</dt><dd class="${cls(o.order_book_imbalance)}">${num(o.order_book_imbalance * 100, 1)}% (+ alıcı ağırlıklı)</dd><dt>60 dk momentum</dt><dd class="${cls(o.momentum)}">${pct(o.momentum * 100)}</dd><dt>Hacim / ortalama</dt><dd>${num(o.volume_ratio)}×</dd><dt>Spread</dt><dd>${num(o.spread_bps)} baz puan</dd>
    <dt>En büyük alış duvarı</dt><dd class="up">${price(o.bid_wall[0])} (${num(o.bid_wall[1], 2)})</dd><dt>En büyük satış duvarı</dt><dd class="down">${price(o.ask_wall[0])} (${num(o.ask_wall[1], 2)})</dd><dt>Veri gecikmesi / hesap</dt><dd>${o.request_ms} ms / ${num(o.processing_ms, 3)} ms</dd></dl><div class="small dim">${esc(o.note)}</div>`;
  } catch (e) { el.innerHTML = `<h3>Emir defteri & akış</h3><div class="muted">${esc(e.message || "alınamadı")}</div>`; }
}
/* ------------------------------------------------------------ grafik motoru: canlı mum + Fibonacci çizim aracı */
const FIB_R = [0, 0.236, 0.382, 0.5, 0.618, 0.705, 0.786, 1], FIB_E = [1.272, 1.414, 1.618, 2, 2.618];
const FIB_COL = { 0: "#aeaa9e", 0.236: "#38bdf8", 0.382: "#22d3ee", 0.5: "#fbbf24", 0.618: "#f59e0b", 0.705: "#fb923c", 0.786: "#fb7185", 1: "#aeaa9e" };
const fibKey = () => "gat_fib:" + (state.chart ? state.chart.mid + ":" + state.chart.symbol : "");
function fibLoad() { try { return JSON.parse(localStorage.getItem(fibKey()) || "[]"); } catch { return []; } }
function fibSave(l) { try { localStorage.setItem(fibKey(), JSON.stringify(l)); } catch { /* depolama yok */ } }
function autoSwing(cs) { // sunucudaki fibonacci.compute ile aynı yöntem; canlı mumla birlikte anında güncellenir
  if (cs.length < 20) return null; let hi = 0, lo = 0; cs.forEach((k, i) => { if (k[2] > cs[hi][2]) hi = i; if (k[3] < cs[lo][3]) lo = i; });
  const H = cs[hi][2], L = cs[lo][3]; if (!(H > L) || (H - L) / L < 0.01) return null;
  return lo < hi ? { ta: cs[lo][0], a: L, tb: cs[hi][0], b: H, auto: true } : { ta: cs[hi][0], a: H, tb: cs[lo][0], b: L, auto: true };
}
function fibLevels(f, ext) { // A→B hareketi; seviye = B − (B−A)·r (geri çekilme), uzatma = A + (B−A)·e
  const d = f.b - f.a, out = FIB_R.map((r) => ({ r, p: f.b - d * r, ext: false }));
  if (ext) FIB_E.forEach((e) => out.push({ r: e, p: f.a + d * e, ext: true }));
  return out;
}
const idxOf = (cs, ts) => { let bi = 0, bd = Infinity; cs.forEach((k, i) => { const dd = Math.abs(k[0] - ts); if (dd < bd) { bd = dd; bi = i; } }); return bi; };
function chartRedraw() { const C = state.chart; if (!C) return; const c = $("#chart"); if (c) drawCandles(c, C.cd, C.plan); }
function chartTick(key, px) { // canlı fiyat → son mumu güncelle / yeni mum aç
  const C = state.chart; if (!C || C.mid + ":" + C.symbol !== key || !C.cd || C.cd.simulated) return; const cs = C.cd.candles; if (!cs.length) return;
  const last = cs[cs.length - 1], step = cs.length > 2 ? Math.max(1, cs[cs.length - 1][0] - cs[cs.length - 2][0]) : 3600, now = Date.now() / 1000;
  if (now >= last[0] + step) { const t = last[0] + Math.floor((now - last[0]) / step) * step; cs.push([t, px, px, px, px, 0]); if (cs.length > 400) cs.shift(); }
  else { last[4] = px; if (px > last[2]) last[2] = px; if (px < last[3]) last[3] = px; }
  if (!C.raf) C.raf = requestAnimationFrame(() => { C.raf = 0; chartRedraw(); });
}
function drawCandles(c, cd, plan) {
  const { x, w, h } = sizeCanvas(c); const cs = cd.candles, n = cs.length; if (!n) return;
  const padR = w < 500 ? 62 : 72, padB = 22, volH = Math.round(h * 0.14), top = 8, ph = h - padB - volH - top, pw = w - padR;
  const ov = cd.overlays || {}; let lo = Infinity, hi = -Infinity;
  cs.forEach((k) => { lo = Math.min(lo, k[3]); hi = Math.max(hi, k[2]); });
  [plan?.stop, plan?.target].forEach((v) => { if (v) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
  const C = state.chart || {}, ext = C.ext !== false;
  const drawn = fibLoad().map((f) => ({ ...f, auto: false })), auto = C.auto !== false && !fibLoad().length ? autoSwing(cs) : null, fibs = [...(auto ? [auto] : []), ...drawn];
  fibs.forEach((f) => { [f.a, f.b].forEach((v) => { lo = Math.min(lo, v); hi = Math.max(hi, v); }); if (ext && !f.auto) fibLevels(f, true).filter((l) => l.ext && l.r <= 1.618).forEach((l) => { lo = Math.min(lo, l.p); hi = Math.max(hi, l.p); }); });
  const span = hi - lo || 1; lo -= span * 0.05; hi += span * 0.05;
  const X = (i) => (i + 0.5) * (pw / n), Y = (v) => top + (hi - v) / (hi - lo) * ph, bw = Math.max(1, pw / n * 0.64), tfont = (w < 500 ? "9.5px" : "11px") + " ui-monospace,monospace";
  c._geo = { pw, n, top, ph, hi, lo, h, padB };
  x.clearRect(0, 0, w, h); x.font = tfont; x.textBaseline = "middle"; x.textAlign = "left";
  for (let g = 0; g <= 5; g++) { const v = lo + (hi - lo) * g / 5, y = Y(v); x.strokeStyle = "#28281f"; x.beginPath(); x.moveTo(0, y); x.lineTo(pw, y); x.stroke(); x.fillStyle = "#848075"; x.fillText(price(v), pw + 6, y); }
  const maxV = Math.max(...cs.map((k) => k[5]), 1);
  // --- Fibonacci (altlarında: mumların arkasında)
  const tags = [];
  fibs.forEach((f) => {
    const ia = idxOf(cs, f.ta), x0 = Math.max(0, X(ia) - 4), lev = fibLevels(f, f.auto ? true : ext), up = f.b > f.a;
    const g1 = f.b - (f.b - f.a) * 0.618, g2 = f.b - (f.b - f.a) * 0.65; x.fillStyle = f.auto ? "rgba(245,158,11,.10)" : "rgba(245,158,11,.18)"; x.fillRect(x0, Math.min(Y(g1), Y(g2)), pw - x0, Math.max(3, Math.abs(Y(g1) - Y(g2))));
    lev.forEach((l) => { if (l.p < lo || l.p > hi) return; const y = Y(l.p), col = l.ext ? "#a78bfa" : FIB_COL[l.r], key = l.r === 0.5 || l.r === 0.618; 
      x.strokeStyle = col; x.globalAlpha = f.auto ? 0.55 : 0.95; x.lineWidth = key ? 2 : 1.2; x.setLineDash(l.ext ? [2, 4] : f.auto ? [7, 4] : []); x.beginPath(); x.moveTo(x0, y); x.lineTo(pw, y); x.stroke(); x.setLineDash([]); x.lineWidth = 1; x.globalAlpha = 1;
      x.fillStyle = col; x.font = "bold " + tfont; x.textAlign = "left"; x.fillText(((l.r * 100) % 1 ? (l.r * 100).toFixed(1) : (l.r * 100).toFixed(0)) + "%" + (l.ext ? " hedef" : "") + (f.auto ? " ·oto" : ""), x0 + 4, y - 8);
      x.textAlign = "right"; x.fillText(price(l.p), pw - 4, y - 8); x.textAlign = "left"; x.font = tfont; tags.push({ y, col, p: l.p }); });
    x.strokeStyle = f.auto ? "rgba(251,191,36,.6)" : "#fbbf24"; x.lineWidth = f.auto ? 1 : 1.8; x.setLineDash([3, 3]); x.beginPath(); x.moveTo(X(ia), Y(f.a)); x.lineTo(X(idxOf(cs, f.tb)), Y(f.b)); x.stroke(); x.setLineDash([]); x.lineWidth = 1;
    [[ia, f.a], [idxOf(cs, f.tb), f.b]].forEach(([i, v]) => { x.fillStyle = "#fbbf24"; x.beginPath(); x.arc(X(i), Y(v), f.auto ? 3 : 4.5, 0, 7); x.fill(); });
  });
  (cd.levels || []).forEach((v) => { if (v > lo && v < hi) { x.strokeStyle = "rgba(45,212,191,.35)"; x.setLineDash([4, 4]); x.beginPath(); x.moveTo(0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.setLineDash([]); } });
  cs.forEach((k, i) => { const up = k[4] >= k[1], col = up ? "#22c55e" : "#ef4444"; x.fillStyle = col; x.strokeStyle = col; const cx = X(i);
    x.beginPath(); x.moveTo(cx, Y(k[2])); x.lineTo(cx, Y(k[3])); x.stroke(); const y1 = Y(Math.max(k[1], k[4])), y2 = Y(Math.min(k[1], k[4])); x.fillRect(cx - bw / 2, y1, bw, Math.max(1, y2 - y1));
    if (maxV > 1) { x.globalAlpha = 0.28; x.fillRect(cx - bw / 2, h - padB - (k[5] / maxV) * volH, bw, (k[5] / maxV) * volH); x.globalAlpha = 1; } });
  const line = (arr, col, dash) => { if (!arr) return; x.strokeStyle = col; x.lineWidth = 1.3; if (dash) x.setLineDash(dash); x.beginPath(); let st = false; arr.slice(-n).forEach((v, i) => { if (v == null) return; const px = X(i), py = Y(v); st ? x.lineTo(px, py) : (x.moveTo(px, py), st = true); }); x.stroke(); x.setLineDash([]); x.lineWidth = 1; };
  line(ov.bb_up, "#6e6a5f", [3, 3]); line(ov.bb_lo, "#6e6a5f", [3, 3]); line(ov.ema200, "#a78bfa"); line(ov.ema50, "#4c9aff"); line(ov.ema20, "#f59e0b");
  [[plan?.stop, "#ef4444", "STOP"], [plan?.target, "#22c55e", "HEDEF"]].forEach(([v, col, t]) => { if (!v) return; x.strokeStyle = col; x.setLineDash([6, 4]); x.beginPath(); x.moveTo(0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = col; x.fillText(t, 4, Y(v) - 6); });
  (cd.markers || []).forEach((m) => { const k = cs[m.i]; if (!k || m.i >= n) return; const cx = X(m.i); x.fillStyle = m.dir > 0 ? "#22c55e" : "#ef4444"; x.beginPath();
    if (m.dir > 0) { const y = Y(k[3]) + 10; x.moveTo(cx, y - 7); x.lineTo(cx - 4, y); x.lineTo(cx + 4, y); } else { const y = Y(k[2]) - 10; x.moveTo(cx, y + 7); x.lineTo(cx - 4, y); x.lineTo(cx + 4, y); } x.fill(); });
  // sağ eksen fiyat etiketleri (fib seviyeleri: renkli kutu)
  tags.forEach((t) => { x.fillStyle = t.col; x.fillRect(pw, t.y - 7, padR - 2, 14); x.fillStyle = "#11110d"; x.fillText(price(t.p), pw + 4, t.y); });
  const last = cs[n - 1], ly = Y(last[4]); x.strokeStyle = last[4] >= last[1] ? "#22c55e" : "#ef4444"; x.setLineDash([2, 3]); x.beginPath(); x.moveTo(0, ly); x.lineTo(pw, ly); x.stroke(); x.setLineDash([]);
  x.fillStyle = last[4] >= last[1] ? "#22c55e" : "#ef4444"; x.fillRect(pw, ly - 8, padR - 2, 16); x.fillStyle = "#06100a"; x.fillText(price(last[4]), pw + 4, ly);
  x.fillStyle = "#848075"; [0, Math.floor(n / 2), n - 1].forEach((i) => { x.textAlign = i === 0 ? "left" : i === n - 1 ? "right" : "center"; x.fillText(dt(cs[i][0]), i === n - 1 ? pw : X(i), h - 8); }); x.textAlign = "left";
  // çizim modu: bekleyen nokta + önizleme
  const hv = c._hv; if (C.tool === "fib" && C.pending) { const ia = idxOf(cs, C.pending.t); x.fillStyle = "#fbbf24"; x.beginPath(); x.arc(X(ia), Y(C.pending.p), 5, 0, 7); x.fill(); if (hv) { x.strokeStyle = "#fbbf24"; x.setLineDash([4, 3]); x.beginPath(); x.moveTo(X(ia), Y(C.pending.p)); x.lineTo(hv.x, hv.y); x.stroke(); x.setLineDash([]); } }
  if (hv && hv.x < pw) { const i = Math.max(0, Math.min(n - 1, Math.floor(hv.x / (pw / n)))), k = cs[i], cx = X(i), vv = hi - (hv.y - top) / ph * (hi - lo);
    x.strokeStyle = "#9d9a90"; x.setLineDash([2, 3]); x.beginPath(); x.moveTo(cx, 0); x.lineTo(cx, h - padB); x.moveTo(0, hv.y); x.lineTo(pw, hv.y); x.stroke(); x.setLineDash([]);
    x.fillStyle = "#49483b"; x.fillRect(pw, hv.y - 8, padR - 2, 16); x.fillStyle = "#eceae6"; x.fillText(price(vv), pw + 4, hv.y);
    x.fillStyle = "rgba(17,16,13,.92)"; x.fillRect(8, 8, 330, 20); x.fillStyle = "#dbd8d1"; x.fillText(`${dt(k[0])}  A ${price(k[1])}  Y ${price(k[2])}  D ${price(k[3])}  K ${price(k[4])}`, 14, 18); }
  c.style.cursor = C.tool === "fib" ? "crosshair" : "default";
}
function chartPoint(c, e) { const r = c.getBoundingClientRect(), g = c._geo, cs = state.chart.cd.candles; if (!g) return null; const mx = e.clientX - r.left, my = e.clientY - r.top;
  const i = Math.max(0, Math.min(g.n - 1, Math.floor(mx / (g.pw / g.n)))), k = cs[i]; let p = g.hi - (my - g.top) / g.ph * (g.hi - g.lo);
  const yH = g.top + (g.hi - k[2]) / (g.hi - g.lo) * g.ph, yL = g.top + (g.hi - k[3]) / (g.hi - g.lo) * g.ph; // mum tepe/dibine yapış (14 px içinde)
  if (Math.abs(my - yH) < 14 && Math.abs(my - yH) <= Math.abs(my - yL)) p = k[2]; else if (Math.abs(my - yL) < 14) p = k[3];
  return { x: mx, y: my, t: k[0], p }; }
function chartInit(mid, symbol, cd, plan) {
  state.chart = { mid, symbol, cd, plan, tool: null, pending: null, auto: store.get("gat_fib_auto") !== "0", ext: store.get("gat_fib_ext") !== "0" };
  const c = $("#chart"); if (!c) return; const C = state.chart;
  const draw = () => drawCandles(c, C.cd, C.plan);
  c.onmousemove = (e) => { c._hv = { x: e.clientX - c.getBoundingClientRect().left, y: e.clientY - c.getBoundingClientRect().top }; draw(); };
  c.onmouseleave = () => { c._hv = null; draw(); };
  c.onclick = (e) => { if (C.tool !== "fib") return; const pt = chartPoint(c, e); if (!pt) return;
    if (!C.pending) { C.pending = { t: pt.t, p: pt.p }; setHint("Şimdi hareketin BİTİŞ noktasına tıkla."); }
    else { const l = fibLoad(); l.push({ ta: C.pending.t, a: C.pending.p, tb: pt.t, b: pt.p }); fibSave(l.slice(-8)); C.pending = null; C.tool = null; setHint(""); fibUi(); }
    draw(); };
  document.onkeydown = (e) => { if (e.key === "Escape" && C.tool) { C.tool = null; C.pending = null; setHint(""); fibUi(); draw(); } };
  const setHint = (t) => { const el = $("#fib-hint"); if (el) el.textContent = t; };
  const fibUi = () => { const l = fibLoad(), box = $("#fib-list"); if (!box) return; $("#fib-draw").classList.toggle("on", C.tool === "fib");
    box.innerHTML = l.map((f, i) => `<span class="chipx">Fib ${i + 1}: ${price(f.a)} → ${price(f.b)} <a href="#" data-del="${i}" title="Sil">✕</a></span>`).join(""); box.querySelectorAll("[data-del]").forEach((a) => (a.onclick = (ev) => { ev.preventDefault(); const q = fibLoad(); q.splice(+a.dataset.del, 1); fibSave(q); fibUi(); draw(); })); };
  $("#fib-draw").onclick = () => { C.tool = C.tool === "fib" ? null : "fib"; C.pending = null; setHint(C.tool ? "Hareketin BAŞLANGIÇ noktasına tıkla (dip ya da tepe; mum ucuna yapışır). Çıkmak için Esc." : ""); fibUi(); draw(); };
  $("#fib-clear").onclick = () => { fibSave([]); fibUi(); draw(); };
  $("#fib-auto").checked = C.auto; $("#fib-auto").onchange = (e) => { C.auto = e.target.checked; store.set("gat_fib_auto", C.auto ? "1" : "0"); draw(); };
  $("#fib-ext").checked = C.ext; $("#fib-ext").onchange = (e) => { C.ext = e.target.checked; store.set("gat_fib_ext", C.ext ? "1" : "0"); draw(); };
  fibUi(); draw();
}
async function chartRefresh() { // her 15 sn gerçek mumları yeniden çek (yeni kapanışlar, güncel formasyon işaretleri)
  const C = state.chart; if (!C || state.route !== "#/market/" + C.mid + "/" + encodeURIComponent(C.symbol) && !state.route.endsWith("/" + C.symbol)) return;
  try { const nd = await api(`/candles?market=${encodeURIComponent(C.mid)}&symbol=${encodeURIComponent(C.symbol)}`); if (state.chart === C && nd && nd.candles) { C.cd = nd; chartRedraw(); } } catch { /* bir sonraki turda */ }
}
function drawLine(c, series, opts = {}) {
  const { x, w, h } = sizeCanvas(c); const pts = series; if (pts.length < 2) return; const padR = 70, padB = 20, pw = w - padR;
  let lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1])); const sp = hi - lo || 1; lo -= sp * 0.05; hi += sp * 0.05;
  const t0 = pts[0][0], t1 = pts[pts.length - 1][0]; const X = (t) => (t - t0) / (t1 - t0) * pw, Y = (v) => 8 + (hi - v) / (hi - lo) * (h - padB - 8);
  x.clearRect(0, 0, w, h); x.font = "11px ui-monospace,monospace"; x.textBaseline = "middle";
  for (let g = 0; g <= 4; g++) { const v = lo + (hi - lo) * g / 4; x.strokeStyle = "#28281f"; x.beginPath(); x.moveTo(0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.fillStyle = "#848075"; x.fillText(num(v, 0), pw + 6, Y(v)); }
  if (opts.base) { x.strokeStyle = "#605c50"; x.setLineDash([4, 4]); x.beginPath(); x.moveTo(0, Y(opts.base)); x.lineTo(pw, Y(opts.base)); x.stroke(); x.setLineDash([]); }
  x.strokeStyle = opts.color || "#4c9aff"; x.lineWidth = 1.8; x.beginPath(); pts.forEach((p, i) => (i ? x.lineTo(X(p[0]), Y(p[1])) : x.moveTo(X(p[0]), Y(p[1])))); x.stroke(); x.lineWidth = 1;
  x.fillStyle = "#848075"; x.textAlign = "left"; x.fillText(dt(t0), 0, h - 8); x.textAlign = "right"; x.fillText(dt(t1), pw, h - 8); x.textAlign = "left";
}


/* ---------------------------------------------------------------- sinyaller (al/sat seviyeleri) */
const ZONE_ATR = 0.25, STATE_TXT = { ENTER: "GİRİŞ BÖLGESİNDE — şimdi girilebilir", WAIT: "Girişin gerisinde — giriş bölgesine gelmesini bekle", CHASE: "Giriş geçildi — kovalama", TARGET: "HEDEFE ULAŞTI — kâr al", STOP: "STOP seviyesine ulaştı — sinyal geçersiz" };
function planView(p) { const z = ZONE_ATR * (p.atr || 0); return { side: p.side, lo: p.entry - z, hi: p.entry + z, entry: p.entry, stop: p.stop, target: p.target }; }
function sigState(p, px) {
  const v = planView(p), long = v.side === "long";
  if ((long && px <= v.stop) || (!long && px >= v.stop)) return "STOP";
  if ((long && px >= v.target) || (!long && px <= v.target)) return "TARGET";
  if (px >= v.lo && px <= v.hi) return "ENTER";
  return (px < v.lo) === long ? "WAIT" : "CHASE";
}
const STCLS = { ENTER: "up", WAIT: "warn", CHASE: "warn", TARGET: "up", STOP: "down" };
function planCell(r) {
  if (!r.plan) return `<span class="dim">—</span>`;
  const v = planView(r.plan), buy = v.side === "long";
  return `<div><b class="${buy ? "up" : "down"}">${buy ? "AL" : "SAT"}</b> ${price(v.lo)}–${price(v.hi)}</div><div class="down">Stop ${price(v.stop)}</div><div class="up">Hedef ${price(v.target)}</div>`;
}

/* ---- Küresel sinyal paneli ---- */
function spark(a, w = 90, h = 26) {
  if (!a || a.length < 2) return ""; const lo = Math.min(...a), hi = Math.max(...a) || 1, X = (i) => i * w / (a.length - 1), Y = (v) => h - 2 - (hi === lo ? 0.5 : (v - lo) / (hi - lo)) * (h - 4);
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><path d="${a.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1)).join("")}" fill="none" stroke="${a[a.length - 1] >= a[0] ? "#22c55e" : "#ef4444"}" stroke-width="1.6"/></svg>`;
}
function globalHTML(g) {
  const fg = g.fear_greed, sc = (x) => (x.side === "AL" ? "up" : x.side === "SAT" ? "down" : "muted");
  return `<div class="sec">🌍 Küresel veri → sinyal <span class="muted small">· rejim: <b>${esc(g.regime || "—")}</b> · ${g.macro_ok ?? 0}/${g.macro_total ?? 0} makro kaynak${g.data_source === "simulated" ? " · SİMÜLASYON" : ""}</span></div>
  <div class="grid g4" style="margin-bottom:10px">${g.markets.map((m) => `<div class="card" style="padding:10px"><div class="small muted">${esc(m.label)}</div>${m.price == null ? `<div class="small warn">alınamadı</div>` : `<div class="mono" style="font-size:16px">${price(m.price)}</div><div style="display:flex;justify-content:space-between;align-items:center"><span class="${cls(m.chg_pct)} small">${pct(m.chg_pct)}</span>${spark(m.spark)}</div>`}</div>`).join("")}</div>
  <div class="grid g2"><div class="card"><h3>Küresel yön sinyalleri</h3>${g.signals.map((x) => `<div style="padding:8px 0;border-bottom:1px solid rgba(255,255,255,.06)"><div style="display:flex;justify-content:space-between;gap:8px"><b>${esc(x.title)}</b><span class="${sc(x)}"><b>${esc(x.side)}</b> · ${x.strength}</span></div><div class="small muted">${esc(x.reason)}</div><div class="small dim">Etkilenen: ${x.assets.map(esc).join(", ")} · kaynak: ${esc(x.source)}</div></div>`).join("")}${fg ? `<div class="small muted" style="margin-top:8px">Kripto Korku/Açgözlülük: <b>${esc(fg.value)}</b> ${esc(fg.label || fg.classification || "")}</div>` : ""}</div>
  <div class="card"><h3>Haber akışı <span class="small muted">${g.news_tilt.sources.length} kaynak · ${g.news_tilt.bull} olumlu / ${g.news_tilt.bear} olumsuz başlık</span></h3>${g.news.length ? g.news.map((n) => `<div style="padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06)"><span class="${n.tilt > 0 ? "up" : n.tilt < 0 ? "down" : "muted"}">${n.tilt > 0 ? "▲" : n.tilt < 0 ? "▼" : "•"}</span> ${n.link ? `<a href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>` : esc(n.title)} <span class="small dim">· ${esc(n.source)} · ${ago(n.ts)}</span></div>`).join("") : `<div class="small muted">Haber kaynaklarından henüz başlık gelmedi (ağ erişimi gerekir).</div>`}</div></div>
  ${g.picks.length ? `<div class="card" style="margin-top:10px"><h3>Varlık sinyalleri × küresel rüzgâr</h3><div class="chips" style="margin:0">${g.picks.map((p) => `<a class="cp" href="#/market/${esc(p.market)}/${encodeURIComponent(p.symbol)}"><b class="${p.side === "AL" ? "up" : "down"}">${p.side}</b> ${esc(p.symbol)} · %${Math.round((p.confidence || 0) * 100)} · rüzgâr: ${esc(p.global_wind)}</a>`).join("")}</div></div>` : ""}
  ${Object.keys(g.missing || {}).length ? `<div class="small warn" style="margin-top:8px">Alınamayan: ${Object.values(g.missing).map((m) => esc(m.label)).join(", ")} — Yahoo/Stooq yanıt vermedi; otomatik yeniden denenir.</div>` : ""}`;
}
async function pageSignals() {
  const [r, g] = await Promise.all([api("/signals"), api("/global/signals").catch((e) => ({ err: e.message }))]); state.sigs = {};
  r.signals.forEach((s) => (state.sigs[s.market + ":" + s.symbol] = s.plan.side ? { side: s.plan.side, entry: s.plan.entry, stop: s.plan.stop, target: s.plan.target, atr: s.atr } : null));
  setMain(`<div class="page-head"><div><h2>Sinyaller · ne zaman al, ne zaman sat</h2><div class="muted">Aktif AL/SAT sinyalleri. <b>Giriş bölgesi</b> = sinyal fiyatı ± ${ZONE_ATR} ATR. Durum, canlı fiyatla her saniye yeniden hesaplanır; bölgeye girince, hedefe ya da stop'a değince bildirim gelir. Paper işlem — emri sen onaylarsın.</div></div></div>
  ${g.err ? `<div class="card warn">Küresel veri alınamadı: ${esc(g.err)}</div>` : globalHTML(g)}
  <div class="sec">Aktif AL/SAT planları</div>
  ${r.signals.length ? `<div class="card scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Canlı fiyat</th><th class="r">Giriş bölgesi</th><th class="r">Stop</th><th class="r">Hedef</th><th class="r">Ödül/Risk</th><th>Durum</th><th class="r">Güven</th><th>Sinyal</th></tr></thead><tbody>
  ${r.signals.map((s) => { const v = planView({ ...s.plan, atr: s.atr }), buy = s.plan.side === "long", k = s.market + ":" + s.symbol, st = s.state;
    return `<tr class="row" onclick="go('#/market/${esc(s.market)}/${encodeURIComponent(s.symbol)}')"><td><b>${esc(s.symbol)}</b><div class="small muted">${esc(s.name)}${s.simulated ? " · SİMÜLASYON" : ""}${s.market_open === false ? " · seans kapalı" : ""}</div></td>
    <td><b class="${buy ? "up" : "down"}">${buy ? "AL" : "SAT"}</b></td><td class="r mono" data-px="${esc(k)}">${price(s.price)}</td><td class="r mono">${price(v.lo)} – ${price(v.hi)}</td><td class="r mono down">${price(s.plan.stop)}</td><td class="r mono up">${price(s.plan.target)}</td>
    <td class="r mono">${num(s.plan.net_rr)}</td><td class="small" data-st="${esc(k)}"><span class="${STCLS[st] || ""}">${esc(STATE_TXT[st] || "—")}</span></td><td class="r mono">%${Math.round((s.confidence || 0) * 100)}</td><td class="small muted">${s.created_ts ? dt(s.created_ts) : ""}${s.live ? ' · <span class="up">canlı</span>' : ""}</td></tr>`; }).join("")}
  </tbody></table></div>` : `<div class="card muted">Şu an kurallardan geçen AL/SAT sinyali yok. Bu normaldir: robot çoğu zaman BEKLE der; sinyal oluşunca burada ve bildirimlerde görünür.</div>`}
  <div class="small dim" style="margin-top:10px">Bu bir yatırım tavsiyesi değildir; seviyeler ATR ve destek/direnç ile hesaplanan simülasyon planıdır. Gecikmeli (Yahoo) verilerde giriş bölgesi geçmiş olabilir.</div>`);
  state.pageTimer = setTimeout(() => state.route === "#/signals" && pageSignals(), 60000);
}
function patchSigStates(prices) {
  Object.entries(prices || {}).forEach(([k, v]) => { const p = state.sigs && state.sigs[k]; if (!p) return; const el = document.querySelector(`[data-st="${CSS.escape(k)}"]`); if (!el) return; const st = sigState(p, v[0]); el.innerHTML = `<span class="${STCLS[st] || ""}">${esc(STATE_TXT[st])}</span>`; });
}

/* ---------------------------------------------------------------- yapay zekâ merkezi */
state.aiTab = "sum"; state.aiSel = state.aiSel || "crypto|BTC/USDT";
const VOTE_B = { BUY: ["up", "AL"], SELL: ["down", "SAT"], HOLD: ["off", "BEKLE"], ABSTAIN: ["off", "ÇEKİMSER"], VETO: ["down", "VETO"], CAUTION: ["warn", "DİKKAT"], OK: ["on", "ONAY"] };
function renderInsight(r) {
  const c = r.consensus, d = r.bull_bear, sm = r.smart_money || {}, of = r.order_flow || {}, rk = r.risk || {}, sz = rk.sizing, ds = rk.dynamic_stop, ex = rk.exposure, em = rk.emergency;
  const kv = (o) => Object.entries(o).filter(([k, v]) => (typeof v === "number" || typeof v === "string") && k !== "source" && k !== "execution_authorized" && k !== "note").map(([k, v]) => `<dt>${esc(k.replace(/_/g, " "))}</dt><dd>${typeof v === "number" ? num(v, 3) : esc(v)}</dd>`).join("");
  return `<div class="tiles"><div class="tile"><div class="t-l">${esc(r.symbol)} · ${esc(r.name)}</div><div class="t-v">${price(r.price)}</div><div class="t-s">${r.simulated ? "SİMÜLASYON verisi" : "gerçek veri"}</div></div>
  <div class="tile"><div class="t-l">Karar</div><div class="t-v" style="font-size:18px">${bdg(r.action === "BUY" ? "up" : r.action === "SELL" ? "down" : "off", r.action_label)}</div><div class="t-s">güven %${Math.round((r.confidence || 0) * (r.confidence > 1 ? 1 : 100))}</div></div>
  <div class="tile"><div class="t-l">Kurul</div><div class="t-v">${c.buy_votes}–${c.sell_votes}</div><div class="t-s">alış–satış oyu</div></div>
  <div class="tile"><div class="t-l">Boğa gücü</div><div class="t-v">%${Math.round(d.bull_power * 100)}</div><div class="t-s">${d.winner === "bull" ? "boğa önde" : d.winner === "bear" ? "ayı önde" : "denge"}</div></div></div>
  <div class="small muted" style="margin-bottom:10px">${esc(c.summary)}</div>
  <div class="sec">Çok ajanlı kurul</div><div class="card scroll-x"><table class="tbl"><thead><tr><th>Oy</th><th>Ajan</th><th>Güç</th><th>Gerekçe</th></tr></thead><tbody>${c.agents.map((a) => { const v = VOTE_B[a.vote] || ["off", a.vote]; return `<tr><td>${bdg(v[0], v[1])}</td><td><b>${esc(a.name)}</b></td><td style="min-width:90px"><div class="bar ${a.vote === "SELL" ? "dn" : ""}"><i style="width:${Math.round(Math.min(1, a.strength) * 100)}%"></i></div></td><td class="small muted">${esc(a.note || "")}</td></tr>`; }).join("")}</tbody></table></div>
  <div class="sec">Boğa ve Ayı tartışması</div><div class="grid g2" style="align-items:start">
  <div class="card"><h3 class="up">▲ Boğa tezi</h3>${d.bull.length ? d.bull.map((x) => `<div class="chk"><span class="mono up">+${num(x.score, 2)}</span><div>${esc(x.label)}<div class="d">${esc(x.text)}</div></div></div>`).join("") : `<div class="muted">Yükseliş yönlü motor yok.</div>`}</div>
  <div class="card"><h3 class="down">▼ Ayı tezi</h3>${d.bear.length ? d.bear.map((x) => `<div class="chk"><span class="mono down">${num(x.score, 2)}</span><div>${esc(x.label)}<div class="d">${esc(x.text)}</div></div></div>`).join("") : `<div class="muted">Düşüş yönlü motor yok.</div>`}</div></div>
  ${(d.devil_args || []).length ? `<div class="banner sim" style="margin-top:12px"><b>Şeytanın avukatı:</b> ${d.devil_args.map(esc).join(" · ")}</div>` : ""}
  <div class="sec">Akıllı para ve emir akışı</div><div class="grid g2" style="align-items:start">
  <div class="card"><h3>Akıllı para (vekil) ${sm.available ? bdg(sm.score > 0.25 ? "up" : sm.score < -0.25 ? "down" : "off", sm.label) : ""}</h3>${sm.available ? `<dl class="kv"><dt>skor</dt><dd>${num(sm.score, 2)}</dd><dt>CMF</dt><dd>${num(sm.cmf, 3)}</dd><dt>OBV eğimi</dt><dd>${num(sm.obv_slope, 3)}</dd></dl>${(sm.events || []).map((e) => `<div class="small" style="margin-top:6px">• ${esc(e.text)} <span class="dim">(${e.bars_ago} mum önce)</span></div>`).join("")}` : `<div class="muted">Hacim verisi yok veya yetersiz.</div>`}<div class="small dim" style="margin-top:8px">${esc(sm.note || "")}</div></div>
  <div class="card"><h3>Emir akışı ${bdg("info", of.source === "binance_depth" ? "EMİR DEFTERİ" : "MUM VEKİLİ")}</h3>${kv(of) ? `<dl class="kv">${kv(of)}</dl>` : `<div class="muted">Veri yok.</div>`}<div class="small dim" style="margin-top:8px">${esc(of.note || "Gerçek dark-pool verisi yoktur.")}</div></div></div>
  <div class="sec">Risk yöneticisi</div><div class="grid g3" style="align-items:start">
  <div class="card"><h3>Pozisyon büyüklüğü</h3>${sz && sz.ok ? `<dl class="kv"><dt>miktar</dt><dd>${num(sz.qty, 4)}</dd><dt>tutar</dt><dd>${num(sz.notional, 0)}</dd><dt>riske edilen</dt><dd>${num(sz.risk_amount, 0)} (%${num(sz.risk_pct, 2)})</dd><dt>stop mesafesi</dt><dd>%${num(sz.stop_distance_pct, 2)}</dd></dl>${sz.capped_by_max_position ? `<div class="small warn">Azami pozisyon sınırıyla kısıldı.</div>` : ""}` : `<div class="muted">Aktif işlem planı yok.</div>`}</div>
  <div class="card"><h3>Dinamik stop</h3>${ds ? `<dl class="kv"><dt>stop</dt><dd>${price(ds.stop)}</dd><dt>ATR</dt><dd>${price(ds.atr)}</dd></dl><div class="small dim" style="margin-top:6px">${esc(ds.method)}</div>` : `<div class="muted">Yön yok.</div>`}</div>
  <div class="card"><h3>Portföy riski</h3>${ex ? `<dl class="kv"><dt>açık pozisyon</dt><dd>${ex.open} / ${ex.limit}</dd></dl>${(ex.warnings || []).map((w) => `<div class="small warn" style="margin-top:6px">⚠ ${esc(w)}</div>`).join("")}` : ""}${em ? `<div class="small ${em.halt ? "down" : "up"}" style="margin-top:8px">${esc(em.text)}</div>` : ""}</div></div>
  <div class="small dim" style="margin-top:12px">Bu analiz yatırım tavsiyesi değildir. Karar kuralı değişmez; kurul yalnızca nedenini ve kimin karşı çıktığını gösterir.</div>`;
}
async function pageAI() {
  const tabs = [["sum", "Özet"], ["council", "Analiz kurulu"], ["opp", "Fırsat tarayıcı"], ["corr", "Piyasa korelasyonu"], ["port", "Portföy optimizasyonu"], ["pred", "Tahmin geçmişi & liderlik"], ["rep", "Günlük rapor"]];
  setMain(`<div class="page-head"><div><h2>Yapay Zekâ Merkezi</h2><div class="muted">Tüm piyasaları tarayan çok ajanlı kurul, boğa/ayı tartışması, akıllı para, risk yönetimi, fırsat tarayıcı ve kendi tahmin karnesi · hepsi paper ve bilgi amaçlıdır, yatırım tavsiyesi değildir.</div></div></div>
  <div class="tabs">${tabs.map(([k, n]) => `<a class="tab ${state.aiTab === k ? "active" : ""}" href="#" data-t="${k}" style="text-decoration:none">${n}</a>`).join("")}</div><div id="ai-body"><div class="muted">Yükleniyor…</div></div>`);
  document.querySelectorAll("[data-t]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); state.aiTab = a.dataset.t; pageAI(); }));
  const body = $("#ai-body"), go2 = (m, s) => `onclick="go('#/market/${esc(m)}/${encodeURIComponent(s)}')"`;
  try {
    if (state.aiTab === "sum") {
      const [rg, op, pr, au] = await Promise.all([api("/ai/regime").catch(() => ({})), api("/ai/opportunities").catch(() => ({ rows: [] })), api("/ai/predictions").catch(() => ({})), api("/auto").catch(() => ({}))]);
      const RN = { trend_up: "Yükseliş trendi", trend_down: "Düşüş trendi", range: "Yatay", volatile: "Oynak", high_vol: "Yüksek oynaklık" };
      const ov = rg.overall ? (RN[rg.overall] || rg.overall) : "—", cnt = rg.counts || {}, tot = Object.values(cnt).reduce((a, b) => a + b, 0);
      const rows = op.rows || [], buy = rows.filter((o) => (o.action || o.bias) === "BUY").length, sell = rows.filter((o) => (o.action || o.bias) === "SELL").length;
      body.innerHTML = `<div class="tiles">
      <div class="tile"><div class="t-l">Genel piyasa rejimi</div><div class="t-v" style="font-size:17px">${esc(ov)}</div><div class="t-s">${tot} ürün tarandı</div></div>
      <div class="tile"><div class="t-l">Fırsat sayısı</div><div class="t-v">${rows.length}</div><div class="t-s"><span class="up">${buy} AL</span> · <span class="down">${sell} SAT</span></div></div>
      <div class="tile"><div class="t-l">Tahmin isabeti</div><div class="t-v">${pr.win_rate == null ? "—" : "%" + Math.round(pr.win_rate * 100)}</div><div class="t-s">${pr.closed || 0} sonuçlanan / ${pr.total || 0} kayıt</div></div>
      <div class="tile"><div class="t-l">Ortalama R</div><div class="t-v">${pr.avg_r == null ? "—" : num(pr.avg_r)}</div><div class="t-s">risk birimi başına</div></div>
      <div class="tile"><div class="t-l">Otomatik al/sat</div><div class="t-v" style="font-size:16px">${bdg(au.enabled ? "on" : "off", au.enabled ? "AÇIK" : "KAPALI")}</div><div class="t-s">${(au.open || []).length} açık pozisyon</div></div></div>
      <div class="sec">Piyasa bazında rejim dağılımı</div>
      <div class="card scroll-x">${Object.keys(rg.by_market || {}).length ? `<table class="tbl"><thead><tr><th>Piyasa</th><th>Baskın rejim</th><th>Dağılım</th><th class="r">Ürün</th></tr></thead><tbody>${Object.entries(rg.by_market).map(([m, v]) => `<tr><td><b>${esc(((state.markets || []).find((x) => x.id === m) || {}).name || m)}</b></td><td>${esc(RN[v.dominant] || v.dominant)}</td><td class="small muted">${Object.entries(v.counts).map(([k, n]) => esc(RN[k] || k) + " " + n).join(" · ")}</td><td class="r mono">${v.n}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Henüz analiz edilmiş ürün yok; tarama sürüyor.</div>`}</div>
      <div class="sec">En iyi 5 fırsat</div>
      <div class="card scroll-x">${rows.length ? `<table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Puan</th><th>Giriş · Stop · Hedef</th></tr></thead><tbody>${rows.slice(0, 5).map((o) => `<tr class="row" ${go2(o.market, o.symbol)}><td><b>${esc(o.symbol)}</b><div class="small muted">${esc(o.name)}${o.simulated ? " · SİMÜLASYON" : ""}</div></td><td>${bdg((o.action || o.bias) === "BUY" ? "up" : "down", (o.action || o.bias) === "BUY" ? "AL" : "SAT")}</td><td class="r mono"><b>${o.score}</b></td><td class="small mono">${planCell(o)}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Şu an kurallardan geçen fırsat yok. Robot çoğu zaman bekler.</div>`}</div>
      <div class="small dim" style="margin-top:10px">Ayrıntı için “Analiz kurulu” sekmesinden bir ürün seç.</div>`; }
    else if (state.aiTab === "council") {
      const mk = await api("/markets");
      const opts = mk.markets.map((m) => `<optgroup label="${esc(m.name)}">${m.instruments.map((i) => `<option value="${esc(m.id)}|${esc(i.symbol)}" ${state.aiSel === m.id + "|" + i.symbol ? "selected" : ""}>${esc(i.symbol)} · ${esc(i.name)}</option>`).join("")}</optgroup>`).join("");
      body.innerHTML = `<div class="card" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><b>Ürün</b><select id="ai-sel" style="max-width:340px">${opts}</select><button class="btn primary" id="ai-go">Analiz et</button><span class="small dim">Analiz kapalı mumlarla yapılır; birkaç saniye sürebilir.</span></div><div id="ai-out" style="margin-top:14px"></div>`;
      const run = async () => { state.aiSel = $("#ai-sel").value; const [m, sy] = state.aiSel.split("|"), out = $("#ai-out"); out.innerHTML = `<div class="muted">Kurul toplanıyor…</div>`;
        try { const r = await api("/ai/insight?market=" + encodeURIComponent(m) + "&symbol=" + encodeURIComponent(sy)); out.innerHTML = renderInsight(r); } catch (e) { out.innerHTML = `<div class="banner crit">${esc(e.message)}</div>`; } };
      $("#ai-go").onclick = run; $("#ai-sel").onchange = run; run(); }
    else if (state.aiTab === "opp") { const r = await api("/ai/opportunities");
      body.innerHTML = r.rows.length ? `<div class="card scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Puan</th><th>Giriş · Stop · Hedef</th><th>Neden</th></tr></thead><tbody>${r.rows.map((o) => `<tr class="row" ${go2(o.market, o.symbol)}><td><b>${esc(o.symbol)}</b><div class="small muted">${esc(o.name)}${o.simulated ? " · SİMÜLASYON" : ""}</div></td><td>${o.action === "BUY" || o.bias === "BUY" ? '<b class="up">AL</b>' : '<b class="down">SAT</b>'}${o.action === "NO_TRADE" ? '<div class="small dim">izlemede</div>' : ""}</td><td class="r mono"><b>${o.score}</b></td><td class="small mono">${planCell(o)}</td><td class="small muted">${o.why.map(esc).join(" · ")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="card muted">Şu an sıralanacak fırsat yok. Robot çoğu zaman bekler; tarama sürüyor.</div>`; }
    else if (state.aiTab === "corr") { const r = await api("/ai/correlation");
      body.innerHTML = !r.matrix.length ? `<div class="card muted">${esc(r.note)}</div>` : `<div class="card scroll-x"><h3>Korelasyon matrisi (${r.days} gün)</h3><table class="tbl"><thead><tr><th></th>${r.names.map((n) => `<th class="r small">${esc(n)}</th>`).join("")}</tr></thead><tbody>${r.matrix.map((row, i) => `<tr><td class="small"><b>${esc(r.names[i])}</b></td>${row.map((v) => `<td class="r mono" style="background:${v >= 0 ? "rgba(34,197,94," : "rgba(239,68,68,"}${Math.min(0.55, Math.abs(v) * 0.55)})">${num(v, 2)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <div class="grid g2" style="margin-top:12px"><div class="card"><h3>En güçlü ilişkiler</h3>${r.pairs.slice(0, 6).map((p) => `<div class="chk"><span class="mono ${cls(p.corr)}">${num(p.corr, 2)}</span><div>${esc(p.a)} ↔ ${esc(p.b)}<div class="d">son 20 gün: ${num(p.recent, 2)}</div></div></div>`).join("")}</div>
      <div class="card"><h3>Son 20 günde en çok değişen</h3>${r.shifts.map((p) => `<div class="chk"><span class="mono ${cls(p.shift)}">${p.shift > 0 ? "+" : ""}${num(p.shift, 2)}</span><div>${esc(p.a)} ↔ ${esc(p.b)}<div class="d">${num(p.corr, 2)} → ${num(p.recent, 2)}</div></div></div>`).join("")}</div></div><div class="small dim" style="margin-top:8px">${esc(r.note)}</div>`; }
    else if (state.aiTab === "port") { const r = await api("/ai/portfolio");
      body.innerHTML = !r.ok ? `<div class="card muted">${esc(r.error)}</div>` : `<div class="grid g3">${Object.values(r.methods).map((m) => `<div class="card"><h3>${esc(m.label)}</h3><div class="small muted">Yıllık oynaklık %${num(m.port_vol * 100, 1)} · çeşitlendirme ${m.div_ratio}×</div>${r.names.map((n, i) => `<div style="margin:6px 0"><div style="display:flex;justify-content:space-between"><span>${esc(n)}</span><span class="mono">%${num(m.weights[i] * 100, 1)}</span></div><div class="bar"><i style="left:0;width:${Math.round(m.weights[i] * 100)}%;background:var(--blue)"></i></div></div>`).join("")}</div>`).join("")}</div>
      ${r.high_corr.length ? `<div class="banner crit" style="margin-top:12px"><b>Korelasyon riski:</b> ${r.high_corr.map((p) => `${esc(p.a)}↔${esc(p.b)} (${p.corr})`).join(", ")} — aynı yönde birikmiş risk; birlikte büyük pozisyon açma.</div>` : `<div class="banner info" style="margin-top:12px">Yüksek korelasyonlu (≥0,8) çift yok.</div>`}<div class="small dim" style="margin-top:8px">Kaynak: ${esc(r.source)}. ${esc(r.note)}</div>`; }
    else if (state.aiTab === "pred") { const r = await api("/ai/predictions" + (state.aiSim ? "?sim=1" : ""));
      body.innerHTML = `<label class="small muted"><input type="checkbox" id="ai-sim" style="width:auto;display:inline" ${state.aiSim ? "checked" : ""}> Simülasyon tahminlerini de göster (${r.excluded_simulated} gizli)</label>
      <div class="grid g4" style="margin-top:8px">${[["Toplam", r.total], ["Sonuçlanan", r.closed], ["İsabet", r.win_rate == null ? "—" : "%" + Math.round(r.win_rate * 100)], ["Ort. R", r.avg_r == null ? "—" : num(r.avg_r)]].map(([k, v]) => `<div class="card"><div class="small muted">${k}</div><div class="mono" style="font-size:22px">${v}</div></div>`).join("")}</div>
      <div class="grid g2" style="margin-top:12px;align-items:start"><div class="card"><h3>Uzman liderlik tablosu</h3>${r.leaderboard.length ? r.leaderboard.map((b, i) => `<div class="chk"><span class="mono">${i + 1}.</span><div>${esc(b.engine)} <b>%${Math.round(b.accuracy * 100)}</b><div class="d">${b.n} sonuçlanmış tahmin${b.n < 5 ? " — örnek az, güvenme" : ""}</div></div></div>`).join("") : `<div class="muted">Henüz sonuçlanmış tahmin yok. AL/SAT kararları hedef ya da stop görülünce otomatik değerlendirilir.</div>`}
      <h3 style="margin-top:14px">Öğrenme önerileri (elle onay)</h3>${r.suggestions.map((s) => `<div class="small" style="margin:5px 0"><b>${esc(s.engine)}</b>: ${esc(s.why)}</div>`).join("") || `<div class="muted small">Yeterli örnek yok.</div>`}</div>
      <div class="card scroll-x"><h3>Tahmin geçmişi</h3><table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Giriş</th><th class="r">Hedef</th><th class="r">Stop</th><th>Sonuç</th><th class="r">R</th></tr></thead><tbody>${r.recent.map((p) => `<tr><td><b>${esc(p.symbol)}</b>${p.simulated ? '<div class="small dim">sim</div>' : ""}</td><td>${p.side === "long" ? "AL" : "SAT"}</td><td class="r mono">${price(p.entry)}</td><td class="r mono up">${price(p.target)}</td><td class="r mono down">${price(p.stop)}</td><td class="small">${{ open: "açık", target: "HEDEF ✔", stop: "STOP ✖", expired: "süre doldu" }[p.status]}</td><td class="r mono ${cls(p.r)}">${p.r == null ? "—" : num(p.r)}</td></tr>`).join("") || `<tr><td colspan="7" class="muted">Kayıt yok</td></tr>`}</tbody></table></div></div>
      <div class="small dim" style="margin-top:8px">Bu, backtest değil gerçek zamanlı sanal doğrulamadır: her AL/SAT kararı kaydedilir, fiyat hedefe ya da stop'a değince sonuçlanır.</div>`;
      $("#ai-sim").onchange = (e) => { state.aiSim = e.target.checked; pageAI(); }; }
    else { const r = await api("/ai/report");
      body.innerHTML = `<div class="card"><pre style="white-space:pre-wrap;font-family:inherit;margin:0">${esc(r.text)}</pre><div style="margin-top:12px"><button class="btn primary" id="rp-send">Telefona gönder</button> <span id="rp-res" class="small"></span></div><div class="small dim" style="margin-top:8px">Her sabah otomatik göndermek için .env dosyasına REPORT_HOUR=8 yaz (Bildirimler sayfasındaki kanal ayarı gerekir).</div></div>`;
      $("#rp-send").onclick = async () => { try { const x = await api("/ai/report/send", { method: "POST", body: {} }); $("#rp-res").textContent = Object.entries(x.result).map(([k, v]) => k + ": " + v).join(" · "); } catch (e) { $("#rp-res").textContent = e.message; } }; }
  } catch (e) { body.innerHTML = `<div class="banner crit">${esc(e.message)}</div>`; }
}

/* ---------------------------------------------------------------- telefon bildirimleri */
/* ---------------------------------------------------------------- küresel veri merkezi */
const bdg = (k, t) => `<span class="bdg ${k}">${esc(t)}</span>`;
const chgCls = (v) => (v == null ? "" : v > 0 ? "up" : v < 0 ? "down" : "");
async function pageContext() {
  setMain(`<div class="page-head"><div><h2>Küresel Veri Merkezi</h2><div class="muted">Yükleniyor…</div></div></div>`);
  const [x, c, g, o] = await Promise.all([api("/context").catch((e) => ({ regime: {}, errors: { genel: e.message }, fred: {}, tr: {}, calendar: [], news: [], sources: {} })), api("/connectors"), api("/global-markets").catch(() => ({ items: [] })), api("/overview").catch(() => ({ markets: [] }))]);
  const rg = x.regime || {}, f = Object.values(x.fred || {}), tr = Object.entries(x.tr || {});
  const rgK = { risk_on: "up", caution: "warn", risk_off: "down" }[rg.regime] || "off";
  const when = x.ts ? new Date(x.ts * 1000).toLocaleTimeString("tr-TR") : "—";
  const SRC = { aktif: ["on", "AKTİF"], hata: ["err", "HATA"], "kapalı": ["off", "KAPALI"] };
  setMain(`<div class="page-head"><div><h2>Küresel Veri Merkezi</h2><div class="muted">Dünya piyasaları, makro göstergeler, ekonomik takvim ve haberler tek ekranda · son yenileme ${when} · hiçbir değer uydurulmaz, kaynak yoksa "kapalı" yazar</div></div><button class="btn" id="cx-r">Yenile</button></div>
  <div class="banner ${rg.regime === "risk_off" ? "crit" : rg.regime === "caution" ? "sim" : "info"}"><b>Küresel rejim: ${esc(rg.label || "Bilinmiyor")}</b> ${(rg.reasons || []).length ? "· " + esc(rg.reasons.join(" · ")) : "· FRED anahtarı girilince hesaplanır"} <span class="dim">— yapay zekâ kuruluna “Küresel Bağlam” ajanı olarak girer, yalnızca uyarı oyu verir.</span></div>

  <div class="sec">Canlı küresel göstergeler</div>
  <div class="tiles">${g.items.map((m) => `<div class="tile"><div class="t-l">${esc(m.label)}</div><div class="t-v mono">${m.price == null ? "—" : price(m.price)}</div>
    <div class="t-s"><span class="${chgCls(m.chg_pct)}">${m.chg_pct == null ? "" : (m.chg_pct > 0 ? "▲ +" : "▼ ") + num(m.chg_pct, 2) + "%"}</span> <span class="dim">· ${m.error ? "alınamadı" : m.simulated ? "SİMÜLASYON" : m.delayed ? "gecikmeli" : "canlı"}</span></div></div>`).join("") || `<div class="card muted">Gösterge alınamadı.</div>`}</div>

  <div class="sec">Piyasa saatleri</div>
  <div class="tiles">${(o.markets || []).map((m) => `<div class="tile"><div class="t-l">${esc(m.name)}</div><div class="t-v" style="font-size:16px">${bdg(m.open ? "on" : "off", m.open ? "AÇIK" : "KAPALI")}</div><div class="t-s">${m.count} ürün · ${m.buy} AL / ${m.sell} SAT</div></div>`).join("")}</div>

  <div class="sec">Makro ve Türkiye</div>
  <div class="grid g2" style="align-items:start">
  <div class="card scroll-x"><h3>ABD makro (FRED)</h3>${f.length ? `<table class="tbl"><thead><tr><th>Gösterge</th><th class="r">Değer</th><th class="r">Önceki</th><th>Tarih</th></tr></thead><tbody>${f.map((m) => `<tr><td>${esc(m.label)}</td><td class="r mono"><b>${m.value}</b></td><td class="r mono dim">${m.prev == null ? "—" : m.prev}</td><td class="dim">${esc(m.date)}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Veri yok. <span class="dim">.env: FRED_API_KEY (ücretsiz: fred.stlouisfed.org)</span></div>`}</div>
  <div class="card scroll-x"><h3>Türkiye (TCMB EVDS)</h3>${tr.length ? `<table class="tbl"><thead><tr><th>Seri</th><th class="r">Değer</th><th>Tarih</th></tr></thead><tbody>${tr.map(([k, m]) => `<tr><td>${esc(k.replace(/_/g, "."))}</td><td class="r mono"><b>${m.value}</b></td><td class="dim">${esc(m.date || "")}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Veri yok. <span class="dim">.env: EVDS_API_KEY (ücretsiz: evds2.tcmb.gov.tr)</span></div>`}</div></div>

  <div class="sec">Ekonomik takvim · önümüzdeki 7 gün</div>
  <div class="card scroll-x">${(x.calendar || []).length ? `<table class="tbl"><thead><tr><th>Zaman</th><th>Ülke</th><th>Olay</th><th>Etki</th></tr></thead><tbody>${x.calendar.map((e) => `<tr><td class="mono dim">${esc(e.time || "")}</td><td>${esc(e.country || "")}</td><td>${esc(e.event || "")}</td><td>${bdg(e.impact === "high" ? "down" : "warn", e.impact === "high" ? "YÜKSEK" : "ORTA")}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Veri yok. <span class="dim">.env: FINNHUB_API_KEY</span></div>`}</div>

  <div class="sec">Küresel haberler · Finnhub + GDELT</div>
  <div class="card">${(x.news || []).length ? x.news.slice(0, 30).map((n) => `<div class="chk w"><span>${bdg("info", n.via)}</span><div><a href="${esc(n.url)}" target="_blank" rel="noopener">${esc(n.title)}</a><div class="d">${esc(n.source)}</div></div></div>`).join("") : `<div class="muted">Haber alınamadı (GDELT anahtarsız çalışır; erişim engeli olabilir).</div>`}</div>

  <div class="sec">Veri kaynakları</div>
  <div class="card scroll-x"><table class="tbl"><thead><tr><th>Durum</th><th>Kaynak</th><th>Kapsam</th><th>Ayar</th></tr></thead><tbody>${c.items.map((k) => { const live = (x.sources || {})[k.id]; const st = live ? SRC[live] : k.active ? SRC.aktif : SRC["kapalı"]; return `<tr><td>${bdg(...st)}</td><td><b>${esc(k.name)}</b></td><td class="muted">${esc(k.covers)}</td><td class="mono dim">${k.env ? esc(k.env) : "anahtar gerekmez"}</td></tr>`; }).join("")}</tbody></table>
  ${Object.keys(x.errors || {}).length ? `<div class="banner sim" style="margin:12px 0 0"><b>Hatalar:</b> ${Object.entries(x.errors).map(([k, v]) => esc(k + " → " + v)).join(" · ")}</div>` : ""}</div>`);
  $("#cx-r").onclick = async () => { $("#cx-r").textContent = "Yenileniyor…"; try { await api("/context?force=1"); } catch (e) {} pageContext(); };
}

/* ---------------------------------------------------------------- işlemler ve geçmiş */
function fmtDur(sec) { sec = Math.max(0, sec | 0); if (sec < 90) return sec + " sn"; if (sec < 5400) return Math.round(sec / 60) + " dk"; if (sec < 172800) return (sec / 3600).toFixed(1) + " sa"; return (sec / 86400).toFixed(1) + " gün"; }
function cumSvg(cum) {
  if (cum.length < 2) return `<div class="muted small">Grafik için en az 2 kapanan işlem gerekir.</div>`;
  const v = cum.map((c) => c[1]), mn = Math.min(0, ...v), mx = Math.max(0, ...v), r = mx - mn || 1, W = 700, H = 120;
  const pts = v.map((y, i) => `${(i / (v.length - 1) * W).toFixed(1)},${(H - 6 - (y - mn) / r * (H - 12)).toFixed(1)}`).join(" "), z = H - 6 - (0 - mn) / r * (H - 12);
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:130px"><line x1="0" x2="${W}" y1="${z}" y2="${z}" stroke="#4e4d41" stroke-dasharray="4 4"/><polyline fill="none" stroke="${v[v.length - 1] >= 0 ? "#22c55e" : "#ef4444"}" stroke-width="2" points="${pts}"/></svg>`;
}
const dt2 = (ts) => new Date(ts * 1000).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
const trSel = (id, opts, cur) => `<select id="${id}">${opts.map(([v, n]) => `<option value="${esc(v)}" ${cur === v ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
/* ---- İŞLEMLER: yalnız açık pozisyonlar (MT5 "Ticaret" sekmesi gibi), canlı K/Z */
async function pageOpenTrades() {
  const f = state.otr = state.otr || { market: "", source: "" };
  const q = new URLSearchParams({ status: "open" }); if (f.market) q.set("market", f.market); if (f.source) q.set("source", f.source);
  const [d, o] = await Promise.all([api("/trades?" + q), state.overview ? Promise.resolve(state.overview) : api("/overview")]), a = d.account, mk = o.markets || [];
  const tot = d.rows.reduce((x, p) => x + p.pnl, 0);
  setMain(`<div class="page-head"><div><h2>İşlemler · açık pozisyonlar</h2><div class="muted">Şu an açık olan tüm paper işlemler (robot + elle) · kâr/zarar canlı fiyatla anlık hesaplanır · kapanan işlemler "Geçmiş" sayfasında</div></div></div>
  <div class="tiles">
   <div class="tile"><div class="t-l">Bakiye</div><div class="t-v">${num(a.balance)}</div><div class="t-s">kapanan işlemler dahil</div></div>
   <div class="tile"><div class="t-l">Özsermaye</div><div class="t-v">${num(a.equity)}</div><div class="t-s">bakiye + açık K/Z</div></div>
   <div class="tile"><div class="t-l">Açık K/Z</div><div class="t-v ${cls(tot)}">${tot > 0 ? "+" : ""}${num(tot)}</div><div class="t-s">${d.rows.length} pozisyon</div></div>
   <div class="tile"><div class="t-l">Kullanılan</div><div class="t-v">${num(a.exposure, 0)}</div><div class="t-s">serbest ${num(a.free, 0)}</div></div>
   <div class="tile"><div class="t-l">Bugünkü K/Z</div><div class="t-v ${cls(a.day_pnl)}">${a.day_pnl > 0 ? "+" : ""}${num(a.day_pnl)}</div><div class="t-s">gerçekleşen + açık</div></div></div>
  <div class="card scroll-x"><div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
   ${trSel("ot-m", [["", "Tüm piyasalar"], ...mk.map((m) => [m.id, m.name])], f.market)}${trSel("ot-s", [["", "Robot + elle"], ["robot", "Yalnız robot"], ["elle", "Yalnız elle"]], f.source)}</div>
  ${d.rows.length ? `<table class="tbl"><thead><tr><th>Açılış</th><th>Sembol</th><th>Tür</th><th class="r">Hacim</th><th class="r">Açılış fiyatı</th><th class="r">S/L</th><th class="r">T/P</th><th class="r">Güncel fiyat</th><th class="r">Kâr / Zarar</th><th class="r">%</th><th>Vade · kaynak</th><th></th></tr></thead><tbody>${d.rows.map((p) => { const L = p.side === "long";
   return `<tr><td class="small mono dim">${dt2(p.opened_ts)}</td><td class="row" onclick="go('#/market/${esc(p.market)}/${encodeURIComponent(p.symbol)}')"><b>${esc(p.symbol)}</b><div class="small dim">${esc(p.market_name)}</div></td><td>${bdg(L ? "up" : "down", L ? "AL" : "SAT")}</td><td class="r mono">${num(p.qty, 4)}</td><td class="r mono">${price(p.entry)}</td><td class="r mono down">${price(p.stop)}</td><td class="r mono up">${price(p.target)}</td><td class="r mono"><b>${price(p.mark)}</b></td><td class="r mono ${cls(p.pnl)}"><b>${p.pnl > 0 ? "+" : ""}${num(p.pnl)}</b></td><td class="r mono ${cls(p.pnl)}">${pct(p.pnl_pct)}</td><td class="small">${p.robot ? esc(p.robot.horizon) + " vade · robot" : "elle"}<div class="dim">${fmtDur(p.held_s)} açık</div></td><td><button class="btn sm danger" data-close="${p.id}">Kapat</button></td></tr>`; }).join("")}
   <tr><td colspan="8" class="r"><b>Toplam açık K/Z</b></td><td class="r mono ${cls(tot)}"><b>${tot > 0 ? "+" : ""}${num(tot)}</b></td><td colspan="3"></td></tr></tbody></table>` : `<div class="muted">Açık pozisyon yok. Robotlar onaylı sinyal bulup giriş bölgesine gelince burada görünür. <a href="#/auto">Robot ayarları</a></div>`}</div>`);
  $("#ot-m").onchange = (e) => { f.market = e.target.value; pageOpenTrades(); }; $("#ot-s").onchange = (e) => { f.source = e.target.value; pageOpenTrades(); };
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = async () => { if (!confirm("Bu paper pozisyon şu anki fiyattan kapatılsın mı?")) return; try { await api("/paper/close/" + b.dataset.close, { method: "POST" }); toast("Pozisyon kapatıldı", "ok"); pageOpenTrades(); } catch (e) { toast(e.message, "err"); } }));
  state.pageTimer = setTimeout(() => state.route === "#/trades" && !["SELECT"].includes(document.activeElement?.tagName) && pageOpenTrades(), 2000);
}
/* ---- GEÇMİŞ: yalnız kapanan işlemler, dönem seçimi, kâr/zarar özeti (MT5 "Geçmiş" sekmesi gibi) */
async function pageHistory() {
  const f = state.htr = state.htr || { period: "all", market: "", source: "", horizon: "" };
  const d0 = new Date(); d0.setHours(0, 0, 0, 0);
  const since = { today: d0.getTime() / 1000, week: Date.now() / 1000 - 7 * 86400, month: Date.now() / 1000 - 30 * 86400, all: 0 }[f.period];
  const q = new URLSearchParams({ status: "closed" }); if (since) q.set("since", since); ["market", "source", "horizon"].forEach((k) => f[k] && q.set(k, f[k]));
  const [d, o] = await Promise.all([api("/trades?" + q), state.overview ? Promise.resolve(state.overview) : api("/overview")]), st = d.stats, mk = o.markets || [];
  const brk = (title, arr) => `<div class="card scroll-x"><h3>${title}</h3>${arr.length ? `<table class="tbl"><thead><tr><th></th><th class="r">İşlem</th><th class="r">İsabet</th><th class="r">Net K/Z</th></tr></thead><tbody>${arr.map((a) => `<tr><td><b>${esc(a.key)}</b></td><td class="r mono">${a.n}</td><td class="r mono">%${num(a.win_rate, 0)}</td><td class="r mono ${cls(a.pnl)}"><b>${a.pnl > 0 ? "+" : ""}${num(a.pnl)}</b></td></tr>`).join("")}</tbody></table>` : `<div class="muted small">Bu dönemde kapanan işlem yok.</div>`}</div>`;
  const sg = (v) => (v > 0 ? "+" : "") + num(v);
  setMain(`<div class="page-head"><div><h2>Geçmiş · kapanan işlemler</h2><div class="muted">Robotun ve elle kapanan tüm paper işlemler · kâr/zarar komisyon, spread ve kayma dahil · açık pozisyonlar "İşlemler" sayfasında · gerçek para yok</div></div></div>
  <div class="tabs">${[["today", "Bugün"], ["week", "Son 7 gün"], ["month", "Son 30 gün"], ["all", "Tümü"]].map(([id, n]) => `<button class="tab ${f.period === id ? "active" : ""}" data-p="${id}">${n}</button>`).join("")}</div>
  <div class="tiles">
   <div class="tile"><div class="t-l">Net kâr / zarar</div><div class="t-v ${cls(st.realized)}">${sg(st.realized)}</div><div class="t-s">${st.closed} işlem</div></div>
   <div class="tile"><div class="t-l">Toplam kâr</div><div class="t-v up">${sg(st.gross_win || 0)}</div><div class="t-s">ort. ${st.avg_win == null ? "—" : sg(st.avg_win)} · en iyi ${st.best == null ? "—" : sg(st.best)}</div></div>
   <div class="tile"><div class="t-l">Toplam zarar</div><div class="t-v down">${num(st.gross_loss || 0)}</div><div class="t-s">ort. ${st.avg_loss == null ? "—" : num(st.avg_loss)} · en kötü ${st.worst == null ? "—" : num(st.worst)}</div></div>
   <div class="tile"><div class="t-l">İsabet oranı</div><div class="t-v">${st.win_rate == null ? "—" : "%" + num(st.win_rate, 0)}</div><div class="t-s">kâr faktörü ${st.profit_factor == null ? "—" : num(st.profit_factor, 2)}</div></div></div>
  <div class="card"><h3>Kümülatif net K/Z</h3>${cumSvg(d.cum)}</div>
  <div class="grid g3" style="margin-top:14px;align-items:start">${brk("Piyasaya göre", d.by_market)}${brk("Vadeye göre (robot)", d.by_horizon)}${brk("Kaynağa göre", d.by_source)}</div>
  <div class="sec">Kapanan işlemler</div>
  <div class="card scroll-x"><div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
   ${trSel("h-m", [["", "Tüm piyasalar"], ...mk.map((m) => [m.id, m.name])], f.market)}${trSel("h-s", [["", "Robot + elle"], ["robot", "Yalnız robot"], ["elle", "Yalnız elle"]], f.source)}${trSel("h-h", [["", "Tüm vadeler"], ["15m", "Kısa"], ["1h", "Orta"], ["1d", "Uzun"]], f.horizon)}</div>
  ${d.rows.length ? `<table class="tbl"><thead><tr><th>Açılış</th><th>Kapanış</th><th>Sembol</th><th>Tür</th><th class="r">Hacim</th><th class="r">Giriş</th><th class="r">Çıkış</th><th class="r">Kâr / Zarar</th><th class="r">%</th><th class="r">Süre</th><th>Sonuç · neden</th><th>Vade · kaynak</th></tr></thead><tbody>${d.rows.map((p) => { const L = p.side === "long";
   return `<tr class="row" onclick="go('#/market/${esc(p.market)}/${encodeURIComponent(p.symbol)}')"><td class="small mono dim">${dt2(p.opened_ts)}</td><td class="small mono dim">${dt2(p.closed_ts)}</td><td><b>${esc(p.symbol)}</b><div class="small dim">${esc(p.market_name)}</div></td><td>${bdg(L ? "up" : "down", L ? "AL" : "SAT")}</td><td class="r mono">${num(p.qty, 4)}</td><td class="r mono">${price(p.entry)}</td><td class="r mono">${price(p.exit)}</td><td class="r mono ${cls(p.pnl)}"><b>${sg(p.pnl)}</b></td><td class="r mono ${cls(p.pnl)}">${pct(p.pnl_pct)}</td><td class="r small">${fmtDur(p.held_s)}</td><td>${bdg(p.pnl > 0 ? "up" : "down", p.pnl > 0 ? "KÂR" : "ZARAR")}<div class="small dim">${esc(p.reason || "")}</div></td><td class="small">${p.robot ? esc(p.robot.horizon) + " vade · robot" : "elle"}</td></tr>`; }).join("")}
   <tr><td colspan="7" class="r"><b>Toplam (${d.rows.length} işlem)</b></td><td class="r mono ${cls(st.realized)}"><b>${sg(st.realized)}</b></td><td colspan="4"></td></tr></tbody></table>` : `<div class="muted">Bu dönemde kapanan işlem yok.</div>`}</div>`);
  document.querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => { f.period = b.dataset.p; pageHistory(); }));
  [["h-m", "market"], ["h-s", "source"], ["h-h", "horizon"]].forEach(([id, k]) => { $("#" + id).onchange = (e) => { f[k] = e.target.value; pageHistory(); }; });
  state.pageTimer = setTimeout(() => state.route === "#/history" && !["SELECT"].includes(document.activeElement?.tagName) && pageHistory(), 8000);
}

/* ---------------------------------------------------------------- otomatik al/sat (paper) */
/* ---------------------------------------------------------------- AMD / NVIDIA bağımsız robotlar */
const fAge = (s) => (s == null ? "" : s < 90 ? Math.round(s) + " sn önce" : s < 5400 ? Math.round(s / 60) + " dk önce" : s < 172800 ? Math.round(s / 3600) + " sa önce" : Math.round(s / 86400) + " gün önce");
const CO_NAME = { amd: "AMD", nvda: "NVIDIA" };
const DIRL = { up: ["up", "YUKARI"], down: ["down", "AŞAĞI"], flat: ["off", "YATAY"] };

/* ---- AMD/NVIDIA sekmeli ekran yardımcıları (bağımsız küçük grafikler) */
function coCandles(c, cd) {
  if (!c || !cd || !cd.candles || !cd.candles.length) return; const { x, w, h } = sizeCanvas(c), cs = cd.candles.slice(-90), n = cs.length, ov = cd.overlays || {};
  const padR = 56, padB = 18, volH = Math.round(h * 0.18), ph = h - padB - volH - 6, pw = w - padR; let lo = Infinity, hi = -Infinity;
  cs.forEach((k) => { lo = Math.min(lo, k[3]); hi = Math.max(hi, k[2]); }); const sp = (hi - lo) || 1; lo -= sp * 0.05; hi += sp * 0.05;
  const X = (i) => (i + 0.5) * (pw / n), Y = (v) => 6 + (hi - v) / (hi - lo) * ph, bw = Math.max(1, pw / n * 0.62), mv = Math.max(...cs.map((k) => k[5]), 1);
  x.clearRect(0, 0, w, h); x.font = "10px ui-monospace,monospace"; x.textBaseline = "middle";
  for (let g = 0; g <= 4; g++) { const v = lo + (hi - lo) * g / 4, y = Y(v); x.strokeStyle = "#28281f"; x.beginPath(); x.moveTo(0, y); x.lineTo(pw, y); x.stroke(); x.fillStyle = "#848075"; x.fillText(price(v), pw + 4, y); }
  (cd.levels || []).forEach((v) => { if (v > lo && v < hi) { x.strokeStyle = "rgba(45,212,191,.35)"; x.setLineDash([4, 4]); x.beginPath(); x.moveTo(0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.setLineDash([]); } });
  cs.forEach((k, i) => { const up = k[4] >= k[1], col = up ? "#22c55e" : "#ef4444", cx = X(i); x.fillStyle = col; x.strokeStyle = col; x.beginPath(); x.moveTo(cx, Y(k[2])); x.lineTo(cx, Y(k[3])); x.stroke();
    const y1 = Y(Math.max(k[1], k[4])), y2 = Y(Math.min(k[1], k[4])); x.fillRect(cx - bw / 2, y1, bw, Math.max(1, y2 - y1)); x.globalAlpha = 0.3; x.fillRect(cx - bw / 2, h - padB - (k[5] / mv) * volH, bw, (k[5] / mv) * volH); x.globalAlpha = 1; });
  const ln = (arr, col) => { if (!arr) return; x.strokeStyle = col; x.beginPath(); let st = false; arr.slice(-n).forEach((v, i) => { if (v == null) return; st ? x.lineTo(X(i), Y(v)) : (x.moveTo(X(i), Y(v)), st = true); }); x.stroke(); };
  ln(ov.ema20, "#f59e0b"); ln(ov.ema50, "#4c9aff"); x.fillStyle = "#848075"; x.textAlign = "left"; x.fillText(dt(cs[0][0]), 2, h - 7); x.textAlign = "right"; x.fillText(dt(cs[n - 1][0]), pw, h - 7); x.textAlign = "left";
}
function coSeries(c, arrs, o = {}) { // çizgi paneli (RSI, MACD, kümülatif getiri); o.bands: [[y,renk]], o.hist: histogram dizisi, o.zero
  if (!c) return; const { x, w, h } = sizeCanvas(c), padR = 44, pw = w - padR; const all = arrs.flatMap((a) => a.v).concat(o.hist || []).filter((v) => v != null);
  x.clearRect(0, 0, w, h); x.font = "10px ui-monospace,monospace"; x.textBaseline = "middle"; if (!all.length) { x.fillStyle = "#848075"; x.fillText("veri yok", 8, h / 2); return; }
  let lo = o.min ?? Math.min(...all), hi = o.max ?? Math.max(...all); if (hi === lo) { hi += 1; lo -= 1; } const pad = (hi - lo) * 0.08; if (o.min == null) lo -= pad; if (o.max == null) hi += pad;
  const n = Math.max(...arrs.map((a) => a.v.length), (o.hist || []).length), X = (i) => (i + 0.5) * (pw / n), Y = (v) => 4 + (hi - v) / (hi - lo) * (h - 8);
  (o.bands || []).forEach(([v, col]) => { x.strokeStyle = col; x.setLineDash([4, 4]); x.beginPath(); x.moveTo(0, Y(v)); x.lineTo(pw, Y(v)); x.stroke(); x.setLineDash([]); x.fillStyle = col; x.fillText(v, pw + 4, Y(v)); });
  if (o.zero !== false && lo < 0 && hi > 0) { x.strokeStyle = "#3d3c31"; x.beginPath(); x.moveTo(0, Y(0)); x.lineTo(pw, Y(0)); x.stroke(); }
  (o.hist || []).forEach((v, i) => { if (v == null) return; x.fillStyle = v >= 0 ? "rgba(34,197,94,.55)" : "rgba(239,68,68,.55)"; x.fillRect(X(i) - Math.max(1, pw / n * 0.3), Math.min(Y(0), Y(v)), Math.max(1.5, pw / n * 0.6), Math.abs(Y(v) - Y(0))); });
  arrs.forEach((a) => { x.strokeStyle = a.col; x.lineWidth = 1.5; x.beginPath(); let st = false; a.v.forEach((v, i) => { if (v == null) return; st ? x.lineTo(X(i), Y(v)) : (x.moveTo(X(i), Y(v)), st = true); }); x.stroke(); x.lineWidth = 1;
    if (o.area) { x.lineTo(X(a.v.length - 1), Y(Math.max(lo, Math.min(0, hi)))); x.lineTo(X(0), Y(Math.max(lo, Math.min(0, hi)))); x.closePath(); x.fillStyle = "rgba(76,154,255,.15)"; x.fill(); } });
  x.fillStyle = "#848075"; x.fillText(num(hi - pad, 1), pw + 4, 8); x.fillText(num(lo + pad, 1), pw + 4, h - 8);
}
function coDonut(p) { const t = p.positive + p.neutral + p.negative || 1, R = 38, C = 2 * Math.PI * R; let off = 0;
  const seg = (v, col) => { const d = v / t * C, el = `<circle r="${R}" cx="50" cy="50" fill="none" stroke="${col}" stroke-width="16" stroke-dasharray="${d} ${C - d}" stroke-dashoffset="${-off}" transform="rotate(-90 50 50)"/>`; off += d; return el; };
  return `<svg viewBox="0 0 100 100" width="120" height="120">${seg(p.positive, "#22c55e")}${seg(p.neutral, "#848075")}${seg(p.negative, "#ef4444")}<text x="50" y="54" text-anchor="middle" fill="#eceae6" font-size="15" font-weight="700">${p.positive + p.neutral + p.negative}</text></svg>`; }
const COTABS = [["piyasa", "Ana piyasa"], ["haber", "Haber istihbaratı"], ["teknik", "Teknik analiz"], ["tahmin", "Tahmin performansı"], ["analist", "Analist · SEC"], ["kritik", "Kritik veri"], ["robot", "Borsa robotu"], ["rapor", "Günlük rapor"]];

/* Panoya kopyala: güvenli bağlamda navigator.clipboard, değilse (telefonda http) seçili metin kutusu */
async function copyText(text, label = "Metin") {
  try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); toast(label + " kopyalandı", "ok"); return; } } catch (e) { /* aşağıdaki yedek */ }
  const ta = document.createElement("textarea"); ta.value = text; ta.style.cssText = "position:fixed;inset:8% 4%;width:92%;height:80%;z-index:99;background:#11110d;color:#eceae6;border:2px solid #4c9aff;border-radius:10px;padding:12px;font-size:14px";
  const bar = document.createElement("button"); bar.className = "btn primary"; bar.textContent = "Kapat"; bar.style.cssText = "position:fixed;top:2%;right:6%;z-index:100";
  document.body.append(ta, bar); ta.focus(); ta.select(); let ok = false; try { ok = document.execCommand("copy"); } catch (e) { /* elle kopyalanır */ }
  toast(ok ? label + " kopyalandı" : "Metin seçili: elle kopyalayın (basılı tut → Kopyala)", ok ? "ok" : "warn"); bar.onclick = () => { ta.remove(); bar.remove(); };
}
function downloadText(name, text) { const u = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" })), l = document.createElement("a"); l.href = u; l.download = name; document.body.append(l); l.click(); l.remove(); setTimeout(() => URL.revokeObjectURL(u), 2000); }
async function pageCompany(cid) {
  const base = "/co/" + cid, nm = CO_NAME[cid] || cid;
  const get = (p) => api(base + p).catch((e) => ({ _err: e.message }));
  const [m, sg, pr, pf, nw, pj, rp, an, sec, tc, cr, fa, au] = await Promise.all([get("/market"), get("/signals"), get("/predictions?limit=60"), get("/performance"), get("/news?limit=40"), get("/projects"), get("/report"), get("/analysts"), get("/sec"), get("/technical?tf=1d"), get("/critical?limit=30"), get("/analysis"), get("/auto")]);
  const cd = await api(`/candles?market=us_equities&symbol=${encodeURIComponent(m.symbol || nm)}&timeframe=1d`).catch(() => null);
  state.coTab = state.coTab || {}; const tab = state.coTab[cid] || "piyasa";
  const NS = nw.summary || { articles: 0, positive: 0, neutral: 0, negative: 0, pct: { positive: 0, neutral: 0, negative: 0 }, bias: "—", categories: [] };
  const sx = (fa.fundamentals || {}).sec || {};
  const money = (v) => (v == null ? "—" : Math.abs(v) >= 1e9 ? num(v / 1e9, 2) + " Mr$" : num(v / 1e6, 0) + " Mn$");
  const cumPts = (pr.predictions || []).filter((p) => p.status !== "open" && p.net_return_pct != null).sort((a, b) => (a.closed_ts || 0) - (b.closed_ts || 0)); let cum = 0; const cumV = cumPts.map((p) => (cum += p.net_return_pct));
  const stOf = { "CANLI": "up", "CANLI (gecikmeli olabilir)": "warn", "PİYASA KAPALI": "off", "BAYAT": "down", "SİMÜLASYON": "warn", "veri yok": "down" }[m.status] || "off";
  const px = (v) => (v == null ? "—" : num(v, 2));
  const A = pf.all || {}, rate = (v) => (v == null ? "ölçülmedi" : "%" + num(v, 1));
  const hz = { short: "Kısa (1–5 gün)", mid: "Orta (1–4 hafta)", long: "Uzun (1–3 ay)" };
  const tech = sg.engine || {}, risk = sg.risk || {}, sc = sg.scenarios;
  const ent = (arr) => (arr || []).map((e) => `<tr><td><b>${esc(e.name)}</b><div class="small dim">${esc(e.note)}</div></td><td class="small">${esc(e.status)}</td><td class="r">${e.mentions}</td></tr>`).join("") || `<tr><td class="dim">—</td></tr>`;
  const rep = rp.report, S = rep && rep.sections;
  setMain(`<div class="page-head"><div><h2 style="color:${cid === "amd" ? "#ed1c24" : "#76b900"}">${nm} Intelligence · bağımsız robot</h2><div class="muted">NASDAQ: ${esc(m.symbol || "")} · yalnız ${nm} verisiyle karar verir; diğer robotun verisi/tahmini bu ekrana karışmaz · gerçek emir gönderilmez</div></div>
   <div><button class="btn" id="co-pred">Tahmin üret</button> <button class="btn primary" id="co-rep">Günlük raporu şimdi hazırla</button></div></div>
  <div class="tabs" id="co-tabs">${COTABS.map(([k, l]) => `<button class="tab ${k === tab ? "active" : ""}" data-tab="${k}">${l}</button>`).join("")}</div>
  <div class="banner ${stOf === "up" ? "info" : "sim"}" id="co-banner"><b>${esc(m.status)}</b> · ${esc(m.status_detail || "")} ${m.source ? "· kaynak: " + esc(m.source) : ""}</div>
  <div class="tiles" id="co-tiles">
   <div class="tile"><div class="t-l">Canlı fiyat</div><div class="t-v ${cls(m.change_pct)}" id="co-px">${px(m.price)}</div><div class="t-s" id="co-px-s">${m.change_pct != null ? pct(m.change_pct) + " · " : ""}${fAge(m.age_s)}</div></div>
   <div class="tile"><div class="t-l">Gün açılış / yüksek / düşük</div><div class="t-v" style="font-size:15px">${px(m.day_open)} / ${px(m.day_high)} / ${px(m.day_low)}</div><div class="t-s">önceki kapanış ${px(m.prev_close)}</div></div>
   <div class="tile"><div class="t-l">VWAP · hacim</div><div class="t-v" style="font-size:15px">${px(m.vwap)}</div><div class="t-s">bugün ${m.volume_today ? num(m.volume_today, 0) : "—"} · son saat ${m.volume_ratio_1h != null ? m.volume_ratio_1h + "× ort." : "—"}</div></div>
   <div class="tile"><div class="t-l">Volatilite (20g yıllık)</div><div class="t-v">${m.volatility_20d_pct != null ? "%" + num(m.volatility_20d_pct, 1) : "—"}</div><div class="t-s">ATR ${px(m.atr_daily)} · 52h ${m.range_52w ? px(m.range_52w[0]) + "–" + px(m.range_52w[1]) : "—"}</div></div>
   <div class="tile"><div class="t-l">Tahmin yön isabeti</div><div class="t-v">${rate(A.direction_accuracy_pct)}</div><div class="t-s">${A.resolved || 0} sonuçlanan / ${A.total || 0} kayıt</div></div></div>
  <div class="tp" data-tp="piyasa">
  <div class="card" style="margin-top:12px"><h3>${nm} · fiyat, hacim ve ortalamalar (günlük)</h3>${cd && cd.candles ? `<canvas id="co-chart" height="300"></canvas><div class="small dim">turuncu EMA20 · mavi EMA50 · turkuaz kesikli: destek/direnç · alttaki çubuklar hacim${m.status === "SİMÜLASYON" ? " · <b>SİMÜLASYON verisi</b>" : ""}</div>` : `<div class="dim">Grafik verisi yok.</div>`}</div>
  <div class="grid g2" style="align-items:start;margin-top:12px">
   <div class="card"><h3>İşlem sinyalleri · senaryo</h3><div class="small dim">${esc(sg.label || "")}</div>
    ${sc ? `<table class="tbl"><tbody>
     <tr><td><b>${esc(sc.bull.label)}</b><div class="small dim">${esc(sc.bull.entry_cond)}</div></td><td class="r up">hedef ${px(sc.bull.target)}<br>stop ${px(sc.bull.stop)}</td></tr>
     <tr><td><b>${esc(sc.bear.label)}</b><div class="small dim">${esc(sc.bear.entry_cond)}</div></td><td class="r down">hedef ${px(sc.bear.target)}<br>stop ${px(sc.bear.stop)}</td></tr>
     <tr><td><b>${esc(sc.flat.label)}</b><div class="small dim">${esc(sc.flat.entry_cond)}</div></td><td class="r">${px(sc.flat.range[0])} – ${px(sc.flat.range[1])}</td></tr></tbody></table><div class="small dim">risk/getiri ≈ ${sc.rr} · ${esc(sc.horizon)}</div>` : `<div class="dim">Senaryo için fiyat/ATR verisi yok.</div>`}
    <h3 style="margin-top:14px">Motor kararı (kullanıcı onaylı sanal işlem)</h3>
    ${["1h", "1d"].map((tf) => { const t = tech[tf] || {}; return t.error ? `<div class="small down">${tf}: ${esc(t.error)}</div>` : `<div style="display:flex;gap:8px;align-items:center;justify-content:space-between;margin:6px 0"><div><b>${tf === "1h" ? "Kısa vade (1s)" : "Orta/uzun (1g)"}</b> ${chip(t.action || "HOLD")} <span class="small dim">güven ${t.confidence != null ? num(t.confidence * 100, 0) + "%" : "—"} · ${esc((t.blockers || [])[0] || t.headline || "")}</span></div>
      <button class="btn small" data-ap="${tf === "1h" ? "short" : "mid"}" ${t.action === "BUY" || t.action === "SELL" ? "" : "disabled"}>Onayla · sanal aç</button></div>`; }).join("")}
    <div class="small dim">Otomatik emir kapalı. Onay yalnızca paper hesapta pozisyon açar.</div></div>
   <div class="card"><h3>Risk yönetimi</h3><table class="tbl"><tbody>
    <tr><td>Günlük maksimum kayıp</td><td class="r">${risk.daily_max_loss != null ? num(risk.daily_max_loss) + " (%" + risk.daily_max_loss_pct + ")" : "—"}</td></tr>
    <tr><td>Volatiliteye göre önerilen adet</td><td class="r">${risk.suggested_qty ?? "—"}</td></tr>
    <tr><td>Stop mesafesi (1,5 × ATR)</td><td class="r">${px(risk.stop_distance)}</td></tr></tbody></table>
    ${(risk.warnings || []).map((w) => `<div class="small" style="margin-top:6px">⚠ ${esc(w)}</div>`).join("")}
    <h3 style="margin-top:14px">Veri kaynağı durumu</h3>
    <div class="small dim">${(m.unavailable || []).map((g) => "✕ " + esc(g)).join("<br>")}</div></div></div>
  </div>
  <div class="tp" data-tp="tahmin" hidden>
  <div class="card" style="margin-top:12px"><h3>Gerçekleşen sonuçlar · kümülatif net getiri</h3>${cumV.length ? `<canvas id="co-cum" height="170"></canvas><div class="small dim">${cumV.length} sonuçlanan tahmin · toplam ${pct(cumV[cumV.length - 1])} (komisyon/spread/kayma dahil, tahmin başına yüzdelerin toplamı)</div>` : `<div class="dim">Henüz sonuçlanan tahmin yok: performans <b>ölçülmedi</b>. Tahmin vadesi dolunca sonuç otomatik buraya düşer.</div>`}</div>
  <div class="sec">AI tahminleri · mühürlü kayıt (tarih, saat, fiyat) · komisyon/spread/kayma dahil</div>
  <div class="card scroll-x"><table class="tbl"><thead><tr><th>Tarih</th><th>Vade</th><th>Yön</th><th class="r">Fiyat</th><th class="r">Hedef</th><th class="r">Stop</th><th class="r">Beklenen net</th><th>Risk</th><th class="r">Güven (ham → kalibre)</th><th>Durum</th><th></th></tr></thead><tbody>
   ${(pr.predictions || []).map((p) => { const d = DIRL[p.direction]; return `<tr><td class="small">${esc(p.created_iso.replace("T", " ").slice(0, 16))} UTC<div class="dim">#${p.seq} v${p.version}</div></td><td>${esc(hz[p.horizon])}</td><td>${bdg(d[0], d[1])}</td><td class="r">${px(p.price)}</td><td class="r">${px(p.target)}</td><td class="r">${px(p.stop)}</td><td class="r ${cls(p.expected_return_pct)}">${pct(p.expected_return_pct)}</td><td>${esc(p.risk)}</td><td class="r small">${num(p.conf_raw * 100, 0)}% → ${p.conf_calibrated == null ? "<span class=dim>kalibre edilmedi</span>" : num(p.conf_calibrated * 100, 0) + "%"}</td><td>${p.status === "open" ? bdg("info", "AÇIK") : bdg(p.hit_dir ? "up" : "down", p.status.toUpperCase() + " " + pct(p.net_return_pct))}${p.integrity ? "" : bdg("down", "MÜHÜR BOZUK")}</td><td class="small dim" title="${esc(p.rationale)}">${esc((p.rationale || "").slice(0, 60))}</td></tr>`; }).join("") || `<tr><td colspan="11" class="dim">Henüz tahmin yok. Gerçek (simüle olmayan) veri geldiğinde robot otomatik üretir; simüle veride tahmin üretmez.</td></tr>`}</tbody></table></div>
  <div class="grid g2" style="align-items:start;margin-top:12px">
   <div class="card"><h3>Geçmiş tahmin performansı</h3><table class="tbl"><thead><tr><th></th><th class="r">Sonuç</th><th class="r">Yön isabeti</th><th class="r">Hedef</th><th class="r">Stop</th><th class="r">Ort. hata</th><th class="r">Ort. net</th></tr></thead><tbody>
    ${[["all", "Tümü"], ["short", "Kısa"], ["mid", "Orta"], ["long", "Uzun"]].map(([k, l]) => { const a = pf[k] || {}; return `<tr><td>${l}</td><td class="r">${a.resolved || 0}/${a.total || 0}</td><td class="r">${rate(a.direction_accuracy_pct)}</td><td class="r">${rate(a.target_hit_pct)}</td><td class="r">${rate(a.stop_hit_pct)}</td><td class="r">${a.mean_abs_error_pct == null ? "—" : num(a.mean_abs_error_pct) + "%"}</td><td class="r ${cls(a.avg_net_return_pct)}">${a.avg_net_return_pct == null ? "—" : pct(a.avg_net_return_pct)}</td></tr>`; }).join("")}</tbody></table>
    <div class="small dim" style="margin-top:6px">${esc(pf.note || "")} ${pf.integrity_ok === false ? "<b class=down>Mühür doğrulaması başarısız!</b>" : ""}</div>
    ${(A.miss_reasons || []).length ? `<div class="small" style="margin-top:6px"><b>Yanlış tahmin nedenleri:</b> ${(A.miss_reasons || []).map(([r, n]) => esc(r) + " (" + n + ")").join(" · ")}</div>` : ""}</div>
   <div class="card"><h3>Teknik görünüm</h3><table class="tbl"><tbody>
    ${["1h", "1d"].map((tf) => { const t = tech[tf]; if (!t || t.error) return ""; return `<tr><td>${tf === "1h" ? "Kısa (1 saatlik)" : "Orta/uzun (günlük)"}</td><td class="r">${chip(t.bias || "HOLD")} <span class="small dim">skor ${t.score != null ? num(t.score, 2) : "—"}</span></td></tr>`; }).join("")}</tbody></table>
    <div class="small dim" style="margin-top:6px">Destek/direnç ve motor ayrıntıları için analiz ekranına bakın; bu robot yalnız ${nm} serisini kullanır.</div></div></div>
  </div>
  <div class="tp" data-tp="haber" hidden>
  <div class="card" style="margin-top:12px"><h3>Haber özeti</h3><div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">${coDonut(NS)}
   <div><div class="small"><span class="up">● Olumlu ${NS.positive} (%${NS.pct.positive})</span> · <span class="dim">● Nötr ${NS.neutral} (%${NS.pct.neutral})</span> · <span class="down">● Olumsuz ${NS.negative} (%${NS.pct.negative})</span></div>
   <div style="margin-top:6px"><b>Piyasa eğilimi:</b> ${esc(NS.bias)} · <b>ort. güvenilirlik:</b> ${NS.avg_confidence == null ? "ölçülmedi" : "%" + NS.avg_confidence}</div>
   <div class="small dim" style="margin-top:4px">${(NS.categories || []).slice(0, 6).map(([k, v]) => esc(k) + " " + v).join(" · ")}</div>
   <div class="small dim">Duygu: sözlük + (varsa) Alpha Vantage sağlayıcı skoru karması. Kaynak: Google News, Yahoo, Finnhub, Alpha Vantage, SEC.</div></div></div></div>
  <div class="sec">Haber akışı · kaynak, saat, doğrulama durumu${nw.duplicates_filtered ? " · " + nw.duplicates_filtered + " tekrar elendi" : ""}</div>
  <div class="card scroll-x"><table class="tbl"><thead><tr><th>Zaman</th><th>Başlık</th><th>Kategori</th><th>Etki</th><th>Doğrulama</th></tr></thead><tbody>
   ${(nw.news || []).map((n) => `<tr><td class="small">${dt(n.ts)}<div class="dim">${ago(n.ts)}</div></td><td><a href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a><div class="small dim">${esc(n.publisher)} · güven <span class="bar" style="display:inline-block;width:60px;vertical-align:middle"><i style="left:0;width:${Math.round(n.credibility * 100)}%;background:${n.credibility >= 0.7 ? "#22c55e" : n.credibility >= 0.5 ? "#f59e0b" : "#ef4444"}"></i></span> ${num(n.credibility * 100, 0)}% (${esc(n.credibility_label)})${n.av_label ? " · AV: " + esc(n.av_label) : ""}</div></td><td class="small">${esc(n.category_label)}</td><td class="small">${bdg(n.sentiment > 0.15 ? "up" : n.sentiment < -0.15 ? "down" : "off", n.sentiment_label)}<div class="dim">${esc(n.impact_horizon)}</div></td><td class="small">${esc(n.verification)}</td></tr>`).join("") || `<tr><td colspan="5" class="dim">${nw._err ? esc(nw._err) : "Henüz haber yok."} ${nw.health && nw.health.err ? "Kaynak hatası: " + esc(nw.health.err) : "Haber kaynakları yoklanıyor (60 sn'de bir)."}</td></tr>`}</tbody></table></div>
  <div class="sec">Projeler · müşteriler · tedarikçiler · rakipler</div>
  <div class="grid g2" style="align-items:start">
   <div class="card"><h3>Ürün ve projeler</h3><table class="tbl"><tbody>${(pj.products || []).map((p) => `<tr><td>${esc(p.name)}${p.latest ? `<div class="small dim"><a href="${esc(p.latest.link)}" target="_blank" rel="noopener noreferrer">${esc(p.latest.title.slice(0, 80))}</a></div>` : ""}</td><td class="r small">${p.mentions} haber</td></tr>`).join("")}</tbody></table></div>
   <div class="card"><h3>Müşteriler</h3><table class="tbl"><tbody>${ent(pj.customers)}</tbody></table><h3 style="margin-top:12px">Tedarikçiler${(pj.partners || []).length ? " / ortaklar" : ""}</h3><table class="tbl"><tbody>${ent((pj.suppliers || []).concat(pj.partners || []))}</tbody></table><h3 style="margin-top:12px">Rakipler</h3><table class="tbl"><tbody>${ent(pj.competitors)}</tbody></table></div></div>
  <div class="small dim" style="margin:6px 0">${esc(pj.note || "")}</div>
  </div>
  <div class="tp" data-tp="teknik" hidden>
  ${tc && tc.available ? `<div class="card" style="margin-top:12px"><h3>${nm} · teknik görünüm: ${esc(tc.verdict)}</h3>${tc.note ? `<div class="banner sim">${esc(tc.note)}</div>` : ""}
   <div class="tiles"><div class="tile"><div class="t-l">RSI (14)</div><div class="t-v">${tc.last.rsi == null ? "—" : num(tc.last.rsi, 1)}</div></div><div class="tile"><div class="t-l">MACD / sinyal</div><div class="t-v" style="font-size:15px">${tc.last.macd == null ? "—" : num(tc.last.macd, 3)} / ${tc.last.macd_signal == null ? "—" : num(tc.last.macd_signal, 3)}</div></div>
   <div class="tile"><div class="t-l">Destek</div><div class="t-v up" style="font-size:16px">${tc.support ? px(tc.support.price) : "—"}</div><div class="t-s">${tc.support ? tc.support.touches + " dokunuş" : ""}</div></div><div class="tile"><div class="t-l">Direnç</div><div class="t-v down" style="font-size:16px">${tc.resistance ? px(tc.resistance.price) : "—"}</div><div class="t-s">${tc.resistance ? tc.resistance.touches + " dokunuş" : ""}</div></div></div>
   <div class="small dim" style="margin-top:8px">RSI</div><canvas id="co-rsi" height="110"></canvas>
   <div class="small dim" style="margin-top:8px">MACD (mavi) · sinyal (turuncu) · histogram</div><canvas id="co-macd" height="130"></canvas></div>
  <div class="grid g2" style="align-items:start;margin-top:12px"><div class="card"><h3>Sinyal özeti</h3><table class="tbl"><tbody>${tc.signals.map((g) => `<tr><td><b>${esc(g.name)}</b></td><td class="small">${esc(g.text)}</td><td>${bdg(g.dir > 0 ? "up" : g.dir < 0 ? "down" : "off", g.dir > 0 ? "olumlu" : g.dir < 0 ? "olumsuz" : "nötr")}</td></tr>`).join("")}</tbody></table></div>
   <div class="card"><h3>Destek / direnç seviyeleri</h3><table class="tbl"><thead><tr><th>Seviye</th><th class="r">Fiyat</th><th class="r">Dokunuş</th><th class="r">Uzaklık</th></tr></thead><tbody>${[...tc.levels].reverse().map((l) => `<tr><td>${l.price > tc.price ? bdg("down", "direnç") : bdg("up", "destek")}</td><td class="r">${px(l.price)}</td><td class="r">${l.touches}</td><td class="r ${cls(l.price - tc.price)}">${pct((l.price / tc.price - 1) * 100)}</td></tr>`).join("") || `<tr><td class="dim">Seviye bulunamadı</td></tr>`}</tbody></table></div></div>`
   : `<div class="card" style="margin-top:12px"><div class="dim">${esc((tc && (tc.note || tc._err)) || "Teknik veri yok")}</div></div>`}
  </div>
  <div class="tp" data-tp="analist" hidden>
  <div class="card" style="margin-top:12px"><h3>Resmî finansallar · SEC XBRL (anahtarsız)</h3>${sx.available ? `<div class="tiles"><div class="tile"><div class="t-l">Son çeyrek gelir</div><div class="t-v" style="font-size:16px">${money(((sx.revenue || {}).quarterly || []).slice(-1)[0] && sx.revenue.quarterly.slice(-1)[0].val)}</div><div class="t-s">${esc(sx.latest_quarter || "")}</div></div>
   <div class="tile"><div class="t-l">Gelir (yıllık değişim)</div><div class="t-v ${cls(sx.revenue_yoy_pct)}">${sx.revenue_yoy_pct == null ? "—" : pct(sx.revenue_yoy_pct, 1)}</div></div>
   <div class="tile"><div class="t-l">Net kâr marjı</div><div class="t-v">${sx.net_margin_pct == null ? "—" : "%" + num(sx.net_margin_pct, 1)}</div></div>
   <div class="tile"><div class="t-l">Toplam varlık</div><div class="t-v" style="font-size:16px">${money(((sx.assets || []).slice(-1)[0] || {}).val)}</div></div></div>
   <table class="tbl"><thead><tr><th>Çeyrek sonu</th><th class="r">Gelir</th><th class="r">Net kâr</th></tr></thead><tbody>${((sx.revenue || {}).quarterly || []).slice().reverse().map((r) => { const ni = ((sx.net_income || {}).quarterly || []).find((q) => q.end === r.end); return `<tr><td>${esc(r.end)}</td><td class="r">${money(r.val)}</td><td class="r">${ni ? money(ni.val) : "—"}</td></tr>`; }).join("")}</tbody></table>` : `<div class="small dim">${esc(sx.note || "SEC verisi bekleniyor")}</div>`}</div>
  <div class="sec">Analist istihbaratı · SEC dosyaları</div>
  <div class="grid g2" style="align-items:start">
   <div class="card"><h3>Analist değerlendirmeleri</h3>
    ${an.available ? `<div class="tiles" style="margin:6px 0"><div class="tile"><div class="t-l">Uzlaşı</div><div class="t-v" style="font-size:15px">${esc(an.consensus ? an.consensus.label : "—")}</div><div class="t-s">${an.consensus ? an.consensus.analysts + " analist" : ""}</div></div>
     <div class="tile"><div class="t-l">Ort. hedef fiyat</div><div class="t-v">${an.price_target ? px(an.price_target.mean) : "—"}</div><div class="t-s">${an.price_target ? px(an.price_target.low) + " – " + px(an.price_target.high) : ""}</div></div></div>
     <table class="tbl"><thead><tr><th>Dönem</th><th class="r">Güçlü AL</th><th class="r">AL</th><th class="r">TUT</th><th class="r">SAT</th><th class="r">Güçlü SAT</th></tr></thead><tbody>${(an.recommendations || []).map((r) => `<tr><td>${esc(r.period)}</td><td class="r">${r.strong_buy}</td><td class="r">${r.buy}</td><td class="r">${r.hold}</td><td class="r">${r.sell}</td><td class="r">${r.strong_sell}</td></tr>`).join("")}</tbody></table>
     ${(an.earnings || []).length ? `<div class="small" style="margin-top:6px"><b>Bilanço sürprizleri:</b> ${an.earnings.map((e) => esc(e.period) + " " + (e.surprise_pct == null ? "—" : pct(e.surprise_pct, 1))).join(" · ")}</div>` : ""}`
     : `<div class="small dim">${esc(an.unavailable_note || an._err || "Veri yok")}</div>`}
    <div class="small dim" style="margin-top:8px">${esc(an.note || "")}</div>
    <div class="small" style="margin-top:6px"><b>Araştırma kaynağı kurumlar:</b> ${(an.institutions || []).map(esc).join(" · ")}</div>
    <div class="small" style="margin-top:6px"><b>Lisanslı platformlar:</b> ${Object.entries(an.platforms || {}).map(([k, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(k)}</a>`).join(" · ")} · <a href="${esc(an.official_coverage_page || "#")}" target="_blank" rel="noopener noreferrer">Şirket analist sayfası</a></div></div>
   <div class="card scroll-x"><h3>SEC EDGAR · son dosyalar (birincil kaynak)</h3>${sec.error ? `<div class="small down">${esc(sec.error)}</div>` : ""}
    <table class="tbl"><tbody>${(sec.filings || []).map((f) => `<tr><td class="small">${esc(f.date)}</td><td><a href="${esc(f.link)}" target="_blank" rel="noopener noreferrer"><b>${esc(f.form)}</b></a> <span class="small dim">${esc(f.label || "")}</span></td></tr>`).join("") || `<tr><td class="dim">${sec.error ? "" : "Dosya yok"}</td></tr>`}</tbody></table></div></div>
  </div>
  <div class="tp" data-tp="kritik" hidden>
  <div class="card" style="margin-top:12px"><h3>${nm} · kritik olaylar (SEC, haber, fiyat/hacim, kırılım)</h3><div class="small dim">Tarayıcı: ${cr.scanner ? cr.scanner.cycles + " döngü · son " + (cr.scanner.last_ms ?? "—") + " ms · ort. " + (cr.scanner.avg_ms ?? "—") + " ms" : "—"} · tüm robotlar için <a href="#/critical">Kritik Veri sayfası</a></div>
   <table class="tbl"><tbody>${(cr.events || []).map((e) => `<tr><td class="small">${dt(e.ts)}<div class="dim">${ago(e.ts)}</div></td><td>${bdg(e.severity === "high" ? "down" : "warn", e.kind)}</td><td>${e.link ? `<a href="${esc(e.link)}" target="_blank" rel="noopener noreferrer">${esc(e.text)}</a>` : esc(e.text)}</td></tr>`).join("") || `<tr><td class="dim">Henüz kritik olay yok; tarama sürüyor.</td></tr>`}</tbody></table></div>
  </div>
  <div class="tp" data-tp="robot" hidden>
  <div class="card" style="margin-top:12px"><h3>${nm} · Borsa robotu (otomatik SANAL işlem)</h3>
   <div class="banner ${au.config.enabled ? "info" : "sim"}">${au.config.enabled ? "AÇIK: yalnız sanal (paper) pozisyon açar; gerçek emir göndermez." : "KAPALI: robot işlem açmaz. Aşağıdan bakiyeyi ayarlayıp açabilirsiniz."} Simüle veride, piyasa kapalıyken, Kill Switch aktifken veya risk kapıları geçmezken işlem açılmaz.</div>
   <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:end;margin:10px 0">
    <label class="small">Robot bakiyesi<br><input id="ar-budget" type="number" min="100" step="100" value="${au.config.budget}" style="width:130px"></label>
    <label class="small">Asgari güven (%)<br><input id="ar-conf" type="number" min="30" max="95" value="${au.config.min_conf}" style="width:90px"></label>
    <label class="small"><input type="checkbox" class="ar-hz" value="short" ${au.config.horizons.includes("short") ? "checked" : ""}> Kısa</label>
    <label class="small"><input type="checkbox" class="ar-hz" value="mid" ${au.config.horizons.includes("mid") ? "checked" : ""}> Orta</label>
    <label class="small"><input type="checkbox" class="ar-hz" value="long" ${au.config.horizons.includes("long") ? "checked" : ""}> Uzun</label>
    <button class="btn" id="ar-save">Ayarları kaydet</button>
    <button class="btn ${au.config.enabled ? "" : "primary"}" id="ar-toggle">${au.config.enabled ? "Robotu durdur" : "Robotu başlat"}</button></div>
   <div class="tiles"><div class="tile"><div class="t-l">Robot özsermayesi</div><div class="t-v">${num(au.equity, 2)}</div><div class="t-s">bakiye ${num(au.config.budget, 0)}</div></div>
    <div class="tile"><div class="t-l">Kullanılan / boş</div><div class="t-v" style="font-size:16px">${num(au.used, 0)} / ${num(au.free, 0)}</div></div>
    <div class="tile"><div class="t-l">Gerçekleşen K/Z</div><div class="t-v ${cls(au.realized_pnl)}">${num(au.realized_pnl, 2)}</div></div>
    <div class="tile"><div class="t-l">İşlem · isabet</div><div class="t-v" style="font-size:16px">${au.trades} · ${au.win_rate_pct == null ? "ölçülmedi" : "%" + au.win_rate_pct}</div></div></div>
   <h3 style="margin-top:12px">Açık pozisyon</h3><table class="tbl"><tbody>${au.open.map((p) => `<tr><td>${p.side === "long" ? bdg("up", "AL") : bdg("down", "SAT")}</td><td>${num(p.qty, 0)} adet @ ${px(p.entry)}</td><td class="small">stop ${px(p.stop)} · hedef ${px(p.target)}</td><td class="small dim">${dt(p.opened_ts)}</td></tr>`).join("") || `<tr><td class="dim">Açık pozisyon yok.</td></tr>`}</tbody></table>
   <h3 style="margin-top:12px">Robot günlüğü</h3><table class="tbl"><tbody>${au.log.map((l) => `<tr><td class="small dim" style="white-space:nowrap">${new Date(l.ts * 1000).toLocaleString("tr-TR")}</td><td class="small ${l.ok ? "up" : "dim"}">${esc(l.text)}</td></tr>`).join("") || `<tr><td class="dim">Henüz kayıt yok.</td></tr>`}</tbody></table>
   <div class="small dim" style="margin-top:8px">${esc(au.note)} Pozisyonlar stop/hedefe göre mevcut paper motoru tarafından kapatılır.</div></div>
  </div>
  <div class="tp" data-tp="rapor" hidden>
  <div class="card" style="margin-top:12px"><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn primary" id="rp-copy">Raporu kopyala</button><button class="btn" id="rp-dl">⬇ .txt indir</button><button class="btn" id="rp-both">İki robotun raporunu kopyala</button></div><div class="small dim" style="margin-top:6px">Güncel rapor düz metin olarak kopyalanır; yoksa önce "Günlük raporu şimdi hazırla" deyin.</div></div>
  <div class="sec">Günlük rapor ${rep ? "· " + esc(rep.date) : ""}</div>
  <div class="card">${rep ? `<div class="small dim">${esc(rep.sufficiency)} · veri durumu: ${esc(rep.data_status)}</div>
   <p>${esc(S["2_news"].summary)}</p><ol class="small">${S["2_news"].top5.map((n) => `<li><a href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a> — ${esc(n.sentiment_label)}, etki ${esc(n.impact_horizon)}, ${esc(n.verification)}</li>`).join("") || "<li class=dim>Önemli yeni gelişme bulunmadı.</li>"}</ol>
   <div class="small"><b>Finansal:</b> ${S["5_financial"].available ? Object.entries(S["5_financial"].metrics || {}).map(([k, v]) => esc(k) + ": " + num(v, 2)).join(" · ") : esc(S["5_financial"].note)}</div>
   <div class="small" style="margin-top:6px"><b>Kaynaklar (${S["9_sources"].length}):</b> ${S["9_sources"].slice(0, 12).map((s) => `<a href="${esc(s.link)}" target="_blank" rel="noopener noreferrer">${esc(s.publisher)}</a>`).join(" · ") || "—"}</div>
   <div class="banner info" style="margin-top:10px">${esc(rep.status_line)}</div>` : `<div class="dim">Henüz rapor yok. Her gün 08:00'de otomatik hazırlanır; "Günlük raporu şimdi hazırla" ile hemen üretebilirsiniz.</div>`}</div></div>`);
  const showTab = (k) => { state.coTab[cid] = k; document.querySelectorAll("#co-tabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === k)); document.querySelectorAll(".tp").forEach((p) => (p.hidden = p.dataset.tp !== k)); requestAnimationFrame(drawCo); };
  const drawCo = () => { const vis = (id) => { const e = $("#" + id); return e && e.offsetParent ? e : null; };
    [["co-chart"], ["co-rsi"], ["co-macd"], ["co-cum"]].forEach(([id]) => { const e = $("#" + id); if (e) { e._w = 0; } });
    if (vis("co-chart")) coCandles(vis("co-chart"), cd);
    if (tc && tc.available) { if (vis("co-rsi")) coSeries(vis("co-rsi"), [{ v: tc.rsi, col: "#a78bfa" }], { min: 0, max: 100, bands: [[70, "#ef4444"], [30, "#22c55e"]], zero: false }); if (vis("co-macd")) coSeries(vis("co-macd"), [{ v: tc.macd, col: "#4c9aff" }, { v: tc.macd_signal, col: "#f59e0b" }], { hist: tc.macd_hist }); }
    if (cumV.length && vis("co-cum")) coSeries(vis("co-cum"), [{ v: cumV, col: "#4c9aff" }], { area: true }); };
  document.querySelectorAll("#co-tabs .tab").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  showTab(tab);
  const act = async (fn, msg) => { try { await fn(); toast(msg, "ok"); pageCompany(cid); } catch (e) { toast(e.message, "err"); } };
  const getTxt = async (all) => { const r = await api(all ? "/co/report/text" : base + "/report/text"); if (!r.text) { toast("Önce raporu hazırlayın", "warn"); return ""; } return r.text; };
  $("#rp-copy").onclick = async () => { const t = await getTxt(false); t && copyText(t, "Rapor"); };
  $("#rp-both").onclick = async () => { const t = await getTxt(true); t && copyText(t, "İki rapor"); };
  $("#rp-dl").onclick = async () => { const t = await getTxt(false); t && downloadText(`${cid}-rapor-${new Date().toISOString().slice(0, 10)}.txt`, t); };
  const arSave = (extra = {}) => act(() => api(base + "/auto", { method: "POST", body: { budget: +$("#ar-budget").value, min_conf: +$("#ar-conf").value, horizons: [...document.querySelectorAll(".ar-hz:checked")].map((x) => x.value), ...extra } }), "Robot ayarı kaydedildi");
  $("#ar-save").onclick = () => arSave(); $("#ar-toggle").onclick = () => arSave({ enabled: !au.config.enabled });
  $("#co-pred").onclick = () => act(() => api(base + "/predict", { method: "POST", body: {} }), "Tahmin istendi");
  $("#co-rep").onclick = () => act(() => api(base + "/report/build", { method: "POST", body: {} }), "Rapor hazırlandı");
  document.querySelectorAll("[data-ap]").forEach((b) => (b.onclick = () => confirm(nm + " için SANAL pozisyon açılsın mı? (gerçek emir gönderilmez)") && act(() => api(base + "/approve", { method: "POST", body: { horizon: b.dataset.ap } }), "Sanal pozisyon açıldı")));
  const fast = async () => { if (state.route !== "#/co/" + cid) return; try { const q = await api(base + "/market"); const el = $("#co-px"); if (el && q.price != null) { el.textContent = px(q.price); el.className = "t-v " + cls(q.change_pct); $("#co-px-s").textContent = (q.change_pct != null ? pct(q.change_pct) + " · " : "") + fAge(q.age_s); $("#co-banner").innerHTML = `<b>${esc(q.status)}</b> · ${esc(q.status_detail || "")}`; } } catch { /* sessiz */ } state.lvTimer = setTimeout(fast, 4000); };
  state.lvTimer = setTimeout(fast, 4000);
  state.pageTimer = setTimeout(() => state.route === "#/co/" + cid && pageCompany(cid), 45000);
}


/* TradingView canlı veri ürünleri (TradingView'in kendi gömme widget'ları; veri TradingView'dan gelir) */
const TV = { sym: "BINANCE:BTCUSDT", iv: "60", list: [["BTC", "BINANCE:BTCUSDT"], ["ETH", "BINANCE:ETHUSDT"], ["SOL", "BINANCE:SOLUSDT"], ["BIST100", "BIST:XU100"], ["THYAO", "BIST:THYAO"], ["NVDA", "NASDAQ:NVDA"], ["AMD", "NASDAQ:AMD"], ["S&P 500", "SP:SPX"], ["EUR/USD", "FX:EURUSD"], ["USD/TRY", "FX_IDC:USDTRY"], ["ALTIN", "OANDA:XAUUSD"], ["PETROL", "TVC:USOIL"]] };
function tvWidget(host, name, cfg, h) {
  if (!host) return; host.innerHTML = ""; host.style.height = h + "px";
  const box = document.createElement("div"); box.className = "tradingview-widget-container"; box.style.cssText = "height:100%;width:100%";
  const inner = document.createElement("div"); inner.className = "tradingview-widget-container__widget"; inner.style.cssText = "height:100%;width:100%"; box.appendChild(inner);
  const s = document.createElement("script"); s.async = true; s.src = `https://s3.tradingview.com/external-embedding/embed-widget-${name}.js`;
  s.text = JSON.stringify({ colorTheme: "dark", locale: "tr", isTransparent: true, width: "100%", height: "100%", ...cfg });
  s.onerror = () => { host.innerHTML = `<div class="card warn small">TradingView yüklenemedi (internet / reklam engelleyici olabilir).</div>`; };
  box.appendChild(s); host.appendChild(box);
}
/* 🎓 Canlıya Hazırlık Karnesi */
function readyExtra(r) {
  const cv = r.equity_curve || [], w = 600, h = 120;
  let eq = `<div class="muted small">Henüz kapanmış işlem yok; eğri ilk işlemlerle oluşacak.</div>`;
  if (cv.length > 1) { const lo = Math.min(0, ...cv), hi = Math.max(0, ...cv) || 1, X = (i) => i * w / (cv.length - 1), Y = (v) => h - 6 - (v - lo) / (hi - lo || 1) * (h - 12);
    eq = `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" style="width:100%;height:${h}px"><line x1="0" x2="${w}" y1="${Y(0)}" y2="${Y(0)}" stroke="currentColor" opacity=".2"/><path d="${cv.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1)).join("")}" fill="none" stroke="${cv[cv.length - 1] >= 0 ? "#22c55e" : "#ef4444"}" stroke-width="2"/></svg><div class="small muted">Kümülatif sanal K/Z: <b class="${cls(cv[cv.length - 1])}">${num(cv[cv.length - 1], 2)}</b> · ${cv.length} işlem</div>`; }
  const wf = r.walk_forward;
  return `<div class="sec">Sanal öz sermaye eğrisi</div><div class="card">${eq}</div>
  <div class="grid g2"><div class="card"><h3>Sistem sağlığı</h3>${(r.health || []).map((x) => `<div class="find"><span style="width:22px">${x.ok ? "✅" : "⚠️"}</span><div style="flex:1">${esc(x.name)}<div class="small dim">${esc(x.note || "")}</div></div></div>`).join("")}</div>
  <div class="card"><h3>Piyasa kırılımı</h3>${(r.breakdown || []).length ? `<table class="tbl"><thead><tr><th>Piyasa</th><th class="r">İşlem</th><th class="r">K/Z</th><th class="r">İsabet</th></tr></thead><tbody>${r.breakdown.map((b) => `<tr><td>${esc(b.market)}</td><td class="r mono">${b.n}</td><td class="r mono ${cls(b.pnl)}">${num(b.pnl, 2)}</td><td class="r mono">%${b.win_rate}</td></tr>`).join("")}</tbody></table>` : `<div class="muted small">Kapanan işlem yok.</div>`}
  ${r.eta ? `<div class="small muted" style="margin-top:8px">Hız: ${r.eta.trades_per_day} işlem/gün → 100 işlem için ≈ ${r.eta.days_to_n} gün; süre kapısı için ${r.eta.days_to_min} gün kaldı.</div>` : ""}</div></div>
  ${wf ? `<div class="card" style="margin-top:10px"><h3>Walk-forward (görülmemiş veri) · ${esc(wf.strategy)}</h3><div class="small">Test getirisi <b class="${cls(wf.test_return_pct)}">%${num(wf.test_return_pct, 1)}</b> · al-tut %${num(wf.buy_hold_pct, 1)} · Sharpe ${num(wf.sharpe, 2)} · ${wf.beats_bh ? "al-tutu geçti" : "al-tutu geçemedi"} · ${wf.overfit ? "aşırı uyum şüphesi" : "aşırı uyum yok"}</div></div>` : ""}`;
}

/* ---- Replay: geçmiş sinyalleri mum mum oynat ---- */
function replayChart(w, upto) {
  const n = w.c.length, W = 800, H = 280, bw = Math.max(3, W / n * 0.6), X = (i) => (i + 0.5) * W / n;
  const Y = chScale([...w.h, ...w.l, w.stop, w.target], H, 10);
  let g = ""; for (let i = 0; i < n; i++) { if (i > upto) break; const up = w.c[i] >= w.o[i], c = up ? CH_COL.up : CH_COL.dn; g += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(w.h[i])}" y2="${Y(w.l[i])}" stroke="${c}"/><rect x="${X(i) - bw / 2}" y="${Math.min(Y(w.o[i]), Y(w.c[i]))}" width="${bw}" height="${Math.max(1, Math.abs(Y(w.o[i]) - Y(w.c[i])))}" fill="${c}"/>`; }
  const hl = (v, col, t) => `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="${col}" stroke-dasharray="5 4"/><text x="4" y="${Y(v) - 3}" fill="${col}" font-size="11">${t} ${price(v)}</text>`;
  const done = upto >= w.exit_k;
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="width:100%;height:${H}px;background:rgba(255,255,255,.02);border-radius:8px">${hl(w.target, "#22c55e", "HEDEF")}${hl(w.stop, "#ef4444", "STOP")}${upto >= w.entry_k ? hl(w.entry, "#38bdf8", "GİRİŞ") : ""}${g}${done ? `<circle cx="${X(w.exit_k)}" cy="${Y(w.exit)}" r="6" fill="none" stroke="#f59e0b" stroke-width="2"/>` : ""}</svg>`;
}
async function pageReplay() {
  const st = (state.rpSel = state.rpSel || { market: "crypto", symbol: "BTC/USDT", tf: "1h", strategy: "ema_cross" });
  setMain(`<div class="page-h"><h1>Replay — geçmiş sinyalleri oynat</h1><div class="small muted">Bir stratejinin geçmişte verdiği her AL sinyalini mum mum izleyin: stopa mı hedefe mi gitti? Gerçek paraya geçmeden önce sonuçları görün. Geçmiş başarı geleceği garanti etmez.</div></div><div class="card" id="rp-host">Yükleniyor…</div>`);
  const host = $("#rp-host");
  try {
    const insList = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === st.market)?.instruments || []).catch(() => []);
    if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) st.symbol = insList[0].symbol;   // piyasa değişince sembol boş kalmasın
    const d = await api(`/replay/run?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}&strategy=${st.strategy}`);
    if (!host.isConnected) return; const sm = d.summary;
    host.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px"><select id="rp-m" class="inp">${state.markets.map((m) => `<option value="${esc(m.id)}" ${m.id === st.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("")}</select>
      <select id="rp-s" class="inp" style="min-width:180px">${insList.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)}</option>`).join("")}</select>
      <select id="rp-t" class="inp">${["15m", "1h", "4h", "1d"].map((t) => `<option ${t === st.tf ? "selected" : ""}>${t}</option>`).join("")}</select>
      <select id="rp-g" class="inp" style="min-width:200px">${d.strategies.map((x) => `<option value="${x.id}" ${x.id === st.strategy ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></div>
      <div class="small muted">${esc(d.strategy.name)} — ${esc(d.strategy.desc)} · veri: ${esc(d.source)}${d.simulated ? " · SİMÜLASYON" : ""} · ${d.bars} mum</div>
      <div class="grid g4" style="margin:10px 0">${[["İşlem", sm.n], ["İsabet", sm.win_rate == null ? "—" : "%" + sm.win_rate], ["Beklenen (R)", sm.expectancy_r ?? "—"], ["Kâr faktörü", sm.profit_factor ?? "—"], ["Toplam R", sm.total_r], ["Azami düşüş (R)", sm.max_dd_r], ["Zarar serisi", sm.loss_streak], ["Hedef/Stop", (sm.by_outcome["HEDEF"] || 0) + "/" + (sm.by_outcome["STOP"] || 0)]].map(([k, v]) => `<div class="card" style="padding:10px"><div class="small muted">${k}</div><div class="mono" style="font-size:17px">${esc(String(v))}</div></div>`).join("")}</div>
      ${d.warnings.map((x) => `<div class="small warn">⚠ ${esc(x)}</div>`).join("")}
      <div class="small dim" style="margin:6px 0">${esc(d.assumptions)}</div>
      <div id="rp-eq"></div><div class="sec">İşlemler (son ${d.trades.length}) — birine tıklayıp oynatın</div><div id="rp-view" class="card" style="display:none"></div>
      <div class="scroll-x"><table class="tbl"><thead><tr><th>#</th><th>Giriş</th><th class="r">Fiyat</th><th>Sonuç</th><th class="r">R</th><th class="r">Mum</th></tr></thead><tbody>${d.trades.map((t, k) => `<tr class="rp-r" data-k="${k}" style="cursor:pointer"><td>${k + 1}</td><td>${new Date(t.t * 1000).toLocaleString("tr-TR")}</td><td class="r mono">${price(t.entry)}</td><td>${esc(t.outcome)}</td><td class="r mono ${cls(t.r)}">${num(t.r, 2)}</td><td class="r">${t.bars}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">Bu veride bu stratejiden sinyal çıkmadı.</td></tr>`}</tbody></table></div>`;
    const cv = d.equity_r; if (cv.length > 1) { const w = 700, h = 100, lo = Math.min(0, ...cv), hi = Math.max(0, ...cv) || 1, X = (i) => i * w / (cv.length - 1), Y = (v) => h - 6 - (v - lo) / (hi - lo || 1) * (h - 12);
      $("#rp-eq").innerHTML = `<div class="small muted">Kümülatif sonuç (R cinsinden)</div><svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" style="width:100%;height:${h}px"><line x1="0" x2="${w}" y1="${Y(0)}" y2="${Y(0)}" stroke="currentColor" opacity=".2"/><path d="${cv.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1)).join("")}" fill="none" stroke="${cv[cv.length - 1] >= 0 ? "#22c55e" : "#ef4444"}" stroke-width="2"/></svg>`; }
    const re = () => { pageReplay(); };
    $("#rp-m").onchange = (e) => { st.market = e.target.value; st.symbol = ""; const m = state.markets.find((x) => x.id === st.market); st.tf = m?.default_tf || "1h"; re(); };
    $("#rp-s").onchange = (e) => { st.symbol = e.target.value; re(); }; $("#rp-t").onchange = (e) => { st.tf = e.target.value; re(); }; $("#rp-g").onchange = (e) => { st.strategy = e.target.value; re(); };
    if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) { st.symbol = insList[0].symbol; return re(); }
    host.querySelectorAll(".rp-r").forEach((tr) => (tr.onclick = async () => {
      const v = $("#rp-view"); v.style.display = "block"; v.innerHTML = "Yükleniyor…";
      const r = await api(`/replay/run?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}&strategy=${st.strategy}&i=${+tr.dataset.k + (d.summary.n - d.trades.length)}`).catch((e) => ({ err: e.message }));
      if (r.err) { v.textContent = r.err; return; } const w = r.window; let k = w.entry_k - 1; clearInterval(state.rpT);
      const paint = () => { v.innerHTML = `<div style="display:flex;justify-content:space-between"><b>${esc(w.outcome)} · ${num(w.r, 2)} R</b><span><button class="btn" id="rp-p">Oynat</button> <button class="btn" id="rp-n">Adım ›</button> <button class="btn" id="rp-a">Sonuç</button></span></div>${replayChart(w, k)}`;
        $("#rp-p").onclick = () => { clearInterval(state.rpT); k = w.entry_k - 1; state.rpT = setInterval(() => { if (!v.isConnected || k >= w.c.length - 1) return clearInterval(state.rpT); k++; paint(); }, 350); };
        $("#rp-n").onclick = () => { clearInterval(state.rpT); k = Math.min(w.c.length - 1, k + 1); paint(); }; $("#rp-a").onclick = () => { clearInterval(state.rpT); k = w.c.length - 1; paint(); }; };
      paint(); v.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }));
  } catch (e) { host.innerHTML = `<div class="warn">Replay çalışmadı: ${esc(e.message)}</div>`; }
}

/* ---- Geniş tarayıcı ---- */
async function pageScreener() {
  const st = (state.scSel = state.scSel || { preset: "breakout", market: "" });
  setMain(`<div class="page-h"><h1>Tarayıcı</h1><div class="small muted">Tüm piyasalardaki enstrümanları günlük mumlarla tarar: kırılım, hacim patlaması, aşırı satım, güçlü trend, gap, volatilite. Yatırım tavsiyesi değildir.</div></div><div class="card" id="sc-host">Taranıyor… (ilk tarama 10-25 sn sürebilir)</div>`);
  const host = $("#sc-host");
  try {
    const d = await api(`/screener?preset=${st.preset}&market=${encodeURIComponent(st.market)}`); if (!host.isConnected) return;
    host.innerHTML = `<div class="chips">${Object.entries(d.presets).map(([k, v]) => `<span class="cp ${k === st.preset ? "on" : ""}" data-p="${k}" title="${esc(v.desc)}">${esc(v.name)}${k === "volatile" ? "" : ` · ${d.counts[k] || 0}`}</span>`).join("")}</div>
      <div class="chips"><span class="cp ${st.market ? "" : "on"}" data-mk="">Tüm piyasalar</span>${state.markets.map((m) => `<span class="cp ${m.id === st.market ? "on" : ""}" data-mk="${esc(m.id)}">${esc(m.short || m.name)}</span>`).join("")}</div>
      <div class="small muted" style="margin:6px 0">${esc(d.presets[st.preset]?.desc || "Hepsi (günlük değişime göre)")} · ${d.scanned}/${d.total} enstrüman tarandı${d.scanning ? ` · <b class="warn">taranıyor ${d.done}/${d.total}…</b>` : ""}${d.simulated ? " · SİMÜLASYON" : ""}${d.age_s != null ? ` · ${d.age_s} sn önce` : ""} <a href="#" id="sc-re">yenile</a></div>
      <div class="scroll-x"><table class="tbl"><thead><tr><th>Enstrüman</th><th class="r">Fiyat</th><th class="r">Gün %</th><th class="r">5g %</th><th class="r">Hacim ×</th><th class="r">RSI</th><th class="r">ADX</th><th class="r">ATR %</th><th>Etiket</th></tr></thead><tbody>
      ${d.rows.map((r) => `<tr><td><a href="#/market/${esc(r.market)}/${encodeURIComponent(r.symbol)}"><b>${esc(r.symbol)}</b></a> <span class="small dim">${esc(r.market)}</span></td><td class="r mono">${price(r.price)}</td><td class="r mono ${cls(r.chg)}">${pct(r.chg)}</td><td class="r mono ${cls(r.chg5)}">${pct(r.chg5)}</td><td class="r mono">${r.vol_x ?? "—"}</td><td class="r mono">${r.rsi ?? "—"}</td><td class="r mono">${r.adx ?? "—"}</td><td class="r mono">${r.atr_pct ?? "—"}</td><td class="small">${r.tags.map((t) => esc(d.presets[t].name)).join(", ")}${r.broke_down ? " · 20g dip kırdı" : ""}</td></tr>`).join("") || `<tr><td colspan="9" class="muted">Bu filtreye uyan enstrüman yok.</td></tr>`}</tbody></table></div>
      ${d.failed_n ? `<div class="small warn" style="margin-top:8px">Taranamayan ${d.failed_n}: ${d.failed.slice(0, 6).map((x) => esc(x.fail)).join(", ")}${d.failed_n > 6 ? "…" : ""} (veri kaynağı yanıt vermedi)</div>` : ""}<div class="small dim" style="margin-top:6px">${esc(d.note)}</div>`;
    host.querySelectorAll("[data-p]").forEach((c) => (c.onclick = () => { st.preset = c.dataset.p; pageScreener(); }));
    host.querySelectorAll("[data-sp]").forEach((b) => (b.onclick = () => crewSpeak(b)));
    host.querySelectorAll("[data-sm]").forEach((b) => (b.onclick = async () => { try { await api("/studio/sample", { method: "POST", body: { market: b.dataset.sm, horizon: ($("#sm-h") || {}).value || "plan" } }); toast("Örnek video hazırlanıyor"); } catch (e) { toast(e.message, "bad"); } crewLoad(); }));
    host.querySelectorAll("[data-mk]").forEach((c) => (c.onclick = () => { st.market = c.dataset.mk; pageScreener(); }));
    $("#sc-re").onclick = async (e) => { e.preventDefault(); host.textContent = "Yenileniyor…"; await api("/screener?force=1").catch(() => 0); pageScreener(); };
    clearTimeout(state.scT); if (d.scanning) state.scT = setTimeout(() => state.route === "#/screener" && pageScreener(), 3500);
  } catch (e) { host.innerHTML = `<div class="warn">Tarayıcı çalışmadı: ${esc(e.message)}</div>`; }
}

/* ---- Gün içi zamanlama ---- */
function intradayChart(d) {
  const b = d.bars, n = b.c.length, W = 800, H = 300, bw = Math.max(2, W / n * 0.6), X = (i) => (i + 0.5) * W / n;
  const Y = chScale([...b.h, ...b.l, d.opening_range.high, d.opening_range.low, ...b.up, ...b.dn], H, 10);
  let g = ""; for (let i = 0; i < n; i++) { const up = b.c[i] >= b.o[i], c = up ? CH_COL.up : CH_COL.dn; g += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(b.h[i])}" y2="${Y(b.l[i])}" stroke="${c}"/><rect x="${X(i) - bw / 2}" y="${Math.min(Y(b.o[i]), Y(b.c[i]))}" width="${bw}" height="${Math.max(1, Math.abs(Y(b.o[i]) - Y(b.c[i])))}" fill="${c}"/>`; }
  const hl = (v, col, t) => `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="${col}" stroke-dasharray="5 4"/><text x="4" y="${Y(v) - 3}" fill="${col}" font-size="11">${t} ${price(v)}</text>`;
  const orw = Math.max(1, Math.round(d.opening_range.minutes * 60 / ((b.t[1] - b.t[0]) || 900)));
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="width:100%;height:${H}px;background:rgba(255,255,255,.02);border-radius:8px"><rect x="0" y="0" width="${X(orw - 1) + W / n / 2}" height="${H}" fill="#38bdf8" opacity=".07"/>${hl(d.opening_range.high, "#22c55e", "AÇ.ÜST")}${hl(d.opening_range.low, "#ef4444", "AÇ.ALT")}<path d="${chPath(b.up, X, Y)}" fill="none" stroke="#a78bfa" stroke-dasharray="3 3" opacity=".7"/><path d="${chPath(b.dn, X, Y)}" fill="none" stroke="#a78bfa" stroke-dasharray="3 3" opacity=".7"/><path d="${chPath(b.vwap, X, Y)}" fill="none" stroke="#f59e0b" stroke-width="2"/>${g}</svg>`;
}
async function pageDayTrader() {
  const st = (state.dtSel = state.dtSel || { market: "us_equities", symbol: "AAPL", or_bars: 2, account: 5000, max_loss: 50, target_r: 1, stop_rule: "or_mid" });
  setMain(`<div class="page-h"><h1>Day Trader — ORB + Time Machine</h1><div class="small muted">Açılış aralığı kırılımını tarar, <b>stop / hedefi</b> çıkarır, adet ve riski hesaplar, geçmiş mumlardan <b>10.000 senaryo</b> oynatır. <b>Sanal hesap; emir göndermez.</b> Yatırım tavsiyesi değildir. Yöntem: <span class="dim">github.com/Jakeschincariol/day-trader-skill (MIT)</span></div></div><div class="card" id="dt-host">Yükleniyor…</div>`);
  const host = $("#dt-host");
  const insList = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === st.market)?.instruments || []).catch(() => []);
  if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) st.symbol = insList[0].symbol;
  if (!host.isConnected) return;
  const pc = (x) => (100 * x).toFixed(1) + "%";
  host.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;align-items:end">
    <label class="small">Piyasa<br><select id="dt-m" class="inp">${state.markets.map((m) => `<option value="${esc(m.id)}" ${m.id === st.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("")}</select></label>
    <label class="small">Sembol<br><select id="dt-s" class="inp" style="min-width:170px">${insList.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)} — ${esc(i.name)}</option>`).join("")}</select></label>
    <label class="small">Açılış aralığı<br><select id="dt-or" class="inp">${[1, 2, 3, 4].map((n) => `<option value="${n}" ${n === st.or_bars ? "selected" : ""}>${n * 15} dk</option>`).join("")}</select></label>
    <label class="small">Sanal hesap<br><input id="dt-ac" class="inp" type="number" min="100" value="${st.account}" style="width:100px"></label>
    <label class="small">En çok kayıp<br><input id="dt-ml" class="inp" type="number" min="1" value="${st.max_loss}" style="width:80px"></label>
    <label class="small">Hedef (R)<br><input id="dt-r" class="inp" type="number" min="0.25" max="5" step="0.25" value="${st.target_r}" style="width:70px"></label>
    <label class="small">Stop<br><select id="dt-sr" class="inp"><option value="or_mid" ${st.stop_rule === "or_mid" ? "selected" : ""}>aralık ortası</option><option value="or_low" ${st.stop_rule === "or_low" ? "selected" : ""}>aralık dibi</option></select></label>
    <button class="btn" id="dt-scan">Piyasayı tara</button><button class="btn pri" id="dt-run">Plan + Time Machine</button></div>
    <div id="dt-out" class="muted small">Bir sembol seç ve “Plan + Time Machine”e bas ya da piyasayı tara.</div>`;
  const out = $("#dt-out");
  const rd = () => { st.market = $("#dt-m").value; st.symbol = $("#dt-s").value; st.or_bars = +$("#dt-or").value; st.account = +$("#dt-ac").value; st.max_loss = +$("#dt-ml").value; st.target_r = +$("#dt-r").value; st.stop_rule = $("#dt-sr").value; };
  $("#dt-m").onchange = () => { rd(); st.symbol = ""; pageDayTrader(); };
  $("#dt-scan").onclick = async () => {
    rd(); out.innerHTML = "Taranıyor…";
    try {
      const d = await api(`/dt/scan?market=${encodeURIComponent(st.market)}&or_bars=${st.or_bars}`); if (!out.isConnected) return;
      const sc = { triggered: ["up", "TETİKLENDİ"], waiting: ["warn", "bekliyor"], forming: ["dim", "oluşuyor"], below: ["dn", "aralık altı"] };
      out.innerHTML = `<table class="tbl"><thead><tr><th>Sembol</th><th>Durum</th><th>Aralık</th><th>Son</th><th>Kırılım</th></tr></thead><tbody>${d.rows.map((r) => `<tr class="dt-row" data-s="${esc(r.symbol)}" style="cursor:pointer"><td><b>${esc(r.symbol)}</b>${r.sim ? ` <span class="dim small">sim</span>` : ""}</td><td class="${(sc[r.state] || ["dim"])[0]}">${(sc[r.state] || [0, r.state])[1]}</td><td>${r.or_low != null ? price(r.or_low) + " – " + price(r.or_high) : "—"}</td><td>${r.last != null ? price(r.last) : "—"}</td><td>${r.entry != null ? price(r.entry) + " @" + esc(r.at) + " (+%" + r.pct_over + ")" : "—"}</td></tr>`).join("")}</tbody></table><div class="small dim" style="margin-top:6px">${esc(d.note)} Satıra tıkla → plan.</div>`;
      out.querySelectorAll(".dt-row").forEach((tr) => (tr.onclick = () => { $("#dt-s").value = tr.dataset.s; $("#dt-run").click(); }));
    } catch (e) { out.innerHTML = `<div class="warnbox">${esc(e.message)}</div>`; }
  };
  $("#dt-run").onclick = async () => {
    rd(); out.innerHTML = "Hesaplanıyor (10.000 senaryo)…";
    try {
      const d = await api("/dt/run", { method: "POST", body: { market: st.market, symbol: st.symbol, account: st.account, max_loss: st.max_loss, or_bars: st.or_bars, target_r: st.target_r, stop_rule: st.stop_rule } }); if (!out.isConnected) return;
      const s = d.state, sim = d.sim ? `<div class="warnbox">Veri SİMÜLASYON: sonuçlar yalnızca mekanik denemedir.</div>` : "";
      if (!d.plan) { out.innerHTML = `${sim}${dtChart(d)}<div class="mh-card"><h3>${esc(d.symbol)} — ${esc(s.msg || s.state)}</h3><div class="small dim">Aralık: ${s.or_low != null ? price(s.or_low) + " – " + price(s.or_high) : "—"} · son ${s.last != null ? price(s.last) : "—"}</div><div class="small" style="margin-top:6px">${esc(d.next || "")}</div></div>`; return; }
      const p = d.plan, z = d.size, r = d.risk, tm = d.time_machine || {}, mc = tm.mc, h = tm.history;
      out.innerHTML = `${sim}${dtChart(d)}<div class="grid g4" style="margin-bottom:10px">
        <div class="card" style="padding:10px"><div class="small muted">Giriş (kırılım kapanışı)</div><b style="font-size:18px">${price(p.entry)}</b><div class="small dim">${esc(s.at)} · aralık ${price(p.or_low)}–${price(p.or_high)}</div></div>
        <div class="card" style="padding:10px"><div class="small muted">Stop · ${esc(p.stop_label)}</div><b class="dn" style="font-size:18px">${price(p.stop)}</b><div class="small dim">risk ${price(p.risk)} / adet</div></div>
        <div class="card" style="padding:10px"><div class="small muted">Hedef · ${p.target_r}R</div><b class="up" style="font-size:18px">${price(p.target)}</b><div class="small dim">ödül/risk ${p.reward_risk}</div></div>
        <div class="card" style="padding:10px"><div class="small muted">Adet · sanal</div><b style="font-size:18px">${z.qty}</b><div class="small dim">maliyet ${price(z.cost)} · stopta −${price(z.loss_at_stop)} · hedefte +${price(z.gain_at_target)}</div></div></div>
        <div class="mh-card"><h3>Risk kontrolü: <span class="${r.verdict === "GEÇTİ" ? "up" : "dn"}">${esc(r.verdict)}</span></h3>${r.fails.map((x) => `<div class="small dn">✗ ${esc(x)}</div>`).join("")}${r.passes.map((x) => `<div class="small dim">✓ ${esc(x)}</div>`).join("")}</div>
        ${mc ? `<div class="mh-card"><h3>Time Machine — ${mc.replays.toLocaleString("tr")} senaryo · ${tm.past_sessions} geçmiş seans</h3><div style="font-weight:700;margin-bottom:8px">${esc(tm.verdict)}</div>
          <div style="display:flex;height:22px;border-radius:6px;overflow:hidden;font-size:11px;font-weight:700"><div style="width:${100 * mc.p_target}%;background:#1f9d62;color:#fff;padding:3px 6px">hedef ${pc(mc.p_target)}</div><div style="width:${100 * mc.p_neither}%;background:#6e6b62;color:#fff;padding:3px 6px">ikisi de değil ${pc(mc.p_neither)}</div><div style="width:${100 * mc.p_stop}%;background:#c0392b;color:#fff;padding:3px 6px">stop ${pc(mc.p_stop)}</div></div>
          ${dtFan(mc, p)}<div class="small dim" style="margin-top:6px">Ortalama R ${mc.avg_R} · kapanış medyanı ${price(mc.median_close)} (%5–%95: ${price(mc.p5_close)} – ${price(mc.p95_close)}) · seed ${mc.seed}</div>${(tm.notes || []).map((n) => `<div class="small">${esc(n)}</div>`).join("")}
          ${h ? `<h4 style="margin:12px 0 4px">Aynı kural geçmiş seanslarda</h4><div class="small">${h.sessions} seans · ${h.triggered} tetik · hedef ${h.target} · stop ${h.stop} · ikisi de değil ${h.close}${h.avg_R != null ? " · ort. R " + h.avg_R : ""}</div>` : ""}
          <div class="small dim" style="margin-top:8px">${esc(tm.disclaimer)}</div></div>` : `<div class="warnbox">Time Machine: ${esc(tm.error || "veri yok")}</div>`}
        <div class="small dim">Alarm seviyeleri (sanal): stop ${price(p.stop)} · hedef ${price(p.target)} · kapanıştan 5 dk önce flat.</div>`;
    } catch (e) { out.innerHTML = `<div class="warnbox">${esc(e.message)}</div>`; }
  };
}

async function pageIntraday() {
  const st = (state.idSel = state.idSel || { market: "us_equities", symbol: "AAPL", tf: "15m" });
  setMain(`<div class="page-h"><h1>Gün İçi Zamanlama</h1><div class="small muted">Seans penceresi, açılış aralığı (ilk 30 dk) kırılımı ve VWAP. Bu bir <b>zamanlama bağlamıdır</b>, tek başına al/sat sinyali değildir. Yatırım tavsiyesi değildir.</div></div><div class="card" id="id-host">Yükleniyor…</div>`);
  const host = $("#id-host");
  try {
    const insList = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === st.market)?.instruments || []).catch(() => []);
    if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) st.symbol = insList[0].symbol;
    const d = await api(`/intraday?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}`); if (!host.isConnected) return;
    const vc = d.verdict === "UYGUN" ? "up" : d.verdict === "BEKLE" ? "warn" : "muted";
    host.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px"><select id="id-m" class="inp">${state.markets.map((m) => `<option value="${esc(m.id)}" ${m.id === st.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("")}</select>
      <select id="id-s" class="inp" style="min-width:180px">${insList.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)} — ${esc(i.name)}</option>`).join("")}</select>
      <select id="id-t" class="inp">${["15m", "1h"].map((t) => `<option ${t === st.tf ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      <div class="grid g4" style="margin-bottom:10px"><div class="card" style="padding:10px"><div class="small muted">Zamanlama</div><div class="${vc}" style="font-size:20px;font-weight:800">${esc(d.verdict)}</div><div class="small">${esc(d.bias)}</div></div>
      <div class="card" style="padding:10px"><div class="small muted">Seans penceresi</div><b>${esc(d.window.label)}</b></div>
      <div class="card" style="padding:10px"><div class="small muted">Açılış aralığı</div><b>${esc(d.opening_range.label)}</b><div class="small dim">${price(d.opening_range.low)} – ${price(d.opening_range.high)}</div></div>
      <div class="card" style="padding:10px"><div class="small muted">VWAP${d.vwap.volume_based ? "" : " (TWAP)"}</div><b class="mono">${price(d.vwap.value)}</b><div class="small ${cls(d.vwap.dist_pct)}">fiyat ${d.vwap.side === "above" ? "üstünde" : "altında"} (${pct(d.vwap.dist_pct)})</div></div></div>
      <div class="small" style="margin-bottom:6px">💡 ${esc(d.window.advice)}</div>${d.reasons.map((x) => `<div class="small dim">• ${esc(x)}</div>`).join("")}
      <div style="margin-top:10px">${intradayChart(d)}</div><div class="small muted" style="margin-top:4px"><span style="color:#f59e0b">━ VWAP</span> · <span style="color:#a78bfa">┄ ±1σ</span> · mavi bölge = açılış aralığı · veri: ${esc(d.source)}${d.simulated ? " · SİMÜLASYON" : ""}</div><div class="small dim" style="margin-top:6px">${esc(d.note)}</div>`;
    idOptions(host, st);
    $("#id-m").onchange = (e) => { st.market = e.target.value; st.symbol = ""; pageIntraday(); }; $("#id-s").onchange = (e) => { st.symbol = e.target.value; pageIntraday(); }; $("#id-t").onchange = (e) => { st.tf = e.target.value; pageIntraday(); };
  } catch (e) { host.innerHTML = `<div class="warn">Zamanlama alınamadı: ${esc(e.message)}</div>`; }
}

/* ---- Terminal Masası (koyu zemin, amber; izleme tablosu + grafik + net AL/SAT + akış + haber + harita) ---- */
const DESK = { market: "", act: "", key: null, rows: [], order: [], polls: 0, after: 0, stats: null, counts: null, alerts: [], ts: [], sound: false, notif: false, seeded: false, busy: false };
try { DESK.sound = localStorage.getItem("gat.deskSound") === "1"; } catch (e) { /* yok say */ }
function deskBeep(side) {
  if (!DESK.sound) return;
  try { const A = window.AudioContext || window.webkitAudioContext, c = new A(), o = c.createOscillator(), g = c.createGain(); o.connect(g); g.connect(c.destination); o.type = "sine"; o.frequency.value = side === "AL" ? 880 : 330; g.gain.value = 0.06; o.start(); o.stop(c.currentTime + 0.18); } catch (e) { /* ses yok */ }
}
function deskTick(prices) {
  if (state.route !== "#/desk" || !DESK.key || !prices || !prices[DESK.key]) return;
  const v = prices[DESK.key], last = DESK.ts[0];
  if (last && last.px === v[0]) return;
  DESK.ts.unshift({ t: new Date().toLocaleTimeString("tr-TR"), px: v[0], dir: last ? (v[0] > last.px ? 1 : -1) : 0 }); DESK.ts.length = Math.min(DESK.ts.length, 24); deskPaintTS();
}
function deskPaintTS() { const b = $("#dk-ts"); if (!b) return; b.innerHTML = DESK.ts.length ? DESK.ts.map((x) => `<div class="dk-r"><span class="am">${x.t}</span><span class="${x.dir > 0 ? "up" : x.dir < 0 ? "down" : ""}">${price(x.px)}</span></div>`).join("") : `<div class="dim small">Canlı fiyat akışı bekleniyor…</div>`; }
function deskAlertCheck(rows) {
  rows.forEach((r) => {
    const k = r.market + ":" + r.symbol, old = DESK.prev[k]; DESK.prev[k] = r.action;
    if (!DESK.seeded || old === r.action || !["BUY", "SELL"].includes(r.action) || (r.confidence || 0) < 0.55) return;
    const side = r.action === "BUY" ? "AL" : "SAT", a = { t: new Date().toLocaleTimeString("tr-TR"), symbol: r.symbol, market: r.market, side, conf: Math.round((r.confidence || 0) * 100), price: r.price };
    DESK.alerts.unshift(a); DESK.alerts.length = Math.min(DESK.alerts.length, 20);
    toast(`${side === "AL" ? "▲ AL" : "▼ SAT"} sinyali: ${r.symbol} · güven %${a.conf}`, side === "AL" ? "ok" : "bad"); deskBeep(side);
    try { if (DESK.notif && window.Notification && Notification.permission === "granted") new Notification(`${side} · ${r.symbol}`, { body: `Güven %${a.conf} · ${price(r.price)}` }); } catch (e) { /* bildirim yok */ }
  });
  DESK.seeded = true;
}
function deskPaintAlerts() { const b = $("#dk-al"); if (b) b.innerHTML = DESK.alerts.length ? DESK.alerts.map((a) => `<div class="dk-r"><span class="am">${a.t}</span><b class="${a.side === "AL" ? "up" : "down"}">${a.side}</b><span>${esc(a.symbol)}</span><span class="dim">%${a.conf}</span></div>`).join("") : `<div class="dim small">Yeni AL/SAT sinyali gelince burada ve ekranda bildirilir.</div>`; }
function deskPaintMonitor() {
  const b = $("#dk-mon"); if (!b) return;
  const byKey = {}; DESK.rows.forEach((r) => { byKey[r.market + ":" + r.symbol] = r; });
  b.innerHTML = DESK.order.map((k) => byKey[k]).filter(Boolean).map((r) => { const k = r.market + ":" + r.symbol, c = r.action === "BUY" ? "buy" : r.action === "SELL" ? "sell" : "hold", mk = (state.markets.find((m) => m.id === r.market) || {}).short || r.market;
    return `<div class="dk-m ${k === DESK.key ? "sel" : ""}" data-k="${esc(k)}"><span class="sy">${esc(r.symbol)}<small class="dim"> ${esc(mk)}</small></span><span class="mono ${r.live ? "" : "dim"}" data-px="${esc(k)}">${price(r.price)}</span><span class="${cls(r.change_pct)}" data-ch="${esc(k)}">${pct(r.change_pct)}</span><span class="sg ${c}">${r.action === "BUY" ? "AL" : r.action === "SELL" ? "SAT" : "BEKLE"}${r.confidence ? " " + Math.round(r.confidence * 100) : ""}</span></div>`; }).join("") || `<div class="dim small" style="padding:10px">Analiz motoru ilk turu tamamlıyor…</div>`;
  const tape = $("#dk-tape"); if (tape && !tape.dataset.f) { tape.dataset.f = "1"; const h = DESK.rows.slice(0, 40).map((r) => `<span class="tp"><b>${esc(r.symbol)}</b> <span data-px="${esc(r.market + ":" + r.symbol)}">${price(r.price)}</span> <span class="${cls(r.change_pct)}">${r.change_pct > 0 ? "▲" : r.change_pct < 0 ? "▼" : ""} ${pct(r.change_pct)}</span></span>`).join(""); tape.innerHTML = `<div class="tp-in">${h}${h}</div>`; }
}
function deskBan(r) {
  const ban = $("#dk-ban"); if (!ban || !r) return; const key = r.market + ":" + r.symbol;
  const side = r.action === "BUY" ? "AL" : r.action === "SELL" ? "SAT" : "BEKLE", c = side === "AL" ? "buy" : side === "SAT" ? "sell" : "hold", pl = r.plan || {};
  ban.innerHTML = `<div class="dk-sym"><span class="am">${esc(r.symbol)}</span> <span class="dim">${esc(r.name || "")}</span></div><div class="dk-big mono" data-px="${esc(key)}">${price(r.price)}</div><div class="${cls(r.change_pct)}" data-ch="${esc(key)}">${pct(r.change_pct)}</div>
    <div class="dk-call ${c}">${side === "AL" ? "▲ BUY · AL" : side === "SAT" ? "▼ SELL · SAT" : "● BEKLE"}</div>
    <div class="dk-gauge"><i class="${c}" style="width:${Math.round((r.confidence || 0) * 100)}%"></i></div><div class="small dim">Güven %${Math.round((r.confidence || 0) * 100)} · RSI ${r.rsi ?? "—"} · ${r.live ? "canlı fiyat" : "son kapanış (canlı değil)"} · ${esc(r.why || "")}</div>
    ${pl.e ? `<div class="dk-plan"><span>GİRİŞ <b>${price(pl.e)}</b></span><span>STOP <b class="down">${price(pl.st)}</b></span><span>HEDEF <b class="up">${price(pl.tg)}</b></span><span>R:R <b>2.0</b></span></div>` : `<div class="small dim">Net bir işlem planı yok.</div>`}
    <div class="small"><a href="#/agents" onclick="state.agSel={market:'${esc(r.market)}',symbol:'${esc(r.symbol)}',tf:''}">🤖 Ajan Masası'nda aç</a></div>`;
}
async function deskSelect(key) {
  const i = key.indexOf(":"), mk = key.slice(0, i), sym = key.slice(i + 1);
  DESK.key = key; DESK.ts = []; deskPaintMonitor(); deskPaintTS();
  const r = DESK.rows.find((x) => x.market === mk && x.symbol === sym) || {}, ch = $("#dk-chart"); if (!ch) return;
  deskBan({ market: mk, symbol: sym, ...r });
  ch.innerHTML = `<div class="dim small" style="padding:8px">Grafik yükleniyor…</div>`;
  try { const d = await api(`/intraday?market=${encodeURIComponent(mk)}&symbol=${encodeURIComponent(sym)}&tf=15m`); if (!ch.isConnected || DESK.key !== key) return;
    ch.innerHTML = `<div class="dk-ph"><span class="tag">GIP</span> ${esc(sym)} · GÜN İÇİ (15m) <span class="dim">· ${esc(d.window.label)} · açılış aralığı: ${esc(d.opening_range.label)} · zamanlama: <b class="${d.verdict === "UYGUN" ? "up" : "am"}">${esc(d.verdict)}</b></span></div>${intradayChart(d)}<div class="small dim" style="padding:2px 8px"><span class="am">━ VWAP</span> · ┄ ±1σ · mavi bölge = açılış aralığı${d.simulated ? " · SİMÜLASYON" : ""}</div>`;
  } catch (e) { ch.innerHTML = `<div class="dim small" style="padding:8px">Gün içi grafik alınamadı: ${esc(e.message)}</div>`; }
}
function deskStatPaint() {
  const el = $("#dk-stat"), st = DESK.stats, c = DESK.counts; if (!el || !st) return;
  el.innerHTML = `<b class="am">⚡ SANİYELİK ANALİZ</b> · ${st.ready}/${st.total || st.ready} enstrüman hazır · canlı fiyat ${st.live} · döngü ${st.loop_ms} ms · ${c ? `<b class="up">${c.BUY} AL</b> · <b class="down">${c.SELL} SAT</b> · ${c.HOLD} bekle` : ""}${st.refreshing ? " · günlük taban yenileniyor…" : ""}${st.fail_n ? ` · <span class="warn">${st.fail_n} sembolde veri yok</span>` : ""}`;
}
async function deskLoadMon() {
  if (DESK.busy) return; DESK.busy = true;
  try {
    const d = await api(`/desk/board?market=${encodeURIComponent(DESK.market)}&action=${DESK.act}&after=${DESK.after}&limit=500`); if (!$("#dk-mon")) return;
    DESK.stats = d.stats; DESK.counts = d.counts;
    DESK.rows = d.rows.map((r) => ({ market: r.m, symbol: r.s, name: r.n, price: r.px, change_pct: r.chg, action: r.a, action_label: r.a, confidence: r.c, rsi: r.rsi, why: r.why, live: r.lv, plan: r.plan }));
    const keys = DESK.rows.map((r) => r.market + ":" + r.symbol);
    if (DESK.polls % 5 === 0 || keys.length !== DESK.order.length || keys.some((k) => !DESK.order.includes(k))) DESK.order = keys;   // sıra 5 sn'de bir yenilenir: satırlar sürekli kaymaz
    DESK.polls++;
    (d.alerts || []).forEach((a) => { DESK.after = Math.max(DESK.after, a.id); if (!DESK.seeded) return; const side = a.side === "BUY" ? "AL" : "SAT", al = { t: new Date(a.t * 1000).toLocaleTimeString("tr-TR"), side, symbol: a.s, conf: Math.round(a.c * 100) };
      DESK.alerts.unshift(al); DESK.alerts.length = Math.min(DESK.alerts.length, 30); toast(`${side === "AL" ? "▲ AL" : "▼ SAT"} sinyali: ${a.s} · güven %${al.conf}`, side === "AL" ? "ok" : "bad"); deskBeep(side);
      try { if (DESK.notif && window.Notification && Notification.permission === "granted") new Notification(`${side} · ${a.s}`, { body: `Güven %${al.conf} · ${price(a.px)}` }); } catch (e) { /* bildirim yok */ } });
    DESK.seeded = true;
    deskPaintMonitor(); deskPaintAlerts(); deskStatPaint();
    const cur = DESK.key && DESK.rows.find((r) => r.market + ":" + r.symbol === DESK.key);
    if (cur) { deskBan(cur); }
    else if (DESK.rows[0] && (!DESK.key || !$("#dk-ban").innerHTML)) deskSelect(DESK.rows[0].market + ":" + DESK.rows[0].symbol);
  } catch (e) { const b = $("#dk-mon"); if (b && !DESK.rows.length) b.innerHTML = `<div class="warn small">Veri alınamadı: ${esc(e.message)}</div>`; }
  finally { DESK.busy = false; }
}
async function deskLoadSide() {
  api("/news").then((d) => { const b = $("#dk-news"); if (b) b.innerHTML = d.news.slice(0, 9).map((n) => `<div class="dk-n"><span class="am">${n.age_hours < 1 ? Math.round(n.age_hours * 60) + "dk" : Math.round(n.age_hours) + "sa"}</span> <span class="${n.sentiment > 0.15 ? "up" : n.sentiment < -0.15 ? "down" : ""}">${n.sentiment > 0.15 ? "▲" : n.sentiment < -0.15 ? "▼" : "•"}</span> ${esc(n.title)} <span class="dim">· ${esc(n.domain)}${n.demo ? " · demo" : ""}</span></div>`).join("") || `<div class="dim small">Haber yok.</div>`; }).catch(() => 0);
  api("/desk/sectors").then((d) => { const b = $("#dk-map"); if (!b) return; const mx = Math.max(1, ...d.sectors.map((x) => Math.abs(x.avg_chg)));
    b.innerHTML = d.sectors.map((x) => { const a = Math.min(1, Math.abs(x.avg_chg) / mx), col = x.avg_chg >= 0 ? `rgba(0,200,90,${0.25 + a * 0.6})` : `rgba(230,40,60,${0.25 + a * 0.6})`;
      return `<a class="dk-t" href="#/market/${esc(x.market)}" style="background:${col};flex:${Math.max(1, x.n)} 1 ${60 + x.n * 3}px"><b>${esc(x.name)}</b><span class="big">${pct(x.avg_chg)}</span><span class="small">${x.up}↑ ${x.down}↓ · ${x.n} enstr.</span><span class="small">en iyi ${esc(x.best.symbol)} ${pct(x.best.chg)}</span></a>`; }).join("") + (d.scanning ? `<div class="dim small" style="flex-basis:100%">Tarama sürüyor (${d.scanned} enstrüman), harita doluyor…</div>` : ""); if (d.scanning) { clearTimeout(state.dkM); state.dkM = setTimeout(() => state.route === "#/desk" && deskLoadSide(), 6000); } }).catch(() => 0);
  api("/desk/funding").then((d) => { const b = $("#dk-fund"); if (!b) return; b.innerHTML = d.ok ? d.rows.slice(0, 8).map((x) => `<div class="dk-r"><b>${esc(x.symbol)}</b><span class="${x.funding_pct > 0 ? "up" : "down"}">${x.funding_pct > 0 ? "+" : ""}${x.funding_pct}%</span><span class="dim">yıllık ${x.ann_pct}%</span><span class="dim">baz ${x.basis_pct ?? "—"}%</span></div>`).join("") + `<div class="dim small">${esc(d.note)}</div>` : `<div class="dim small">${esc(d.error)}</div>`; }).catch(() => 0);
}
async function pageDesk() {
  setMain(`<div class="desk"><div id="dk-tape" class="dk-tape"></div>
  <div class="dk-head"><b class="am">CRAZZYGORİLLA TERMİNAL</b><span class="dim">MASA · ${new Date().toLocaleDateString("tr-TR")}</span><span class="dk-sp"></span>
    <select id="dk-mk" class="inp"><option value="">Tüm evren</option>${state.markets.map((m) => `<option value="${esc(m.id)}" ${m.id === DESK.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("")}</select>
    <select id="dk-ac" class="inp"><option value="">Hepsi</option><option value="BUY" ${DESK.act === "BUY" ? "selected" : ""}>Yalnız AL</option><option value="SELL" ${DESK.act === "SELL" ? "selected" : ""}>Yalnız SAT</option></select>
    <button class="btn" id="dk-snd">${DESK.sound ? "🔔 Ses açık" : "🔕 Ses kapalı"}</button><button class="btn" id="dk-ntf">Bildirim izni</button></div>
  <div class="dk-grid"><div class="dk-p dk-mon"><div class="dk-ph"><span class="tag">WCRS</span> İZLEME · ${esc(DESK.market ? (state.markets.find((m) => m.id === DESK.market) || {}).name || "" : "TÜM EVREN")}</div><div id="dk-stat" class="small" style="padding:4px 8px"></div><div class="dk-mh"><span>Sembol</span><span>Son</span><span>%</span><span>Sinyal</span></div><div id="dk-mon" class="dk-scroll">Yükleniyor…</div></div>
  <div class="dk-p dk-ctr"><div id="dk-ban" class="dk-ban"></div><div id="dk-chart" class="dk-chart"></div></div>
  <div class="dk-p dk-rt"><div class="dk-ph"><span class="tag">QR</span> İŞLEM AKIŞI</div><div id="dk-ts" class="dk-box"></div><div class="dk-ph"><span class="tag">ALM</span> SİNYAL ALARMLARI</div><div id="dk-al" class="dk-box"></div></div>
  <div class="dk-p dk-b1"><div class="dk-ph"><span class="tag">IMAP</span> PİYASA HARİTASI · günlük değişim</div><div id="dk-map" class="dk-map">Taranıyor…</div></div>
  <div class="dk-p dk-b2"><div class="dk-ph"><span class="tag">TOP</span> HABERLER</div><div id="dk-news" class="dk-box">Yükleniyor…</div></div>
  <div class="dk-p dk-b3"><div class="dk-ph"><span class="tag">FND</span> KRİPTO FONLAMA (vadeli)</div><div id="dk-fund" class="dk-box">Yükleniyor…</div></div></div>
  <div class="small dim" style="margin-top:8px">Bu ekran bilgi amaçlıdır; sinyaller kural/analiz tabanlıdır, yatırım tavsiyesi değildir. İşlemler yalnız sanal hesapta yapılır.</div></div>`);
  DESK.seeded = false; DESK.after = 0; DESK.polls = 0;
  $("#dk-mk").onchange = (e) => { DESK.market = e.target.value; DESK.key = null; DESK.order = []; DESK.polls = 0; pageDesk(); };
  $("#dk-ac").onchange = (e) => { DESK.act = e.target.value; DESK.order = []; DESK.polls = 0; pageDesk(); };
  $("#dk-mon").onclick = (e) => { const r = e.target.closest(".dk-m"); if (r) deskSelect(r.dataset.k); };
  $("#dk-snd").onclick = () => { DESK.sound = !DESK.sound; try { localStorage.setItem("gat.deskSound", DESK.sound ? "1" : "0"); } catch (e) { /* yok say */ } $("#dk-snd").textContent = DESK.sound ? "🔔 Ses açık" : "🔕 Ses kapalı"; deskBeep("AL"); };
  $("#dk-ntf").onclick = async () => { try { const p = await Notification.requestPermission(); DESK.notif = p === "granted"; toast(DESK.notif ? "Tarayıcı bildirimi açıldı" : "Bildirim izni verilmedi"); } catch (e) { toast("Bu tarayıcı bildirimi desteklemiyor"); } };
  deskPaintTS(); deskPaintAlerts(); await deskLoadMon(); deskLoadSide();
  clearInterval(state.dkT); let n = 0; state.dkT = setInterval(() => { if (state.route !== "#/desk") return clearInterval(state.dkT); deskLoadMon(); if (++n % 15 === 0) deskLoadSide(); }, 1000);
}
/* ---- Ajan Masası (canlı): 6 ajan + sanal hesapta kendi kendine işlem açıp kapatan akış ---- */
const AG_COL = { LONG: "#22c55e", SHORT: "#ef4444", FLAT: "#aeaa9e", PASS: "#807c6f" };
const AG_ORDER = ["spotter", "prior", "edge", "kelly", "closer", "taker"];
const AG_LET = { spotter: "S", prior: "P", edge: "E", kelly: "K", closer: "C", taker: "T" };
const AG_NAME = { SPOTTER: "spotter", PRIOR: "prior", EDGE: "edge", KELLY: "kelly", CLOSER: "closer", TAKER: "taker" };
const AG_IMG = new Image(); AG_IMG.src = "goril-dusun.jpg";   /* merkez: goril (yüz yerine) */
const AG = { acc: null, after: 0, queue: [], cur: null, curUntil: 0, voice: false, mood: "think", talkUntil: 0, speaker: "taker", mx: null, my: null, blinkAt: 0, blink: 0, r: null, seen: new Set(), nf: 0, tail: 0 };   /* nf: uçuştaki veri istekleri, tail: istek bitince kısa parlama */
try { AG.voice = localStorage.getItem("gat.agVoice") === "1"; } catch (e) { /* yok say */ }
const by = (r, id) => r.agents.find((a) => a.id === id);
const agT = (ts) => new Date(ts * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const agD = (ts) => new Date(ts * 1000).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const agUsd = (x) => (x >= 0 ? "+" : "−") + Math.abs(x).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " $";
function agSay(e) {  // olaydan konuşma satırı
  return `${e.text}`;
}
function agSpeak(text) {
  if (!AG.voice || !window.speechSynthesis) return;
  try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text); u.lang = "tr-TR"; u.rate = 1.05; speechSynthesis.speak(u); } catch (e) { /* ses yok */ }
}
/* --- canvas: insan yüzlü parlayan çekirdek, gökkuşağı yörüngeler, harfli ajan düğümleri --- */
function agDraw(t) {
  const cv = $("#ag-cv"); if (!cv || state.route !== "#/agents") return; const ctx = cv.getContext("2d"), dpr = Math.min(2, window.devicePixelRatio || 1);
  const W = cv.clientWidth, H = cv.clientHeight; if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const cx = W / 2, cy = H / 2, s = Math.min(W, H) / 520, now = Date.now(), talking = now < AG.talkUntil, sec = t / 1000;
  const mood = AG.mood, mc = { happy: "#22c55e", excited: "#38bdf8", sad: "#f97316", think: "#a78bfa", focus: "#ef4444" }[mood] || "#a78bfa";
  const g = ctx.createRadialGradient(cx, cy, 10 * s, cx, cy, 250 * s); g.addColorStop(0, mc + "55"); g.addColorStop(1, "transparent"); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  // gökkuşağı yörünge şeritleri
  for (let k = 0; k < 3; k++) {
    const rx = W * (0.47 - k * 0.07), ry = H * (0.45 - k * 0.07), rot = sec * (0.25 + k * 0.12) * (k % 2 ? -1 : 1) + k, N = 80;
    ctx.lineWidth = (4 - k) * s; ctx.lineCap = "round";
    for (let i = 0; i < N; i++) {
      const a0 = (i / N) * Math.PI * 2, a1 = ((i + 1.2) / N) * Math.PI * 2, f = (a) => { const x = rx * Math.cos(a), y = ry * Math.sin(a); return [cx + x * Math.cos(rot) - y * Math.sin(rot), cy + x * Math.sin(rot) + y * Math.cos(rot)]; };
      const p0 = f(a0), p1 = f(a1); ctx.strokeStyle = `hsla(${(i * 4.5 + sec * 40 + k * 60) % 360},90%,62%,${0.28 + 0.25 * Math.sin(a0 * 2 + sec * 2 + k)})`; ctx.beginPath(); ctx.moveTo(p0[0], p0[1]); ctx.lineTo(p1[0], p1[1]); ctx.stroke();
    }
  }
  // ajan düğümleri
  const vote = (id) => (AG.r ? (by(AG.r, id) || {}).vote : "PASS"), pos = {};
  const RX = W * 0.40, RY = H * 0.40, SPIN = 0.85;   /* yörünge yarıçapları ve dönüş hızı (rad/sn) */
  AG_ORDER.forEach((id, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / 6 + sec * SPIN, x = cx + RX * Math.cos(a), y = cy + RY * Math.sin(a); pos[id] = [x, y];
    const col = AG_COL[vote(id)] || AG_COL.PASS, sp = AG.speaker === id && talking, rad = (sp ? 34 + 3 * Math.sin(sec * 10) : 30) * s;
    // bağ = gerçek veri akışı. Nokta yalnız bir veri isteği uçuştayken (AG.nf>0) ve ajan gerçekten LONG/SHORT oy verdiyse akar.
    // Nokta sayısı ve hızı ajanın gerçek skoruna (0-1) göre; oy vermeyen ajanın bağı silik ve durağan kalır. Sahte döngü yok.
    const av = AG.r ? (by(AG.r, id) || {}) : {}, sc = Math.max(0, Math.min(1, av.score || 0)), live = av.vote === "LONG" || av.vote === "SHORT", fetching = AG.nf > 0;
    ctx.save(); ctx.lineCap = "round";
    ctx.globalAlpha = live ? 0.35 + 0.5 * sc : 0.22; ctx.strokeStyle = live ? col : "#aeaa9e"; ctx.lineWidth = (live ? 1.2 + 1.8 * sc : 1) * s;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(cx, cy); ctx.stroke();
    if (fetching && live) {
      const n = 1 + Math.round(sc * 3), speed = 0.4 + sc * 1.2;
      for (let j = 0; j < n; j++) { const q = (sec * speed + j / n) % 1; ctx.fillStyle = "#fff"; ctx.shadowColor = col; ctx.shadowBlur = 12 * s; ctx.beginPath(); ctx.arc(x + (cx - x) * q, y + (cy - y) * q, 3.4 * s, 0, 7); ctx.fill(); }
      ctx.shadowBlur = 0;
    }
    ctx.restore();
    if (sp) { ctx.strokeStyle = mc; ctx.globalAlpha = 0.7; ctx.lineWidth = 2 * s; ctx.setLineDash([5 * s, 6 * s]); ctx.lineDashOffset = -sec * 30; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(cx, cy); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1; const q = (sec * 1.4) % 1; ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(x + (cx - x) * q, y + (cy - y) * q, 4 * s, 0, 7); ctx.fill(); }
    ctx.shadowColor = col; ctx.shadowBlur = sp ? 28 * s : 10 * s; ctx.fillStyle = "#212016"; ctx.beginPath(); ctx.arc(x, y, rad, 0, 7); ctx.fill(); ctx.lineWidth = 3 * s; ctx.strokeStyle = col; ctx.stroke(); ctx.shadowBlur = 0;
    ctx.fillStyle = "#fff"; ctx.font = `800 ${22 * s}px system-ui`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(AG_LET[id], x, y + 1 * s);
    ctx.font = `700 ${12 * s}px system-ui`; ctx.fillStyle = "rgba(236,234,230,.85)"; ctx.fillText(id.toUpperCase(), x, y + (rad + 13 * s));
  });
  // goril çekirdek (yüz yerine): dairesel kırpılmış görsel, mod renginde halka, konuşurken hafif nabız
  const gr = Math.min(W, H) * 0.23, breathe = Math.sin(sec * 1.6) * 2 * s, pulse = talking ? 1 + 0.03 * Math.sin(sec * 12) : 1, R = gr * pulse, gy = cy + breathe;
  ctx.save(); ctx.shadowColor = mc; ctx.shadowBlur = 38 * s; ctx.strokeStyle = mc; ctx.lineWidth = 3 * s;
  ctx.beginPath(); ctx.arc(cx, gy, R, 0, 7); ctx.fillStyle = "#232316"; ctx.fill(); ctx.stroke(); ctx.shadowBlur = 0;
  ctx.beginPath(); ctx.arc(cx, gy, R - 2 * s, 0, 7); ctx.clip();
  if (AG_IMG.complete && AG_IMG.naturalWidth) ctx.drawImage(AG_IMG, cx - R, gy - R, R * 2, R * 2);
  ctx.restore();
  AG.raf = requestAnimationFrame(agDraw);
}
/* --- konuşma kuyruğu: olaylar sırayla balonda söylenir --- */
function agPump() {
  if (state.route !== "#/agents") return; const now = Date.now(), bub = $("#ag-bubble"); if (!bub) return;
  if (AG.cur && now < AG.curUntil) return;
  if (AG.queue.length > 4) AG.queue.splice(0, AG.queue.length - 3);
  const e = AG.queue.shift(); if (!e) { if (AG.cur && now > AG.curUntil + 4000) { AG.cur = null; AG.talkUntil = 0; } return; }
  AG.cur = e; AG.curUntil = now + Math.max(2800, Math.min(7000, e.text.length * 55)); AG.talkUntil = AG.curUntil - 300; AG.speaker = AG_NAME[e.agent] || "taker";
  AG.mood = e.kind === "open" ? "excited" : e.kind === "close" ? (e.pnl >= 0 ? "happy" : "sad") : e.kind === "signal" ? "excited" : e.kind === "error" ? "think" : AG.r && AG.r.go ? (AG.r.side === "LONG" ? "happy" : "focus") : "think";
  bub.innerHTML = `<b style="color:${AG_COL[e.side > 0 ? "LONG" : e.side < 0 ? "SHORT" : "PASS"]}">${esc(e.agent)}</b> ${esc(agSay(e))}`; agSpeak(`${e.agent}. ${e.text}`);
}
/* --- hesap paneli --- */
function agPaintAccount(a) {
  const st = a.stats, pl = a.realized + a.unrealized, el = $("#ag-acc"); if (!el) return;
  const cell = (k, v, c) => `<div class="agl-c"><div class="small muted">${k}</div><div class="mono ${c || ""}">${v}</div></div>`;
  const cv = a.curve, mn = Math.min(0, ...cv, 0), mx = Math.max(0, ...cv, 1), sp = cv.length > 1 ? `<svg viewBox="0 0 200 40" preserveAspectRatio="none" style="width:100%;height:40px"><path d="${cv.map((v, i) => (i ? "L" : "M") + (i * 200 / (cv.length - 1)).toFixed(1) + " " + (36 - (v - mn) / (mx - mn || 1) * 32).toFixed(1)).join("")}" fill="none" stroke="${cv[cv.length - 1] >= 0 ? "#22c55e" : "#ef4444"}" stroke-width="2"/></svg>` : "";
  el.innerHTML = `<div class="agl-h"><b>💼 AJAN HESABI (SANAL)</b><span class="${a.running ? "up" : "dim"}">● ${a.running ? "çalışıyor" : "durdu"}</span></div>
  <div style="font-size:26px;font-weight:800" class="mono ${cls(pl)}">${a.equity.toLocaleString("tr-TR", { maximumFractionDigits: 2 })} $</div><div class="small muted">Başlangıç ${a.start.toLocaleString("tr-TR")} $ · toplam ${agUsd(pl)}${a.simulated ? " · <b>SİMÜLASYON VERİSİ</b>" : ""}</div>${sp}
  <div class="agl-g">${cell("Kapanan işlem", st.n)}${cell("Kazanma oranı", st.win_rate == null ? "—" : Math.round(st.win_rate * 100) + "%")}${cell("Gerçekleşen", agUsd(a.realized), cls(a.realized))}${cell("Açık K/Z", agUsd(a.unrealized), cls(a.unrealized))}${cell("Ort. R", st.avg_r == null ? "—" : num(st.avg_r, 2))}${cell("Kâr faktörü", st.profit_factor == null ? "—" : st.profit_factor)}${cell("Maks. düşüş", agUsd(-st.max_dd), "down")}${cell("Açık pozisyon", a.open.length)}</div>
  <div class="small ${st.reliable ? "dim" : "warn"}" style="margin-top:6px">${st.reliable ? "100+ işlem var, istatistik anlamlı olmaya başlıyor." : `⚠ ${st.n}/100 işlem: bu sonuçlar henüz kanıt değildir.`} ${esc(a.note)}</div>
  <div class="small dim">🔎 Taranıyor: <b>${esc(a.scan.current || "—")}</b> (${a.scan.i + 1}/${a.scan.n || "?"}) · tur ${a.scan.cycles} · hata ${a.scan.errors}</div>`;
  const op = $("#ag-open"); if (op) op.innerHTML = a.open.length ? a.open.map((p) => `<div class="ag-tr" data-k="${esc(p.key)}" data-s="${p.side}" data-e="${p.entry}" data-q="${p.qty}"><div class="ag-badge ${p.side > 0 ? "up" : "down"}">${p.side > 0 ? "AL" : "SAT"}</div><div class="ag-trm"><b>${esc(p.symbol)}</b> <span class="small dim">${esc(p.market)}</span><div class="small dim">Giriş ${price(p.entry)} · stop ${price(p.stop)} · hedef ${price(p.target)}</div></div><div class="ag-trp"><div class="mono ag-pl ${cls(p.pnl)}">${agUsd(p.pnl)}</div><div class="small dim">${agT(p.opened)}${p.live ? "" : " · fiyat bekleniyor"}</div></div></div>`).join("") : `<div class="dim small" style="padding:10px">Açık pozisyon yok. Ajanlar 5/5 uyuşma bekliyor; avantaj kanıtlanmadan boyut verilmez, bu yüzden uzun süre işlem açılmayabilir. Bu, sistemin çalıştığını bozmaz.</div>`;
  const cl = $("#ag-closed"); if (cl) cl.innerHTML = a.closed.length ? a.closed.map((t) => `<div class="ag-tr"><div class="ag-badge ${t.pnl >= 0 ? "up" : "down"}">${t.pnl >= 0 ? "✔" : "✖"}</div><div class="ag-trm"><b>${esc(t.symbol)}</b> <span class="small ${t.side > 0 ? "up" : "down"}">${t.side > 0 ? "AL" : "SAT"}</span><div class="small dim">${price(t.entry)} → ${price(t.exit)} · ${esc(t.reason)}</div></div><div class="ag-trp"><div class="mono ${cls(t.pnl)}">${agUsd(t.pnl)}</div><div class="small dim">${num(t.r, 2)} R · ${agD(t.closed)}</div></div></div>`).join("") : `<div class="dim small" style="padding:10px">Henüz kapanan işlem yok.</div>`;
}
function agPaintEvents(list) {
  const ev = $("#ag-ev"); if (!ev) return; const ico = { open: "🟢", close: "🏁", signal: "⚡", scan: "🔎", skip: "⏸", error: "⚠", info: "ℹ" };
  const html = list.map((e) => `<div class="ag-e ${e.kind}"><span class="am">${agT(e.t)}</span> ${ico[e.kind] || "•"} <b>${esc(e.agent)}</b> ${esc(e.text)}</div>`).join(""); ev.insertAdjacentHTML("afterbegin", html.split("</div>").reverse().filter(Boolean).map((x) => x + "</div>").join(""));
  while (ev.children.length > 120) ev.lastChild.remove();
}
async function agPollAccount() {
  if (state.route !== "#/agents") return; try {
    AG.nf++; const a = await api(`/agents/account?after=${AG.after}`); AG.acc = a; agPaintAccount(a);
    const ne = a.events.filter((e) => e.id > AG.after); if (ne.length) { agPaintEvents(ne); AG.after = ne[ne.length - 1].id; ne.filter((e) => e.kind !== "skip").forEach((e) => { if ((e.kind === "scan" || e.kind === "error") && AG.queue.length > 1) return; AG.queue.push(e); }); const imp = ne.filter((e) => e.kind === "open" || e.kind === "close"); imp.forEach((e) => toast(`🤖 ${e.text}`, e.kind === "close" && e.pnl < 0 ? "bad" : "ok")); }
  } catch (e) { const el = $("#ag-acc"); if (el && !AG.acc) el.innerHTML = `<div class="warn small">Ajan hesabı alınamadı: ${esc(e.message)}</div>`; } finally { AG.nf = Math.max(0, AG.nf - 1); AG.tail = Date.now() + 500; }
}
function agDeskTick(prices) {
  if (state.route !== "#/agents" || !prices) return; document.querySelectorAll("#ag-open .ag-tr[data-k]").forEach((row) => { const v = prices[row.dataset.k]; if (!v) return; const pnl = +row.dataset.s * (v[0] - +row.dataset.e) * +row.dataset.q, c = row.querySelector(".ag-pl"); if (c) { c.textContent = agUsd(pnl); c.className = `mono ag-pl ${cls(pnl)}`; } });
}
function agentChart(r) {
  const s = r.series, n = s.c.length, W = 800, H = 230, bw = Math.max(2, W / n * 0.6), X = (i) => (i + 0.5) * W / n, Y = chScale([...s.h, ...s.l], H, 8);
  let g = ""; for (let i = 0; i < n; i++) { const up = s.c[i] >= s.o[i], c = up ? CH_COL.up : CH_COL.dn; g += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(s.h[i])}" y2="${Y(s.l[i])}" stroke="${c}"/><rect x="${X(i) - bw / 2}" y="${Math.min(Y(s.o[i]), Y(s.c[i]))}" width="${bw}" height="${Math.max(1, Math.abs(Y(s.o[i]) - Y(s.c[i])))}" fill="${c}"/>`; }
  const cl = by(r, "closer").metrics, hl = (v, col, t) => v == null ? "" : `<line x1="0" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="${col}" stroke-dasharray="5 4"/><text x="4" y="${Y(v) - 3}" fill="${col}" font-size="11">${t} ${price(v)}</text>`;
  const AH = 90, AY = (v) => AH - 4 - (v / 100) * (AH - 8), ln = (arr, col) => `<path d="${arr.map((v, i) => v == null ? "" : (i && arr[i - 1] != null ? "L" : "M") + X(i).toFixed(1) + " " + AY(v).toFixed(1)).join("")}" fill="none" stroke="${col}" stroke-width="1.8"/>`;
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="width:100%;height:${H}px;background:rgba(255,255,255,.02);border-radius:8px">${r.go ? hl(cl.target, "#22c55e", "HEDEF") + hl(cl.stop, "#ef4444", "STOP") : ""}${g}</svg>
  <svg viewBox="0 0 ${W} ${AH}" preserveAspectRatio="none" style="width:100%;height:${AH}px;margin-top:4px;background:rgba(255,255,255,.02);border-radius:8px"><line x1="0" x2="${W}" y1="${AY(50)}" y2="${AY(50)}" stroke="currentColor" opacity=".2" stroke-dasharray="4 4"/>${ln(s.aroon_up, "#22c55e")}${ln(s.aroon_down, "#ef4444")}<text x="4" y="12" font-size="10" fill="#22c55e">Aroon Up</text><text x="64" y="12" font-size="10" fill="#ef4444">Aroon Down</text></svg>`;
}
async function agLoadDetail() {
  const st = state.agSel, host = $("#ag-detail"); if (!host || state.route !== "#/agents") return; try {
    AG.nf++; const r = await api(`/agents/desk?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}`); if (!host.isConnected) return; AG.r = r;
    const tk = by(r, "taker"), col = r.go ? AG_COL[r.side] : AG_COL.PASS;
    host.innerHTML = `<div class="ag-verdict" style="border-left:6px solid ${col}"><div class="small muted">${esc(st.symbol)} · ${price(r.price)}${r.live ? " · canlı fiyat" : ""} · ${esc(r.state)}</div><div style="font-size:20px;font-weight:800;color:${col}">${esc(tk.headline)}</div><div class="small dim">${esc(tk.detail)}</div></div>
      ${(r.warnings || []).map((x) => `<div class="small warn">⚠ ${esc(x)}</div>`).join("")}
      ${r.playbook && typeof pbHtml === "function" ? `<div class="sec">Seçenekler ve adımlar (sinyale göre)</div>${pbHtml(r.playbook)}` : ""}
      <div class="ag-cards">${r.agents.filter((a) => a.id !== "taker").map((a) => { const c = AG_COL[a.vote] || AG_COL.PASS; return `<div class="ag-card" style="border-left:4px solid ${c}"><div style="display:flex;justify-content:space-between"><b>${a.name}</b><span style="color:${c};font-weight:700">${a.vote === "LONG" ? "AL" : a.vote === "SHORT" ? "SAT" : a.vote === "FLAT" ? "NÖTR" : "GEÇ"}</span></div><div class="small dim">${esc(a.role)}</div><div class="pbar"><i style="width:${Math.round(a.score * 100)}%;background:${c}"></i></div><div class="small">💬 ${esc(a.say || a.headline)}</div><div class="small dim">${esc(a.detail)}</div></div>`; }).join("")}</div>
      <div class="sec">Fiyat ve Aroon (son ${r.series.c.length} mum · ${esc(r.source)}${r.simulated ? " · SİMÜLASYON" : ""})</div>${agentChart(r)}
      <div class="sec">İz kaydı</div><pre class="ag-trace">${r.trace.map(esc).join("\n")}</pre><div class="small dim">${esc(r.note)}</div>`;
  } catch (e) { host.innerHTML = `<div class="warn small">Seçili enstrüman analizi alınamadı: ${esc(e.message)}</div>`; } finally { AG.nf = Math.max(0, AG.nf - 1); AG.tail = Date.now() + 500; }
}
async function pageAgents() {
  const st = (state.agSel = state.agSel || { market: "crypto", symbol: "BTC/USDT", tf: "" }); AG.after = 0; AG.queue = []; AG.cur = null; AG.acc = null; cancelAnimationFrame(AG.raf);
  setMain(`<div class="page-h"><h1>Ajan Masası — canlı</h1><div class="small muted">6 ajan izleme listesini sürekli tarar; <b>5/5 uyuşma</b> olursa <b>sanal hesapta</b> işlem açar, stop/hedef/zaman stopuyla kapatır. Gerçek para ve gerçek emir yoktur. Sonuçlar yüzlerce işlemden önce kanıt değildir; yatırım tavsiyesi değildir.</div></div>
  <div class="ag-top"><div class="card ag-stage"><div class="ag-bubble" id="ag-bubble">Ajanlar uyanıyor…</div><canvas id="ag-cv" class="ag-cv"></canvas><div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-top:6px"><button class="btn" id="ag-v"></button><button class="btn" id="ag-rs">Hesabı sıfırla</button></div></div>
  <div class="card"><div id="ag-acc" class="ag-live">Hesap yükleniyor…</div></div></div>
  <div class="ag-top"><div class="card"><div class="sec" style="margin-top:0">Açık pozisyonlar (canlı K/Z)</div><div id="ag-open"></div><div class="sec">Kapanan işlemler</div><div id="ag-closed" class="ag-scroll"></div></div>
  <div class="card"><div class="sec" style="margin-top:0">Canlı ajan akışı</div><div id="ag-ev" class="ag-ev"></div></div></div>
  <div class="card"><div class="sec" style="margin-top:0">Ajan analizi — seçili enstrüman</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px"><select id="ag-m" class="inp"></select><select id="ag-s" class="inp" style="min-width:180px"></select><select id="ag-t" class="inp">${["15m", "1h", "4h", "1d"].map((t) => `<option>${t}</option>`).join("")}</select></div><div id="ag-detail">Yükleniyor…</div></div>`);
  const cv = $("#ag-cv"); cv.addEventListener("pointermove", (e) => { const b = cv.getBoundingClientRect(); AG.mx = e.clientX - b.left; AG.my = e.clientY - b.top; }); cv.addEventListener("pointerleave", () => { AG.mx = null; });
  const vb = $("#ag-v"), pv = () => { vb.textContent = AG.voice ? "🔊 Sesli anlatım açık" : "🔇 Sesli anlatım kapalı"; }; pv();
  vb.onclick = () => { if (!window.speechSynthesis) return toast("Bu tarayıcı sesli anlatımı desteklemiyor"); AG.voice = !AG.voice; try { localStorage.setItem("gat.agVoice", AG.voice ? "1" : "0"); } catch (e) { /* yok say */ } pv(); if (!AG.voice) speechSynthesis.cancel(); else agSpeak("Ajanlar hazır."); };
  $("#ag-rs").onclick = async () => { if (!confirm("Sanal ajan hesabı 10.000 $'a sıfırlansın mı?")) return; await api("/agents/account/reset", { method: "POST", body: {} }).catch((e) => toast(e.message, "bad")); AG.after = 0; $("#ag-ev").innerHTML = ""; agPollAccount(); };
  const ml = state.markets; $("#ag-m").innerHTML = ml.map((m) => `<option value="${esc(m.id)}" ${m.id === st.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("");
  const fillS = async () => { const ins = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === st.market)?.instruments || []).catch(() => []); if (!ins.some((i) => i.symbol === st.symbol) && ins[0]) st.symbol = ins[0].symbol; $("#ag-s").innerHTML = ins.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)} — ${esc(i.name)}</option>`).join(""); };
  await fillS(); const mk = ml.find((m) => m.id === st.market) || {}; if (!st.tf) st.tf = mk.default_tf || "1h"; $("#ag-t").value = st.tf;
  $("#ag-m").onchange = async (e) => { st.market = e.target.value; st.symbol = ""; st.tf = ""; await fillS(); st.tf = (ml.find((m) => m.id === st.market) || {}).default_tf || "1h"; $("#ag-t").value = st.tf; agLoadDetail(); };
  $("#ag-s").onchange = (e) => { st.symbol = e.target.value; agLoadDetail(); }; $("#ag-t").onchange = (e) => { st.tf = e.target.value; agLoadDetail(); };
  AG.raf = requestAnimationFrame(agDraw); await agPollAccount(); agLoadDetail();
  clearInterval(state.agA); state.agA = setInterval(() => { if (state.route !== "#/agents") return clearInterval(state.agA); agPollAccount(); agPump(); }, 1000);
  clearInterval(state.agD); state.agD = setInterval(() => { if (state.route !== "#/agents") return clearInterval(state.agD); agLoadDetail(); }, 8000);
}

/* ---- İçerik Stüdyosu: YouTube Shorts / TikTok senaryoları + dikey kayıt modu ---- */
const STU = { plan: null, kind: "day", ep: 0, timer: 0 };
const stuCopy = async (t) => { try { await navigator.clipboard.writeText(t); toast("Kopyalandı"); } catch (e) { toast("Kopyalanamadı, metni elle seçin", "bad"); } };
function stuRecord() {
  const p = STU.plan; if (!p) return; document.getElementById("stu-ov")?.remove();
  const ov = document.createElement("div"); ov.id = "stu-ov"; ov.className = "stu-ov";
  ov.innerHTML = `<div class="stu-top"><span id="stu-tag">${esc(p.title)}</span><button id="stu-x" class="btn">✕</button></div><div id="stu-big" class="stu-big">Hazır</div><div id="stu-sub" class="stu-sub">Ekran kaydını başlatın, sonra "Başla"ya basın.</div><div class="stu-bar"><i id="stu-p"></i></div><button id="stu-go" class="btn stu-go">Başla</button><div class="stu-foot">${esc(p.disclosure)}</div>`;
  document.body.appendChild(ov); let stop = false; const close = () => { stop = true; clearTimeout(STU.timer); try { speechSynthesis.cancel(); } catch (e) { /* yok */ } ov.remove(); }; $("#stu-x").onclick = close;
  $("#stu-go").onclick = () => { $("#stu-go").style.display = "none"; let i = 0, total = (window.STU_DUR ? window.STU_DUR.reduce((x, y) => x + y, 0) : p.total_sec), done = 0;
    const next = () => { if (stop) return; const s = p.scenes[i]; if (!s) { $("#stu-big").textContent = "Bitti"; $("#stu-sub").textContent = "Ekran kaydını durdurabilirsiniz."; $("#stu-p").style.width = "100%"; return; }
      $("#stu-big").textContent = s.text; $("#stu-sub").textContent = s.say; $("#stu-p").style.width = Math.round(done / total * 100) + "%";
      if (!window.STU_MUTE) { try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(s.say); u.lang = "tr-TR"; u.rate = 1.0; speechSynthesis.speak(u); } catch (e) { /* ses yok */ } }
      const dur = (window.STU_DUR && window.STU_DUR[i]) || s.sec; done += dur; i++; STU.timer = setTimeout(next, dur * 1000 + 600); }; next(); };
}
async function stuLoad() {
  const host = $("#stu-body"); if (!host) return; host.innerHTML = "Yükleniyor…";
  try {
    const p = (STU.plan = await api(`/content/plan?kind=${STU.kind}&ep=${STU.ep}`)); if (!host.isConnected) return;
    const cap = (k, n) => { const c = p.captions[k]; return `<div class="ag-card"><div style="display:flex;justify-content:space-between"><b>${n}</b><button class="btn" data-cp="${k}">Kopyala</button></div><div class="small"><b>${esc(c.title)}</b></div><pre class="ag-trace" style="white-space:pre-wrap">${esc(c.description)}</pre></div>`; };
    host.innerHTML = `<div class="ag-verdict" style="border-left:6px solid ${p.compliance.ok ? "#22c55e" : "#ef4444"}"><b>${esc(p.title)}</b> · yaklaşık ${p.total_sec} sn<div class="small ${p.compliance.ok ? "dim" : "warn"}">${p.compliance.ok ? "✔ Uyum ajanı: garanti/kesin kazanç ifadesi yok." : "⚠ Yasaklı ifade: " + esc(p.compliance.flagged.join(", "))} ${esc(p.compliance.note)}</div></div>
    ${p.day && p.day.n != null ? `<div class="small muted" style="margin:6px 0">Gerçek kayıtlar (24 sa): ${p.day.n} kapanan işlem · ${p.day.wins} kazanan · ${agUsd(p.day.pnl)} · ${p.day.sim ? "SİMÜLASYON VERİSİ" : "canlı veri"}</div>` : ""}
    <div class="sec">Sahneler</div>${p.scenes.map((s, i) => `<div class="ag-card"><div style="display:flex;justify-content:space-between"><b>Sahne ${i + 1} · ${s.sec} sn</b><span class="small dim">📱 ${esc(s.screen)}</span></div><div style="font-weight:800;margin:4px 0">${esc(s.text)}</div><div class="small">🎙 ${esc(s.say)}</div></div>`).join("")}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0"><button class="btn" id="stu-rec">Kayıt modunu aç (dikey)</button><button class="btn" id="stu-all">Tüm konuşma metnini kopyala</button></div>
    <div class="sec">Başlık, açıklama, etiket</div>${cap("youtube", "YouTube Shorts")}${cap("tiktok", "TikTok")}
    <div class="small dim">Ajanlar: HOOK, SCRIPT, CAPTION, COMPLIANCE. Videoyu iPhone ekran kaydıyla kaydedin; yükleme sırasında finans içeriği ve "sanal hesap" uyarısını platformun seçeneklerinde de belirtin. Sonuçların kanıt olmadığını videoda saklamayın.</div>`;
    $("#stu-rec").onclick = stuRecord; $("#stu-all").onclick = () => stuCopy(p.scenes.map((s) => s.say).join("\n"));
    host.querySelectorAll("[data-cp]").forEach((b) => (b.onclick = () => { const c = p.captions[b.dataset.cp]; stuCopy(`${c.title}\n\n${c.description}`); }));
  } catch (e) { host.innerHTML = `<div class="warn small">Senaryo alınamadı: ${esc(e.message)}</div>`; }
}
/* ---- Yayın Ekibi: ekran kaydı olmadan, ajan verisinden kısa video üreten ajanlar ---- */
const CREW = { t: 0, st: null };
const crewIco = { "KURUCU BAŞ": "👑", AVCI: "🎯", SENARİST: "✍️", "HOOK USTASI": "🪝", SES: "🎙", KURGU: "🎬", KAPAK: "🖼", SEO: "🔎", UYUM: "🛡", TAKVİM: "🗓", YORUM: "💬" };
async function crewLoad() {
  const host = $("#crew-host"); if (!host || state.route !== "#/studio") return; clearTimeout(CREW.t);
  if ([...host.querySelectorAll("video")].some((v) => !v.paused && !v.ended)) { CREW.t = setTimeout(crewLoad, 4000); return; }
  try {
    const c = (CREW.st = await api("/studio/crew")); if (!host.isConnected) return; const tl = c.tools, rendering = c.busy || c.videos.some((v) => v.status === "rendering");
    const tool = (ok, n) => `<span class="${ok ? "up" : "warn"}">${ok ? "✔" : "✖"} ${n}</span>`;
    host.innerHTML = `<div class="ag-verdict" style="border-left:6px solid #eab308"><b>👑 KURUCU BAŞ · Günün teması: «${esc(c.theme)}»</b><div class="small dim">${esc(c.note)}</div><div class="small" style="margin-top:4px">${tool(tl.pillow, "Pillow")} · ${tool(tl.ffmpeg, "ffmpeg")} · ${tool(tl.tts, "seslendirme (edge-tts)")} · otomatik üretim: <b>${c.auto ? "açık" : "kapalı"}</b> (günde en çok ${c.max_per_day})</div>${!tl.tts ? `<div class="small warn">Sunucuda edge-tts kurulu değil, bu yüzden videolar sessiz çıkıyor. requirements.txt güncellendi: yeniden dağıtın/kurun. O zamana kadar videonun altındaki «🔊 Sesli izle» düğmesi telefonun Türkçe sesiyle anlatır.</div>` : ""}${!tl.pillow || !tl.ffmpeg ? `<div class="small warn">Video için komut satırında şunu bir kez çalıştırın ve uygulamayı yeniden başlatın: pip install Pillow imageio-ffmpeg edge-tts (BASLAT-WINDOWS.bat bunu otomatik yapar).</div>` : ""}</div>
    ${crewLive(c)}
    <details style="margin:8px 0"><summary class="small"><b>👥 Yayın kadrosu: ${c.team.total} kişi</b> (Kurucu Baş: ${esc(c.team.founder.name)})</summary>${c.team.depts.map((d) => `<div class="small" style="margin:6px 0"><b>${esc(d.dept)} (${d.n})</b> <span class="dim">${esc(d.role)}</span><div class="dim">${d.people.map(esc).join(", ")}</div></div>`).join("")}</details>
    <div class="small dim" style="margin-top:6px">Örnek video (ipuçlu): <select id="sm-h" class="inp"><option value="short">Kısa vade</option><option value="long">Uzun vade</option><option value="day">Günlük özet</option><option value="plan">Plan (grafik anlatımı)</option></select></div><div class="chips" style="margin:4px 0 8px">${Object.entries(c.samples).map(([k, sym]) => `<button class="btn" data-sm="${k}" ${rendering ? "disabled" : ""}>${esc(k)} · ${esc(sym)}</button>`).join("")}</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0"><button class="btn" id="cw-best" ${rendering ? "disabled" : ""}>${rendering ? "⏳ Üretiliyor…" : "🎬 En iyi andan video üret"}</button><button class="btn" id="cw-cmp" ${rendering ? "disabled" : ""}>Günün videolarını birleştir</button><button class="btn" id="cw-trend" ${rendering ? "disabled" : ""}>Trend başına birleştir</button><button class="btn" id="cw-all" ${rendering ? "disabled" : ""}>Tüm trendler tek video</button><button class="btn" id="cw-auto">${c.auto ? "⏸ Otomatik üretimi kapat" : "▶ Otomatik üretimi aç"}</button></div>
    <div class="sec">🎞 Hazır videolar (en yeni üstte)</div>${c.videos.length ? c.videos.map((v) => crewVideo(v)).join("") : `<div class="dim small" style="padding:8px">Henüz video yok. Otomatik üretim açıksa ilk video birkaç dakika içinde burada belirir.</div>`}
    <div class="sec">Yakalanan anlar (ajan hesabından)</div>${c.moments.length ? c.moments.map((m) => `<div class="ag-tr"><div class="ag-badge ${m.side > 0 ? "up" : m.side < 0 ? "down" : ""}">${m.kind === "open" ? "AÇ" : m.kind === "close" ? "KAP" : "4/5"}</div><div class="ag-trm"><b>${esc(m.sym)}</b> <span class="small dim">${esc(m.kind)} · değer ${m.score.toFixed(2)} · ${agD(m.t)}</span></div><div class="ag-trp">${m.status === "video" ? `<span class="small up">video var</span>` : `<button class="btn" data-mk="${esc(m.id)}" ${rendering ? "disabled" : ""}>Video yap</button>`}</div></div>`).join("") : `<div class="dim small" style="padding:8px">Henüz an yok. Ekip bu sırada piyasaları sırayla gezip video üretir.</div>`}`;
    $("#cw-best").onclick = () => crewMake({ best: true }); $("#cw-cmp").onclick = () => crewMake({ compile: true }); $("#cw-all").onclick = () => crewMake({ compile_trend: "all" });
    $("#cw-trend").onclick = async () => { const mk = [...new Set(c.videos.filter((v) => v.status === "done" && v.kind !== "compile" && v.kind !== "sample" && v.market).map((v) => v.market))]; if (!mk.length) return toast("Önce en az 2 klip üretilmeli", "bad"); for (const m of mk) await crewMake({ compile_trend: m }).catch(() => {}); };
    $("#cw-auto").onclick = async () => { await api("/studio/auto", { method: "POST", body: { on: !c.auto } }); crewLoad(); };
    host.querySelectorAll("[data-mk]").forEach((b) => (b.onclick = () => crewMake({ moment_id: b.dataset.mk })));
    host.querySelectorAll("[data-cpv]").forEach((b) => (b.onclick = () => { const v = c.videos.find((x) => x.id === b.dataset.cpv); if (v) stuCopy(`${v.package.title}\n\n${v.package.description}`); }));
    host.querySelectorAll("[data-cpc]").forEach((b) => (b.onclick = () => { const v = c.videos.find((x) => x.id === b.dataset.cpc); if (v) stuCopy(v.package.pinned_comment || ""); }));
    CREW.t = setTimeout(crewLoad, rendering ? 3000 : 10000);
  } catch (e) { host.innerHTML = `<div class="warn small">Yayın ekibi alınamadı: ${esc(e.message)}</div>`; }
}
function crewLive(c) {
  const nw = c.now || {}, st = c.agents || {}, ev = c.events || [];
  const col = { "çalışıyor": "#eab308", bitti: "#22c55e", planlıyor: "#38bdf8", hata: "#ef4444", bekliyor: "#605c50" };
  const ago = (t) => { const s = Math.max(0, Math.round(Date.now() / 1000 - t)); return s < 60 ? s + " sn" : Math.round(s / 60) + " dk"; };
  const head = nw.vid
    ? `<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b>🔴 ŞU AN ÜRETİLİYOR: ${esc(nw.sym || "")}</b><span class="small">${crewIco[nw.agent] || ""} ${esc(nw.agent)}: ${esc(nw.text)}</span></div><div style="height:10px;background:#313025;border-radius:6px;margin-top:8px;overflow:hidden"><div style="height:100%;width:${Math.max(3, Math.min(100, Math.round(nw.pct || 0)))}%;background:linear-gradient(90deg,#38bdf8,#22c55e);transition:width .6s"></div></div><div class="small dim" style="margin-top:2px">%${Math.round(nw.pct || 0)}</div>`
    : `<div><b>💤 Şu an boşta</b> <span class="small dim">${c.auto ? (c.next_auto_sec != null ? `· sıradaki otomatik video ~${Math.ceil(c.next_auto_sec / 60)} dk içinde (aralık ${c.gap_min} dk, günde en çok ${c.max_per_day})` : "") : "· otomatik üretim kapalı"}</span></div>`;
  const grid = c.roster.map((r) => { const a = st[r.name] || { state: "bekliyor", text: "" }; const on = a.state === "çalışıyor";
    return `<div title="${esc(r.role)}" style="flex:1 1 170px;min-width:160px;border:1px solid ${col[a.state] || "#605c50"};border-radius:10px;padding:6px 8px;background:#212016${on ? ";box-shadow:0 0 10px " + col["çalışıyor"] + "66" : ""}"><div class="small"><b>${crewIco[r.name] || "•"} ${esc(r.name)}</b> <span style="color:${col[a.state] || "#605c50"}">${on ? "● çalışıyor" : esc(a.state)}</span></div><div class="small dim" style="min-height:2.4em">${esc(a.text || r.role)}</div></div>`; }).join("");
  const feed = ev.length ? ev.slice(0, 25).map((e) => `<div class="small" style="padding:3px 0;border-bottom:1px solid #313025"><span class="dim">${ago(e.t)} önce</span> · <b>${crewIco[e.agent] || ""} ${esc(e.agent)}</b> ${e.kind === "done" ? "✅" : e.kind === "error" ? "⛔" : ""} ${esc(e.text)}</div>`).join("") : `<div class="dim small">Henüz kayıt yok. Ekip ilk videoyu başlatınca burada adım adım görünecek.</div>`;
  return `<div class="ag-verdict" style="border-left:6px solid ${nw.vid ? "#ef4444" : "#807c6f"};margin:10px 0">${head}</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0">${grid}</div><details open><summary class="small"><b>📜 Canlı akış: ajanlar ne yapıyor</b></summary><div style="max-height:260px;overflow:auto;margin-top:4px">${feed}</div></details>`;
}
function crewVideo(v) {
  if (v.status === "rendering") return `<div class="ag-card">⏳ ${esc(v.sym)} videosu üretiliyor…</div>`;
  if (v.status === "error") return `<div class="ag-card" style="border-left:4px solid #ef4444"><b>${esc(v.sym)}</b> <span class="warn small">üretilemedi: ${esc(v.error || "")}</span></div>`;
  const pk = v.package || {};
  return `<div class="ag-card"><div style="display:flex;gap:12px;flex-wrap:wrap"><video src="${esc(v.file)}" ${v.thumb ? `poster="${esc(v.thumb)}"` : ""} controls playsinline preload="none" style="width:150px;max-width:40%;border-radius:10px;background:#000"></video>
  <div style="flex:1;min-width:200px"><b>${esc(pk.title || v.sym)}</b><div class="small dim">${v.sec} sn · ${agD(v.t)}${v.audio ? " · sesli" : " · sessiz"}${v.theme ? " · " + esc(v.theme) : ""}</div>
  <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0"><a class="btn" href="${esc(v.file)}" download>⬇ İndir</a>${!v.audio && v.script ? `<button class="btn" data-sp="${esc(v.id)}">Sesli izle</button>` : ""}<button class="btn" data-cpv="${esc(v.id)}">Başlık+açıklama</button>${pk.pinned_comment ? `<button class="btn" data-cpc="${esc(v.id)}">Sabit yorum</button>` : ""}</div>
  <div class="small dim">${esc((pk.chapters || []).join(" · "))}</div><div class="small ${pk.compliance && pk.compliance.ok ? "dim" : "warn"}">🛡 UYUM: ${pk.compliance && pk.compliance.ok ? "temiz" : "engel"} · ${esc(pk.schedule || "")}</div></div></div>
  ${v.shots ? `<details style="margin-top:6px"><summary class="small">🎞 Videoda hangi görüntüler var (${v.shots.length} bölüm)</summary>${v.shots.map((x) => `<div class="small" style="padding:2px 0"><b>${Math.floor(x.t)}. sn</b> · ${esc(x.title)}<div class="dim">${esc(x.what)}</div></div>`).join("")}</details>` : ""}
  ${v.meeting ? `<details style="margin-top:6px"><summary class="small">Ekibin toplantısı</summary>${v.meeting.map((x) => `<div class="small"><b>${crewIco[x.who] || ""} ${esc(x.who)}:</b> ${esc(x.text)}</div>`).join("")}</details>` : ""}</div>`;
}
function crewSpeak(btn) {
  const v = CREW.st.videos.find((x) => x.id === btn.dataset.sp), vd = btn.closest(".ag-card").querySelector("video");
  if (!v || !vd || !window.speechSynthesis) return toast("Bu cihaz sesli okumayı desteklemiyor", "bad");
  const tr = speechSynthesis.getVoices().find((x) => /^tr/i.test(x.lang)); let i = 0; speechSynthesis.cancel(); vd.muted = true; vd.currentTime = 0;
  vd.ontimeupdate = () => { while (i < v.script.length && vd.currentTime >= v.script[i].t) { const u = new SpeechSynthesisUtterance(v.script[i].text); u.lang = "tr-TR"; if (tr) u.voice = tr; u.rate = 1.05; speechSynthesis.cancel(); speechSynthesis.speak(u); i++; } };
  vd.onpause = vd.onended = () => speechSynthesis.cancel(); vd.play();
}
async function crewMake(body) { try { await api("/studio/make", { method: "POST", body }); toast("Ekip çalışıyor, video birazdan hazır"); } catch (e) { toast(e.message, "bad"); } crewLoad(); }
async function pageStudio() {
  setMain(`<div class="page-h"><h1>İçerik Stüdyosu</h1><div class="small muted">Ajanların sanal hesaptaki gününden YouTube Shorts ve TikTok için senaryo, başlık ve etiket üretir; telefonda ekran kaydı için dikey bir kayıt modu sunar. Rakamlar yalnız gerçek kayıtlardan gelir; kazanç uydurulmaz.</div></div>
  <div class="card"><div class="sec" style="margin-top:0">🎬 Yayın Ekibi — otomatik video (ekran kaydı yok)</div><div id="crew-host">Yükleniyor…</div></div>
  <div class="card"><div class="sec" style="margin-top:0">📝 Senaryo ve kayıt modu</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px"><select id="stu-k" class="inp"><option value="day">Günün özeti (bugünkü işlemler)</option><option value="series">Nasıl çalışır? serisi</option></select><select id="stu-e" class="inp" style="display:none"></select></div><div id="stu-body"></div></div>`);
  const k = $("#stu-k"), e = $("#stu-e"); k.value = STU.kind;
  const eps = ["Ajanlar nasıl karar veriyor?", "SPOTTER: Aroon ile yön", "PRIOR ve EDGE: Geçmiş ne diyor?", "KELLY: Ne kadar risk?", "CLOSER ve TAKER: Çıkış ve karar", "Neden sanal hesap?"];
  e.innerHTML = eps.map((t, i) => `<option value="${i}">${i + 1}. ${esc(t)}</option>`).join(""); e.value = STU.ep; e.style.display = STU.kind === "series" ? "" : "none";
  k.onchange = () => { STU.kind = k.value; e.style.display = STU.kind === "series" ? "" : "none"; stuLoad(); }; e.onchange = () => { STU.ep = +e.value; stuLoad(); }; stuLoad(); crewLoad();
}

/* ---- Yayın Odası 7/24: YouTube (12) + TikTok (12) ajanı canlı konuşur, tartışır, video üretir, her şey kayda geçer ---- */
const NR = { after: 0, st: null, raf: 0, speakers: [], seen: new Set(), vids: "" };
const nrKindIco = { say: "💬", rule: "📜", reject: "⛔", approve: "✅", work: "🛠", data: "📊" };
function nrLay(W, H) {  // geniş ekranda yan yana, telefonda alt alta
  if (W < 600) { const r = Math.min(W * 0.27, H * 0.15); return { yt: [W / 2, H * 0.24], tt: [W / 2, H * 0.78], r, hub: [W / 2, H * 0.51], lab: { yt: [W / 2, H * 0.24 - r - 24], tt: [W / 2, H * 0.78 + r + 26] } }; }
  const r = Math.min(W * 0.2, H * 0.4); return { yt: [W * 0.22, H * 0.52], tt: [W * 0.78, H * 0.52], r, hub: [W / 2, H * 0.52], lab: { yt: [W * 0.22, 18], tt: [W * 0.78, 18] } };
}
function nrPos(i, team, W, H) { const L = nrLay(W, H), c = L[team], a = -Math.PI / 2 + (i / 12) * Math.PI * 2; return [c[0] + L.r * Math.cos(a), c[1] + L.r * Math.sin(a)]; }
function nrDraw(t) {
  const cv = $("#nr-cv"); if (!cv || state.route !== "#/newsroom") return; const ctx = cv.getContext("2d"), dpr = Math.min(2, devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); } ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const sec = t / 1000, L = nrLay(W, H), hub = L.hub, ag = (NR.st && NR.st.agents) || [], now = Date.now();
  const g = ctx.createRadialGradient(hub[0], hub[1], 5, hub[0], hub[1], W * 0.35); g.addColorStop(0, "rgba(234,179,8,.18)"); g.addColorStop(1, "transparent"); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const cols = { yt: "#ef4444", tt: "#22d3ee" };
  ["yt", "tt"].forEach((team) => {  // halka bağlantıları
    const list = ag.filter((a) => a.team === team); ctx.strokeStyle = cols[team] + "33"; ctx.lineWidth = 1; ctx.beginPath(); list.forEach((_, i) => { const p = nrPos(i, team, W, H); i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]); }); ctx.closePath(); ctx.stroke();
    list.forEach((_, i) => { const p = nrPos(i, team, W, H); ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(hub[0], hub[1]); ctx.strokeStyle = cols[team] + "12"; ctx.stroke(); });
  });
  ag.forEach((a, k) => {
    const i = a.team === "yt" ? k : k - 12, p = nrPos(i, a.team, W, H), sp = a.speaking, rad = (sp ? 20 + 3 * Math.sin(sec * 9) : 16);
    if (sp) { ctx.strokeStyle = cols[a.team]; ctx.globalAlpha = .75; ctx.lineWidth = 2; ctx.setLineDash([5, 6]); ctx.lineDashOffset = -sec * 40; ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(hub[0], hub[1]); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1; const q = (sec * 1.3 + k) % 1; ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(p[0] + (hub[0] - p[0]) * q, p[1] + (hub[1] - p[1]) * q, 3.5, 0, 7); ctx.fill(); }
    ctx.shadowColor = cols[a.team]; ctx.shadowBlur = sp ? 24 : 6; ctx.fillStyle = "#212016"; ctx.beginPath(); ctx.arc(p[0], p[1], rad, 0, 7); ctx.fill(); ctx.lineWidth = sp ? 3 : 1.5; ctx.strokeStyle = cols[a.team]; ctx.stroke(); ctx.shadowBlur = 0;
    ctx.font = `${sp ? 19 : 15}px system-ui`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(a.emoji, p[0], p[1] + 1);
  });
  // merkez: yayın odası
  const run = NR.st && NR.st.running; ctx.shadowColor = "#eab308"; ctx.shadowBlur = 22; ctx.fillStyle = "#201f17"; ctx.beginPath(); ctx.arc(hub[0], hub[1], 34 + 2 * Math.sin(sec * 2), 0, 7); ctx.fill(); ctx.strokeStyle = run ? "#eab308" : "#807c6f"; ctx.lineWidth = 3; ctx.stroke(); ctx.shadowBlur = 0;
  ctx.font = "30px system-ui"; ctx.fillText("📡", hub[0], hub[1] + 1); ctx.font = "700 12px system-ui"; ctx.fillStyle = "#eceae6"; ctx.fillText(NR.st ? `TUR ${NR.st.cycle} · ${NR.st.stage}` : "bağlanıyor", hub[0], hub[1] + 54);
  ctx.font = "700 13px system-ui"; ctx.fillStyle = cols.yt; ctx.fillText("▶ YOUTUBE", L.lab.yt[0], L.lab.yt[1]); ctx.fillStyle = cols.tt; ctx.fillText("♪ TIKTOK", L.lab.tt[0], L.lab.tt[1]);
  NR.raf = requestAnimationFrame(nrDraw);
}
function nrMsg(m) {
  const col = m.team === "yt" ? "#ef4444" : "#22d3ee";
  return `<div class="nr-m ${m.kind}" style="border-left:3px solid ${col}"><span class="am">${agT(m.t)}</span> <b style="color:${col}">${m.emoji} ${esc(m.label)}</b>${m.title ? ` <span class="small dim">· ${esc(m.title)}</span>` : ""} <span class="nr-k">${nrKindIco[m.kind] || ""}${m.rule ? " " + esc(m.rule) : ""}</span><div>${esc(m.text)}</div></div>`;
}
async function nrPoll() {
  if (state.route !== "#/newsroom") return; try {
    const d = (NR.st = await api(`/newsroom/state?after=${NR.after}`)); if (!$("#nr-feed")) return; const feed = $("#nr-feed"), atEnd = feed.scrollTop + feed.clientHeight >= feed.scrollHeight - 40;
    if (d.messages.length) { feed.insertAdjacentHTML("beforeend", d.messages.map(nrMsg).join("")); NR.after = d.messages[d.messages.length - 1].id; while (feed.children.length > 150) feed.firstChild.remove(); if (atEnd) feed.scrollTop = feed.scrollHeight; if (window.VOICE) VOICE.feed(d.messages.map((m) => ({ ...m, voice: VOICE.hv(m.team + m.agent) }))); }
    const s = d.stats, up = Math.round((Date.now() / 1000 - s.started) / 60);
    $("#nr-top").innerHTML = `<span class="${d.running ? "up" : "warn"}">● ${d.running ? "7/24 çalışıyor" : d.paused ? "duraklatıldı" : "durdu"}</span> · tur <b>${d.cycle}</b> · aşama <b>${esc(d.stage)}</b> (${d.step + 1}/${d.steps}) · mesaj <b>${s.msgs}</b> · kural <b>${s.rules}</b> · veto <b>${s.rejects}</b> · video <b>${s.videos}</b> · hata ${s.errors} · açık ${up} dk`;
    d.agents.forEach((a) => { const el = document.querySelector(`[data-ag="${a.key}"]`); if (!el) return; el.classList.toggle("sp", a.speaking); el.querySelector(".nr-last").textContent = a.last || "henüz konuşmadı"; el.querySelector(".nr-n").textContent = a.n; });
    const sig = d.videos.map((v) => v.id + v.status).join(); if (sig !== NR.vids) { NR.vids = sig; $("#nr-vid").innerHTML = d.videos.length ? d.videos.map(crewVideo).join("") : `<div class="dim small">Henüz video yok. İlk tur video aşamasına gelince burada görünür (canlı fiyat verisi gerekir).</div>`; $("#nr-vid").querySelectorAll("[data-cpv]").forEach((b) => (b.onclick = () => { const v = d.videos.find((x) => x.id === b.dataset.cpv); if (v) stuCopy(`${v.package.title}\n\n${v.package.description}`); })); $("#nr-vid").querySelectorAll("[data-cpc]").forEach((b) => (b.onclick = () => { const v = d.videos.find((x) => x.id === b.dataset.cpc); if (v) stuCopy(v.package.pinned_comment || ""); })); }
    const tl = d.tools; $("#nr-tools").innerHTML = `${tl.pillow ? "✔" : "✖"} Pillow · ${tl.ffmpeg ? "✔" : "✖"} ffmpeg · ${tl.tts ? "✔" : "✖"} seslendirme (edge-tts)${!tl.pillow || !tl.ffmpeg ? ` — <b class="warn">pip install Pillow imageio-ffmpeg edge-tts</b> komutunu çalıştırıp uygulamayı yeniden başlatın` : ""}`;
  } catch (e) { const t = $("#nr-top"); if (t) t.innerHTML = `<span class="warn">Bağlantı hatası: ${esc(e.message)}</span>`; }
}
async function nrCal() {
  const host = $("#nr-cal-b"); if (!host) return;
  try {
    const d = await api("/newsroom/calendar?limit=12"); if (!host.isConnected) return;
    const stt = d.status || {}, ft = stt.fetched ? new Date(stt.fetched * 1000).toLocaleTimeString("tr-TR") : "—";
    const diag = `<div class="small dim" style="margin-bottom:6px">Takvim durumu: <b>${stt.count ?? 0}</b> önemli olay · son çekim ${ft}${stt.error ? ` · <span class="warn">${esc(stt.error)}</span>` : ""} · ${stt.next ? `sıradaki: <b>${esc(stt.next.title)}</b> (${stt.next.in_min < 90 ? stt.next.in_min + " dk" : Math.round(stt.next.in_min / 60) + " saat"} sonra)` : "sıradaki olay yok"} · otomatik video ${stt.due ? "<b class='up'>sıradaki turda</b>" : `olaydan ${stt.pre_h} saat önce başlar`}</div>`;
    if (!d.events.length) { host.innerHTML = diag + `<div class="warn">Takvim kaynağına bağlanılamadı. Elle video için olay gerekir; internet/güvenlik duvarı (nfs.faireconomy.media) erişimini kontrol edin.</div>`; return; }
    if (false) { host.innerHTML = `<div class="warn">Takvimde gösterilecek olay yok${d.error ? " — takvim alınamadı: " + esc(d.error) : ""}. İnternet erişimini kontrol edin; veri uydurulmaz.</div>`; return; }
    host.innerHTML = diag + (d.demo ? `<div class="warn">ECON_DEMO açık: olaylar ÖRNEKTİR.</div>` : "") + `<div class="scroll-x"><table class="tbl"><thead><tr><th>Zaman</th><th>Olay</th><th>Etki</th><th class="r">Beklenti</th><th class="r">Önceki</th><th class="r">Gerçek</th><th>Okuma (kural tabanlı)</th><th></th></tr></thead><tbody>${d.events.map((e) => {
      const a = e.an, when = e.phase === "post" ? "açıklandı" : e.mins < 90 ? `${Math.max(1, e.mins)} dk sonra` : `${e.date} ${e.time}`;
      const read = e.phase === "post" ? (a.surprise ? `Beklentinin <b>${esc(a.surprise)}</b>${a.surprise_pct ? ` (%${a.surprise_pct})` : ""}${a.reading ? " — " + esc(a.reading) : ""}` : "Sürpriz hesaplanamadı") : (a.if_above ? `${esc(a.if_above)}<br>${esc(a.if_below)}` : esc(a.tone || "Sayısal beklenti yok"));
      return `<tr><td class="mono">${esc(when)}</td><td><b>${esc(e.ctry)}</b> ${esc(e.title)}<div class="dim">${esc(a.cat_tr)}${a.exp_vs_prev ? " · beklenti öncekinden " + esc(a.exp_vs_prev) : ""}</div></td><td>${e.impact === "High" ? '<span class="down">Yüksek</span>' : "Orta"}</td><td class="r mono">${esc(e.forecast || "—")}</td><td class="r mono">${esc(e.previous || "—")}</td><td class="r mono">${esc(e.actual || "—")}</td><td class="small">${read}</td><td><button class="btn" data-cal="${esc(e.id)}">Video</button></td></tr>`;
    }).join("")}</tbody></table></div>`;
    host.querySelectorAll("[data-cal]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { const r = await api("/newsroom/calendar/video", { method: "POST", body: { id: b.dataset.cal } }); toast(r.note); } catch (e) { toast(e.message, "bad"); b.disabled = false; } }));
  } catch (e) { host.innerHTML = `<div class="warn">Takvim hatası: ${esc(e.message)}</div>`; }
}
async function pageNewsroom() {
  NR.after = 0; NR.vids = ""; cancelAnimationFrame(NR.raf);
  setMain(`<div class="page-h"><h1>Yayın Odası — 7/24 canlı</h1><div class="small muted">12 YouTube ve 12 TikTok ajanı canlı çalışır: konu bulur, fikirleri tartışır, kuralları uygular, videoyu üretir ve her mesajı kayda geçirir. Ajanlar <b>kural tabanlıdır (LLM değil)</b>; sohbet şablonlarla yürür, <b>rakamlar ve kontroller gerçektir</b>. Otomatik yükleme yok, sanal hesap, yatırım tavsiyesi değildir.</div></div>
  <div class="card"><div id="nr-top" class="small">Bağlanıyor…</div><div id="nr-tools" class="small dim" style="margin-top:4px"></div><canvas id="nr-cv" class="nr-cv"></canvas></div>
  <div class="card" id="nr-cal"><div class="sec" style="margin-top:0">📅 Ekonomik takvim — beklenti ve sonuç videoları</div><div class="small dim">Ajanlar takvimi izler: açıklamadan <b>8 saat önce</b> «beklenti» videosu, açıklandıktan sonra «sonuç» videosu üretir (iki turdan biri). Rakamlar ForexFactory takviminden gelir; yorum kural tabanlıdır, tahmin değildir. İsterseniz bir olay için elle de üretebilirsiniz.</div><div id="nr-cal-b" class="small" style="margin-top:8px">Takvim yükleniyor…</div></div>
  <div class="ag-top"><div class="card"><div class="sec" style="margin-top:0">Canlı konuşma ve tartışma</div><div id="nr-feed" class="nr-feed"></div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px"><button class="btn" id="nr-pause">Duraklat</button><button class="btn voice-btn" id="nr-voice">Sesi aç</button><button class="btn" id="nr-js">Kaydı indir (JSON)</button><button class="btn" id="nr-csv">Kaydı indir (CSV)</button></div></div>
  <div class="card"><div class="sec" style="margin-top:0">📜 Kurallar</div><div id="nr-rules" class="small"></div><div class="sec">Üretilen videolar</div><div id="nr-vid"></div></div></div>
  <div class="card"><div class="sec" style="margin-top:0">Ajanlar (karta dokunun: kuralları)</div><div class="nr-teams"><div><div class="nr-th" style="color:#ef4444">▶ YOUTUBE · 12 ajan</div><div id="nr-yt"></div></div><div><div class="nr-th" style="color:#22d3ee">♪ TIKTOK · 12 ajan</div><div id="nr-tt"></div></div></div></div>`);
  const d = await api("/newsroom/state?after=0").catch((e) => { toast(e.message, "bad"); return null; }); if (!d) return; NR.st = d;
  $("#nr-rules").innerHTML = d.rules.map((r) => `<div><b>${r.id}</b> ${esc(r.text)}</div>`).join("") + `<div class="dim" style="margin-top:6px">Yasaklı kalıplar (otomatik denetlenir): ${d.banned.map(esc).join(" · ")}</div>`;
  ["yt", "tt"].forEach((tm) => { $(`#nr-${tm}`).innerHTML = d.agents.filter((a) => a.team === tm).map((a) => `<div class="nr-ag" data-ag="${esc(a.key)}"><div class="nr-ah"><span class="nr-em">${a.emoji}</span><b>${esc(a.label)}</b><span class="small dim"> · ${esc(a.title || a.name)}</span><span class="nr-n small dim" style="margin-left:auto">0</span></div><div class="small dim">${esc(a.role)}</div><div class="nr-last small"></div><div class="nr-rl small" style="display:none">${a.rules.map((x) => "📜 " + esc(x)).join("<br>")}</div></div>`).join(""); });
  document.querySelectorAll(".nr-ag").forEach((el) => (el.onclick = () => { const r = el.querySelector(".nr-rl"); r.style.display = r.style.display === "none" ? "" : "none"; }));
  const pb = $("#nr-pause"); pb.onclick = async () => { const p = !(NR.st && NR.st.paused); await api("/newsroom/pause", { method: "POST", body: { paused: p } }); pb.textContent = p ? "▶ Sürdür" : "⏸ Duraklat"; nrPoll(); };
  const dl = async (fmt) => { const j = await api("/newsroom/journal?limit=3000"), items = j.items; let blob, name; if (fmt === "json") { blob = new Blob([JSON.stringify(items, null, 1)], { type: "application/json" }); name = "yayin-odasi-kayit.json"; } else { const q = (x) => '"' + String(x ?? "").replace(/"/g, '""') + '"'; blob = new Blob(["﻿zaman,tur,takim,ajan,tur_mesaj,kural,metin\n" + items.map((m) => [new Date(m.t * 1000).toISOString(), m.cycle, m.team, m.agent, m.kind, m.rule || "", m.text].map(q).join(",")).join("\n")], { type: "text/csv" }); name = "yayin-odasi-kayit.csv"; } const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click(); toast(`${items.length} kayıt indirildi`); };
  $("#nr-voice").onclick = () => VOICE.toggle(); $("#nr-js").onclick = () => dl("json"); $("#nr-csv").onclick = () => dl("csv");
  nrCal(); clearInterval(state.nrC); state.nrC = setInterval(() => { if (state.route !== "#/newsroom") return clearInterval(state.nrC); nrCal(); }, 60000);
  NR.raf = requestAnimationFrame(nrDraw); await nrPoll(); clearInterval(state.nrP); state.nrP = setInterval(() => { if (state.route !== "#/newsroom") return clearInterval(state.nrP); nrPoll(); }, 2500);
}

/* ---- Yön Olasılığı: "yukarı mı aşağı mı?" (walk-forward ile ölçülmüş olasılık) ---- */
async function pageUpDown() {
  const st = (state.udSel = state.udSel || { market: "crypto", symbol: "BTC/USDT", tf: "1h", h: 1, price: 50 });
  setMain(`<div class="page-h"><h1>Yön Olasılığı</h1><div class="small muted">Seçtiğiniz vadede fiyatın <b>yukarı mı aşağı mı</b> kapanacağını geçmiş benzer durumlardan tahmin eder ve tahminin gerçekten işe yarayıp yaramadığını <b>geçmişe bakmadan (walk-forward)</b> ölçer. "Piyasa fiyatı" alanına bir tahmin piyasasındaki (ör. Polymarket) YUKARI fiyatını girerseniz avantajı hesaplar. Hiçbir piyasaya bağlı değildir, gerçek emir göndermez. Yatırım tavsiyesi değildir.</div></div><div class="card" id="ud-host">Yükleniyor…</div>`);
  const host = $("#ud-host");
  try {
    const insList = await api("/markets").then((x) => (x.markets || x).find((m) => m.id === st.market)?.instruments || []).catch(() => []);
    if (!insList.some((i) => i.symbol === st.symbol) && insList[0]) st.symbol = insList[0].symbol;
    const mk = state.markets.find((m) => m.id === st.market) || {}; if (!st.tf) st.tf = mk.default_tf || "1h";
    const r = await api(`/updown?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}&tf=${st.tf}&h=${st.h}&price=${(st.price / 100).toFixed(2)}`); if (!host.isConnected) return;
    const wf = r.walk_forward, vc = r.verdict === "AVANTAJ VAR" ? "up" : r.verdict === "FİYAT PAHALI" ? "warn" : "muted", pu = Math.round(r.p_up * 1000) / 10, pd = Math.round(r.p_down * 1000) / 10;
    host.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;align-items:center"><select id="ud-m" class="inp">${state.markets.map((m) => `<option value="${esc(m.id)}" ${m.id === st.market ? "selected" : ""}>${esc(m.short || m.name)}</option>`).join("")}</select>
      <select id="ud-s" class="inp" style="min-width:180px">${insList.map((i) => `<option value="${esc(i.symbol)}" ${i.symbol === st.symbol ? "selected" : ""}>${esc(i.symbol)} — ${esc(i.name)}</option>`).join("")}</select>
      <select id="ud-t" class="inp">${["15m", "1h", "4h", "1d"].map((t) => `<option ${t === st.tf ? "selected" : ""}>${t}</option>`).join("")}</select>
      <select id="ud-h" class="inp">${[1, 3, 6, 12].map((h) => `<option value="${h}" ${h === st.h ? "selected" : ""}>${h} mum sonra</option>`).join("")}</select>
      <label class="small muted">Piyasa fiyatı (YUKARI) % <input id="ud-p" class="inp" type="number" min="1" max="99" step="1" value="${st.price}" style="width:70px"></label><button class="btn" id="ud-go">Hesapla</button></div>
      ${(r.warnings || []).map((x) => `<div class="small warn">⚠ ${esc(x)}</div>`).join("")}
      <div class="ud-bar"><div class="ud-up" style="width:${pu}%"><b>YUKARI %${pu}</b></div><div class="ud-dn" style="width:${pd}%"><b>AŞAĞI %${pd}</b></div></div>
      <div class="ag-verdict" style="margin-top:10px;border-left:6px solid ${r.proven ? (r.verdict === "AVANTAJ VAR" ? "#22c55e" : "#f59e0b") : "#807c6f"}"><div class="${vc}" style="font-size:22px;font-weight:800">${esc(r.verdict)}</div><div class="small">${esc(r.verdict_text)}</div>
        <div class="small dim">Durum: ${esc(r.state)} (geçmişte ${r.state_n} kez) · genel taban yukarı oranı %${Math.round(r.base_rate * 1000) / 10}${r.state_raw_up == null ? "" : " · bu durumda ham yukarı oranı %" + Math.round(r.state_raw_up * 1000) / 10} · avantaj ${r.edge >= 0 ? "+" : ""}${(r.edge * 100).toFixed(1)} puan · önerilen risk %${(r.risk_pct * 100).toFixed(2)}</div></div>
      <div class="sec">Ölçüm: tahmin işe yarıyor mu? (walk-forward, ${wf.n} tahmin)</div>
      <div class="grid g4" style="margin-bottom:8px">${[["İsabet (tümü)", "%" + (wf.hit * 100).toFixed(1)], ["İsabet (güçlü tahmin)", wf.hit_strong == null ? "—" : "%" + (wf.hit_strong * 100).toFixed(1) + ` (n=${wf.n_strong})`], ["Brier (düşük iyi)", wf.brier], ["Brier tabanı", wf.brier_base]].map(([k, v]) => `<div class="card" style="padding:10px"><div class="small muted">${k}</div><div class="mono" style="font-size:17px">${esc(String(v))}</div></div>`).join("")}</div>
      <div class="scroll-x"><table class="tbl"><thead><tr><th>Tahmin grubu</th><th class="r">Adet</th><th class="r">Ort. tahmin</th><th class="r">Gerçekleşen yukarı</th></tr></thead><tbody>${wf.buckets.map((b) => `<tr><td>${esc(b.name)}</td><td class="r mono">${b.n}</td><td class="r mono">${b.avg_p == null ? "—" : "%" + (b.avg_p * 100).toFixed(1)}</td><td class="r mono">${b.up_rate == null ? "—" : "%" + (b.up_rate * 100).toFixed(1)}</td></tr>`).join("")}</tbody></table></div>
      <div class="small dim" style="margin-top:6px">Doğru çalışan bir tahminde "ort. tahmin" ile "gerçekleşen yukarı" birbirine yakındır ve güçlü gruplarda isabet %50'nin belirgin üstündedir. Veri: ${esc(r.source)}${r.simulated ? " · SİMÜLASYON" : ""}. ${esc(r.note)}</div>`;
    const re = () => pageUpDown(); const apply = () => { st.price = Math.max(1, Math.min(99, +$("#ud-p").value || 50)); re(); };
    $("#ud-m").onchange = (e) => { st.market = e.target.value; st.symbol = ""; st.tf = ""; re(); }; $("#ud-s").onchange = (e) => { st.symbol = e.target.value; re(); };
    $("#ud-t").onchange = (e) => { st.tf = e.target.value; re(); }; $("#ud-h").onchange = (e) => { st.h = +e.target.value; re(); }; $("#ud-go").onclick = apply;
  } catch (e) { host.innerHTML = `<div class="warn">Yön Olasılığı hesaplanamadı: ${esc(e.message)}</div>`; }
}

async function pageReady() {
  clearTimeout(state.pageTimer); setMain(`<div class="muted" style="padding:20px">Karne hesaplanıyor…</div>`);
  let r; try { r = await api("/readiness"); } catch (e) { setMain(`<div class="card warn">${esc(e.message)}</div>`); return; }
  const ic = { pass: "✅", fail: "❌", unknown: "⏳" }, vc = r.kind === "ok" ? "up" : r.kind === "bad" ? "down" : "flat";
  setMain(`<div class="page-h"><h1>Canlıya Hazırlık Karnesi</h1><div class="small muted">Gerçek paraya geçmeden önce sistemin <b>kanıtla</b> kendini göstermesi gerekir. Aşağıdaki kapılar bilinçli olarak katıdır. Bu uygulama gerçek emir göndermez.</div></div>
  <div class="card"><div class="ar-v ${vc}" style="font-size:20px">${esc(r.verdict)}</div><div class="small muted">${r.passed}/${r.total} kapı geçildi · ${r.stats.closed} kapanan işlem · ${r.stats.days} gün kayıt</div></div>
  <div class="sec">Kapılar</div><div class="card">${r.checks.map((c) => `<div class="find"><span style="width:22px">${ic[c.status]}</span><div style="flex:1"><b>${esc(c.title)}</b><div class="small dim">${esc(c.note || "")}</div></div><div class="small mono" style="text-align:right">${c.value == null ? "—" : esc(String(c.value))}<div class="dim">gerekli: ${esc(String(c.need))}</div></div></div>${c.progress != null ? `<div class="pbar"><i style="width:${Math.round(c.progress * 100)}%" class="${c.status === "pass" ? "ok" : ""}"></i></div>` : ""}${c.status !== "pass" && c.how ? `<div class="small dim" style="margin:-2px 0 8px 32px">💡 ${esc(c.how)}</div>` : ""}`).join("")}</div>
  ${readyExtra(r)}
  <div class="sec">Gerçek paraya geçiş yol haritası</div><div class="card"><ol class="small" style="margin-left:18px;line-height:1.6">${r.plan.map((x) => `<li>${esc(x.replace(/^\d\) /, ""))}</li>`).join("")}</ol></div>
  <div class="small dim" style="margin-top:8px">${esc(r.note)}</div>`);
}
/* 💬 Her sayfada canlı AI sohbet: araç kullanır (analiz/tarama/hesap/haber), işlem YALNIZ onayla açılır (sanal) */
const CH = { open: false, hist: [], busy: false };
const CH_TOOLS = { get_analysis: "analiz", scan_market: "piyasa taraması", verify_signal: "sinyal doğrulama", get_account: "sanal hesap", get_news: "haberler", list_instruments: "enstrüman listesi", propose_trade: "işlem önerisi" };
function chatInit() {
  if ($("#ch-fab")) return;
  document.body.insertAdjacentHTML("beforeend", `<button id="ch-fab" class="ch-fab" title="Yardımcılar" aria-label="Yardımcılar" aria-expanded="false"><img src="goril-mini.jpg" alt="" width="54" height="54"></button><div id="ch-menu" class="ch-menu" hidden><button type="button" data-a="chat">AI asistanla konuş</button><button type="button" data-a="brief">Günlük sunum</button><button type="button" data-a="dock"></button><button type="button" data-a="fx">Görsel efektleri aç/kapat</button></div><div id="ch-box" class="ch-box" hidden><div class="ch-h"><b>🤖 AI Asistan</b><span class="small dim">canlı veriyle konuşur · yalnız danışman</span><button class="btn small" id="ch-x">✕</button></div><div id="ch-log" class="ch-log"></div><div class="ch-in"><input id="ch-q" class="inp" maxlength="800" placeholder="Örn: Bugün hangi kripto güçlü? BTC'de AL mantıklı mı?"><button class="btn primary" id="ch-go">Gönder</button></div></div>`);
  const mn = $("#ch-menu"), dk = () => document.body.classList.contains("dock-on"), show = (v) => { mn.hidden = !v; $("#ch-fab").setAttribute("aria-expanded", String(v)); mn.querySelector('[data-a="dock"]').textContent = dk() ? "Canlı akışı gizle" : "Canlı akışı göster"; };
  document.body.classList.toggle("dock-on", store.get("gat_dock") === "1");
  $("#ch-fab").onclick = () => (CH.open ? chatToggle(false) : show(mn.hidden));
  mn.onclick = (e) => { const a = e.target.closest("button")?.dataset.a; if (!a) return; show(false); if (a === "chat") chatToggle(true); else if (a === "brief") briefToggle(true); else if (a === "fx") $("#fx-tog")?.click(); else { document.body.classList.toggle("dock-on"); store.set("gat_dock", dk() ? "1" : "0"); } };
  document.addEventListener("click", (e) => { if (!mn.hidden && !e.target.closest("#ch-menu,#ch-fab")) show(false); }); $("#ch-x").onclick = () => chatToggle(false);
  $("#ch-go").onclick = chatSend; $("#ch-q").onkeydown = (e) => { if (e.key === "Enter") chatSend(); };
  chatPaint();
}
function chatToggle(v) { CH.open = v === undefined ? !CH.open : v; $("#ch-box").hidden = !CH.open; if (CH.open) { chatPaint(); setTimeout(() => $("#ch-q").focus(), 50); } }
function chatPaint() {
  const l = $("#ch-log"); if (!l) return;
  if (CH.off === undefined) { CH.off = null; api("/ai/status").then((s) => { CH.off = s.enabled ? false : s.hint || true; chatPaint(); }).catch(() => {}); }
  const hello = CH.off ? `<div class="ai-m assistant"><b>🤖 AI</b><div><b>Şu an kapalıyım.</b> ${esc(typeof CH.off === "string" ? CH.off : "ANTHROPIC_API_KEY tanımlı değil.")}<br><span class="small dim">Kaydedince uygulama kendini yeniden başlatır; <a href="#/ai">AI Analist</a> sayfasındaki "Bağlantıyı test et" ile doğrula.</span></div></div>` : `<div class="ai-m assistant"><b>🤖 AI</b><div>Merhaba! Canlı verileri okuyabilirim: <i>"BTC'yi analiz et"</i>, <i>"hangi hisse güçlü?"</i>, <i>"neden sinyal yok?"</i>, <i>"hesabım nasıl?"</i>. İşlem önerebilirim ama <b>sen onaylamadan açılmaz</b> (sanal).</div></div>`;
  l.innerHTML = hello + CH.hist.map((m) => `<div class="ai-m ${m.role}"><b>${m.role === "user" ? "Sen" : "🤖 AI"}</b><div>${esc(m.content).replace(/\n/g, "<br>")}</div>${m.tools && m.tools.length ? `<div class="small dim">🔧 ${[...new Set(m.tools)].map((t) => esc(CH_TOOLS[t] || t)).join(", ")}</div>` : ""}${(m.proposals || []).map((p) => `<div class="ch-prop" data-pid="${esc(p.id)}"><b>${p.side === "BUY" ? "▲ AL" : "▼ SAT"} önerisi · ${esc(p.symbol)}</b> <span class="dim small">${esc(p.market)}${p.side === "BUY" ? " · " + p.usdt + " USDT" : ""}</span><div class="small">${esc(p.reason)}</div><button class="btn ${p.side === "BUY" ? "primary" : ""}" data-ok="${esc(p.id)}">Onayla (sanal)</button> <span class="small" data-res="${esc(p.id)}"></span></div>`).join("")}</div>`).join("");
  l.querySelectorAll("[data-ok]").forEach((b) => (b.onclick = async () => { const id = b.dataset.ok, r = l.querySelector(`[data-res="${CSS.escape(id)}"]`); b.disabled = true; try { const x = await api("/ai/trade/confirm", { method: "POST", body: { id } }); r.innerHTML = `<span class="up">${esc(x.msg)}</span>`; toast(x.msg, "ok"); } catch (e) { r.innerHTML = `<span class="down">${esc(e.message)}</span>`; b.disabled = false; } }));
  l.scrollTop = l.scrollHeight;
}
async function chatSend() {
  const i = $("#ch-q"), q = i.value.trim(); if (q.length < 2 || CH.busy) return; i.value = ""; CH.busy = true;
  const hist = CH.hist.filter((m) => !m.pending).map((m) => ({ role: m.role, content: m.content }));
  CH.hist.push({ role: "user", content: q }); CH.hist.push({ role: "assistant", content: "…veriyi okuyor, düşünüyor", pending: true }); chatPaint();
  try { const r = await api("/ai/chat", { method: "POST", body: { message: q, history: hist } }); CH.hist[CH.hist.length - 1] = { role: "assistant", content: r.answer, tools: r.tools, proposals: r.proposals }; }
  catch (e) { CH.hist[CH.hist.length - 1] = { role: "assistant", content: "⚠ " + e.message }; }
  CH.hist = CH.hist.slice(-30); CH.busy = false; chatPaint();
}
/* 🤖 Gerçek yapay zekâ analisti (LLM): motor verisini + göstergeleri + haberleri okuyup Türkçe yorum üretir; yalnız danışman */
const AI = { market: "crypto", symbol: "BTC/USDT", chat: [] };
async function pageAI() {
  clearTimeout(state.pageTimer);
  const [st, mk] = await Promise.all([api("/ai/status").catch(() => ({ enabled: false })), api("/markets").then((x) => x.markets || x).catch(() => [])]);
  const insts = (m) => ((mk.find((x) => x.id === m) || {}).instruments || []).map((i) => i.symbol);
  setMain(`<div class="page-h"><h1>AI Analist <span class="small dim">gerçek yapay zekâ (LLM)</span></h1><div class="small muted">Motorun skorlarını, göstergeleri, risk kapısını ve haber başlıklarını okuyup Türkçe yorum üretir; motorla çelişirse söyler. <b>Yalnız danışmandır</b>: emir açmaz, risk kapısını aşamaz. Yatırım tavsiyesi değildir.</div></div>
  ${st.enabled ? `<div class="small dim">Model: <b>${esc(st.model)}</b> · bugün ${st.used_today}/${st.daily_limit} çağrı · <button class="btn small" id="ai-ping">Bağlantıyı test et</button> <span id="ai-pr"></span></div>` : `<div class="card warn"><b>AI analist kapalı.</b> ${esc(st.hint || "ANTHROPIC_API_KEY tanımlı değil.")}</div>`}
  <div class="card" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px"><select id="ai-m" class="inp">${mk.map((m) => `<option value="${esc(m.id)}" ${m.id === AI.market ? "selected" : ""}>${esc(m.name || m.id)}</option>`).join("")}</select><select id="ai-s" class="inp"></select><button class="btn primary" id="ai-go" ${st.enabled ? "" : "disabled"}>AI analiz et</button><span class="small dim" id="ai-st"></span></div>
  <div id="ai-out"></div>
  <div class="sec">AI'ya sor</div><div class="card"><div id="ai-chat" class="ai-chat"></div><div style="display:flex;gap:8px;margin-top:8px"><input id="ai-q" class="inp" style="flex:1" maxlength="600" placeholder="Örn: Bu seviyeden AL riskli mi? Stop nereye konmalı?" ${st.enabled ? "" : "disabled"}><button class="btn" id="ai-send" ${st.enabled ? "" : "disabled"}>Gönder</button></div></div>`);
  const pg = $("#ai-ping"); if (pg) pg.onclick = async () => { const o = $("#ai-pr"); o.textContent = "test ediliyor…"; try { const r = await api("/ai/ping"); o.innerHTML = r.ok ? `<span class="up">✓ çalışıyor (${r.ms} ms, ${esc(r.model)})</span>` : `<span class="down">✗ ${esc(r.error)}</span>`; } catch (e) { o.innerHTML = `<span class="down">✗ ${esc(e.message)}</span>`; } };
  const fill = () => { $("#ai-s").innerHTML = insts($("#ai-m").value).map((s) => `<option ${s === AI.symbol ? "selected" : ""}>${esc(s)}</option>`).join(""); };
  $("#ai-m").onchange = () => { AI.market = $("#ai-m").value; AI.symbol = insts(AI.market)[0]; AI.chat = []; fill(); $("#ai-out").innerHTML = ""; chatPaint(); };
  fill(); $("#ai-s").onchange = () => { AI.symbol = $("#ai-s").value; AI.chat = []; chatPaint(); };
  const chatPaint = () => { $("#ai-chat").innerHTML = AI.chat.length ? AI.chat.map((m) => `<div class="ai-m ${m.role}"><b>${m.role === "user" ? "Sen" : "🤖 AI"}</b><div>${esc(m.content).replace(/\n/g, "<br>")}</div></div>`).join("") : `<div class="small dim">Seçili enstrüman için soru sor; AI yalnız uygulamanın verisiyle yanıtlar.</div>`; const c = $("#ai-chat"); c.scrollTop = c.scrollHeight; };
  chatPaint();
  $("#ai-go").onclick = async () => {
    AI.market = $("#ai-m").value; AI.symbol = $("#ai-s").value; const o = $("#ai-out"); o.innerHTML = `<div class="card muted">AI veriyi okuyor ve yorumluyor… (10-30 sn)</div>`; $("#ai-go").disabled = true;
    try { const r = await api(`/ai/analyze?market=${encodeURIComponent(AI.market)}&symbol=${encodeURIComponent(AI.symbol)}`); aiPaint(r); } catch (e) { o.innerHTML = `<div class="card warn">${esc(e.message)}</div>`; }
    $("#ai-go").disabled = false;
  };
  const send = async () => { const q = $("#ai-q").value.trim(); if (q.length < 3) return; $("#ai-q").value = ""; const hist = AI.chat.slice(); AI.chat.push({ role: "user", content: q }); AI.chat.push({ role: "assistant", content: "…düşünüyor" }); chatPaint();
    try { const r = await api("/ai/ask", { method: "POST", body: { market: AI.market, symbol: AI.symbol, question: q, history: hist } }); AI.chat[AI.chat.length - 1].content = r.answer; } catch (e) { AI.chat[AI.chat.length - 1].content = "⚠ " + e.message; } chatPaint(); };
  $("#ai-send").onclick = send; $("#ai-q").onkeydown = (e) => { if (e.key === "Enter") send(); };
}
function aiPaint(r) {
  const c = r.karar === "AL" ? "up" : r.karar === "SAT" ? "down" : "flat", ul = (a) => (a || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const conflict = r.motorla_uyum === "çelişkili";
  $("#ai-out").innerHTML = `${r.simulated ? `<div class="banner sim" style="margin:8px 0">SİMÜLASYON verisi — AI yalnız bu demo verisini yorumladı.</div>` : ""}
  <div class="card" style="margin-top:10px"><div class="sg-row"><div class="sg-call ${c}">${r.karar === "AL" ? "▲ AL" : r.karar === "SAT" ? "▼ SAT" : "● BEKLE"}</div><div class="sg-gauge"><div class="sg-bar"><i class="${c}" style="width:${r.guven}%"></i></div><div class="small"><b>AI güveni %${r.guven}</b> · ${esc(r.symbol)} · fiyat ${price(r.price)} · motor: <b>${esc(r.engine_side || "—")}</b> (${esc(r.engine_gate || "")}) · uyum: <b class="${conflict ? "down" : "up"}">${esc(r.motorla_uyum)}</b></div></div></div>
  <p style="margin:8px 0">${esc(r.ozet)}</p>${conflict && r.motor_itirazi ? `<div class="card warn small"><b>Motorla çelişki:</b> ${esc(r.motor_itirazi)}</div>` : ""}
  <div class="grid g2"><div><h4>Gerekçe</h4><ul class="small">${ul(r.gerekce)}</ul></div><div><h4>Riskler</h4><ul class="small">${ul(r.riskler)}</ul></div></div>
  <div class="grid g3 small"><div class="card"><b class="up">Yükseliş</b><div>${esc(r.senaryolar.yukselis)}</div></div><div class="card"><b class="down">Düşüş</b><div>${esc(r.senaryolar.dusus)}</div></div><div class="card"><b>Yatay</b><div>${esc(r.senaryolar.yatay)}</div></div></div>
  ${r.iptal_seviyesi ? `<div class="small" style="margin-top:6px"><b>Fikir iptal:</b> ${esc(r.iptal_seviyesi)}</div>` : ""}
  <div class="small dim" style="margin-top:8px">${esc(r.model)} · ${r.news_used} haber başlığı okundu${r.cached ? " · önbellekten (2 dk)" : ""} · ${esc(r.note)}</div></div>`;
}
const TV_TABS = [["grafik", "📈 Grafik"], ["tarama", "🔎 Tarayıcı & Haritalar"], ["haber", "📰 Haber & Temel"], ["pine", "🌲 Pine Script"], ["urun", "🧰 TradingView ürünleri"]];
const PINE = `//@version=5
indicator("CRAZZYGORİLLA · EMA/RSI/MACD AL-SAT", overlay=true)
// Uygulamanın sinyal mantığının sadeleştirilmiş hali. Eğitim amaçlıdır, yatırım tavsiyesi değildir.
emaF = ta.ema(close, 20), emaS = ta.ema(close, 50)
rsi  = ta.rsi(close, 14)
[m, s, h] = ta.macd(close, 12, 26, 9)
atr  = ta.atr(14)
al   = emaF > emaS and rsi > 50 and rsi < 70 and h > 0
sat  = emaF < emaS and rsi < 50 and rsi > 30 and h < 0
plot(emaF, "EMA20", color=color.new(color.yellow, 0))
plot(emaS, "EMA50", color=color.new(color.aqua, 0))
plotshape(al and not al[1], "AL",  shape.triangleup,   location.belowbar, color.green, size=size.small, text="AL")
plotshape(sat and not sat[1], "SAT", shape.triangledown, location.abovebar, color.red,   size=size.small, text="SAT")
plot(al ? close - 1.5*atr : na, "Stop (1.5xATR)", color=color.red,   style=plot.style_circles)
plot(al ? close + 3.0*atr : na, "Hedef (3xATR)",  color=color.green, style=plot.style_circles)
alertcondition(al and not al[1],  "AL sinyali",  "CRAZZYGORİLLA AL: {{ticker}} {{close}}")
alertcondition(sat and not sat[1], "SAT sinyali", "CRAZZYGORİLLA SAT: {{ticker}} {{close}}")`;
const TV_PROD = [["Supercharts (grafik)", "https://www.tradingview.com/chart/", "Tam grafik, çizim araçları, 100+ gösterge, çoklu zaman dilimi."], ["Hisse tarayıcı", "https://www.tradingview.com/screener/", "Filtrelerle hisse arama (BIST, ABD, dünya)."], ["Kripto tarayıcı", "https://www.tradingview.com/crypto-coins-screener/", "Coin filtreleme ve sıralama."], ["Döviz tarayıcı", "https://www.tradingview.com/forex-screener/", "Parite tarayıcı."], ["Isı haritaları", "https://www.tradingview.com/heatmap/stock/", "Hisse / kripto / ETF ısı haritaları."], ["Ekonomik takvim", "https://www.tradingview.com/economic-calendar/", "Küresel veri ve faiz takvimi."], ["Haber akışı", "https://www.tradingview.com/news/", "Piyasa haberleri."], ["Pine Script editörü", "https://www.tradingview.com/pine-script-docs/", "Kendi gösterge ve stratejini yaz, uyarı kur (alarm)."], ["Strateji test aracı", "https://www.tradingview.com/support/solutions/43000562078-strategy-tester/", "Pine stratejilerini geçmişte test et."], ["Uyarılar (alarm)", "https://www.tradingview.com/support/solutions/43000595315-how-to-create-alerts/", "Fiyat/gösterge alarmı; telefona bildirim."], ["Topluluk fikirleri", "https://www.tradingview.com/ideas/", "Yatırımcıların paylaştığı analizler."], ["Paper Trading", "https://www.tradingview.com/support/solutions/43000516466-paper-trading-main-functionality/", "TradingView'ın kendi sanal işlem hesabı."]];
async function tvSignal(host) {
  if (!host || !$("#tv-sig")) return;
  let s; try { s = await api("/tv/signal?tv=" + encodeURIComponent(TV.sym)); } catch (e) { host.innerHTML = `<div class="small muted">🎯 Analiz & sinyal: ${esc(e.message)}</div>`; return; }
  const c = s.side === "AL" ? "up" : s.side === "SAT" ? "down" : "flat", dg = s.power;
  const px = (v) => (v == null ? "—" : price(v));
  host.innerHTML = `${s.simulated ? `<div class="banner sim" style="margin-bottom:8px">SİMÜLASYON verisi — gerçek piyasa değil.</div>` : ""}
  <div class="sg-row"><div class="sg-call ${c}">${s.side === "AL" ? "▲ BUY · AL" : s.side === "SAT" ? "▼ SELL · SAT" : "● BEKLE"}</div><div class="sg-gauge"><div class="sg-bar"><i class="${c}" style="width:${dg}%"></i></div><div class="small"><b>Güç derecesi ${dg}/100</b> · ${esc(s.degree)} · güven %${Math.round(s.confidence * 100)} · motor uyumu %${Math.round(s.agreement * 100)}</div></div></div>
  <div class="small" style="margin:6px 0">${esc(s.action || "")}${s.actionable ? "" : " · risk kapısı kapalı"} — ${s.side === "BEKLE" ? "net yön yok" : s.actionable ? "işlem planı geçerli" : "yalnız bilgi sinyali"}</div>
  ${s.plan ? `<div class="sg-lv small mono"><span>Giriş ${px(s.plan.entry)}</span><span class="down">Stop ${px(s.plan.stop)}</span><span class="up">Hedef ${px(s.plan.target)}</span><span>Net R/R ${s.plan.net_rr == null ? "—" : (+s.plan.net_rr).toFixed(2)}</span></div>` : ""}
  ${s.verify ? `<div class="small dim">Doğrulama: <b>${esc(s.verify.status || "")}</b> ${esc(s.verify.note || "")}</div>` : ""}
  ${s.blockers.length ? `<div class="small warn">Engeller: ${s.blockers.map(esc).join(" · ")}</div>` : ""}
  <ul class="small" style="margin:6px 0 6px 16px">${s.reasons.map((r) => `<li>${esc(typeof r === "string" ? r : r.text || JSON.stringify(r))}</li>`).join("")}</ul>
  ${s.market === "crypto" ? `<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn ar-btn up" style="flex:1" id="sg-buy">▲ AL (sanal)</button><button class="btn ar-btn down" style="flex:1" id="sg-sell">▼ SAT / kapat (sanal)</button></div><div class="small" id="sg-msg"></div>` : `<div class="small dim">Sanal işlem butonu yalnız kripto için açık; diğer piyasalar için <a href="#/market/${esc(s.market)}/${encodeURIComponent(s.symbol)}">analiz sayfası ›</a></div>`}
  <div style="margin-top:8px"><a class="btn" href="#/ai" id="sg-ai">🤖 AI analist yorumu</a></div><div class="small dim" style="margin-top:6px">${esc(s.note)}</div>`;
  const sa = $("#sg-ai"); if (sa) sa.onclick = () => { AI.market = s.market; AI.symbol = s.symbol; AI.chat = []; };
  const go = async (side) => { const m = $("#sg-msg"); m.textContent = "Gönderiliyor…"; try { const r = await api("/crypto/trade", { method: "POST", body: { symbol: s.symbol, side, usdt: 300 } }); m.innerHTML = `<span class="up">${esc(r.msg)}</span>${r.warn ? `<div class="warn">${esc(r.warn)}</div>` : ""}`; } catch (e) { m.innerHTML = `<span class="down">${esc(e.message)}</span>`; } };
  const b = $("#sg-buy"); if (b) { b.onclick = () => go("BUY"); $("#sg-sell").onclick = () => go("SELL"); }
}
async function pageTV() {
  clearTimeout(state.pageTimer);
  const tab = (state.tvTab = state.tvTab || "grafik");
  setMain(`<div class="page-h"><h1>TradingView · canlı veri ürünleri</h1><div class="small muted">Widget'lar TradingView'ın kendi gömme ürünleridir; veri TradingView'dan gelir (bazı borsalarda gecikmeli) ve robot sinyallerinden bağımsızdır. İnternet gerekir.</div></div>
  <div id="tv-tape" class="card" style="padding:0"></div>
  <div class="small muted" style="margin:8px 0">ℹ️ Grafikteki gösterge listesi TradingView'a aittir; bazıları ve gösterge sayısı sınırı TradingView hesap planına bağlıdır, uygulama bunu değiştiremez. Aynı klasik göstergelerin <b>95+'ı uygulamada ücretsiz ve sınırsız</b>: <a href="#/ind">İndikatörler (tümü)</a> — her piyasa için AL/SAT/NÖTR sinyaliyle.</div>
  <div class="tabs" style="margin-top:10px">${TV_TABS.map(([k, n]) => `<a class="tab ${tab === k ? "active" : ""}" href="#" data-tt="${k}" style="text-decoration:none">${n}</a>`).join("")}</div><div id="tv-body" style="margin-top:12px"></div>
  <div class="small dim" style="margin-top:10px">Widget'lar tarayıcınızdan doğrudan tradingview.com'a bağlanır. Yatırım tavsiyesi değildir.</div>`);
  document.querySelectorAll("[data-tt]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); state.tvTab = a.dataset.tt; pageTV(); }));
  tvWidget($("#tv-tape"), "ticker-tape", { symbols: TV.list.slice(0, 10).map(([n, s]) => ({ proName: s, title: n })), showSymbolLogo: true, displayMode: "adaptive" }, 76);
  const box = (id, t) => `<div class="card" style="padding:0;margin-bottom:12px">${t ? `<h3 style="padding:10px 12px 0">${t}</h3>` : ""}<div id="${id}"></div></div>`, body = $("#tv-body");
  if (tab === "grafik") {
    body.innerHTML = `<div class="chips" style="margin:0 0 10px">${TV.list.map(([n, s]) => `<span class="cp ${s === TV.sym ? "on" : ""}" data-tv="${esc(s)}">${esc(n)}</span>`).join("")}</div>
    <div class="grid g2"><div><div class="card" style="padding:0"><div id="tv-chart"></div></div><div class="card" id="tv-sig" style="margin-top:12px"><h3>Analiz & sinyal · <span class="small dim">AL/SAT ve güç derecesi</span></h3><div id="tv-sigb" class="muted small">Hesaplanıyor…</div></div></div><div>${box("tv-ta")}${box("tv-ov")}</div></div>${box("tv-mini", "Hızlı bakış (mini grafikler)")}`;
    const sym = () => { tvSignal($("#tv-sigb")); tvWidget($("#tv-chart"), "advanced-chart", { symbol: TV.sym, interval: TV.iv, timezone: "Europe/Istanbul", style: "1", allow_symbol_change: true, studies: ["RSI@tv-basicstudies", "MACD@tv-basicstudies"] }, 560); tvWidget($("#tv-ta"), "technical-analysis", { symbol: TV.sym, interval: "1h", showIntervalTabs: true }, 340); tvWidget($("#tv-sym"), "symbol-overview", { symbols: [[TV.sym]], chartOnly: false }, 320); };
    tvWidget($("#tv-ov"), "market-overview", { tabs: [{ title: "Kripto", symbols: [{ s: "BINANCE:BTCUSDT" }, { s: "BINANCE:ETHUSDT" }, { s: "BINANCE:SOLUSDT" }] }, { title: "Endeks", symbols: [{ s: "BIST:XU100" }, { s: "SP:SPX" }, { s: "NASDAQ:NDX" }] }, { title: "Döviz", symbols: [{ s: "FX_IDC:USDTRY" }, { s: "FX:EURUSD" }, { s: "OANDA:XAUUSD" }] }], showSymbolLogo: true }, 320);
    tvWidget($("#tv-mini"), "market-quotes", { symbolsGroups: [{ name: "Kripto", symbols: [{ name: "BINANCE:BTCUSDT" }, { name: "BINANCE:ETHUSDT" }, { name: "BINANCE:SOLUSDT" }, { name: "BINANCE:XRPUSDT" }] }, { name: "Hisse", symbols: [{ name: "NASDAQ:NVDA" }, { name: "NASDAQ:AMD" }, { name: "NASDAQ:AAPL" }, { name: "BIST:THYAO" }] }, { name: "Döviz / Emtia", symbols: [{ name: "FX:EURUSD" }, { name: "FX_IDC:USDTRY" }, { name: "OANDA:XAUUSD" }, { name: "TVC:USOIL" }] }], showSymbolLogo: true }, 460);
    sym(); clearInterval(state.tvT); state.tvT = setInterval(() => (state.route === "#/tv" && state.tvTab === "grafik" ? tvSignal($("#tv-sigb")) : clearInterval(state.tvT)), 20000);
    document.querySelectorAll("[data-tv]").forEach((c) => (c.onclick = () => { TV.sym = c.dataset.tv; document.querySelectorAll("[data-tv]").forEach((x) => x.classList.toggle("on", x === c)); sym(); }));
  } else if (tab === "tarama") {
    body.innerHTML = box("tv-scr", "Hisse tarayıcı (ABD)") + box("tv-cscr", "Kripto tarayıcı") + box("tv-hs", "Hisse ısı haritası") + box("tv-heat", "Kripto ısı haritası") + box("tv-fx", "Döviz çapraz kurlar") + box("tv-fxh", "Döviz ısı haritası");
    tvWidget($("#tv-scr"), "screener", { market: "america", showToolbar: true, defaultColumn: "overview", defaultScreen: "most_capitalized" }, 520);
    tvWidget($("#tv-cscr"), "screener", { market: "crypto", showToolbar: true, defaultColumn: "overview", defaultScreen: "general", screener_type: "crypto_mkt" }, 520);
    tvWidget($("#tv-hs"), "stock-heatmap", { exchanges: [], dataSource: "SPX500", grouping: "sector", blockSize: "market_cap_basic", blockColor: "change", hasTopBar: true }, 520);
    tvWidget($("#tv-heat"), "crypto-coins-heatmap", { dataSource: "Crypto", blockSize: "market_cap_calc", blockColor: "change", hasTopBar: true }, 520);
    tvWidget($("#tv-fx"), "forex-cross-rates", { currencies: ["EUR", "USD", "TRY", "GBP", "JPY", "CHF"] }, 420);
    tvWidget($("#tv-fxh"), "forex-heat-map", { currencies: ["EUR", "USD", "TRY", "GBP", "JPY", "CHF", "AUD", "CAD"] }, 420);
  } else if (tab === "haber") {
    body.innerHTML = `<div class="chips" style="margin:0 0 10px">${TV.list.map(([n, s]) => `<span class="cp ${s === TV.sym ? "on" : ""}" data-tv="${esc(s)}">${esc(n)}</span>`).join("")}</div><div class="grid g2">${box("tv-news", "Haber akışı")}${box("tv-cal", "Ekonomik takvim")}${box("tv-prof", "Şirket profili (hisse seçiliyse)")}${box("tv-fin", "Temel veriler (hisse seçiliyse)")}</div>`;
    const draw = () => { tvWidget($("#tv-news"), "timeline", { feedMode: "symbol", symbol: TV.sym, displayMode: "regular" }, 520); tvWidget($("#tv-prof"), "symbol-profile", { symbol: TV.sym }, 420); tvWidget($("#tv-fin"), "financials", { symbol: TV.sym, displayMode: "regular" }, 420); };
    tvWidget($("#tv-cal"), "events", { countryFilter: "us,eu,tr,gb,jp", importanceFilter: "0,1" }, 520); draw();
    document.querySelectorAll("[data-tv]").forEach((c) => (c.onclick = () => { TV.sym = c.dataset.tv; document.querySelectorAll("[data-tv]").forEach((x) => x.classList.toggle("on", x === c)); draw(); }));
  } else if (tab === "pine") {
    body.innerHTML = `<div class="card"><h3>Pine Script · uygulamanın mantığı TradingView'da</h3><div class="small muted">TradingView'da <b>Pine Editor</b>'ü aç → aşağıdaki kodu yapıştır → "Grafiğe ekle". EMA20/50 + RSI + MACD ile AL/SAT okları, 1.5×ATR stop ve 3×ATR hedef çizer; alarm olarak da kurulabilir. Uygulamadaki motorun tamamı değil, sadeleştirilmiş eğitim örneğidir.</div><pre id="pine" style="white-space:pre-wrap;font-size:12px;background:#191911;padding:10px;border-radius:8px;overflow:auto;max-height:420px">${esc(PINE)}</pre><button class="btn primary" id="pine-cp">Kodu kopyala</button> <a class="btn" href="https://www.tradingview.com/chart/" target="_blank" rel="noopener noreferrer">TradingView'ı aç ›</a></div>`;
    $("#pine-cp").onclick = async () => { try { await navigator.clipboard.writeText(PINE); toast("Pine kodu kopyalandı", "ok"); } catch { const r = document.createRange(); r.selectNodeContents($("#pine")); getSelection().removeAllRanges(); getSelection().addRange(r); toast("Kod seçildi, Ctrl+C ile kopyalayın", "ok"); } };
  } else {
    body.innerHTML = `<div class="grid g3">${TV_PROD.map(([n, u, d]) => `<a class="card" style="text-decoration:none;color:inherit" href="${u}" target="_blank" rel="noopener noreferrer"><b>${esc(n)} ›</b><div class="small muted" style="margin-top:4px">${esc(d)}</div></a>`).join("")}</div><div class="small dim" style="margin-top:8px">Bağlantılar TradingView'ın kendi sayfalarını yeni sekmede açar. Bazı özellikler TradingView hesabı / ücretli plan gerektirebilir.</div>`;
  }
}
async function pageCritical() {
  const render = async () => {
    if (state.route !== "#/critical") return;
    let d; try { d = await api("/co/critical?limit=120&hours=72"); } catch (e) { toast(e.message, "err"); d = null; }
    const host = $("#crit-host"); if (!d || !host) return;
    const sc = d.scanners || {}, ev = d.events || [];
    const col = (cid) => { const s = sc[cid] || {}, rows = ev.filter((e) => e.co === cid);
      return `<div class="card"><h3 style="color:${cid === "amd" ? "#ed1c24" : "#76b900"}">${CO_NAME[cid]}</h3>
       <div class="small dim">fiyat <b>${d.prices && d.prices[cid] != null ? num(d.prices[cid], 2) : "—"}</b> · tarama döngüsü ${s.cycles ?? 0} · son <b>${s.last_ms ?? "—"} ms</b> · ort. ${s.avg_ms ?? "—"} ms · en yüksek ${s.max_ms ?? "—"} ms · fiyat adımı ${s.last_price_gap_ms ?? "—"} ms · ${s.price_ticks ?? 0} fiyat güncellemesi</div>
       <table class="tbl"><tbody>${rows.map((e) => `<tr><td class="small" style="white-space:nowrap">${new Date(e.ts * 1000).toLocaleTimeString("tr-TR")}<div class="dim">${ago(e.ts)}</div></td><td>${bdg(e.severity === "high" ? "down" : "warn", e.kind)}</td><td>${e.link ? `<a href="${esc(e.link)}" target="_blank" rel="noopener noreferrer">${esc(e.text)}</a>` : esc(e.text)}</td></tr>`).join("") || `<tr><td class="dim">Son 72 saatte kritik olay yok.</td></tr>`}</tbody></table></div>`; };
    host.innerHTML = `<div class="grid g2" style="align-items:start">${col("amd")}${col("nvda")}</div><div class="small dim" style="margin-top:8px">${esc(d.note || "")} · son yenileme ${new Date().toLocaleTimeString("tr-TR")}</div>`;
    state.pageTimer = setTimeout(render, 2000);
  };
  setMain(`<div class="page-head"><div><h2>Kritik Veri · 7/24 tarama</h2><div class="muted">SEC dosyaları (8-K, 10-Q/K, Form 4/144), önemli haberler, olağan dışı fiyat/hacim, teknik kırılımlar · iki robot ayrı sütunda · 2 sn'de bir yenilenir</div></div></div><div id="crit-host"><div class="dim">Yükleniyor…</div></div>`);
  render();
}

async function pagePhone() {
  const j = await fetch((typeof API !== "undefined" ? API : "/v1/terminal") + "/phone-info").then((r) => r.json()).catch(() => ({ urls: [] }));
  const here = location.origin + "/app/", lan = !/^(localhost|127\.)/.test(location.hostname);
  setMain(`<div class="page-head"><div><h2>Telefona Kur</h2><div class="muted">Uygulama telefonda tarayıcıdan açılır ve ana ekrana eklenince normal uygulama gibi çalışır</div></div></div>
  <div class="card"><h3>1 · Laptop olmadan, her yerden</h3>${location.protocol === "https:" ? `<div class="small">Uygulama şu an internetteki adresinden açık: <b>${esc(here)}</b>. Laptop gerekmez; 2. adıma geç.</div>` : `<div class="small">Uygulamanın internette bir adresi olmalı. <a href="https://render.com/deploy?repo=https://github.com/gorilcrazzy060-stack/day-trader-skill/tree/claude/vigilant-bohr-umu0id" target="_blank" rel="noopener"><b>Render'da ücretsiz yayınla</b></a>: hesap aç, onayla, birkaç dakika bekle. Sana verilen adresin sonuna <b>/app/</b> ekleyip Safari'de aç.</div>`}
   <div class="small dim" style="margin-top:6px">Ücretsiz planda 15 dakika kullanılmayınca uyur, ilk açılış yaklaşık 1 dakika sürer ve uyurken tarama yapmaz. Ücretsiz veritabanının süresi 30 günde dolar.</div></div>
  <div class="card" style="margin-top:12px"><h3>2 · Ana ekrana ekle (uygulama gibi)</h3>
   <div class="small"><b>iPhone (Safari):</b> Paylaş düğmesi → <b>Ana Ekrana Ekle</b> → <b>Ekle</b>. Artık ana ekrandaki simgeden tam ekran açılır.<br><b>Android (Chrome):</b> ⋮ menü → <b>Uygulamayı yükle</b> / <b>Ana ekrana ekle</b>.</div></div>
  <details class="card" style="margin-top:12px"><summary>Yedek yol: bilgisayar açıkken aynı Wi-Fi'den</summary>
   <ol class="small"><li>Bilgisayarda <b>BASLAT-WINDOWS.bat telefon</b> ile başlatın (Mac/Linux: <b>./baslat.sh telefon</b>). Güvenlik duvarı sorarsa "Özel ağlara izin ver".</li><li>Telefon aynı Wi-Fi'de olsun; tarayıcıya bu adresi yazın:</li></ol>
   ${(j.urls || []).map((u, n) => `<div style="font-size:18px;margin:6px 0;display:flex;gap:10px;align-items:center;flex-wrap:wrap"><b><a href="${esc(u)}">${esc(u)}</a></b>${n === 0 ? '<span class="bdg on">büyük olasılıkla bu</span>' : ""}<button class="btn small" data-cp="${esc(u)}">Kopyala</button></div>`).join("") || `<div class="dim">Adres bulunamadı. Bilgisayarda <b>ipconfig</b> ile IPv4 adresini bulup <b>http://ADRES:8000/app/</b> yazın.</div>`}
   <div class="small dim">${lan ? "Şu an zaten ağ adresinden açıksınız." : "Şu an bu bilgisayardan (localhost) açıksınız; yukarıdaki adres telefon içindir."} Bilgisayar kapalı/uykudaysa uygulama da durur.</div><div class="small dim" style="margin-top:8px">Telefonda açılmazsa: (1) ikisi de aynı Wi-Fi'de mi, (2) bat dosyasını <b>telefon</b> ile başlattın mı, (3) Windows güvenlik duvarı sorusuna "Özel ağlara izin ver" dedin mi, (4) başka adres dene (listede birden fazla olabilir). Uygulama güncellenince telefon sayfayı otomatik tazeler; kilitten dönünce veriler hemen yenilenir.</div></details>
  <div class="small dim" style="margin-top:8px">Güvenlik: adresi yalnızca kendi ağınızda kullanın; internete açacaksanız güçlü şifre ve HTTPS (Render) kullanın. Uygulama yalnızca paper işlem yapar.</div>`);
  document.querySelectorAll("[data-cp]").forEach((b) => (b.onclick = () => copyText(b.dataset.cp)));
}


async function pageGlobal() {
  const [d, n, rl] = await Promise.all([api("/global/market"), api("/global/news").catch(() => ({ news: [], available: false })), api("/price-rules").catch(() => ({ rules: [] }))]);
  const syms = d.stocks.map((s) => s.symbol);
  setMain(`<div class="page-head"><div><h2>Küresel Yarı İletken · izleme listesi</h2><div class="muted">AMD · NVDA · TSM · ASML · AVGO · MU · ARM · INTC — genel görünüm; AMD/NVIDIA robotlarının kararına karışmaz</div></div></div>
  <div class="card scroll-x"><table class="tbl"><thead><tr><th>Hisse</th><th class="r">Fiyat</th><th class="r">Değişim</th><th>Veri</th><th class="r">F/K</th><th class="r">Brüt marj</th><th class="r">Gelir büyümesi</th><th class="r">Hedef (ort.)</th><th>Analist uzlaşı</th></tr></thead><tbody>
   ${d.stocks.map((s) => { const m = s.metrics || {}, t = s.price_target || {}; return `<tr class="row" ${["AMD", "NVDA"].includes(s.symbol) ? `onclick="go('#/co/${s.symbol.toLowerCase()}')"` : ""}><td><b>${esc(s.symbol)}</b><div class="small dim">${esc(s.name)}</div></td><td class="r">${s.price == null ? "—" : num(s.price, 2)}</td><td class="r ${cls(s.change_pct)}">${pct(s.change_pct)}</td><td class="small">${esc(s.status)}</td><td class="r">${m.pe_ttm == null ? "—" : num(m.pe_ttm, 1)}</td><td class="r">${m.gross_margin_ttm == null ? "—" : "%" + num(m.gross_margin_ttm, 1)}</td><td class="r">${m.revenue_growth_ttm_yoy == null ? "—" : "%" + num(m.revenue_growth_ttm_yoy, 1)}</td><td class="r">${t.mean == null ? "—" : num(t.mean, 2)}</td><td class="small">${s.consensus ? esc(s.consensus.label) : "—"}</td></tr>`; }).join("")}</tbody></table>
   ${d.stocks.some((s) => !s.fundamentals_available) ? `<div class="small dim" style="padding:8px">Çarpan, hedef fiyat ve uzlaşı için .env içine FINNHUB_API_KEY girin; yoksa "—" görünür (uydurulmaz).</div>` : ""}</div>
  <div class="small dim" style="margin:6px 0">${esc(d.note)}</div>
  <div class="grid g2" style="align-items:start;margin-top:12px">
   <div class="card"><h3>Fiyat alarmları</h3><div class="small dim">Eşik KESİLDİĞİNDE bir kez uyarır (Uyarılar'a düşer). Gerçek emir göndermez.</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:8px 0"><select id="pr-sym">${syms.map((x) => `<option>${x}</option>`).join("")}</select><select id="pr-kind"><option value="PRICE_ABOVE">üstüne çıkarsa</option><option value="PRICE_BELOW">altına inerse</option></select><input id="pr-th" type="number" step="any" placeholder="eşik fiyat" style="width:110px"><button class="btn" id="pr-add">Alarm ekle</button></div>
    <table class="tbl"><tbody>${(rl.rules || []).map((r) => `<tr><td><b>${esc(r.symbol)}</b> ${r.kind === "PRICE_ABOVE" ? "üstüne çıkarsa" : "altına inerse"} <b>${num(r.threshold, 2)}</b></td><td class="small dim">tetiklenme ${r.fired || 0}</td><td class="r"><a href="#" data-rd="${r.id}">sil</a></td></tr>`).join("") || `<tr><td class="dim">Alarm yok.</td></tr>`}</tbody></table></div>
   <div class="card"><h3>5 günlük yön modeli · SMA 20/50 testi</h3><div class="small dim">Deneysel; yatırım tavsiyesi değildir. Simüle veride model çalıştırılmaz.</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:8px 0"><select id="ml-sym">${syms.map((x) => `<option>${x}</option>`).join("")}</select><button class="btn" id="ml-run">Modeli çalıştır</button><button class="btn" id="bt-run">Geriye dönük test</button></div><div id="ml-out" class="small dim">Bir hisse seçin.</div></div></div>
  <div class="sec">Küresel haberler</div><div class="card scroll-x"><table class="tbl"><tbody>
   ${(n.news || []).map((x) => `<tr><td class="small">${dt(x.ts)}</td><td><b>${esc(x.symbol)}</b> <a href="${esc(x.link)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a><div class="small dim">${esc(x.publisher)} · ${esc(x.verification)}</div></td><td class="small">${esc(x.sentiment_label)}</td></tr>`).join("") || `<tr><td class="dim">${esc(n.note || "Haber yok")}</td></tr>`}</tbody></table></div>`);
  $("#pr-add").onclick = async () => { try { await api("/price-rules", { method: "POST", body: { symbol: $("#pr-sym").value, kind: $("#pr-kind").value, threshold: +$("#pr-th").value } }); toast("Alarm eklendi", "ok"); pageGlobal(); } catch (e) { toast(e.message, "err"); } };
  document.querySelectorAll("[data-rd]").forEach((a) => (a.onclick = async (ev) => { ev.preventDefault(); await api("/price-rules/" + a.dataset.rd, { method: "DELETE" }); pageGlobal(); }));
  const out = (h) => ($("#ml-out").innerHTML = h);
  $("#ml-run").onclick = async () => { out("çalışıyor…"); try { const r = await api(`/global/stock/${$("#ml-sym").value}/ml`); out(r.available ? `<b>${esc(r.symbol)}</b> · 5 gün yukarı olasılığı (ham): <b>%${num(r.probability_up_5d * 100, 0)}</b><br>test isabeti %${num(r.holdout_accuracy * 100, 0)} · taban (hep çoğunluk) %${num(r.naive_baseline * 100, 0)} · ${r.test_samples} örnek · ${r.beats_baseline ? "tabanı geçiyor" : "<b class=down>tabanı geçmiyor: model faydasız</b>"}<br><span class="dim">${esc(r.interpretation)}</span>` : `<span class="warn">${esc(r.reason)}</span>`); } catch (e) { out(esc(e.message)); } };
  $("#bt-run").onclick = async () => { out("çalışıyor…"); try { const r = await api(`/global/stock/${$("#ml-sym").value}/backtest`); out(r.available ? `<b>${esc(r.symbol)}</b> · ${r.days} gün · strateji ${pct(r.strategy_return_pct)} · al-tut ${pct(r.buy_hold_return_pct)} · en büyük düşüş ${pct(r.max_drawdown_pct)} · ${r.trade_changes} değişim<br><span class="dim">${esc(r.note)}</span>` : esc(r.reason)); } catch (e) { out(esc(e.message)); } };
  state.pageTimer = setTimeout(() => state.route === "#/global" && !document.activeElement?.matches?.("input,select") && pageGlobal(), 30000);
}

async function pageAuto() {
  const [r, rb] = await Promise.all([api("/auto"), api("/robots")]);
  const KIND = { open: ["up", "AÇILDI"], close: ["warn", "KAPANDI"], skip: ["off", "ATLANDI"], info: ["info", "BİLGİ"] };
  setMain(`<div class="page-head"><div><h2>Otomatik Al/Sat · paper</h2><div class="muted">Sinyal giriş bölgesine girince simüle hesapta otomatik alır/satar; stop ve hedefte kapatır. Gerçek emir gönderilmez.</div></div>
  <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn primary" id="rb-quick">Hepsini otomatik kur ve başlat</button><button class="btn ${r.enabled ? "danger" : "primary"}" id="auto-t">${r.enabled ? "Otomatiği kapat" : "Otomatiği aç"}</button></div></div>
  <div class="banner ${r.enabled ? "info" : "sim"}">Otomatik işlem: <b>${r.enabled ? "AÇIK" : "KAPALI"}</b> · risk kapısı, kill switch ve pozisyon limitleri her işlemde geçerli · yalnızca taze ve simüle olmayan veriyle çalışır.</div>
  <div class="tiles"><div class="tile"><div class="t-l">Durum</div><div class="t-v" style="font-size:16px">${bdg(r.enabled ? "on" : "off", r.enabled ? "AÇIK" : "KAPALI")}</div><div class="t-s">mod: paper</div></div>
  <div class="tile"><div class="t-l">Açık pozisyon</div><div class="t-v">${r.open.length}</div><div class="t-s">otomatik + elle</div></div>
  <div class="tile"><div class="t-l">Son işlem sayısı</div><div class="t-v">${r.log.filter((l) => l.kind === "open").length}</div><div class="t-s">kayıtlı açılış</div></div></div>
  <div class="sec">Piyasa robotları · her piyasa ayrı robot, ayrı bakiye</div>
  ${rb.markets.every((m) => m.ledger.state === "unset") ? `<div class="banner sim"><b>Robotlar henüz kurulmadı:</b> her robota sanal bakiye yüklenmeden işlem açmaz. <b>“Hepsini otomatik kur ve başlat”</b> düğmesi bakiyeyi eşit bölüp hepsini başlatır. İşlem; ONAYLI sinyal, taze gerçek veri ve risk kapısı koşulları oluşunca açılır — hemen işlem açmaması normaldir.</div>` : ""}
  <div class="banner ${rb.unallocated < 0 ? "crit" : ""}"><b>Hesap özsermayesi:</b> ${num(rb.equity)} · <b>Robotlara dağıtılan:</b> ${num(rb.allocated)} · <b>Dağıtılabilir kalan:</b> ${num(rb.unallocated)} <span class="dim">— Her robot yalnızca kendisine yüklediğin bakiyeyle işlem açar; bakiyesi bitince veya zarar limitine ulaşınca durur. Pozisyon robot bakiyesinin %${rb.max_position_pct}'ini, işlem başı kayıp %${rb.max_loss_pct}'ini aşmaz.</span></div>
  <div class="grid g2" style="align-items:start;margin-top:12px">
  ${rb.markets.map((m) => { const L = m.ledger, ST = { unset: ["off", "KURULMADI"], off: ["off", "KAPALI"], halted: ["down", "ZARAR LİMİTİ · DURDU"], active: ["up", "AKTİF"] }[L.state];
   return `<div class="card" data-m="${esc(m.market)}"><div style="display:flex;justify-content:space-between;align-items:center;gap:8px"><h3 style="margin:0">${esc(m.name)} robotu</h3>${bdg(ST[0], ST[1])}</div>
   <div class="small dim">${esc(m.currency)}${m.shortable ? "" : " · yalnız AL"} · ${L.open}/${m.max_open} açık pozisyon</div>
   <div class="tiles" style="margin:10px 0"><div class="tile"><div class="t-l">Robot bakiyesi</div><div class="t-v">${num(L.equity)}</div><div class="t-s">yüklenen ${num(L.budget)}</div></div>
    <div class="tile"><div class="t-l">Robot K/Z</div><div class="t-v ${cls(L.realized + L.unrealized)}">${L.realized + L.unrealized > 0 ? "+" : ""}${num(L.realized + L.unrealized)}</div><div class="t-s">kapanan ${num(L.realized)} · açık ${num(L.unrealized)}</div></div>
    <div class="tile"><div class="t-l">Serbest / kullanılan</div><div class="t-v" style="font-size:16px">${num(L.free, 0)} / ${num(L.used, 0)}</div><div class="t-s">kayıp %${num(L.loss_pct, 1)} / limit %${m.max_dd}</div></div></div>
   <div class="grid g2" style="gap:8px">
    <label class="small">Bakiye (yüklenecek tutar)<input data-k="budget" type="number" min="0" step="any" value="${m.budget}" style="width:100%"></label>
    <label class="small">Vade<select data-k="horizon" style="width:100%">${[["short", "Kısa (15 dk)"], ["mid", "Orta (1 saat)"], ["long", "Uzun (1 gün)"], ["all", "Hepsi"]].map(([v, n]) => `<option value="${v}" ${m.horizon === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    <label class="small">İşlem büyüklüğü kuralı<select data-k="size_mode" style="width:100%">${[["risk", "Risk % (sistem hesaplar)"], ["fixed", "Sabit tutar"], ["pct", "Robot bakiyesinin %'si"]].map(([v, n]) => `<option value="${v}" ${m.size_mode === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    <label class="small">Değer <span class="dim">(${m.size_mode === "fixed" ? esc(m.currency) : "%"})</span><input data-k="size_value" type="number" step="any" min="0" value="${m.size_value}" style="width:100%"></label>
    <label class="small">En çok açık pozisyon<input data-k="max_open" type="number" min="1" max="20" value="${m.max_open}" style="width:100%"></label>
    <label class="small">Maks. zarar % (aşınca durur)<input data-k="max_dd" type="number" min="5" max="90" value="${m.max_dd}" style="width:100%"></label></div>
   <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px"><button class="btn primary" data-save="${esc(m.market)}">${L.state === "unset" ? "Robotu kur ve başlat" : "Ayarları kaydet"}</button>
    ${L.state !== "unset" ? `<button class="btn" data-toggle="${esc(m.market)}" data-on="${m.enabled ? 0 : 1}">${m.enabled ? "Duraklat" : "Başlat"}</button><button class="btn" data-topup="${esc(m.market)}">+ Bakiye yükle</button>` : ""}</div></div>`; }).join("")}</div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;margin:12px 0"><button class="btn" id="rb-all-on">Tüm robotları başlat</button><button class="btn" id="rb-all-off">Tüm robotları durdur</button></div>
  <div class="sec">Açık pozisyonlar</div>
  <div class="card scroll-x">${r.open.length ? `<table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Giriş</th><th class="r">Stop</th><th class="r">Hedef</th><th class="r">Miktar</th><th>Vade</th></tr></thead><tbody>${r.open.map((p) => `<tr><td><b>${esc(p.symbol)}</b><div class="small muted">${esc(p.market)}</div></td><td>${bdg(p.side === "long" ? "up" : "down", p.side === "long" ? "AL" : "SAT")}</td><td class="r mono">${price(p.entry)}</td><td class="r mono down">${price(p.stop)}</td><td class="r mono up">${price(p.target)}</td><td class="r mono">${num(p.qty, 4)}</td><td>${p.robot ? esc(p.robot.horizon) + " · " + ({ risk: "risk %", fixed: "sabit", pct: "özsermaye %" }[p.robot.mode] || "") : "elle"}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">Açık pozisyon yok.</div>`}</div>
  <div class="sec">Karar günlüğü</div>
  <div class="card">${r.log.length ? r.log.slice(0, 30).map((l) => { const k = KIND[l.kind] || KIND.info; return `<div class="chk w"><span>${bdg(k[0], k[1])}</span><div>${esc(l.msg)}<div class="d">${new Date(l.ts * 1000).toLocaleString("tr-TR")}</div></div></div>`; }).join("") : `<div class="muted">Henüz kayıt yok. Gerçek veri akarken ve bir sinyal giriş bölgesine girince burada görünür.</div>`}</div>`);
  const rbSend = async (body, msg) => { try { await api("/robots/config", { method: "POST", body }); toast(msg || "Robot ayarı kaydedildi", "ok"); pageAuto(); } catch (e) { toast(e.message, "err"); } };
  document.querySelectorAll("[data-save]").forEach((bt) => (bt.onclick = () => {
    const card = bt.closest("[data-m]"), body = { market: bt.dataset.save, enabled: true };
    card.querySelectorAll("[data-k]").forEach((el) => { body[el.dataset.k] = el.type === "number" ? +el.value : el.value; });
    if (!(body.budget > 0)) return toast("Önce robota yüklenecek bakiyeyi yaz", "err");
    rbSend(body, "Robot kuruldu / güncellendi");
  }));
  document.querySelectorAll("[data-toggle]").forEach((bt) => (bt.onclick = () => rbSend({ market: bt.dataset.toggle, enabled: bt.dataset.on === "1" }, bt.dataset.on === "1" ? "Robot başladı" : "Robot duraklatıldı")));
  document.querySelectorAll("[data-topup]").forEach((bt) => (bt.onclick = () => {
    const m = rb.markets.find((x) => x.market === bt.dataset.topup), v = parseFloat(prompt(`${m.name} robotuna eklenecek bakiye (${m.currency}):`, "1000"));
    if (v > 0) rbSend({ market: m.market, budget: m.budget + v }, "Bakiye yüklendi");
  }));
  $("#rb-quick").onclick = async () => { try { await api("/robots/quickstart", { method: "POST", body: {} }); toast("Robotlar kuruldu ve başlatıldı (paper)", "ok"); pageAuto(); } catch (e) { toast(e.message, "err"); } };
  $("#rb-all-on").onclick = () => rbSend({ market: "*", enabled: true }, "Kurulu robotlar başlatıldı");
  $("#rb-all-off").onclick = () => rbSend({ market: "*", enabled: false }, "Tüm robotlar durduruldu");
  document.querySelectorAll('[data-m] [data-k="size_mode"]').forEach((el) => { el.onchange = () => { el.closest("[data-m]").querySelector('[data-k="size_value"]').value = { risk: 0.5, fixed: 1000, pct: 2 }[el.value]; }; });
  $("#auto-t").onclick = async () => { try { await api("/auto/toggle", { method: "POST", body: { enabled: !r.enabled } }); toast(r.enabled ? "Otomatik kapatıldı" : "Otomatik açıldı", "ok"); pageAuto(); } catch (e) { toast(e.message, "err"); } };
  state.pageTimer = setTimeout(() => state.route === "#/auto" && !document.activeElement?.closest("[data-m]") && pageAuto(), 8000);
}

async function pageNotify() {
  const r = await api("/notify"), on = r.channels.length > 0, names = { telegram: "Telegram", whatsapp_callmebot: "WhatsApp (CallMeBot)", whatsapp_twilio: "WhatsApp (Twilio)" };
  setMain(`<div class="page-head"><div><h2>Telefon bildirimleri</h2><div class="muted">Sinyal uyarıları (giriş bölgesi, hedef, stop) ve anahtar kelimeli önemli haberler, sunucudan telefonuna otomatik gönderilir.</div></div></div>
  <div class="grid g2" style="align-items:start"><div class="card"><h3>Durum</h3>
    ${on ? `<div class="chk"><span class="up">●</span><div>Açık kanallar: <b>${r.channels.map((c) => esc(names[c] || c)).join(", ")}</b></div></div>
    <div class="chk"><span>·</span><div>Gönderilen: <b>${r.status.sent}</b> · atlanan (saatlik sınır): ${r.status.skipped} · saatlik üst sınır: ${r.max_per_hour}</div></div>
    ${r.status.errors.length ? `<div class="banner crit">Son hatalar: ${r.status.errors.map(esc).join("; ")}</div>` : ""}
    <button class="btn primary" id="nt-test" style="margin-top:10px">Test mesajı gönder</button> <span id="nt-res" class="small"></span>`
    : `<div class="banner info">Hiçbir kanal ayarlı değil. Sağdaki adımlardan birini <b>.env</b> dosyasına yazıp sunucuyu yeniden başlat.</div>`}
    <h3 style="margin-top:16px">Ne gönderilir?</h3><ul class="ev"><li>Sinyal uyarıları: ${r.signals ? "açık" : "kapalı"}</li><li>Haberler: ${r.news ? "açık, yalnızca şu kelimeleri içerenler" : "kapalı"}</li></ul><div class="small dim">${r.keywords.map(esc).join(", ")}</div>
    ${r.recent.length ? `<h3 style="margin-top:16px">Son gönderilenler</h3>${r.recent.slice().reverse().map((m) => `<div class="small" style="margin:6px 0"><span class="muted">${dt(m.ts)}</span> ${esc(m.text)}</div>`).join("")}` : ""}</div>
  <div class="card"><h3>Kurulum (en kolayı: Telegram)</h3><ol class="ev"><li>Telegram'da <b>@BotFather</b> → /newbot → adım adım bot oluştur, verdiği <b>token</b>'ı kopyala.</li><li>Yeni botuna bir mesaj yaz, sonra tarayıcıda <span class="mono">api.telegram.org/bot&lt;TOKEN&gt;/getUpdates</span> aç; <b>chat id</b> sayısını bul.</li><li><span class="mono">.env</span>: <span class="mono">TELEGRAM_BOT_TOKEN=...</span> ve <span class="mono">TELEGRAM_CHAT_ID=...</span></li></ol>
    <h3 style="margin-top:14px">WhatsApp</h3><ul class="ev"><li><b>CallMeBot</b> (kişisel, ücretsiz, resmî değil): callmebot.com'dan WhatsApp için API anahtarı al; <span class="mono">CALLMEBOT_PHONE=+90...</span> ve <span class="mono">CALLMEBOT_APIKEY=...</span></li><li><b>Twilio</b> (resmî, ücretli): <span class="mono">TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM, WHATSAPP_TO</span></li></ul>
    <div class="small dim" style="margin-top:10px">Anahtarlar yalnızca sunucudaki .env dosyasında durur; ekranda veya kayıtta görünmez.</div></div></div>`);
  const b = $("#nt-test"); if (b) b.onclick = async () => { b.disabled = true; try { const t = await api("/notify/test", { method: "POST", body: {} }); $("#nt-res").textContent = Object.entries(t.result).map(([k, v]) => (names[k] || k) + ": " + v).join(" · "); } catch (e) { $("#nt-res").textContent = e.message; } b.disabled = false; };
}

/* ---------------------------------------------------------------- canlı haberler */
state.news = []; state.newsSrc = ""; state.newsQ = "";
function newsRow(n, fresh) {
  const age = Math.max(0, Math.floor(Date.now() / 1000 - n.ts)), a = age < 60 ? age + " sn önce" : age < 3600 ? Math.floor(age / 60) + " dk önce" : age < 86400 ? Math.floor(age / 3600) + " sa önce" : dt(n.ts);
  return `<a class="news-i ${fresh ? "fresh" : ""}" href="${esc(n.link)}" target="_blank" rel="noopener noreferrer"><div class="nt">${esc(n.title)}</div><div class="small muted"><b>${esc(n.source)}</b> · ${a}${n.summary ? " · " + esc(n.summary.slice(0, 140)) : ""}</div></a>`;
}
async function pageNews() {
  state.newsUnread = 0;
  const r = await api("/live-news?limit=150"); state.news = r.items;
  const bad = r.sources.filter((s) => !s.ok);
  setMain(`<div class="page-head"><div><h2>Canlı haberler</h2><div class="muted">Halka açık RSS kaynakları, her ${r.poll_sec} sn yoklanır; yeni haber çıkar çıkmaz bu listeye anında düşer (sayfayı yenilemeye gerek yok). Başlıklar doğrulanmamıştır ve karar puanına girmez.</div></div></div>
  <div class="form-row"><label>Kaynak<select id="n-src"><option value="">Hepsi</option>${r.configured.map((n) => `<option>${esc(n)}</option>`).join("")}</select></label><label>Ara<input id="n-q" placeholder="ör. bitcoin, Fed, altın" style="width:220px"></label></div>
  <div class="grid g2" style="margin-top:10px;align-items:start"><div class="card" style="padding:6px"><div id="news-list"></div></div>
  <div class="card"><h3>Kaynak durumu</h3>${r.sources.length ? r.sources.map((s) => `<div class="chk"><span class="${s.ok ? "up" : "down"}">${s.ok ? "●" : "✖"}</span><div>${esc(s.name)}<div class="d">${s.ok ? s.count + " haber · " + s.ms + " ms" : esc(s.error || "erişilemedi")}</div></div></div>`).join("") : `<div class="muted">İlk yoklama sürüyor, birkaç saniye sonra yenileyin.</div>`}
  ${bad.length === r.sources.length && r.sources.length ? `<div class="banner crit" style="margin-top:10px">Hiçbir kaynağa erişilemedi. İnternet/güvenlik duvarını kontrol edin; haber uydurulmaz.</div>` : ""}</div></div>`);
  const draw = () => { const rows = state.news.filter((n) => (!state.newsSrc || n.source === state.newsSrc) && (!state.newsQ || (n.title + " " + n.summary).toLowerCase().includes(state.newsQ))); const el = $("#news-list"); if (el) el.innerHTML = rows.length ? rows.map((n) => newsRow(n, false)).join("") : `<div class="muted" style="padding:12px">Haber yok.</div>`; };
  state.drawNews = draw; draw();
  $("#n-src").onchange = (e) => { state.newsSrc = e.target.value; draw(); }; $("#n-q").oninput = (e) => { state.newsQ = e.target.value.toLowerCase(); draw(); };
}
function onNews(n) {
  if (state.news.some((x) => x.id === n.id)) return; state.news.unshift(n); state.news = state.news.slice(0, 300);
  if (state.route === "#/news" && $("#news-list") && (!state.newsSrc || n.source === state.newsSrc)) { $("#news-list").insertAdjacentHTML("afterbegin", newsRow(n, true)); }
  else if (state.route !== "#/news") { state.newsUnread = (state.newsUnread || 0) + 1; }
}

/* ---------------------------------------------------------------- portfolio */
async function pagePortfolio() {
  const r = await api("/paper/account"); const a = r.account;
  setMain(`<div class="page-head"><div><h2>Portföy (paper)</h2><div class="muted">Simüle edilmiş hesap · gerçek para yok · komisyon/spread/kayma dahil</div></div></div>
  ${r.kill_switch.active ? `<div class="banner crit"><b>KILL SWITCH AKTİF:</b> ${esc(r.kill_switch.reason)}</div>` : ""}
  <div class="grid g4"><div class="card kpi"><div class="l">Özsermaye</div><div class="v mono">${num(a.equity)}</div></div><div class="card kpi"><div class="l">Gerçekleşen K/Z</div><div class="v mono ${cls(a.realized_pnl)}">${num(a.realized_pnl)}</div></div>
  <div class="card kpi"><div class="l">Gerçekleşmemiş K/Z</div><div class="v mono ${cls(a.unrealized_pnl)}">${num(a.unrealized_pnl)}</div></div><div class="card kpi"><div class="l">Ödenen maliyet</div><div class="v mono">${num(a.fees_paid)}</div><div class="small muted">kazanma oranı ${a.win_rate == null ? "—" : num(a.win_rate, 0) + "%"} (${a.closed_count} işlem)</div></div></div>
  <div class="card" style="margin-top:14px"><h3>Açık pozisyonlar</h3>${a.open_positions.length ? `<div class="scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Miktar</th><th class="r">Giriş</th><th class="r">Güncel</th><th class="r">Stop</th><th class="r">Hedef</th><th class="r">K/Z</th><th></th></tr></thead><tbody>${a.open_positions.map((p) => `<tr><td><b>${esc(p.symbol)}</b><div class="small muted">${esc(p.name)} · karar #${esc(p.decision_id)}</div></td><td>${p.side === "long" ? "AL" : "SAT"}</td><td class="r mono">${num(p.qty, 4)}</td><td class="r mono">${price(p.entry)}</td><td class="r mono">${price(p.mark)}</td><td class="r mono down">${price(p.stop)}</td><td class="r mono up">${price(p.target)}</td><td class="r mono ${cls(p.unrealized)}">${num(p.unrealized)} <span class="small">(${pct(p.unrealized_pct)})</span></td><td><button class="btn small" data-close="${p.id}">Kapat</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="muted">Açık pozisyon yok. Bir varlığın analiz sayfasından, kurallardan geçen bir sinyali onaylayarak paper işlem açabilirsin.</div>`}</div>
  <div class="card" style="margin-top:14px"><h3>Kapanan işlemler</h3>${r.closed.length ? `<div class="scroll-x"><table class="tbl"><thead><tr><th>Varlık</th><th>Yön</th><th class="r">Giriş</th><th class="r">Çıkış</th><th class="r">K/Z (net)</th><th>Neden</th><th>Kapanış</th></tr></thead><tbody>${r.closed.map((p) => `<tr><td><b>${esc(p.symbol)}</b></td><td>${p.side === "long" ? "AL" : "SAT"}</td><td class="r mono">${price(p.entry)}</td><td class="r mono">${price(p.exit)}</td><td class="r mono ${cls(p.pnl)}">${num(p.pnl)}</td><td class="small">${esc(p.reason)}</td><td class="small muted">${dt(p.closed_ts)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="muted">Henüz kapanmış işlem yok.</div>`}</div>`);
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = async () => { try { await api("/paper/close/" + b.dataset.close, { method: "POST" }); toast("Pozisyon kapatıldı", "ok"); pagePortfolio(); } catch (e) { toast(e.message, "err"); } }));
}

/* ---------------------------------------------------------------- backtest */
async function pageBacktest() {
  const opts = state.markets.map((m) => m.instruments.map((i) => `<option value="${esc(m.id)}|${esc(i.symbol)}">${esc(m.short)} · ${esc(i.symbol)} ${esc(i.name)}</option>`).join("")).join("");
  setMain(`<div class="page-head"><div><h2>Backtest & doğrulama</h2><div class="muted">Sinyal mum kapanışında üretilir, işlem sonraki mumun açılışında maliyetlerle dolar (geleceği bilme yok). Walk-forward + Monte Carlo ile birlikte.</div></div></div>
  <div class="card"><div class="form-row"><label style="min-width:240px">Varlık<select id="bt-sym">${opts}</select></label><label>Zaman dilimi<select id="bt-tf"><option>1h</option><option>1d</option></select></label>
  <label>Giriş eşiği<input id="bt-th" type="number" step="0.05" min="0.05" max="0.9" value="0.30" style="width:90px"></label><label>Stop (ATR)<input id="bt-st" type="number" step="0.25" min="0.5" max="6" value="2" style="width:90px"></label>
  <label>Hedef (R)<input id="bt-tr" type="number" step="0.25" min="0.5" max="8" value="2.5" style="width:90px"></label><label>İşlem riski %<input id="bt-rk" type="number" step="0.05" min="0.05" max="3" value="0.5" style="width:90px"></label><button class="btn primary" id="bt-run">Çalıştır</button></div></div>
  <div id="bt-out" style="margin-top:14px"></div>`);
  $("#bt-run").onclick = async () => {
    const [market, symbol] = $("#bt-sym").value.split("|"); $("#bt-out").innerHTML = `<div class="skeleton"></div>`; $("#bt-run").disabled = true;
    try {
      const r = await api("/backtest", { method: "POST", body: { market, symbol, timeframe: $("#bt-tf").value, entry_th: $("#bt-th").value, stop_atr: $("#bt-st").value, target_r: $("#bt-tr").value, risk_pct: $("#bt-rk").value } });
      const m = r.result.metrics, wf = r.walk_forward, mc = r.monte_carlo;
      const tile = (l, v, c = "") => `<div class="card kpi"><div class="l">${l}</div><div class="v mono ${c}">${v}</div></div>`;
      $("#bt-out").innerHTML = `${r.warnings.map((w) => `<div class="banner ${r.simulated && w.includes("SİMÜLASYON") ? "sim" : "info"}">${esc(w)}</div>`).join("")}
      <div class="grid g4">${tile("Toplam getiri", pct(m.total_return_pct), cls(m.total_return_pct))}${tile("Al-tut getirisi", pct(m.buy_hold_return_pct), cls(m.buy_hold_return_pct))}${tile("Maks. düşüş", num(m.max_drawdown_pct) + "%")}${tile("Sharpe", num(m.sharpe))}${tile("İşlem sayısı", m.trades)}${tile("Kazanma oranı", m.win_rate_pct == null ? "—" : num(m.win_rate_pct, 0) + "%")}${tile("Profit factor", m.profit_factor == null ? "—" : num(m.profit_factor))}${tile("Beklenti (R)", m.expectancy_r == null ? "—" : num(m.expectancy_r), cls(m.expectancy_r))}</div>
      <div class="card" style="margin-top:14px"><h3>Özsermaye eğrisi · ${r.bars} mum</h3><canvas id="bt-eq" height="240"></canvas><div class="small muted" style="margin-top:6px">Ödenen toplam komisyon+spread+kayma: ${num(m.fees_paid, 0)}</div></div>
      <div class="grid g2" style="margin-top:14px"><div class="card"><h3>Walk-forward (görülmemiş veri)</h3>${wf.ok ? `${wf.overfit_warning ? `<div class="banner crit">${esc(wf.overfit_warning)}</div>` : ""}<table class="tbl"><thead><tr><th>Kat</th><th>Seçilen parametre</th><th class="r">Eğitim Sharpe</th><th class="r">Test getiri</th><th class="r">Test Sharpe</th><th class="r">İşlem</th></tr></thead><tbody>${wf.folds.map((f) => `<tr><td>${f.fold}</td><td class="small">eşik ${f.params.entry_th} · stop ${f.params.stop_atr} ATR</td><td class="r mono">${num(f.train_sharpe)}</td><td class="r mono ${cls(f.test_return_pct)}">${pct(f.test_return_pct)}</td><td class="r mono">${num(f.test_sharpe)}</td><td class="r mono">${f.test_trades}</td></tr>`).join("")}</tbody></table><div class="small muted" style="margin-top:8px">Kârlı kat: ${wf.summary.folds_profitable}/${wf.summary.folds} · ortalama test getirisi ${pct(wf.summary.mean_oos_return_pct)}</div>` : `<div class="muted">${esc(wf.note)}</div>`}</div>
      <div class="card"><h3>Monte Carlo (işlem sırası bootstrap)</h3>${mc.ok ? `<dl class="kv"><dt>Getiri %5 / %50 / %95</dt><dd>${pct(mc.final_return_pct.p5, 1)} / ${pct(mc.final_return_pct.p50, 1)} / ${pct(mc.final_return_pct.p95, 1)}</dd><dt>Zarar olasılığı</dt><dd>${num(mc.prob_loss_pct, 0)}%</dd><dt>Maks. düşüş (medyan / %95)</dt><dd>${num(mc.max_drawdown_pct.p50, 1)}% / ${num(mc.max_drawdown_pct.p95, 1)}%</dd><dt>Düşüş > %${mc.dd_limit} olasılığı</dt><dd>${num(mc.prob_drawdown_over_limit_pct, 0)}%</dd></dl><div class="small dim" style="margin-top:8px">${esc(mc.note)}</div>` : `<div class="muted">${esc(mc.note)}</div>`}</div></div>
      <div class="card" style="margin-top:14px"><h3>Son işlemler</h3><div class="scroll-x"><table class="tbl"><thead><tr><th>Giriş</th><th>Yön</th><th class="r">Giriş fiyatı</th><th class="r">Çıkış</th><th class="r">K/Z</th><th class="r">R</th><th>Neden</th></tr></thead><tbody>${r.result.trades_list.slice(-25).reverse().map((t) => `<tr><td class="small">${dt(t.entry_ts)}</td><td>${t.side === "long" ? "AL" : "SAT"}</td><td class="r mono">${price(t.entry)}</td><td class="r mono">${price(t.exit)}</td><td class="r mono ${cls(t.pnl)}">${num(t.pnl)}</td><td class="r mono">${t.r_multiple == null ? "—" : num(t.r_multiple)}</td><td class="small">${esc(t.reason)}</td></tr>`).join("")}</tbody></table></div></div>`;
      drawLine($("#bt-eq"), r.result.equity, { base: r.result.params.initial, color: m.total_return_pct >= 0 ? "#22c55e" : "#ef4444" });
    } catch (e) { $("#bt-out").innerHTML = `<div class="banner crit">${esc(e.message)}</div>`; } finally { $("#bt-run").disabled = false; }
  };
}

/* ---------------------------------------------------------------- strateji kütüphanesi */
async function pageStrategies() {
  const opts = state.markets.map((m) => m.instruments.map((i) => `<option value="${esc(m.id)}|${esc(i.symbol)}">${esc(m.short)} · ${esc(i.symbol)} ${esc(i.name)}</option>`).join("")).join("");
  setMain(`<div class="page-head"><div><h2>Strateji Kütüphanesi</h2><div class="muted">16 klasik strateji (SMA/EMA, MACD, Turtle, SuperTrend, Ichimoku, RSI, Bollinger…) gerçek veride test edilir. Parametre eğitim diliminde seçilir, sıralama görülmemiş test diliminde yapılır; maliyet dahildir.</div></div></div>
  <div class="card"><div class="form-row"><label style="min-width:240px">Varlık<select id="st-sym">${opts}</select></label><label>Zaman dilimi<select id="st-tf"><option value="1d">1d</option><option value="1h">1h</option></select></label>
  <label>Maliyet % (değişim başına)<input id="st-cost" type="number" step="0.02" min="0" max="2" value="0.1" style="width:90px"></label><button class="btn primary" id="st-run">Stratejileri yarıştır</button></div></div>
  <div id="st-out" style="margin-top:14px"></div>`);
  $("#st-run").onclick = async () => {
    const [market, symbol] = $("#st-sym").value.split("|"); $("#st-out").innerHTML = `<div class="skeleton"></div>`; $("#st-run").disabled = true;
    try {
      const r = await api("/strategies/evaluate", { method: "POST", body: { market, symbol, timeframe: $("#st-tf").value, cost_pct: $("#st-cost").value } });
      const bh = r.buy_hold_test;
      const spark = (c) => { if (!c || c.length < 2) return ""; const mn = Math.min(...c), mx = Math.max(...c), w = 110, h = 28; const pts = c.map((v, i) => `${(i / (c.length - 1) * w).toFixed(1)},${(h - (v - mn) / ((mx - mn) || 1) * h).toFixed(1)}`).join(" "); return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${c[c.length - 1] >= 1 ? "#0ecb81" : "#f6465d"}" stroke-width="1.6" points="${pts}"/></svg>`; };
      $("#st-out").innerHTML = `${r.warnings.map((w) => `<div class="banner ${w.includes("SİMÜLASYON") ? "sim" : "info"}">${esc(w)}</div>`).join("")}
      <div class="small muted" style="margin:6px 0">${esc(symbol)} · ${esc(r.source)} · ${r.bars} mum (eğitim ${r.train_bars} / test ${r.test_bars}) · Al-tut (test): <b class="${cls(bh.return_pct)}">${pct(bh.return_pct)}</b>, maks. düşüş ${num(bh.max_dd_pct)}%</div>
      <div class="card"><div class="scroll-x"><table class="tbl"><thead><tr><th>#</th><th>Strateji</th><th>Seçilen parametre</th><th class="r">Test getiri</th><th class="r">Test Sharpe</th><th class="r">Maks. düşüş</th><th class="r">İşlem</th><th class="r">Kazanma</th><th>Eğri</th><th>Şimdi</th><th>Not</th></tr></thead><tbody>
      ${r.strategies.map((x) => { const t = x.test; return `<tr><td>${x.rank}</td><td><b>${esc(x.name)}</b><div class="small dim">${esc(x.category)} · ${esc(x.desc)}</div></td><td class="small mono">${Object.entries(x.params).map(([k, v]) => `${k}=${v}`).join(" ")}</td><td class="r mono ${cls(t.return_pct)}">${pct(t.return_pct)}</td><td class="r mono">${num(t.sharpe)}</td><td class="r mono">${num(t.max_dd_pct)}%</td><td class="r mono">${t.trades ?? 0}</td><td class="r mono">${t.win_rate_pct == null ? "—" : num(t.win_rate_pct, 0) + "%"}</td><td>${spark(x.curve)}</td><td><span class="tag ${x.now === "AL" ? "ok" : "info"}">${x.now}</span></td><td class="small">${x.beats_buy_hold ? `<span class="up">al-tutu geçti</span>` : `<span class="dim">al-tutun altında</span>`}${x.reliable ? "" : ` <span class="warn">az işlem</span>`}${x.overfit ? ` <span class="warn">aşırı uyum şüphesi</span>` : ""}</td></tr>`; }).join("")}</tbody></table></div></div>
      <div class="small dim" style="margin-top:8px">“Şimdi” sütunu stratejinin son mumdaki durumudur; bu bir yatırım tavsiyesi değil, sanal analizdir. Az işlemli veya eğitimde iyi/testte kötü stratejilere güvenmeyin.</div>`;
    } catch (e) { $("#st-out").innerHTML = `<div class="banner crit">${esc(e.message)}</div>`; } finally { $("#st-run").disabled = false; }
  };
}

/* ---------------------------------------------------------------- intel */
async function pageIntel() {
  const [n, a] = await Promise.all([api("/news"), api("/analysts")]);
  const badge = (s) => `<span class="tag ${s === "corroborated" ? "ok" : s === "stale" ? "info" : "warn"}">${s === "corroborated" ? "DOĞRULANDI" : s === "stale" ? "ESKİ" : "DOĞRULANMADI"}</span>`;
  setMain(`<div class="page-head"><div><h2>Haber & Analist İstihbaratı</h2><div class="muted">Yalnızca bağımsız kaynakla doğrulanan haberler karara etki eder. Haber tonu şimdilik anahtar-kelime tabanlıdır.</div></div></div>
  <div class="grid g2"><div class="card"><h3>Haber akışı</h3>${n.news.length ? n.news.slice(0, 30).map((x) => `<div class="news-i">${badge(x.status)} ${x.demo ? `<span class="tag info">DEMO</span>` : ""} <span class="small muted">${esc(x.domain)} · ${num(x.age_hours, 0)} sa önce · ton <span class="${cls(x.sentiment)}">${num(x.sentiment)}</span></span><div style="margin-top:4px">${esc(x.title)}</div><div class="small dim">${esc((x.symbols || []).join(", "))}</div></div>`).join("") : `<div class="muted">Haber yok. Swagger'dan (/docs) RSS kaynağı ekleyip POST /v1/intelligence/news/ingest çalıştırın.</div>`}</div>
  <div><div class="card"><h3>Analist itibar sıralaması</h3><table class="tbl"><thead><tr><th>Analist</th><th class="r">Tahmin</th><th class="r">Doğruluk</th><th class="r">Ağırlık</th></tr></thead><tbody>${a.analysts.map((x) => `<tr><td>${esc(x.name)} ${x.demo ? `<span class="tag info">DEMO</span>` : ""}</td><td class="r mono">${x.resolved}</td><td class="r mono">${x.raw_accuracy_pct == null ? "—" : num(x.raw_accuracy_pct, 0) + "%"} <span class="small dim">(daraltılmış ${num(x.shrunk_accuracy_pct, 0)}%)</span></td><td class="r mono">${num(x.weight)}</td></tr>`).join("")}</tbody></table><div class="small dim" style="margin-top:8px">${esc(a.note)}</div></div>
  <div class="card" style="margin-top:14px"><h3>Temel veri girişi (Temel Analiz motoru)</h3><form id="fund-form" class="form-row"><label>Sembol<input id="fd-sym" placeholder="ASELS" required style="width:100px"></label>${[["pe", "F/K"], ["pb", "PD/DD"], ["ev_ebitda", "FD/FAVÖK"], ["debt_equity", "Borç/Öz"], ["roe", "ROE %"], ["rev_growth", "Büyüme %"], ["net_margin", "Net marj %"], ["fcf_yield", "FCF verimi %"]].map(([k, l]) => `<label style="min-width:90px">${l}<input data-f="${k}" type="number" step="any" style="width:90px"></label>`).join("")}<button class="btn primary">Kaydet</button></form><div class="small dim" style="margin-top:6px">Veriyi lisanslı bir kaynaktan girin; boş alanlar kullanılmaz. Eşikler sektörden bağımsızdır (basitleştirme).</div></div></div></div>`);
  $("#fund-form").onsubmit = async (e) => { e.preventDefault(); const body = { symbol: $("#fd-sym").value, source: "manuel giriş" }; document.querySelectorAll("[data-f]").forEach((i) => i.value !== "" && (body[i.dataset.f] = i.value)); try { await api("/fundamentals", { method: "PUT", body }); toast("Temel veri kaydedildi", "ok"); } catch (er) { toast(er.message, "err"); } };
}

/* ---------------------------------------------------------------- risk */
async function pageRisk() {
  const [r, rules, mon] = await Promise.all([api("/risk/status"), api("/rules"), api("/monitor")]); state.limits = r.limits; const k = r.kill_switch, L = r.limits, a = r.account;
  setMain(`<div class="page-head"><div><h2>Risk & Çalışma Kuralları</h2><div class="muted">Risk kapısı, her işlemden önce çalışan son kontrol noktasıdır.</div></div></div>
  <div class="grid g2"><div class="card"><h3>Kill Switch</h3><div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><span class="pill ${k.active ? "kill-on" : "kill-off"}">${k.active ? "AKTİF — yeni işlem yok" : "Kapalı"}</span>${k.active ? `<span class="small muted">${esc(k.reason)} · ${k.tripped_ts ? ago(k.tripped_ts) : ""}</span>` : ""}</div>
    <div style="margin-top:12px;display:flex;gap:10px">${k.active ? `<button class="btn" id="ks-reset">Sıfırla (yalnızca insan)</button>` : `<button class="btn danger" id="ks-trip">Acil durdur</button>`}</div>
    <div class="small dim" style="margin-top:10px">Günlük zarar ve toplam düşüş limitleri aşılırsa sistem kendiliğinden durur; yeniden başlatmayı yalnızca sen yaparsın.</div></div>
  <div class="card"><h3>Limitler</h3><dl class="kv"><dt>İşlem başına risk</dt><dd>%${L.risk_per_trade_pct}</dd><dt>Maks. pozisyon büyüklüğü</dt><dd>%${L.max_position_pct}</dd><dt>Günlük zarar limiti</dt><dd>%${L.max_daily_loss_pct} <span class="${cls(-a.day_pnl_pct)}">(bugün ${pct(a.day_pnl_pct)})</span></dd><dt>Toplam düşüş limiti</dt><dd>%${L.max_drawdown_pct} <span class="small">(şimdi ${num(a.drawdown_pct)}%)</span></dd><dt>Maks. açık pozisyon</dt><dd>${L.max_open_positions}</dd><dt>Piyasa yoğunlaşma sınırı</dt><dd>%${L.max_market_exposure_pct}</dd><dt>Min. maliyet sonrası ödül/risk</dt><dd>${L.min_net_reward_risk}</dd><dt>Min. güven</dt><dd>%${Math.round(L.min_confidence * 100)}</dd></dl><div class="small dim" style="margin-top:8px">Limitleri .env dosyasından değiştirebilirsin.</div></div></div>
  <div class="card" style="margin-top:14px"><h3>Robotun 10 çalışma kuralı</h3>${rules.rules.map((x) => `<div class="chk"><span class="up">✔</span><div>${x.no}. ${esc(x.text)}<div class="d">${esc(x.where)} · ${esc(x.status)}</div></div></div>`).join("")}</div>
  <div class="card" style="margin-top:14px"><h3>İzleyici (7/24 tarama)</h3><dl class="kv"><dt>Durum</dt><dd>${mon.monitor?.running ? "çalışıyor" : "durdu"}</dd><dt>Son tarama</dt><dd>${mon.monitor?.last_scan_ts ? ago(mon.monitor.last_scan_ts) : "—"}</dd><dt>Veri modu</dt><dd>${esc(mon.data_mode)}</dd></dl>${(mon.monitor?.errors || []).map((e) => `<div class="small warn">${esc(e)}</div>`).join("")}<button class="btn" id="scan-now" style="margin-top:10px">Şimdi tara</button>
  <hr style="border:0;border-top:1px solid var(--line);margin:16px 0"><button class="btn danger small" id="acct-reset">Paper hesabı sıfırla</button></div>`);
  const on = (id, fn) => { const b = $(id); if (b) b.onclick = fn; };
  on("#ks-trip", async () => { await api("/risk/kill/trip", { method: "POST", body: { reason: "Kullanıcı acil durdurdu" } }); toast("Kill switch devrede", "ok"); refreshBadges(); pageRisk(); });
  on("#ks-reset", async () => { try { await api("/risk/kill/reset", { method: "POST" }); toast("Kill switch sıfırlandı", "ok"); refreshBadges(); pageRisk(); } catch (e) { toast(e.message, "err"); } });
  on("#scan-now", async (e) => { e.target.disabled = true; try { await api("/monitor/scan", { method: "POST" }); toast("Tarama tamamlandı", "ok"); pageRisk(); } catch (er) { toast(er.message, "err"); e.target.disabled = false; } });
  on("#acct-reset", () => { modal(`<h2>Paper hesabı sıfırla</h2><p class="muted">Tüm paper pozisyonlar ve K/Z geçmişi silinir. Devam etmek için <b>SIFIRLA</b> yaz.</p><input id="rs-in" style="width:100%"><div style="display:flex;gap:10px;margin-top:14px"><button class="btn danger" id="rs-ok">Sıfırla</button><button class="btn" id="rs-no">Vazgeç</button></div>`); $("#rs-no").onclick = closeModal; $("#rs-ok").onclick = async () => { try { await api("/paper/reset", { method: "POST", body: { confirm: $("#rs-in").value } }); closeModal(); toast("Hesap sıfırlandı", "ok"); refreshBadges(); pageRisk(); } catch (e) { toast(e.message, "err"); } }; });
}

/* ---------------------------------------------------------------- canlı akış (SSE, fetch ile) */
function streamPill() {
  if (window.__DEMO) return "";
  const t = state.lastTick ? new Date(state.lastTick * 1000).toLocaleTimeString("tr-TR") : "";
  return state.streamOk ? "" : `<span class="pill sim" title="Akış kopuk, yeniden bağlanıyor">○ akış yok</span>`;
}
function patchPrices(prices) {
  Object.entries(prices || {}).forEach(([k, v]) => {
    document.querySelectorAll(`[data-px="${CSS.escape(k)}"]`).forEach((el) => { const old = el.textContent; el.textContent = price(v[0]); if (old !== el.textContent) { el.style.transition = "none"; const f = (s) => +s.replace(/\./g, "").replace(",", "."); el.style.background = f(el.textContent) >= f(old) ? "rgba(14,203,129,.28)" : "rgba(246,70,93,.28)"; setTimeout(() => { el.style.transition = "background 1s"; el.style.background = ""; }, 30); } });
    document.querySelectorAll(`[data-ch="${CSS.escape(k)}"]`).forEach((el) => { el.textContent = pct(v[1]); el.className = el.classList.contains("chg") ? "chg " + (v[1] > 0 ? "up" : v[1] < 0 ? "down" : "flat") : "r mono " + cls(v[1]); });
  });
}
let _lastShown = Date.now();
document.addEventListener("visibilitychange", () => {   // telefon kilitten/uygulama değişiminden dönünce verileri hemen tazele
  if (document.hidden) { _lastShown = Date.now(); return; }
  if (state.token && Date.now() - _lastShown > 15000 && !document.activeElement?.matches?.("input,select,textarea")) { try { route(); } catch { /* yoksay */ } }
});
window.addEventListener("online", () => { if (state.token) { try { route(); } catch { /* yoksay */ } } });
async function startStream() {
  if (window.__DEMO || state.streaming) return;
  state.streaming = true; let backoff = 2000;
  while (state.token) {
    try {
      const r = await fetch(API + "/stream", { headers: { Authorization: "Bearer " + state.token } });
      if (r.status === 401) { logout(true); break; }
      if (!r.ok || !r.body) throw new Error("stream " + r.status);
      state.streamOk = true; backoff = 2000; refreshBadges();
      const rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
      for (;;) {
        const { value, done } = await rd.read(); if (done) break;
        buf += dec.decode(value, { stream: true }); let i;
        while ((i = buf.indexOf("\n\n")) >= 0) { const chunk = buf.slice(0, i); buf = buf.slice(i + 2); handleEvent(chunk); }
      }
    } catch { /* yeniden dene */ }
    state.streamOk = false; if (state.token) { refreshBadges(); await new Promise((ok) => setTimeout(ok, backoff)); backoff = Math.min(30000, backoff * 1.7); }
  }
  state.streaming = false;
}
function handleEvent(chunk) {
  let type = "message", data = "";
  chunk.split("\n").forEach((l) => { if (l.startsWith("event:")) type = l.slice(6).trim(); else if (l.startsWith("data:")) data += l.slice(5).trim(); });
  if (!data) return; let d; try { d = JSON.parse(data); } catch { return; }
  if (type === "scan") {
    state.lastTick = Date.now() / 1000; patchPrices(d.prices);
    clearTimeout(state.badgeT); state.badgeT = setTimeout(refreshBadges, 800);
    const mine = state.route.startsWith("#/market/") && state.route.split("/").length === 3 && (d.full || (d.markets || []).includes(state.route.split("/")[2]));
    if ((d.full && state.route === "#/overview") || mine) { clearTimeout(state.refT); state.refT = setTimeout(route, 1500); }
  } else if (type === "tick") {
    Object.entries(d.prices).forEach(([k, v]) => (DOCK.px[k] = v)); state.lastTick = Date.now() / 1000; state.tickN = d.n; deskTick(d.prices); agDeskTick(d.prices); state.latMs = d.lat_ms; patchPrices(lvIngest(d.prices)); Object.entries(d.prices).forEach(([k, v]) => chartTick(k, v[0])); patchSigStates(d.prices); cmdTick(d.prices); appTick(d.prices);
    const pl = $("#top-badges .pill.stream"); if (pl) { pl.textContent = "● CANLI"; pl.title = "Fiyat gecikmesi (sunucu→borsa): " + (state.latMs ?? "?") + " ms"; }
  } else if (type === "trade") {
    dockTrade(d); cmdTrade(d); appRefresh(1200); if (state.route === "#/auto" || state.route === "#/trades") { clearTimeout(state.refT); state.refT = setTimeout(route, 1200); }
  } else if (type === "news") {
    onNews(d); state.lastTick = Date.now() / 1000;
  } else if (type === "comment") {
    cmAdd(d);
  } else if (type === "alert") {
    if (!["no_data", "stale", "co_outage"].includes(d.kind)) toast((d.level === "warn" ? "⚠ " : "● ") + d.message, d.level === "warn" ? "err" : "ok");   // veri kesintisi yalnız Uyarılar sayfasına yazılır
    if (state.route === "#/overview") { clearTimeout(state.refT); state.refT = setTimeout(route, 1500); }
  }
}

/* ---------------------------------------------------------------- günlük sunum (sağ hologram panel) */
const BR = { d: null, i: 0, play: null, open: false };
function briefInit() {
  if ($("#brief-tab")) return;
  const tab = document.createElement("button"); tab.id = "brief-tab"; tab.type = "button"; tab.className = "btab"; tab.innerHTML = `<span>📊 GÜNLÜK SUNUM</span>`; tab.onclick = () => briefToggle();
  const pn = document.createElement("div"); pn.id = "brief-panel"; pn.className = "bpanel"; pn.setAttribute("aria-hidden", "true");
  document.body.append(tab, pn);
}
function briefToggle(force) { BR.open = force ?? !BR.open; const p = $("#brief-panel"); p.classList.toggle("open", BR.open); p.setAttribute("aria-hidden", String(!BR.open)); $("#brief-tab").classList.toggle("shift", BR.open); if (BR.open && !BR.d) briefLoad(); if (!BR.open) briefStop(); }
async function briefLoad(date, refresh) {
  const p = $("#brief-panel"); p.innerHTML = `<div class="bp-in">${holoHTML("Günlük sunum hazırlanıyor…", "Takvim · makro · haber · sinyal derleniyor")}</div>`;
  try { BR.d = await api("/brief" + (date || refresh ? `?${date ? "date=" + date : ""}${refresh ? "&refresh=1" : ""}` : "")); BR.i = 0; briefPaint(); }
  catch (e) { p.innerHTML = `<div class="bp-in"><button class="btn small" onclick="briefToggle(false)">Kapat ✕</button><div class="banner crit" style="margin-top:12px">${esc(e.message)}</div></div>`; }
}
/* canlı yorum akışı: dakikada bir yeni yorum, en yeni üstte, eskiler aşağı kayar */
const CM = { items: [], sources: {}, note: "", every: 60, loaded: false };
const CM_K = { investor: ["YATIRIMCI", "inv"], expert: ["UZMAN", "exp"], system: ["SİSTEM", "sys"] };
function cmHTML(x) {
  const k = CM_K[x.kind] || CM_K.system, sc = x.sentiment === "yükseliş" ? "up" : x.sentiment === "düşüş" ? "down" : "";
  const who = `${esc(x.author || "")}${x.source ? ` <span class="dim">· ${esc(x.source)}</span>` : ""}`;
  const body = x.link ? `<a href="${esc(x.link)}" target="_blank" rel="noopener noreferrer">${esc(x.text)}</a>` : esc(x.text);
  return `<div class="cm-i ${k[1]}" data-id="${esc(String(x.id))}"><div class="cm-h"><span class="cm-b ${k[1]}">${k[0]}</span>${x.symbol ? `<b class="mono">${esc(x.symbol)}</b>` : ""}<span class="cm-w">${who}</span><span class="${sc} small">${esc(x.sentiment || "")}</span><span class="dim small cm-t">${ago(x.shown_ts || x.ts)}</span></div><div class="cm-x" ${x.orig ? `title="${esc("Özgün: " + x.orig)}"` : ""}>${body}</div></div>`;
}
function cmSrcLine() {
  const e = Object.entries(CM.sources || {}); if (!e.length) return "";
  return e.map(([k, v]) => `<span class="${v && v.ok ? "up" : "down"}">${v && v.ok ? "●" : "○"} ${esc(k)}${v && v.ok ? "" : " (erişilemiyor)"}</span>`).join(" · ");
}
function cmFeedHTML() {
  return `<div class="cm-wrap"><h4>Canlı yorum akışı <span class="dim small">· her ${CM.every || 60} sn'de bir yeni yorum</span></h4><div id="cm-feed" class="cm-feed">${CM.items.length ? CM.items.map(cmHTML).join("") : `<div class="small dim">Yorum akışı başlıyor… ilk yorum birkaç saniye içinde gelir.</div>`}</div><div class="small dim cm-src" id="cm-src">${cmSrcLine()}</div><div class="small dim">YATIRIMCI/UZMAN yorumları kaynaktan olduğu gibi alıntılanır (makine çevirisiyle Türkçe; özgün metin imleçle görünür) ve yorumlanmaz; SİSTEM yorumları kural tabanlı sinyal özetidir. Yatırım tavsiyesi değildir.</div></div>`;
}
function cmAdd(d) {
  if (!d || CM.items.some((x) => x.id === d.id)) return;
  CM.items.unshift(d); CM.items = CM.items.slice(0, 40);
  const f = $("#cm-feed"); if (!f) return;
  if (!f.querySelector(".cm-i")) f.innerHTML = "";
  f.insertAdjacentHTML("afterbegin", cmHTML(d)); const n = f.firstElementChild; n.classList.add("cm-new");
  while (f.children.length > 40) f.lastElementChild.remove();
}
async function cmLoad() {
  if (!state.token) return;
  try { const r = await api("/commentary?limit=40"); CM.items = r.items || []; CM.sources = r.sources || {}; CM.every = r.every_s || 60; CM.loaded = true; const f = $("#cm-feed"); if (f) { f.innerHTML = CM.items.length ? CM.items.map(cmHTML).join("") : f.innerHTML; } const s = $("#cm-src"); if (s) s.innerHTML = cmSrcLine(); } catch { /* sessiz */ }
}
setInterval(() => { if (BR.open) cmLoad(); }, 120000);
function briefStop() { clearInterval(BR.play); BR.play = null; const b = $("#bp-play"); if (b) b.textContent = "▶ Sunumu oynat"; }
function briefPaint() {
  const d = BR.d, s = d.slides[BR.i], p = $("#brief-panel"), toneC = /YÜKSEK|POZİTİF/.test(d.tone) ? "up" : /KAÇIŞ|NEGATİF/.test(d.tone) ? "down" : "";
  const ev = (s.events || []).map((e) => `<div class="bp-ev ${e.impact === "High" ? "hi" : ""}"><span class="mono">${esc(e.day)} ${esc(e.time)}</span><span><b>${esc(e.ctry)}</b> · ${esc(e.title)}<span class="bp-w">${e.why ? esc(e.why) : ""}</span></span><span class="small dim">bek. ${esc(e.forecast)} · önc. ${esc(e.previous)}<br>etki: ${esc(e.impact_tr)}</span></div>`).join("");
  p.innerHTML = `<div class="bp-in"><div class="bp-top"><div><div class="bp-k">GÜNLÜK SUNUM · ${esc(d.date)}</div><div class="bp-tone ${toneC}">${esc(d.tone)}</div></div>
    <div class="bp-ctl"><select id="bp-date">${d.dates.map((x) => `<option ${x === d.date ? "selected" : ""}>${esc(x)}</option>`).join("")}</select><button class="btn small" id="bp-ref" title="Yenile">⟳</button><button class="btn small" onclick="briefToggle(false)">✕</button></div></div>
    ${(d.warnings || []).map((w) => `<div class="banner ${/SİMÜLASYON/.test(w) ? "sim" : "info"}" style="margin:6px 0">${esc(w)}</div>`).join("")}
    <div class="bp-slide" key="${BR.i}"><div class="bp-st"><span class="bp-ic">${s.icon}</span><div><div class="bp-h">${esc(s.title)}</div><div class="small muted">${esc(s.headline || "")}</div></div><span class="small dim" style="margin-left:auto">${BR.i + 1}/${d.slides.length}</span></div>
     ${(s.metrics || []).length ? `<div class="bp-m">${s.metrics.map((m) => `<div><span class="l">${esc(m.label)}</span><b class="mono">${esc(m.value)}</b><span class="${cls(m.chg)} small mono">${pct(m.chg)}</span></div>`).join("")}</div>` : ""}
     ${ev ? `<div class="bp-evs">${ev}</div>` : ""}
     ${(s.bullets || []).map((b) => `<div class="bp-b"><div>${esc(b.text)}</div><div class="bp-why">↳ Neden önemli: ${esc(b.why)}</div></div>`).join("")}
     ${(s.signals || []).length ? `<h4>Öne çıkan sinyaller</h4><div class="rm-chips">${s.signals.map((x) => `<a class="rm-chip ${x.side === "AL" ? "up" : "down"}" href="#/market/${esc(x.market || "")}/${encodeURIComponent(x.symbol)}" onclick="event.preventDefault();briefToggle(false)">${esc(x.symbol)} ${x.side} %${x.conf} · ${esc(x.tf)}</a>`).join("")}</div>` : ""}
     ${(s.news || []).length ? `<h4>Haber akışı (son 24 saat)</h4>${s.news.map((n) => `<a class="bp-n" href="${esc(n.link || "#")}" target="_blank" rel="noopener noreferrer"><span class="bp-t ${n.tone}">${esc(n.tone)}</span> ${esc(n.title)} <span class="dim small">· ${esc(n.source)} · ${ago(n.ts)}</span></a>`).join("")}` : ""}
     ${s.sim ? `<div class="small warn">Bu slayttaki fiyat verisi SİMÜLASYON.</div>` : ""}<div class="small dim" style="margin-top:8px">Kaynak: ${esc(s.src || "")}</div></div>
    ${cmFeedHTML()}
    <div class="bp-nav"><button class="btn small" id="bp-prev">‹</button><div class="bp-dots">${d.slides.map((x, k) => `<i class="${k === BR.i ? "on" : ""}" data-k="${k}" title="${esc(x.title)}"></i>`).join("")}</div><button class="btn small" id="bp-next">›</button><button class="btn small primary" id="bp-play">${BR.play ? "⏸ Durdur" : "▶ Sunumu oynat"}</button></div>
    <div class="small dim" style="margin-top:8px">Yorumlar kural tabanlıdır (eşik + anahtar kelime); uzman görüşü veya tavsiye değildir. Sunum uygulama açıkken 30 dk'da bir otomatik tazelenir ve günlük arşivlenir.</div></div>`;
  cmLoad();
  const go = (k) => { BR.i = (k + d.slides.length) % d.slides.length; briefPaint(); };
  $("#bp-prev").onclick = () => go(BR.i - 1); $("#bp-next").onclick = () => go(BR.i + 1);
  p.querySelectorAll(".bp-dots i").forEach((el) => (el.onclick = () => go(+el.dataset.k)));
  $("#bp-date").onchange = (e) => { briefStop(); briefLoad(e.target.value); }; $("#bp-ref").onclick = () => briefLoad(null, true);
  $("#bp-play").onclick = () => { if (BR.play) { briefStop(); return; } BR.play = setInterval(() => go(BR.i + 1), 9000); $("#bp-play").textContent = "⏸ Durdur"; };
}
/* ---------------------------------------------------------------- holo dock: anlık işlem + analiz bildirimleri */
const DOCK = { items: [], i: 0, px: {}, on: true, last: 0 };
function dockInit() {
  if ($("#holo-dock")) return;
  const el = document.createElement("div"); el.id = "holo-dock"; el.className = "hdock";
  el.innerHTML = `<div id="hd-toasts" class="hd-toasts"></div><div class="hd-bar"><span class="hd-live"><i></i>HOLO</span><div id="hd-line" class="hd-line"><span class="hd-dim">analiz akışı başlıyor…</span></div><span id="hd-clock" class="hd-clock mono"></span><button type="button" id="hd-x" class="hd-x" title="Küçült/Büyüt">▾</button></div>`;
  document.body.appendChild(el);
  $("#hd-x").onclick = () => { el.classList.toggle("min"); $("#hd-x").textContent = el.classList.contains("min") ? "▴" : "▾"; };
  dockPull(); setInterval(dockTick, 1000); setInterval(dockPull, 15000);
}
async function dockPull() { if (!state.token) return; try { const d = await api("/radar"); DOCK.items = d.items.filter((x) => (x.kind !== "alert" || x.side !== "UYARI") && !(x.verify && x.verify.status === "WARN")).slice(0, 20); } catch { /* sessiz */ } }
function dockTick() {
  const line = $("#hd-line"), clk = $("#hd-clock"); if (!line) return;
  if (!state.token) { $("#holo-dock")?.classList.add("hidden"); $("#brief-tab")?.classList.add("hidden"); return; } $("#brief-tab")?.classList.remove("hidden"); $("#holo-dock").classList.remove("hidden");
  clk.textContent = new Date().toLocaleTimeString("tr-TR");
  if (!DOCK.items.length) return;
  const x = DOCK.items[DOCK.i++ % DOCK.items.length];
  const live = x.symbol && DOCK.px[x.market + ":" + x.symbol];
  const c = x.side === "AL" ? "up" : x.side === "SAT" ? "down" : "";
  line.innerHTML = `<span class="hd-tag ${c}">${esc(x.side)}</span><b>${esc(x.title)}</b><span class="hd-dim"> ${esc(x.sub || "")}</span>${live ? ` <span class="mono ${live[1] > 0 ? "up" : live[1] < 0 ? "down" : ""}">${px(live[0])} ${live[1] != null ? pct(live[1]) : ""}</span>` : ""}`;
  line.classList.remove("flip"); void line.offsetWidth; line.classList.add("flip");
}
function dockTrade(d) {
  const box = $("#hd-toasts"); if (!box || (d.kind !== "open" && d.kind !== "close")) return; /* ayar ve atlama satırları Robotlar sayfasındaki akışta */
  const K = { open: ["up", "İŞLEM AÇILDI", "🟢"], close: ["warn", "İŞLEM KAPANDI", "🔶"], skip: ["", "ATLANDI", "⏭"], info: ["", "BİLGİ", "ℹ"] }[d.kind] || ["", "BİLGİ", "ℹ"];
  const t = document.createElement("div"); t.className = "hd-toast " + K[0];
  t.innerHTML = `<div class="hd-th"><span>${K[2]} ${K[1]}</span><span class="hd-dim mono">${new Date().toLocaleTimeString("tr-TR")}</span></div><div class="hd-tb">${esc(d.msg)}</div><div class="hd-scan"></div>`;
  box.appendChild(t); while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 500); }, d.kind === "open" || d.kind === "close" ? 14000 : 7000);
}
boot();


/* Gün içi zamanlama: ajanlar teker teker AL / SAT / BEKLE seçeneği sunar (zaman dilimi başına) */
async function idOptions(host, st) {
  host.insertAdjacentHTML("beforeend", `<div class="card" id="id-opt" style="margin-top:12px"><div class="sec" style="margin-top:0">🤖 Ajanların seçenekleri · ${esc(st.symbol)}</div><div class="small dim">Hesaplanıyor…</div></div>`);
  const box = $("#id-opt"); let d; try { d = await api(`/agents/options?market=${encodeURIComponent(st.market)}&symbol=${encodeURIComponent(st.symbol)}`); } catch (e) { box.innerHTML += `<div class="warn small">${esc(e.message)}</div>`; return; } if (!box.isConnected) return;
  const lab = { BUY: ["AL", "#22c55e"], SELL: ["SAT", "#ef4444"], HOLD: ["BEKLE", "#aeaa9e"] };
  const cell = (c) => c ? `<td style="text-align:center"><span style="color:${lab[c.action][1]};font-weight:700" title="${esc(c.say)}">${lab[c.action][0]}</span><div class="small dim">${c.score != null ? "%" + Math.round(c.score * 100) : ""}</div></td>` : `<td class="dim" style="text-align:center">–</td>`;
  box.innerHTML = `<div class="sec" style="margin-top:0">🤖 Ajanların seçenekleri · ${esc(st.symbol)} ${d.simulated ? "· SİMÜLASYON" : ""}</div><div class="scroll-x"><table class="tbl"><thead><tr><th>Ajan</th>${d.tfs.map((t) => `<th style="text-align:center">${esc(t)}</th>`).join("")}</tr></thead><tbody>${d.agents.map((a) => `<tr><td><b>${esc(a.name)}</b><div class="small dim">${esc(a.role)}</div></td>${d.tfs.map((t) => cell(a.by_tf[t])).join("")}</tr>`).join("")}<tr><td><b>Ortak karar</b><div class="small dim">sanal hesapta</div></td>${d.tfs.map((t) => { const x = d.final[t]; return x ? `<td style="text-align:center"><b style="color:${lab[x.action][1]}">${lab[x.action][0]}</b><div class="small dim">${x.go ? "işlem uygun" : "işlem yok"}</div></td>` : `<td class="dim" style="text-align:center">–</td>`; }).join("")}</tr></tbody></table></div><div class="small dim" style="margin-top:6px">Her ajanın oyu kural tabanlıdır (LLM değil); hücreye gelince gerekçe görünür. AL = yukarı yön oyu, SAT = aşağı yön oyu. Yatırım tavsiyesi değildir.</div>`;
}
