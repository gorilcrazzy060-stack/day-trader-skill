"""Günlük ekonomi bülteni: takvimdeki olaylardan kısa/uzun vade işlem senaryoları ve beklenti özeti; her gün dosya üretir.
Kural tabanlıdır: rakamlar takvimden gelir, yönler 'beklenti üstü/altı olursa' senaryosudur. Tahmin ve yatırım tavsiyesi değildir; sanal hesap."""
from __future__ import annotations

import hashlib
import html as _h
import json
import os
import threading
from collections import deque
import time
from datetime import datetime, timedelta
from pathlib import Path

from app.services import econ_video as ev_

DIR = Path(os.environ.get("BULLETIN_DIR") or Path(__file__).resolve().parents[2] / "bulletins")
ENABLED = os.environ.get("BULLETIN", "1") != "0"
NOTE = "Bu bülten kural tabanlı bir senaryo özetidir; tahmin ve yatırım tavsiyesi değildir. Hesap sanaldır. Rakamlar ekonomik takvimden alınır, yönler 'beklenti üstü/altı gelirse' senaryosudur."
REFRESH = float(os.environ.get("BULLETIN_REFRESH", "300"))   # takvimi kaç sn'de bir zorla yenile (sunucuyu yormamak için alt sınır 120)
EVERY = float(os.environ.get("BULLETIN_EVERY", "30"))        # döngü aralığı (sn)
LIVE: deque = deque(maxlen=200); _SEQ = [0]
MK = ["Dolar", "Altın", "Hisse endeksleri", "Kripto", "Tahvil getirisi", "Petrol"]
# "güçlü / şahin" (beklenti üstü, ters kategorilerde beklenti altı) sonucu: piyasalara etkisi. ↑ güçlenir, ↓ baskı, ↔ karışık
HOT = {
    "rate": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↓", "Kripto": "↓", "Tahvil getirisi": "↑"},
    "inflation": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↓", "Kripto": "↓", "Tahvil getirisi": "↑"},
    "jobs": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↔", "Kripto": "↓", "Tahvil getirisi": "↑"},
    "jobs_inv": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↔", "Kripto": "↓", "Tahvil getirisi": "↑"},
    "growth": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↑", "Kripto": "↔", "Tahvil getirisi": "↑"},
    "oil_inv": {"Petrol": "↑"},
    "speech": {"Dolar": "↑", "Altın": "↓", "Hisse endeksleri": "↓", "Kripto": "↓", "Tahvil getirisi": "↑"},
}
FLIP = {"↑": "↓", "↓": "↑", "↔": "↔"}
TXT = {"↑": "güçlenebilir", "↓": "baskı altında kalabilir", "↔": "karışık"}


def _day_events(day) -> tuple[list[dict], list[dict], str | None]:
    r = ev_.events(); evs = r.get("events", [])
    today = [e for e in evs if datetime.fromtimestamp(e["ts"]).date() == day]
    ahead = [e for e in evs if day < datetime.fromtimestamp(e["ts"]).date() <= day + timedelta(days=7) and e["impact"] == "High"]
    return today, ahead, r.get("error")


def _scen(cat: str, inverse: bool, cur: str) -> tuple[dict, dict]:
    """(beklenti ÜSTÜ gelirse, beklenti ALTI gelirse) piyasa okuması. Ters kategoride (işsizlik) üst = zayıf ekonomi."""
    base = HOT.get(cat, {})
    if cat == "oil_inv":
        return {"Petrol": "↓"}, {"Petrol": "↑"}
    up = dict(base) if not inverse else {k: FLIP[v] for k, v in base.items()}
    dn = {k: FLIP[v] for k, v in up.items()}
    if cur != "USD":   # USD dışı: yalnız o para birimi ve yerel endeks
        up = {"Yerel para": up.get("Dolar", "↔"), "Yerel endeks": up.get("Hisse endeksleri", "↔")}
        dn = {k: FLIP[v] for k, v in up.items()}
    return up, dn


def _ev_row(e: dict) -> dict:
    a = ev_.analyze(e); up, dn = _scen(a["cat"], a["inverse"], e["country"])
    row = {"time": e["time"], "date": e["date"], "country": e["country"], "ctry": e["ctry"], "title": e["title"], "impact": e["impact"], "cat": a["cat_tr"],
           "forecast": e["forecast"], "previous": e["previous"], "actual": e["actual"], "exp_vs_prev": a.get("exp_vs_prev"), "watch": a.get("watch", []),
           "if_above": a.get("if_above"), "if_below": a.get("if_below"), "tone": a.get("tone"), "surprise": a.get("surprise"), "reading": a.get("reading"),
           "scen_up": up, "scen_dn": dn, "released": bool(e["actual"]), "ts": e["ts"]}
    return row


