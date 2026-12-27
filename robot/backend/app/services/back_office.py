"""Arka Ofis: Çalışma Masası'nın arkasındaki yardımcı ekipler. Masa çalışınca dördü de aynı varlığa bakar.

  İndikatör Ekibi   41 indikatör ajanının AL/SAT/BEKLE oyu (Karar Kurulu'na gider; çoğunluk SAT ise plana itiraz sayılır)
  Strateji Ordusu   strateji kütüphanesindeki her kuralın bütün ayarları: kaçı şu an alışta (bilgi verir, itiraz etmez)
  Araştırma Ekibi   ekonomi takvimi: önümüzdeki 24 saatin önemli açıklamaları (2 saat içinde yüksek etkili olay varsa itiraz)
  Yayın Ekibi       masanın sonucunu paylaşılabilir kısa bir özete çevirir (karara karışmaz)

Kural tabanlıdır (LLM değil). Veri alınamazsa ekip bunu söyler, sayı UYDURMAZ. Yatırım tavsiyesi değildir.
"""
from __future__ import annotations

import time

from app.core import runtime
from app.services import market_feed as feed

TF, BARS = "1h", 1500      # Karar Kurulu ile aynı mumlar: ikinci kez indirilmez
NEAR_MIN, AHEAD_MIN = 120, 24 * 60

# id, ekip, kadro, görev, renk
TEAMS = [
    ("b-ind", "İndikatör Ekibi", 41, "Her indikatör bir ajan: AL, SAT ya da BEKLE der", "#2dd4bf"),
    ("b-ordu", "Strateji Ordusu", 100, "Bütün strateji kurallarını aynı anda dener", "#f472b6"),
    ("b-ara", "Araştırma Ekibi", 9, "Takvimi, ülkeleri ve dipleri izler", "#facc15"),
    ("b-yayin", "Yayın Ekibi", 200, "Masanın sonucunu özetler, video ve bülten hazırlar", "#fb923c"),
]


def roster() -> list[dict]:
    return [{"id": i, "name": n, "count": c, "role": r, "color": k} for i, n, c, r, k in TEAMS]


def _row(tid: str, status: str, headline: str, lines=(), **data) -> dict:
    return {"id": tid, "status": status, "headline": headline, "lines": [x for x in lines if x], **data}


def _tr(x: float, d: int = 0) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def indicators(f, market: str, symbol: str) -> dict:
    from app.services import indicator_agents
    r = indicator_agents.snapshot(f, market, symbol, 20)
    t = r["tally"]
    top = sorted((a for a in r["agents"] if a["v"]), key=lambda a: -a["streak"])
    lines = [f"{a['name']}: {a['vote']}, {a['say']}" for v in (1, -1) for a in [x for x in top if x["v"] == v][:2]]
    return _row("b-ind", "warn" if t["score"] <= -0.2 else "ok" if t["score"] >= 0.2 else "wait",
                f"{t['buy']} AL, {t['sell']} SAT, {t['hold']} BEKLE: {t['verdict']}", lines, tally=t)


def strategies(f) -> dict:
    from app.analysis import strategies as S
    on = tot = 0
    rules: list[tuple[str, int, int]] = []
    for name, _cat, fn, grid, _desc in S.STRATEGIES.values():
        v = []
        for p in S._grid(grid):
            try:
                v.append(int(fn(f, **p)[-1] == 1))
            except Exception:  # noqa: BLE001 - tek kural hesaplanamazsa sayılmaz
                continue
        if v:
            rules.append((name, sum(v), len(v)))
            on += sum(v)
            tot += len(v)
    if not tot:
        return _row("b-ordu", "off", "Strateji hesaplanamadı")
    pc = 100 * on / tot
    full = [n for n, a, b in rules if a == b]
    none = [n for n, a, _ in rules if not a]
    return _row("b-ordu", "ok" if pc >= 50 else "wait", f"{tot} denemenin {on} tanesi alışta (%{_tr(pc)})",
                [f"{len(rules)} kural, {tot} farklı ayar", "Alışta: " + ", ".join(full[:4]) if full else "", "Nakitte: " + ", ".join(none[:4]) if none else "",
                 "Kurallar yalnız alış ya da nakit der; satış oyu yoktur."], on=on, total=tot)


