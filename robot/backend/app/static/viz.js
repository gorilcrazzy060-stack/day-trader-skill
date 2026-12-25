/* Görsel katman: robot işaretli mum grafiği, Time Machine yelpazesi, ajan oy ısı haritası (saf SVG/HTML, kütüphane yok). */
const VZ = { up: "#22c55e", dn: "#ef4444", tx: "#8b9bb5", gr: "#1b2740", bl: "#4c9aff" };
function vzRobot(x, y, c, label, up) {
  const dy = up ? 22 : -22;
  return `<g transform="translate(${x},${y + dy})"><line x1="0" y1="${up ? -12 : 12}" x2="0" y2="${up ? -22 : 22}" stroke="${c}" stroke-width="1.5"/>
  <rect x="-9" y="-8" width="18" height="15" rx="4" fill="#cfd8e6" stroke="${c}" stroke-width="1.5"/><rect x="-6" y="-5" width="12" height="7" rx="2" fill="#0b1220"/>
  <rect x="-4.5" y="-3.5" width="3" height="4" rx="1" fill="${c}"/><rect x="1.5" y="-3.5" width="3" height="4" rx="1" fill="${c}"/><line x1="0" y1="-8" x2="0" y2="-12" stroke="${c}" stroke-width="1.5"/><circle cx="0" cy="-13" r="2" fill="${c}"/>
  <text y="${up ? 22 : -14}" text-anchor="middle" font-size="11" font-weight="700" fill="${c}">${label}</text></g>`;
}
function dtChart(d) {
  const B = d.bars || []; if (B.length < 3) return "";
  const W = 900, H = 300, L = 8, Rr = 150, T = 14, Bt = 26, p = d.plan, st = d.state || {};
  let lo = Math.min(...B.map((b) => b.l)), hi = Math.max(...B.map((b) => b.h));
  if (p) { lo = Math.min(lo, p.stop); hi = Math.max(hi, p.target); }
  const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
  const Y = (v) => T + (hi - v) / (hi - lo) * (H - T - Bt), cw = (W - L - Rr) / B.length, X = (i) => L + cw * (i + 0.5);
  const fmt = (v) => (Math.abs(v) >= 100 ? v.toFixed(2) : v.toFixed(4)).replace(".", ",");
  let s = "";
  for (let g = 0; g <= 4; g++) { const v = lo + (hi - lo) * g / 4; s += `<line x1="${L}" x2="${W - Rr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${VZ.gr}"/>`; }
  const n = d.or_bars || 2;
  if (st.or_high != null) s += `<rect x="${L}" y="${Y(st.or_high)}" width="${cw * n}" height="${Math.max(1, Y(st.or_low) - Y(st.or_high))}" fill="${VZ.bl}" fill-opacity=".14"/><text x="${L + 3}" y="${Y(st.or_high) - 3}" font-size="10" fill="${VZ.tx}">açılış aralığı</text>`;
  B.forEach((b, i) => { const c = b.c >= b.o ? VZ.up : VZ.dn; s += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(b.h)}" y2="${Y(b.l)}" stroke="${c}" stroke-width="1.3"/><rect x="${X(i) - cw * 0.33}" y="${Math.min(Y(b.o), Y(b.c))}" width="${cw * 0.66}" height="${Math.max(1.5, Math.abs(Y(b.o) - Y(b.c)))}" fill="${c}"/>`; });
  if (p) {
    [["Hedef", p.target, VZ.up, "6 4"], ["Giriş", p.entry, VZ.tx, ""], ["Stop", p.stop, VZ.dn, "6 4"]].forEach(([nm, v, c, da]) => { s += `<line x1="${X(st.bar_index || 0)}" x2="${W - Rr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-width="1.5" ${da ? `stroke-dasharray="${da}"` : ""}/><text x="${W - Rr + 6}" y="${Y(v) + 4}" font-size="12" fill="${VZ.tx}">${nm} ${fmt(v)}</text>`; });
  }
  if (st.state === "triggered" && st.bar_index != null) s += vzRobot(X(st.bar_index), Y(B[st.bar_index].l), VZ.up, "AL", true);
  if (st.state === "below") s += vzRobot(X(B.length - 1), Y(B[B.length - 1].h), VZ.dn, "SAT", false);
  const step = Math.max(1, Math.round(B.length / 8)); B.forEach((b, i) => { if (i % step === 0) s += `<text x="${X(i)}" y="${H - 8}" font-size="10" fill="${VZ.tx}" text-anchor="middle">${esc(b.t)}</text>`; });
  return `<div class="mh-card"><h3>📈 Bugünün mumları ve robot işareti</h3><svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Mum grafiği: ${esc(d.symbol)}; durum ${esc(st.state || "")}${p ? "; giriş " + fmt(p.entry) + ", stop " + fmt(p.stop) + ", hedef " + fmt(p.target) : ""}">${s}</svg><div class="small dim">Robot işareti kırılımın tetiklendiği mumu gösterir (tavsiye değil, sanal). Kesikli çizgiler stop ve hedef.${d.sim ? " Veri simülasyon." : ""}</div></div>`;
}
function dtFan(mc, p) {
  const B = mc && mc.bands; if (!B || B.length < 3) return "";
  const W = 900, H = 240, L = 8, Rr = 150, T = 12, Bt = 22; let lo = Math.min(p.stop, ...B.map((b) => b[0])), hi = Math.max(p.target, ...B.map((b) => b[4]));
  const pad = (hi - lo) * 0.06; lo -= pad; hi += pad; const Y = (v) => T + (hi - v) / (hi - lo) * (H - T - Bt), X = (i) => L + i / (B.length - 1) * (W - L - Rr);
  const pts = (k) => B.map((b, i) => `${X(i)},${Y(b[k])}`).join(" "), rev = (k) => B.map((b, i) => `${X(B.length - 1 - i)},${Y(B[B.length - 1 - i][k])}`).join(" ");
  const fmt = (v) => (Math.abs(v) >= 100 ? v.toFixed(2) : v.toFixed(4)).replace(".", ",");
  let s = `<polygon points="${pts(0)} ${rev(4)}" fill="${VZ.bl}" fill-opacity=".14"/><polygon points="${pts(1)} ${rev(3)}" fill="${VZ.bl}" fill-opacity=".26"/><polyline points="${pts(2)}" fill="none" stroke="${VZ.bl}" stroke-width="2" stroke-linejoin="round"/>`;
  [["Hedef", p.target, VZ.up, "6 4"], ["Giriş", p.entry, VZ.tx, ""], ["Stop", p.stop, VZ.dn, "6 4"]].forEach(([nm, v, c, da]) => { s += `<line x1="${L}" x2="${W - Rr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${c}" stroke-width="1.5" ${da ? `stroke-dasharray="${da}"` : ""}/><text x="${W - Rr + 6}" y="${Y(v) + 4}" font-size="12" fill="${VZ.tx}">${nm} ${fmt(v)}</text>`; });
  s += `<text x="${L}" y="${H - 6}" font-size="10" fill="${VZ.tx}">giriş anı</text><text x="${W - Rr}" y="${H - 6}" font-size="10" fill="${VZ.tx}" text-anchor="end">kapanış</text>`;
  return `<h4 style="margin:12px 0 4px">Senaryo yelpazesi</h4><svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Time Machine yelpazesi: orta yol ${fmt(B[B.length - 1][2])} civarında bitiyor; %5-%95 bandı ${fmt(B[B.length - 1][0])} ile ${fmt(B[B.length - 1][4])} arası">${s}</svg><div class="small dim">Koyu bant: senaryoların orta %50'si · açık bant: %5–%95 · çizgi: medyan yol.</div>`;
}
function vzHeat() {
  const ms = SW_MK.filter((m) => SW.live[m.k] && SW.live[m.k].agents && SW.live[m.k].agents.length); if (!ms.length) return `<div class="small dim">Oy verisi yok.</div>`;
  const names = [...new Set(ms.flatMap((m) => SW.live[m.k].agents.map((a) => a.name)))];
  const col = { LONG: VZ.up, SHORT: VZ.dn }, tx = { LONG: "AL", SHORT: "SAT", FLAT: "yönsüz", PASS: "pas" };
  let al = 0, sa = 0, ps = 0;
  const rows = names.map((nm) => `<tr><td class="small" style="padding:3px 8px 3px 0;white-space:nowrap">${esc(nm)}</td>${ms.map((m) => { const a = SW.live[m.k].agents.find((x) => x.name === nm), v = a ? a.vote : null; if (v === "LONG") al++; else if (v === "SHORT") sa++; else ps++;
    return `<td title="${esc(m.k)} · ${esc(nm)}: ${v ? tx[v] || esc(v) : "yok"}" style="padding:2px"><div style="width:100%;min-width:54px;height:24px;border-radius:5px;background:${col[v] || "#3a4458"};opacity:${v ? 1 : 0.35};color:#fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center">${v ? tx[v] || esc(v) : "—"}</div></td>`; }).join("")}</tr>`).join("");
  return `<div class="card" style="margin-top:14px"><div class="sec" style="margin-top:0">🔥 Ajan oy ısı haritası <span class="small dim">· karar hattındaki gerçek oylar</span></div><div style="overflow:auto"><table style="border-collapse:separate;border-spacing:0;width:100%"><thead><tr><th></th>${ms.map((m) => `<th class="small" style="color:${m.c}">${esc(m.k)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div><div class="small dim" style="margin-top:6px">AL ${al} · SAT ${sa} · yönsüz/pas ${ps}. Burada yalnız karar hattında oy veren ajanlar var; 100 ajanın tamamı oy vermez. ${Object.values(SW.live).some((r) => r && r.simulated) ? "Veri SİMÜLASYON." : ""}</div></div>`;
}