def _short_plan(r: dict) -> list[str]:
    out = []
    if r["released"]:
        out.append(f"{r['time']} {r['ctry']} {r['title']} AÇIKLANDI: gerçekleşen {r['actual']} (beklenti {r['forecast'] or '—'}, önceki {r['previous'] or '—'})"
                   + (f" → beklentinin {r['surprise']}." if r["surprise"] else "."))
        if r["reading"]:
            out.append(f"  Okuma: {r['reading']}. İlk 15 dk dalgalı olur; sinyali 1 saatlik mum kapanışıyla doğrulayın, tek mumla işlem açmayın.")
        return out
    out.append(f"{r['time']} {r['ctry']} {r['title']} ({r['cat']}, beklenti {r['forecast'] or '—'}, önceki {r['previous'] or '—'})")
    out.append("  Öncesi: veriden 15-30 dk önce yeni sanal pozisyon açmayın (spread ve ani sıçrama riski); açık pozisyonların stopunu kontrol edin.")
    if r["if_above"]:
        out.append(f"  A) Beklenti ÜSTÜ: {r['if_above'].split(': ', 1)[-1]}")
        out.append(f"  B) Beklenti ALTI: {r['if_below'].split(': ', 1)[-1]}")
        out.append("  C) Beklentiye paralel: genellikle sert yön olmaz; kısa vadede BEKLE.")
    elif r["tone"]:
        out.append("  " + r["tone"])
    return out


def _bias(rows: list[dict]) -> dict:
    """Bugünün açıklanan verilerinden net şahin/güvercin eğilimi (yalnız açıklanmış ve sürprizi olanlar)."""
    hawk = dove = 0
    for r in rows:
        if r["released"] and r["surprise"] in ("üstünde", "altında") and r["country"] == "USD":
            strong = (r["surprise"] == "üstünde") != (r["cat"] == "işsizlik verisi" or r["cat"] == "petrol stok verisi")
            if r["cat"] in ("petrol stok verisi",):
                continue
            hawk += strong; dove += (not strong)
    return {"hawk": hawk, "dove": dove, "txt": "Bugün açıklanan ABD verileri dolar lehine (şahin) ağırlıklı." if hawk > dove else "Bugün açıklanan ABD verileri dolar aleyhine (güvercin) ağırlıklı." if dove > hawk else ("Açıklanan ABD verisi yok ya da sinyaller karışık." if not (hawk or dove) else "Açıklanan ABD verileri birbirini dengeliyor.")}


def _stat(d: dict, n: int = 4) -> str:
    out = [f"{k}: {v}" for k, v in (d or {}).items() if isinstance(v, (int, float, str)) and not isinstance(v, bool)][:n]
    return " · ".join(out) or "okunamadı"