def calendar(now: float | None = None) -> dict:
    from app.services import econ_video
    now = now or time.time()
    r = econ_video.events()
    ev = [(e, round((e["ts"] - now) / 60)) for e in r["events"] if e.get("impact") == "High" and not e.get("actual")]
    ev = sorted(((e, m) for e, m in ev if 0 <= m <= AHEAD_MIN), key=lambda x: x[1])
    if not r["events"]:
        return _row("b-ara", "off", "Ekonomi takvimi alınamadı", [str(r.get("error") or "")[:140]])
    demo = " (DEMO)" if r.get("demo") else ""
    if not ev:
        return _row("b-ara", "ok", "24 saat içinde yüksek etkili açıklama yok" + demo)
    near = ev[0][1] <= NEAR_MIN
    when = lambda m: f"{m} dk sonra" if m < 60 else f"{round(m / 60)} saat sonra"  # noqa: E731
    return _row("b-ara", "warn" if near else "ok", f"{ev[0][0]['title']} {when(ev[0][1])}{demo}" if near else f"24 saatte {len(ev)} önemli açıklama{demo}",
                [f"{e.get('ctry', '')} {e['title']}: {when(m)}".strip() for e, m in ev[:5]], events=len(ev))


def look(market: str, symbol: str, net) -> dict[str, dict]:
    """İlk üç ekip. net: workdesk._net (yavaş kaynak masayı kilitlemesin)."""
    out: dict[str, dict] = {}
    try:
        f = feed.get_frame(market, symbol, TF, BARS)
        if len(f.c) < 60:
            raise ValueError(f"yetersiz mum ({len(f.c)})")
    except Exception as e:  # noqa: BLE001 - ekip hatayı kullanıcıya söyler
        f, err = None, str(e)[:140]
    for tid, fn in (("b-ind", lambda: indicators(f, market, symbol)), ("b-ordu", lambda: strategies(f))):
        if f is None:
            out[tid] = _row(tid, "off", "Mum verisi alınamadı", [err])
            continue
        try:
            out[tid] = fn()
        except Exception as e:  # noqa: BLE001
            out[tid] = _row(tid, "off", "Hesaplanamadı", [str(e)[:140]])
    if runtime.CFG.data_mode == "simulated":
        out["b-ara"] = _row("b-ara", "off", "Simülasyon modunda takvime bağlanılmaz")
    else:
        kind, v = net("calendar", calendar_events)
        out["b-ara"] = calendar() if kind == "ok" else _row("b-ara", "wait" if kind == "wait" else "off", "Takvim yolda, bir sonraki turda gelir" if kind == "wait" else "Ekonomi takvimi alınamadı", [v if kind == "err" else ""])
    return out


def calendar_events() -> bool:
    from app.services import econ_video
    econ_video.events()
    return True


def summary(r: dict, f_=str) -> dict:
    """Yayın Ekibi: masanın sonucundan paylaşılabilir metin. Yalnız masadaki rakamları kullanır."""
    v, p = r["verdict"], r["plan"]
    txt = [f"{r['symbol']} ({r['name']}), {r['day'][8:10]}.{r['day'][5:7]}", f"Masa kararı: {v['code']}. {v['text']}"]
    if p:
        txt.append(f"Plan: giriş {f_(p['entry'])}, stop {f_(p['stop'])}, hedef {f_(p['target'])} {r['currency']}")
    if r["sim"]:
        txt.append("SİMÜLASYON verisi: gerçek piyasa sonucu değildir.")
    txt.append("Sanal hesap. Genel bilgidir, yatırım danışmanlığı değildir.")
    return _row("b-yayin", "ok", "Özet hazır, paylaşabilirsin", txt[:-1], share="\n".join(txt))