def _crew(b: dict) -> dict:
    """Bülteni hazırlayan ekip + çalışan sistemin gerçek durumu. Kural tabanlı; okunamayan bilgi 'okunamadı' kalır."""
    rows = b["events"]; high = [r for r in rows if r["impact"] == "High"]
    src = "DEMO verisi" if b["demo"] else ("takvim alınamadı: " + str(b["error"])[:60] if b["error"] else "canlı takvim")
    agents = [
        {"name": "Takvim Okuyucu", "job": "Ekonomik takvimi tarar, olayları etkiye göre ayırır", "says": f"{len(rows)} olay okudum, {len(high)} tanesi yüksek etkili. Kaynak: {src}."},
        {"name": "Beklenti Analisti", "job": "Beklenti/önceki karşılaştırması ve 'üstü/altı gelirse' senaryosu", "says": b["long"]["bias"]},
        {"name": "Risk Bekçisi", "job": "Veri yoğunluğuna göre pozisyon dikkati", "says": ("Yoğun veri günü: sanal pozisyon boyutu küçük, kaldıraçsız kal; veri sonrası ilk 15 dk işlem açma." if len(high) >= 3 else "Veri akışı sakin: normal sanal pozisyon boyutu uygun; yine de veri saatinde işlem açma." if high else "Yüksek etkili olay yok: takvim kaynaklı ek risk görünmüyor.")},
    ]
    agents.append({"name": "Canlı Bülten Ajanı", "job": "7/24 takvimi izler; veri açıklanınca bülteni ve AL/SAT planını günceller",
                   "says": (LIVE[-1]["text"] if LIVE else "Nöbette: takvim her %d sn'de bir kontrol edilir, değişince bülten yeniden yazılır." % int(EVERY))})
    for p in b["plan"]:
        agents.append({"name": p["market"] + " Ajanı", "job": f"{p['market']} için bülten senaryosu", "says": p["short"].replace("Kısa vade (bugün): ", "")})
    P = {}
    try:
        from app.services import hub_agents
        P = hub_agents.probes()
    except Exception:  # noqa: BLE001
        pass
    system = [
        {"k": "Veri modu", "v": str(P.get("mode", "okunamadı"))},
        {"k": "Terminal Masası", "v": _stat(P.get("desk"))},
        {"k": "Canlı Borsa Katı", "v": _stat(P.get("floor"))},
        {"k": "Yayın Odası", "v": _stat(P.get("news"))},
        {"k": "Takvim önbelleği", "v": _stat(P.get("econ"), 2)},
        {"k": "Bülten döngüsü", "v": "10 dk'da bir veri değişimi kontrol edilir"},
    ]
    return {"agents": agents, "system": system}


def _act(m: str, arrow: str) -> str:
    """Yön okunu sanal işleme çevirir. Tahvil için ok getiriyi gösterir: getiri yukarı = tahvil fiyatı aşağı = SAT."""
    if m.startswith("Tahvil"):
        arrow = FLIP[arrow]
    return {"↑": "AL", "↓": "SAT", "↔": "BEKLE"}[arrow]


def _trades(rows: list[dict]) -> list[dict]:
    """Piyasaya göre AL/SAT planı: yüksek etkili ABD verileri için 'üstü/altı gelirse' + açıklanmışsa gerçekleşen sonuca göre ŞİMDİKİ işlem."""
    out = []
    for m in MK:
        items = []
        for r in rows:
            if r["impact"] != "High" or r["country"] != "USD" or m not in r["scen_up"]:
                continue
            now = None
            if r["released"] and r["surprise"] in ("üstünde", "altında"):
                now = _act(m, (r["scen_up"] if r["surprise"] == "üstünde" else r["scen_dn"])[m])
            items.append({"time": r["time"], "title": r["title"], "if_up": _act(m, r["scen_up"][m]), "if_dn": _act(m, r["scen_dn"][m]),
                          "state": "açıklandı" if r["released"] else "bekleniyor", "surprise": r["surprise"], "now": now})
        if not items:
            continue
        votes = [i["now"] for i in items if i["now"]]
        net = "BEKLE"
        if votes:
            a, s_ = votes.count("AL"), votes.count("SAT")
            net = "AL" if a > s_ else "SAT" if s_ > a else "BEKLE"
        out.append({"market": m, "items": items, "net": net, "live": bool(votes)})
    return out


def build(day=None, force: bool = False) -> dict:
    day = day or datetime.now().date()
    if force:
        ev_.events(force=True)
    today, ahead, err = _day_events(day)
    rows = [_ev_row(e) for e in today]; rows_ahead = [_ev_row(e) for e in ahead]
    high = [r for r in rows if r["impact"] == "High"]
    usd = [r for r in rows if r["country"] == "USD"]
    bias = _bias(rows)
    short = [ln for r in (high or rows) for ln in _short_plan(r)]
    # uzun vade: haftanın ileri yüksek etkili olayları + kalıcı temalar
    long_ = {"ahead": [{"date": r["date"], "time": r["time"], "ctry": r["ctry"], "title": r["title"], "cat": r["cat"], "forecast": r["forecast"], "previous": r["previous"]} for r in rows_ahead][:12],
             "themes": ["Faiz kararları ve enflasyon (CPI/PCE) orta-uzun vadeli yönü belirler; tek veri değil üç veri birlikte okunur: enflasyon, istihdam, faiz beklentisi.",
                        "Beklenti üstü enflasyon/istihdam: faiz indirimi beklentisi azalır → dolar ve getiri güçlü, altın/hisse/kripto için baskı. Beklenti altı: tersi.",
                        "Uzun vadeli sanal pozisyonlar günlük dalgalanmaya göre değil, haftalık/aylık mum kapanışı ve ardışık 2-3 veri yönüyle güncellenir.",
                        "Büyük merkez bankası toplantısı haftasında pozisyon boyutu küçültülür; veri akışı yoğunsa (haftada 3+ yüksek etkili olay) kaldıraçsız kalınır."],
             "bias": bias["txt"]}
    plan = []
    agg_up: dict[str, int] = {}; agg_dn: dict[str, int] = {}
    for r in high:
        if r["country"] != "USD":
            continue
        for m, v in r["scen_up"].items():
            agg_up[m] = agg_up.get(m, 0) + (1 if v == "↑" else -1 if v == "↓" else 0)
    for m in MK:
        ups = [r["scen_up"].get(m) for r in high if r["country"] == "USD" and m in r["scen_up"]]
        if not ups:
            continue
        plan.append({"market": m, "events": len(ups),
                     "short": f"Kısa vade (bugün): {len(ups)} yüksek etkili ABD verisi var. Beklenti üstü gelirse {m.lower()} {TXT[ups[0]]}, altı gelirse tersi; veri sonrası ilk 15 dk işlem açma, 1 saatlik kapanışı bekle.",
                     "long": f"Uzun vade (hafta/ay): {m.lower()} için yön, bu verilerin ardışık sürprizine bağlı; iki ardışık aynı yönlü sürpriz eğilimi güçlendirir, tek sürpriz yetmez."})
    sig = hashlib.md5(json.dumps([(r["title"], r["time"], r["forecast"], r["actual"]) for r in rows], ensure_ascii=False).encode()).hexdigest()[:12]
    summary = (f"{day.strftime('%d.%m.%Y')} için {len(rows)} olay ({len(high)} yüksek etkili; {len(usd)} ABD). " if rows else f"{day.strftime('%d.%m.%Y')} için takvimde Yüksek/Orta etkili olay bulunamadı. ") + bias["txt"]
    b = {"date": day.isoformat(), "generated": time.time(), "sig": sig, "error": err, "demo": ev_.DEMO, "summary": summary, "events": rows, "short_plan": short, "plan": plan, "long": long_, "note": NOTE}
    b["trades"] = _trades(rows)
    b["crew"] = _crew(b)
    return b


def to_md(b: dict) -> str:
    L = [f"# Günlük Ekonomi Bülteni — {b['date']}", "", f"> {b['note']}", "", "## Gün özeti", b["summary"], ""]
    if b.get("error"):
        L += [f"⚠ Takvim uyarısı: {b['error']}", ""]
    L += ["## Bugünün takvimi", "", "| Saat | Ülke | Olay | Etki | Beklenti | Önceki | Gerçekleşen |", "|---|---|---|---|---|---|---|"]
    L += [f"| {r['time']} | {r['ctry']} | {r['title']} | {r['impact']} | {r['forecast'] or '—'} | {r['previous'] or '—'} | {r['actual'] or '—'} |" for r in b["events"]] or ["| — | — | olay yok | | | | |"]
    L += ["", "## Beklenti okuması ve senaryolar"]
    for r in b["events"]:
        L += [f"- **{r['time']} {r['ctry']} {r['title']}** ({r['cat']}): " + (r["if_above"] or r["tone"] or "Sayısal beklenti yok."), ("  " + r["if_below"]) if r["if_below"] else ""]
    L += ["", "## Piyasaya göre sanal AL/SAT planı (senaryo)", ""]
    for t in b.get("trades", []):
        L.append(f"- **{t['market']}** — şimdiki net: **{t['net']}**" + ("" if t["live"] else " (veri bekleniyor)"))
        L += [f"  - {i['time']} {i['title']}: üstü gelirse {i['if_up']}, altı gelirse {i['if_dn']} · {i['state']}" + (f" → şimdi {i['now']}" if i["now"] else "") for i in t["items"]]
    L += ["", "## Kısa vadeli plan (bugün / gün içi)", ""] + [("- " + x if not x.startswith("  ") else x) for x in b["short_plan"]]
    L += ["", "## Piyasa bazında senaryo", ""]
    for p in b["plan"]:
        L += [f"- **{p['market']}** — {p['short']}", f"  - {p['long']}"]
    L += ["", "## Uzun vadeli bakış (hafta / ay)", "", b["long"]["bias"], ""] + [f"- {t}" for t in b["long"]["themes"]]
    if b["long"]["ahead"]:
        L += ["", "### Önümüzdeki 7 gün: yüksek etkili olaylar", ""] + [f"- {a['date']} {a['time']} {a['ctry']} {a['title']} (beklenti {a['forecast'] or '—'}, önceki {a['previous'] or '—'})" for a in b["long"]["ahead"]]
    return "\n".join(x for x in L if x is not None) + "\n"


def to_html(b: dict) -> str:
    md = _h.escape(to_md(b))
    return ("<!doctype html><html lang='tr'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Günlük Bülten " + b["date"] + "</title>"
            "<style>body{font:15px/1.55 system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;background:#0b1220;color:#e2e8f0}pre{white-space:pre-wrap}</style><body><pre>" + md + "</pre></body></html>")


# ---------- Slayt / PDF (Office sunum görünümü) ----------
_CSS = """
@page{size:1280px 720px;margin:0}
*{box-sizing:border-box}html,body{margin:0;background:#cbd5e1}
body{font:16px/1.5 'Segoe UI',system-ui,-apple-system,Arial,sans-serif;color:#0f172a;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.s{width:1280px;height:720px;position:relative;overflow:hidden;background:#f7f9fc;margin:0 auto 18px;page-break-after:always;break-after:page;padding:44px 64px}
@media print{html,body{background:none}.s{margin:0}}
.s h1{font-size:44px;margin:0;color:#0b1b3a;letter-spacing:-.5px}.s .sub{color:#64748b;font-size:15px;margin-top:2px}
.hd{display:flex;justify-content:space-between;align-items:flex-start}.hd .r{text-align:right;font-weight:700;color:#0b1b3a}.hd .r small{display:block;color:#2f6db5;letter-spacing:.5px;font-size:12px;margin-top:2px}
.bar{height:3px;margin:12px 0 18px;background:linear-gradient(90deg,#c0392b 0 38%,#4a90d9 38% 100%)}
.ft{position:absolute;left:64px;right:64px;bottom:22px;border-top:1px solid #d5dbe6;padding-top:8px;display:flex;justify-content:space-between;font-size:11.5px;color:#7b8699}
.card{background:#fff;border:1px solid #dbe2ee;border-radius:12px;padding:18px 22px}.card h3{margin:0 0 10px;color:#c0392b;font-size:19px}
.two{display:grid;grid-template-columns:5fr 6fr;gap:26px}
table{border-collapse:collapse;width:100%;font-size:14px}th{background:#0f2147;color:#fff;text-align:left;padding:9px 12px;font-size:12px;letter-spacing:.6px;border-bottom:3px solid #c0392b}
td{padding:8px 12px;border-bottom:1px solid #e6ebf3}tr:nth-child(even) td{background:#f3f6fb}.hi{color:#c0392b;font-weight:700}.mid{color:#b45309;font-weight:700}
.cover{background:linear-gradient(135deg,#0b1b3a,#16356b);color:#fff;padding:90px 80px}.cover h1{color:#fff;font-size:62px;line-height:1.1}.cover .tag{color:#7fb2ee;letter-spacing:3px;font-size:14px;font-weight:700}
.cover .bar{width:260px;margin:26px 0}.cover p{color:#c7d6ee;font-size:19px;max-width:820px}
.kpi{display:flex;gap:16px;margin-top:34px}.kpi div{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.18);border-radius:12px;padding:16px 22px;min-width:170px}.kpi b{font-size:34px;display:block}.kpi span{color:#9db7de;font-size:13px}
ul.l{margin:0;padding-left:20px}ul.l li{margin:7px 0}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.ag{background:#fff;border:1px solid #dbe2ee;border-left:5px solid #2f6db5;border-radius:10px;padding:12px 16px}.ag b{color:#0b1b3a}.ag i{display:block;color:#64748b;font-size:12px;font-style:normal;margin:1px 0 5px}.ag p{margin:0;font-size:13.5px}
.up{color:#15803d;font-weight:700}.dn{color:#b91c1c;font-weight:700}.mu{color:#64748b;font-weight:700}
.warn{margin-top:14px;font-size:13px;color:#7a5200;background:#fff6dd;border:1px solid #f0dca0;border-radius:8px;padding:8px 12px}
"""
_A = {"↑": '<span class="up">↑</span>', "↓": '<span class="dn">↓</span>', "↔": '<span class="mu">↔</span>'}


def _e(x) -> str:
    return _h.escape(str(x if x not in (None, "") else "—"))


def _imp(i: str) -> str:
    return '<span class="hi">YÜKSEK</span>' if i == "High" else '<span class="mid">ORTA</span>'


def to_slides(b: dict) -> str:
    d = datetime.fromisoformat(b["date"]).strftime("%d.%m.%Y"); rows = b["events"]; high = [r for r in rows if r["impact"] == "High"]
    S: list[str] = []

    def slide(title, sub, body):
        S.append(f"<section class='s'><div class='hd'><div><h1>{title}</h1><div class='sub'>{sub}</div></div><div class='r'>{d}<small>GÜNLÜK VERİ AJANDASI</small></div></div><div class='bar'></div>{body}"
                 f"<div class='ft'><span>Yatırım bilgi ve yorumları yatırım danışmanlığı kapsamında değildir. Hesap sanaldır.</span><span>@@N@@</span></div></section>")

    S.append(f"<section class='s cover'><div class='tag'>CRAZZYGORİLLA GLOBAL AI TRADING</div><h1>Günlük Ekonomi Bülteni<br>{d}</h1><div class='bar'></div><p>{_e(b['summary'])}</p>"
             f"<div class='kpi'><div><b>{len(rows)}</b><span>takvim olayı</span></div><div><b>{len(high)}</b><span>yüksek etkili</span></div><div><b>{len(b['crew']['agents'])}</b><span>bülten ajanı</span></div><div><b>{len(b['long']['ahead'])}</b><span>7 günlük ileri olay</span></div></div></section>")
    ev_txt = "; ".join(f"{r['time']} {r['ctry']} {r['title']}" for r in rows[:6]) or "Bugün Yüksek/Orta etkili olay bulunmuyor"
    mini = "".join(f"<tr><td>{_e(r['time'])}</td><td>{_e(r['ctry'])}</td><td>{_e(r['title'])}</td><td>{_imp(r['impact'])}</td></tr>" for r in rows[:8]) or "<tr><td colspan=4>Olay yok</td></tr>"
    slide("Ekonomik Takvim ve Genel Görünüm", "Sabah Piyasa Bülteni",
          f"<div class='two'><div class='card'><h3>Genel piyasa görünümü</h3><p>{_e(b['summary'])}</p><p>Öne çıkan başlıklar: {_e(ev_txt)}.</p><p>{_e(b['long']['bias'])}</p></div>"
          f"<div class='card'><h3>Ekonomik takvim</h3><table><tr><th>SAAT</th><th>ÜLKE</th><th>VERİ / GELİŞME</th><th>ÖNEM</th></tr>{mini}</table></div></div>")
    for i in range(0, max(len(rows), 1), 9):
        part = rows[i:i + 9]
        t = "".join(f"<tr><td>{_e(r['time'])}</td><td>{_e(r['ctry'])}</td><td>{_e(r['title'])}</td><td>{_e(r['forecast'])}</td><td>{_e(r['previous'])}</td><td>{_e(r['actual'])}</td><td>{_imp(r['impact'])}</td></tr>" for r in part) or "<tr><td colspan=7>Olay yok</td></tr>"
        slide("Ekonomik Takvim", "Beklenti · Önceki · Gerçekleşen", f"<div class='card'><table><tr><th>SAAT</th><th>ÜLKE</th><th>VERİ</th><th>BEKLENTİ</th><th>ÖNCEKİ</th><th>GERÇEKLEŞEN</th><th>ÖNEM</th></tr>{t}</table></div>")
    for i in range(0, len(high), 4):
        cards = "".join(f"<div class='card' style='margin-bottom:12px'><b>{_e(r['time'])} · {_e(r['ctry'])} · {_e(r['title'])}</b> <span class='mu'>({_e(r['cat'])})</span><p style='margin:6px 0 0;font-size:14px'>▲ {_e(r['if_above'] or r['tone'] or 'Sayısal beklenti yok.')}<br>▼ {_e(r['if_below'] or '')}</p></div>" for r in high[i:i + 4])
        slide("Beklenti Okuması", "Yüksek etkili veriler için 'üstü / altı gelirse' senaryosu", cards)
    B = {"AL": "<b class='up'>AL</b>", "SAT": "<b class='dn'>SAT</b>", "BEKLE": "<b class='mu'>BEKLE</b>"}
    tr = "".join(f"<tr><td><b>{_e(t['market'])}</b></td><td>{'; '.join(_e(i['title']) + ' → üstü ' + B[i['if_up']] + ' / altı ' + B[i['if_dn']] for i in t['items'][:2])}</td><td>{B[t['net']]}{'' if t['live'] else ' <small>(veri bekleniyor)</small>'}</td></tr>" for t in b.get("trades", [])) or "<tr><td colspan=3>Bugün ABD yüksek etkili verisi yok.</td></tr>"
    slide("Piyasaya Göre AL / SAT Planı", "Koşullu sanal işlem senaryosu · açıklanan veride şimdiki net yön", f"<div class='card'><table><tr><th>PİYASA</th><th>VERİYE GÖRE</th><th>ŞİMDİKİ NET</th></tr>{tr}</table></div><div class='warn'>Emir değildir; veri saatinde ilk 15 dk işlem açma, 1 saatlik kapanışı bekle.</div>")
    sp = "".join(f"<li>{_e(x.strip())}</li>" for x in b["short_plan"] if x.strip()) or "<li>Bugün plan gerektiren yüksek etkili veri yok.</li>"
    slide("Kısa Vadeli Plan", "Bugün / gün içi", f"<div class='card'><ul class='l'>{sp}</ul></div><div class='warn'>{_e(b['note'])}</div>")
    ms = "".join(f"<tr><td><b>{_e(p['market'])}</b></td><td>{_e(p['short'].replace('Kısa vade (bugün): ', ''))}</td><td>{_e(p['long'].replace('Uzun vade (hafta/ay): ', ''))}</td></tr>" for p in b["plan"]) or "<tr><td colspan=3>Bugün ABD yüksek etkili verisi yok.</td></tr>"
    slide("Piyasa Bazında Senaryo", "Dolar · Altın · Hisse · Kripto · Tahvil · Petrol", f"<div class='card'><table><tr><th>PİYASA</th><th>KISA VADE</th><th>UZUN VADE</th></tr>{ms}</table></div>")
    th = "".join(f"<li>{_e(t)}</li>" for t in b["long"]["themes"])
    ah = "".join(f"<tr><td>{_e(a['date'])}</td><td>{_e(a['time'])}</td><td>{_e(a['ctry'])}</td><td>{_e(a['title'])}</td><td>{_e(a['forecast'])}</td></tr>" for a in b["long"]["ahead"][:8]) or "<tr><td colspan=5>Önümüzdeki 7 gün için olay yok</td></tr>"
    slide("Uzun Vadeli Bakış", "Hafta / ay", f"<div class='two'><div class='card'><h3>Temalar</h3><ul class='l' style='font-size:14px'>{th}</ul></div><div class='card'><h3>Önümüzdeki 7 gün</h3><table><tr><th>TARİH</th><th>SAAT</th><th>ÜLKE</th><th>VERİ</th><th>BEKL.</th></tr>{ah}</table></div></div>")
    ag = b["crew"]["agents"]
    for i in range(0, len(ag), 9):
        slide("Bülten Ajanları", "Her ajan kendi alanını okuyup görüşünü yazar (kural tabanlı)", "<div class='grid'>" + "".join(f"<div class='ag'><b>{_e(a['name'])}</b><i>{_e(a['job'])}</i><p>{_e(a['says'])}</p></div>" for a in ag[i:i + 9]) + "</div>")
    sy = "".join(f"<tr><td><b>{_e(x['k'])}</b></td><td>{_e(x['v'])}</td></tr>" for x in b["crew"]["system"])
    slide("Çalışan Sistem Durumu", "Bülteni besleyen sistemlerin o anki durumu", f"<div class='card'><table><tr><th>BİLEŞEN</th><th>DURUM</th></tr>{sy}</table></div><div class='warn'>Okunamayan bilgi 'okunamadı' yazılır; hiçbir değer uydurulmaz. Ajanlar öneri/senaryo üretir, emir vermez.</div>")
    n = len(S); out = []
    for k, x in enumerate(S, 1):
        out.append(x.replace("@@N@@", f"{k}/{n}"))
    return "<!doctype html><html lang='tr'><meta charset='utf-8'><meta name='viewport' content='width=1280'><title>Günlük Bülten " + b["date"] + "</title><style>" + _CSS + "</style><body>" + "".join(out) + "</body></html>"


def to_pdf(b: dict) -> bytes | None:
    """Slaytları PDF'e çevirir (Playwright/Chromium kuruluysa). Yoksa None: uygulamadaki 'Yazdır → PDF' kullanılır."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            br = pw.chromium.launch(); pg = br.new_page(); pg.set_content(to_slides(b), wait_until="load")
            data = pg.pdf(width="1280px", height="720px", print_background=True, prefer_css_page_size=True); br.close(); return data
    except Exception:  # noqa: BLE001
        return None


def save(b: dict) -> list[str]:
    DIR.mkdir(parents=True, exist_ok=True); stem = DIR / f"{b['date']}_gunluk-bulten"
    stem.with_suffix(".md").write_text(to_md(b), encoding="utf-8"); stem.with_suffix(".html").write_text(to_html(b), encoding="utf-8")
    stem.with_suffix(".json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    (DIR / f"{b['date']}_gunluk-bulten-slayt.html").write_text(to_slides(b), encoding="utf-8")
    names = [stem.name + e for e in (".md", ".html", ".json")] + [f"{b['date']}_gunluk-bulten-slayt.html"]
    pdf = to_pdf(b)
    if pdf:
        (DIR / f"{b['date']}_gunluk-bulten.pdf").write_bytes(pdf); names.append(f"{b['date']}_gunluk-bulten.pdf")
    return names


def make(day=None, force: bool = False) -> dict:
    b = build(day, force); b["files"] = save(b); return b


def list_days() -> list[str]:
    if not DIR.exists():
        return []
    return sorted({p.name[:10] for p in DIR.glob("*_gunluk-bulten.json")}, reverse=True)


def load(day: str) -> dict | None:
    p = DIR / f"{day}_gunluk-bulten.json"
    if not p.exists():
        return None
    b = json.loads(p.read_text(encoding="utf-8")); b["md"] = to_md(b); b["html"] = to_html(b); b["slides"] = to_slides(b); return b


def _log(text: str, kind: str = "info"):
    _SEQ[0] += 1; LIVE.append({"id": _SEQ[0], "t": time.time(), "agent": "Canlı Bülten Ajanı", "kind": kind, "text": text})


def _diff(prev: dict | None, b: dict):
    """Önceki bülten ile karşılaştırır; yeni açıklanan veri / yeni olay varsa ajan haber verir."""
    if prev is None:
        _log(f"Nöbete başladım: {len(b['events'])} olay, {len(b['trades'])} piyasa için AL/SAT planı hazır."); return
    old = {(r["time"], r["title"]): r for r in prev["events"]}
    for r in b["events"]:
        o = old.get((r["time"], r["title"]))
        if o is None:
            _log(f"Yeni olay eklendi: {r['time']} {r['ctry']} {r['title']}")
        elif r["actual"] and not o["actual"]:
            note = f"{r['time']} {r['ctry']} {r['title']} açıklandı: gerçekleşen {r['actual']} (beklenti {r['forecast'] or '—'}), {r['surprise'] or 'sürpriz yok'}."
            if r["impact"] == "High" and r["country"] == "USD":
                acts = [f"{t['market']} {t['net']}" for t in b["trades"] if t["live"]]
                note += " Güncel net plan: " + ", ".join(acts) + "." if acts else ""
            _log(note, "release")


_PREV: dict = {"b": None}


def _loop():
    last = ""; t_force = 0.0
    while True:
        try:
            day = datetime.now().date(); force = time.time() - t_force >= max(REFRESH, 120)
            if force:
                t_force = time.time()
            b = build(day, force=force)
            if b["sig"] != last or not (DIR / f"{day.isoformat()}_gunluk-bulten.json").exists():
                _diff(_PREV["b"], b); b["crew"] = _crew(b); _PREV["b"] = b; save(b); last = b["sig"]
        except Exception:  # noqa: BLE001
            pass
        time.sleep(max(EVERY, 10))


def live(after: int = 0) -> dict:
    b = _PREV["b"]
    return {"sig": b["sig"] if b else None, "generated": b["generated"] if b else None, "every": EVERY, "msgs": [m for m in LIVE if m["id"] > after]}


_T: threading.Thread | None = None


def maybe_start():
    global _T
    if ENABLED and (_T is None or not _T.is_alive()):
        _T = threading.Thread(target=_loop, daemon=True, name="bulletin"); _T.start()
