"""Çalışma Masası: 11 day-trader becerisi + Karar Kurulu, TEK iş akışı (SANAL HESAP).

github.com/Jakeschincariol/day-trader-skill (MIT) paketindeki 11 ajanın her biri burada bir masada oturur ve
sonucunu sıradaki masaya verir:

  Tarayıcı → Haberci → Bilançocu → Kongre Takipçisi → Giriş Zamanlayıcı → Karar Kurulu → Çıkış Planlayıcı
  → Time Machine → Bütçeci → Risk Müdürü → Emir Masası → Alarmcı

Ajanlar kural tabanlıdır (LLM değil). Veri alınamazsa ajan bunu söyler, sayı UYDURMAZ. Emir Masası yalnız sanal
hesapta ve yalnız kullanıcı "Onayla" deyince pozisyon açar; gerçek emir yolu yoktur. Yatırım tavsiyesi değildir.
"""
from __future__ import annotations

import os
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app.analysis import data_quality
from app.core import runtime
from app.markets.registry import VENUES, get_instrument, get_market, venue_is_open
from app.services import agent_desk, back_office
from app.services import daytrader as dt

RUN_KIND = "workdesk_run"
RUN_TTL = 15 * 60          # plan bu kadar saniye sonra bayatlar, onaylanamaz
LATE_R = 0.5               # fiyat tetikten bu kadar R uzaklaştıysa giriş kaçmıştır
FLAT_MIN = 5               # kapanıştan kaç dakika önce düz (pozisyonsuz) olunur
NET_WAIT = 6.0             # SEC / Kongre kaynağını en çok bu kadar bekle; gelmezse arka planda sürer
NET_TTL, NET_FAIL_TTL = 1800, 120

TEAMS = [
    {"id": "kesif", "name": "Keşif", "color": "#38bdf8"},
    {"id": "plan", "name": "Plan", "color": "#a78bfa"},
    {"id": "kasa", "name": "Kasa & Risk", "color": "#f59e0b"},
    {"id": "icra", "name": "İcra", "color": "#22c55e"},
]
# id, ajan, görev, kaynak beceri, ekip
AGENTS = [
    ("scanner", "Tarayıcı", "Grafikleri tarar, kırılım arar", "trader-scanner", "kesif"),
    ("news", "Haberci", "Enstrümanın haberlerini okur", "trader-news", "kesif"),
    ("analyst", "Bilançocu", "SEC bilançosunu özetler", "trader-analyst", "kesif"),
    ("congress", "Kongre Takipçisi", "Kongre üyelerinin bildirimlerini izler", "trader-pelosi", "kesif"),
    ("entry", "Giriş Zamanlayıcı", "Girişin gelip gelmediğini söyler", "trader-entry", "plan"),
    ("council", "Karar Kurulu", "6 uzman ajanın bağımsız ikinci görüşü", "agent-desk", "plan"),
    ("exit", "Çıkış Planlayıcı", "Stop ve hedefi girişten önce koyar", "trader-exit", "plan"),
    ("timemachine", "Time Machine", "Planı geçmiş mumlarla binlerce kez oynatır", "trader-timemachine", "plan"),
    ("budget", "Bütçeci", "Kaç adet alınabileceğini hesaplar", "trader-budget", "kasa"),
    ("risk", "Risk Müdürü", "Limit aşan planı durdurur", "trader-risk", "kasa"),
    ("broker", "Emir Masası", "Bileti hazırlar, onayını bekler", "trader-broker", "icra"),
    ("alerts", "Alarmcı", "Stop, hedef ve kapanış saatini izler", "trader-alerts", "icra"),
]


def roster() -> dict:
    return {"teams": TEAMS, "back": back_office.roster(), "agents": [{"id": a, "name": n, "role": r, "skill": s, "team": t} for a, n, r, s, t in AGENTS],
            "limits": dt.LIMITS, "note": "Kural tabanlı ajanlar, sanal hesap. Gerçek emir göndermez; yatırım tavsiyesi değildir."}


def _f(v: float) -> str:
    """Türkçe sayı: 1.234,56 · küçük fiyatlarda daha çok hane."""
    a = abs(v)
    s = f"{v:,.{2 if a >= 100 or a == 0 else 4 if a >= 1 else 6}f}"
    if a and a < 100:
        s = s.rstrip("0")
        whole, _, dec = s.partition(".")
        s = whole + "." + dec.ljust(2, "0")
    return s.replace(",", "·").replace(".", ",").replace("·", ".")


def _qty(v: float) -> str:
    return f"{v:.6f}".rstrip("0").rstrip(".").replace(".", ",") if v % 1 else f"{int(v)}"


def _pc(v: float, d: int = 1) -> str:
    return "%" + f"{v:.{d}f}".replace(".", ",")


# ------------------------------------------------------------------ ağdan beslenen iki ajan (SEC, Kongre)

_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workdesk-net")
_NET: dict = {}
_NLOCK = threading.Lock()


def _net(key: str, fn):
    """-> ("ok", değer) | ("err", mesaj) | ("wait", None). Yavaş kaynak akışı kilitlemez."""
    with _NLOCK:
        e = _NET.get(key)
        if e and e["f"].done() and time.time() - e["t"] > (NET_FAIL_TTL if e["f"].exception() else NET_TTL):
            e = None
        if e is None:
            e = _NET[key] = {"f": _POOL.submit(fn), "t": time.time()}
    try:
        return "ok", e["f"].result(timeout=NET_WAIT)
    except TimeoutError:
        return ("err", "kaynak zaman aşımına uğradı") if e["f"].done() else ("wait", None)
    except Exception as exc:  # noqa: BLE001 - ajan hatayı kullanıcıya söyler
        return "err", str(exc)[:160] or type(exc).__name__


def _sec_ua() -> str | None:
    from app.skills import trader_facts
    ua = trader_facts.user_agent(None, None)
    mail = os.environ.get("SEC_EMAIL", "").strip()
    return ua or (f"Global AI Trading {mail}" if "@" in mail else None)


def _facts(symbol: str, ua: str) -> dict:
    from app.skills import trader_facts as tf
    fx = tf.Fetcher(ua)
    cik, name = tf.ticker_ciks(fx).get(symbol.upper().replace("-", "."), (None, None))
    if not cik:
        raise tf.FactsError("SEC'te XBRL bilançosu yok (ETF ya da yabancı şirket olabilir)")
    return tf.analyse(fx.json(tf.FACTS_URL % cik, f"companyfacts-CIK{cik}.json"), quarters=5, name=name)


def _congress() -> dict:
    from app.skills import trader_ptr as tp
    today = datetime.now(timezone.utc).date()
    rows = []
    for y in ([today.year] if today.month > 1 else [today.year, today.year - 1]):
        rows += tp.load_index(y)
    rows = sorted(tp.select(rows, None, "P"), key=lambda r: r["filed"] or "", reverse=True)
    pel = tp.select(rows, ["pelosi"], "P")
    read = []
    for r in pel[:2]:      # son iki Pelosi bildiriminin satırları (pdftotext kuruluysa)
        try:
            _, rep = tp._fetch_and_read(r["doc_id"], r["year"], os.path.join(tempfile.gettempdir(), "gat-ptr"), r["filed"])
        except (tp.PtrError, OSError):
            rep = None
        for x in (rep or {}).get("rows", []):
            read.append({"ticker": x.get("ticker"), "asset": x["asset"], "type": x["type"], "date": x["date"], "amount": x["amount"], "filed": r["filed"]})
    return {"latest": rows[:6], "pelosi": pel[:3], "trades": read}


# ------------------------------------------------------------------ masalar

class _Desk:
    def __init__(self) -> None:
        self.out: dict = {}

    def put(self, aid: str, status: str, headline: str, lines=(), **data) -> None:
        """status: ok (iş bitti) · warn (dikkat) · block (durdurdu) · wait (bekliyor) · off (veri/uygulama yok)"""
        self.out[aid] = {"id": aid, "status": status, "headline": headline, "lines": [x for x in lines if x], **data}

    def rows(self) -> list[dict]:
        return [{**dict(zip(("id", "name", "role", "skill", "team"), a)), **self.out[a[0]]} for a in AGENTS]


def _session(market: str, symbol: str) -> dict:
    """Seans durumu: açık mı, hangi gün, kaçta düz olunacak, ne kadar kaldı."""
    v = VENUES[get_instrument(market, symbol).venue]
    now = datetime.now(timezone.utc)
    tz = dt._tz(market, symbol)
    loc = now.astimezone(tz)
    is_open = venue_is_open(v.id, now)
    out = {"open": is_open, "today": loc.date(), "tz": str(tz), "flat_by": None, "mins_left": None}
    if v.kind == "exchange":
        h, m = v.sessions[-1][2:]
        close = loc.replace(hour=h, minute=m, second=0, microsecond=0)
    else:     # 7/24 ve 24/5 piyasalar: gün, UTC gece yarısında biter
        close = loc.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    out["flat_by"] = (close - timedelta(minutes=FLAT_MIN)).strftime("%H:%M")
    if is_open:
        out["mins_left"] = max(0, int((close - loc).total_seconds() // 60) - FLAT_MIN)
    return out


def _progress(bars, k: int, stop: float, target: float) -> str | None:
    """Tetikten sonra plan zaten bitti mi? Aynı mumda ikisi de görüldüyse stop sayılır (temkinli)."""
    for b in bars[k + 1:]:
        if b["l"] <= stop:
            return "stop"
        if b["h"] >= target:
            return "target"
    return None


def _setup(market: str, symbol: str, or_bars: int, stop_rule: str, target_r: float) -> dict:
    """Bir enstrümanın kurulumunu çözer: seans, tetik, plan ve 'hâlâ girilebilir mi?' sorusu."""
    f, days = dt.sessions(market, symbol, 700)
    if not days:
        raise dt.DTError("Bu sembol için mum verisi yok")
    ses, day = _session(market, symbol), list(days)[-1]
    bars, tz = days[day], dt._tz(market, symbol)
    st = dt.orb_state(bars, or_bars, tz)
    live = ses["open"] and day == ses["today"]
    fr = data_quality.freshness(f, get_instrument(market, symbol).venue)
    eq = get_market(market).asset_class == "equity"
    S = {"frame": f, "bars": bars, "tz": tz, "day": day, "state": st, "ses": ses, "live": live, "fresh": fr, "plan": None, "phase": st["state"], "error": None}
    if st["state"] != "triggered":
        return S
    try:
        p = dt.plan(st["entry"], stop_rule, 0.0, target_r, st["or_high"], st["or_low"], dt.dp_for(st["entry"], eq))
        S.update(plan=p, bar=st["bar_index"])
        if not live:
            S["phase"] = "replay"                     # seans kapalı: son seansın tekrarı, onaylanamaz
            return S
        done, last = _progress(bars, st["bar_index"], p["stop"], p["target"]), bars[-1]["c"]
        if done or last <= p["stop"]:
            S["phase"] = "done_target" if done == "target" else "done_stop"
        elif last > st["entry"] + LATE_R * p["risk"]:
            S["phase"] = "late"
        else:                                         # hâlâ geçerli: bugün ödeyeceğin fiyattan yeniden hesapla
            S.update(phase="enter", bar=len(bars) - 1, plan=dt.plan(last, stop_rule, 0.0, target_r, st["or_high"], st["or_low"], dt.dp_for(last, eq)))
    except dt.DTError as e:
        S.update(phase="badplan", error=str(e))
    return S


_RANK = {"enter": 0, "replay": 1, "late": 2, "waiting": 3, "forming": 4, "badplan": 5, "done_target": 6, "done_stop": 7, "below": 8}


def _pick(market: str, rows: list[dict], or_bars: int, stop_rule: str, target_r: float) -> tuple[str, dict]:
    """Taramadan en iyi adayı seçer: önce hâlâ girilebilen kurulum, sonra kırılımı en yakın olan."""
    best = None
    order = {"triggered": 0, "waiting": 1, "forming": 2, "below": 3}      # tetiğe en yakın olan önce: uzaklaşan zaten kaçmıştır
    for r in sorted(rows, key=lambda r: (order.get(r["state"], 9), r.get("pct_over") or 0))[:15]:
        try:
            s = _setup(market, r["symbol"], or_bars, stop_rule, target_r)
        except Exception:  # noqa: BLE001 - bozuk veri: sıradaki aday
            continue
        rank = _RANK.get(s["phase"], 9)
        if best is None or rank < best[0]:
            best = (rank, r["symbol"], s)
        if rank == 0:
            break
    if best is None:
        raise dt.DTError("Bu piyasada incelenebilen enstrüman yok (veri alınamadı)")
    return best[1], best[2]


def _today_usage(store, market: str) -> tuple[float, int]:
    """Bugün masadan açılan sanal işlemler: (riske giren + gerçekleşen kayıp, işlem sayısı)."""
    from app.execution import paper_trading
    today = datetime.now(timezone.utc).date()
    lost, n = 0.0, 0
    for p in paper_trading.positions(store):
        if not str(p.get("decision_id") or "").startswith("masa-") or p["market"] != market:
            continue
        if datetime.fromtimestamp(p["opened_ts"], timezone.utc).date() != today:
            continue
        n += 1
        lost += p["qty"] * max(0.0, p["entry"] - p["stop"]) if p["status"] == "open" else max(0.0, -p.get("pnl", 0.0))
    return round(lost, 2), n


def _news(terminal, market: str, symbol: str) -> list[dict]:
    from app.services import news_feed
    ins, now = get_instrument(market, symbol), time.time()
    keys = {symbol.split("/")[0].lower(), *(a.lower() for a in ins.aliases)}
    names = {k for k in keys | {ins.name.lower()} if len(k) >= 4}
    out = []
    for r in terminal.sources.recent_news(400):
        if keys & {str(s).lower() for s in r.get("symbols", [])}:
            out.append({"title": r["title"], "source": r["domain"], "age_h": round((now - r["published_ts"]) / 3600, 1), "score": r["sentiment_score"], "demo": bool(r.get("demo"))})
    for r in news_feed.get_feed().snapshot(300)["items"]:
        if now - r["ts"] < 48 * 3600 and any(k in (r["title"] + " " + r["summary"]).lower() for k in names):
            out.append({"title": r["title"], "source": r["source"], "age_h": round((now - r["ts"]) / 3600, 1), "score": None, "demo": False})
    real = [x for x in out if not x["demo"]]
    return sorted(real or out, key=lambda x: x["age_h"])[:6]


def run(terminal, user: str, market: str, symbol: str = "", account: float = 5000.0, max_loss: float = 50.0, or_bars: int = 2,
        stop_rule: str = "or_mid", target_r: float = 2.0, replays: int = 5000) -> dict:
    mdef = get_market(market)
    if symbol:
        get_instrument(market, symbol)
    D, cur, sim_mode = _Desk(), mdef.currency, runtime.CFG.data_mode == "simulated"

    # 1 · Tarayıcı
    sc = dt.scan(market, or_bars, 40)
    trig = [r for r in sc["rows"] if r["state"] == "triggered"]
    picked_by = "sen" if symbol else "Tarayıcı"
    if symbol:
        S = _setup(market, symbol, or_bars, stop_rule, target_r)
    else:
        symbol, S = _pick(market, sc["rows"], or_bars, stop_rule, target_r)
    f, bars, st, ses, p, phase = S["frame"], S["bars"], S["state"], S["ses"], S["plan"], S["phase"]
    ins, sim = get_instrument(market, symbol), bool(f.is_simulated)
    D.put("scanner", "ok" if trig else "wait", f"{len(sc['rows'])} grafik tarandı, {len(trig)} kırılım var",
          [f"Seçilen: {symbol} ({ins.name}), seçen: {picked_by}"] + [f"{r['symbol']}: {r['msg']}" for r in sc["rows"][:4] if r["symbol"] != symbol],
          rows=[{k: r.get(k) for k in ("symbol", "state", "pct_over", "last")} for r in sc["rows"][:8]])

    # 2 · Haberci
    try:
        news = _news(terminal, market, symbol)
    except Exception:  # noqa: BLE001
        news = []
    neg = sum(1 for n in news if (n["score"] or 0) <= -0.3)
    demo = any(n["demo"] for n in news)
    if news:
        D.put("news", "warn" if neg else "ok", f"{len(news)} haber" + (f", {neg} tanesi olumsuz" if neg else "") + (" (DEMO)" if demo else ""),
              [f"{n['title']} · {n['source']}, {n['age_h']:.0f} sa önce" for n in news[:4]], news=news)
    else:
        D.put("news", "off", "Bu enstrüman için yeni haber bulunamadı", ["Haber kaynaklarına ulaşılamıyorsa da burası boş kalır."])

    # 3 · Bilançocu (yalnız ABD hisseleri: SEC EDGAR)
    if market != "us_equities":
        D.put("analyst", "off", "Bilanço yok: SEC yalnız ABD şirketlerini kapsar")
    elif sim_mode:
        D.put("analyst", "off", "Simülasyon modunda SEC'e bağlanılmaz", ["Gerçek bilanço için DATA_MODE=auto ile başlat."])
    elif not (ua := _sec_ua()):
        D.put("analyst", "off", "SEC kimlik istiyor", ['.env dosyasına SEC_EMAIL ya da SEC_USER_AGENT="Ad e-posta" ekle.'])
    else:
        kind, v = _net(f"sec:{symbol}", lambda: _facts(symbol, ua))
        rows = v["rows"] if kind == "ok" else []
        if rows:
            q, pc = rows[0], lambda x: "—" if x is None else ("+" if x > 0 else "") + f"{x:.1f}%".replace(".", ",")
            weak = (q["revenue_yoy"] or 0) < 0 or (q["eps_yoy"] or 0) < 0
            D.put("analyst", "warn" if weak else "ok", f"{q['fiscal']}: gelir {pc(q['revenue_yoy'])}, hisse başı kâr {pc(q['eps_yoy'])} (yıllık)",
                  [f"Net marj {pc(q['net_margin'])}, faaliyet marjı {pc(q['operating_margin'])}", f"Çeyrek sonu {q['end']}, dosyalama {q.get('filed') or '—'} (SEC)"],
                  quarters=[{k: r.get(k) for k in ("fiscal", "revenue", "net_income", "revenue_yoy", "net_margin")} for r in rows[:5]])
        else:
            D.put("analyst", "wait" if kind == "wait" else "off", "SEC verisi yolda, bir sonraki turda gelir" if kind == "wait" else "SEC bilançosu alınamadı", [v if kind == "err" else ""])

    # 4 · Kongre Takipçisi
    if sim_mode:
        D.put("congress", "off", "Simülasyon modunda Kongre kaydına bağlanılmaz", ["Gerçek bildirimler için DATA_MODE=auto ile başlat."])
    else:
        kind, v = _net("congress", _congress)
        if kind == "ok":
            mine = [t for t in v["trades"] if t["ticker"] and t["ticker"].upper() == symbol.upper()] if market == "us_equities" else []
            tt = {"P": "alım", "S": "satım"}
            D.put("congress", "ok", f"{symbol}: Pelosi bildiriminde geçiyor" if mine else f"Son bildirim: {v['latest'][0]['name']}, {v['latest'][0]['filed']}" if v["latest"] else "Bu yıl bildirim yok",
                  [f"{t['ticker']} {tt.get(t['type'][:1], t['type'])}, {t['amount']}, işlem {t['date']}" for t in (mine or v["trades"])[:3]]
                  + [f"{r['name']} ({r['district']}), {r['filed']}" for r in v["latest"][:3]] + ["Herkese açık bildirimdir; işlemden 45 güne kadar geç gelir."], filings=v["latest"])
        else:
            D.put("congress", "wait" if kind == "wait" else "off", "Kongre kaydı yolda, bir sonraki turda gelir" if kind == "wait" else "Kongre kaydına ulaşılamadı", [v if kind == "err" else ""])

    # 5 · Giriş Zamanlayıcı
    lvl = f"Açılış aralığı {_f(st['or_low'])} – {_f(st['or_high'])}, son fiyat {_f(st['last'])}" if "or_high" in st else ""
    head = {"enter": ("ok", f"GİR: {st.get('at')} mumu aralığın üstünde kapandı"), "replay": ("warn", f"Seans kapalı: {S['day']:%d.%m} seansının tekrarı"),
            "late": ("block", "KAÇTI: fiyat tetikten çok uzaklaştı, kovalama"), "waiting": ("wait", "BEKLE: aralığın üstünde kapanış yok"),
            "forming": ("wait", "BEKLE: açılış aralığı oluşuyor"), "below": ("block", "İPTAL: fiyat aralığın altına indi"),
            "badplan": ("block", "Kurulum planlanamıyor"), "done_target": ("block", "BİTTİ: bu kurulum hedefe zaten değdi"),
            "done_stop": ("block", "BİTTİ: bu kurulum stopa zaten değdi")}[phase]
    D.put("entry", head[0], head[1], [st["msg"], lvl, S["error"], "Yalnız alış yönü (long) izlenir."])

    # Arka Ofis: indikatörler, strateji ordusu ve takvim aynı varlığa bakar; sonuçları Karar Kurulu'nun önüne gelir
    back = back_office.look(market, symbol, _net)
    team = {t[0]: t[1] for t in back_office.TEAMS}
    notes = [f"{team[k]}: {b['headline']}" for k, b in back.items() if b["status"] != "off"]

    # 6 · Karar Kurulu (uygulamanın 6 ajanlık karar hattı; bağımsız ikinci görüş)
    against = False
    try:
        a = agent_desk.run(market, symbol, "1h", account)
        votes = [{"name": x["name"], "vote": x["vote"], "headline": x["headline"]} for x in a["agents"]]
        up, dn = sum(v["vote"] == "LONG" for v in votes), sum(v["vote"] == "SHORT" for v in votes)
        against = dn > up
        w = {"LONG": "AL", "SHORT": "SAT", "FLAT": "yönsüz", "PASS": "pas"}
        D.put("council", "warn" if against else "ok", f"{up} AL, {dn} SAT, {len(votes) - up - dn} pas" + (": plana karşı" if against else ""),
              [f"{v['name']}: {w.get(v['vote'], v['vote'])} · {v['headline']}" for v in votes] + notes, votes=votes)
    except Exception as e:  # noqa: BLE001
        D.put("council", "off", "Kurul toplanamadı", [str(e)[:140]] + notes)

    # 7-10 · plan, Time Machine, bütçe, risk
    size = risk = tm = None
    skip = ("wait", "Giriş gelince hesaplanır")
    if p is None:
        for aid in ("exit", "timemachine", "budget", "risk"):
            D.put(aid, *skip)
    else:
        D.put("exit", "ok", f"Stop {_f(p['stop'])}, hedef {_f(p['target'])}",
              [f"Giriş {_f(p['entry'])}, stop: {p['stop_label']}", f"Adet başına risk {_f(p['risk'])}, ödül/risk {p['reward_risk']:g}".replace(".", ","), f"En geç {ses['flat_by']} pozisyonsuz ({ses['tz']})"])
        try:
            tm = dt.time_machine(market, symbol, p, or_bars, S["bar"], replays, 19, stop_rule)
            mc, h = tm["mc"], tm["history"]
            D.put("timemachine", "ok" if mc["avg_R"] > 0 else "warn", f"Hedef {_pc(100 * mc['p_target'])}, stop {_pc(100 * mc['p_stop'])}",
                  [re.sub(r"(\d)\.(\d)", r"\1,\2", tm["verdict"]), f"{mc['replays']} senaryo, ortalama {mc['avg_R']:+.2f}R".replace(".", ","),
                   f"Aynı kural son {h['sessions']} seansta {h['triggered']} kez tetiklendi: {h['target']} hedef, {h['stop']} stop, {h['close']} kapanış", *tm["notes"]], bands=mc["bands"])
        except dt.DTError as e:
            D.put("timemachine", "off", "Senaryo üretilemedi", [str(e)])
        size = dt.size(account, max_loss, p, fractional=mdef.asset_class in ("crypto", "fx"))
        cap = dt.LIMITS["max_pos_pct"]
        if size["pct_of_account"] > cap:       # Bütçeci tavanı kendisi uygular; Risk Müdürü'ne geçemeyecek plan yollamaz
            size = dt.size(account, max_loss, p, cash=account * cap / 100, fractional=mdef.asset_class in ("crypto", "fx"))
            size["bound_by"] = "pozisyon tavanı"
        D.put("budget", "ok" if size["qty"] > 0 else "block", f"{_qty(size['qty'])} adet, {_f(size['cost'])} {cur}",
              [f"Belirleyen sınır: {size['bound_by']}", f"Stopta kayıp {_f(size['loss_at_stop'])} {cur}", f"Hedefte kazanç {_f(size['gain_at_target'])} {cur}", f"Hesabın {_pc(size['pct_of_account'])}'i"])
        used, n = _today_usage(terminal.store, market)
        risk = dt.risk_check(p, size, account, {"max_loss": max_loss, "daily_loss": max_loss * 3}, used, n)
        from app.risk import kill_switch
        if kill_switch.status(terminal.store)["active"]:
            risk["verdict"] = "ENGEL"
            risk["fails"].insert(0, "Kill switch açık")
        if S["live"] and (ses["mins_left"] or 0) <= 0:
            risk["verdict"] = "ENGEL"
            risk["fails"].append(f"Kapanışa az kaldı: {ses['flat_by']} sonrası yeni giriş yok")
        D.put("risk", "ok" if risk["verdict"] == "GEÇTİ" else "block", f"{risk['verdict']}: {len(risk['passes'])} geçti, {len(risk['fails'])} takıldı",
              ["✖ " + x for x in risk["fails"]] + ["✔ " + x for x in risk["passes"]], checks={"passes": risk["passes"], "fails": risk["fails"]})

    # 11 · Emir Masası, 12 · Alarmcı, hüküm
    warns = [D.out[a]["headline"] for a in ("news", "analyst", "council", "timemachine") if D.out[a]["status"] == "warn"]
    warns += [f"{team[k]}: {b['headline']}" for k, b in back.items() if b["status"] == "warn"]
    can = bool(phase == "enter" and risk and risk["verdict"] == "GEÇTİ" and S["fresh"]["fresh"])
    if can:
        verdict = ("DİKKAT", "Plan geçti ama itiraz var: " + "; ".join(warns)) if warns else ("HAZIR", "Bütün masalar geçti, onayını bekliyor")
    elif phase == "replay":
        verdict = ("TEKRAR", "Seans kapalı. Bu, son seansın tekrarıdır; onaylanamaz")
    elif phase in ("waiting", "forming"):
        verdict = ("BEKLE", D.out["entry"]["headline"])
    elif phase == "enter":
        verdict = ("ENGEL", "; ".join(risk["fails"]) if risk and risk["fails"] else "Veri eski: " + S["fresh"]["note"])
    else:
        verdict = ("ENGEL", D.out["entry"]["headline"])
    ticket = None
    if p and size:
        ticket = {"side": "AL", "symbol": symbol, "qty": size["qty"], "entry": p["entry"], "stop": p["stop"], "target": p["target"], "max_loss": size["loss_at_stop"], "currency": cur, "paper": True}
    D.put("broker", "ok" if can else "wait", "Bilet hazır, onayını bekliyor" if can else "Onaylanacak bilet yok",
          [f"AL {_qty(ticket['qty'])} {symbol} @ {_f(p['entry'])}" if ticket else "", f"Koruma: stop {_f(p['stop'])}, hedef {_f(p['target'])}" if ticket else "", "Yalnız sanal hesap. Sen onaylamadan açılmaz."], ticket=ticket)
    D.put("alerts", "ok" if can else "wait", f"3 alarm hazır: stop, hedef, {ses['flat_by']}" if can else "Kurulacak alarm yok",
          [f"Stop {_f(p['stop'])}", f"Hedef {_f(p['target'])}", f"{ses['flat_by']} pozisyonu kapat hatırlatması"] if p else [])

    k = S.get("bar", len(bars) - 1)
    out = {"market": market, "market_name": mdef.name, "symbol": symbol, "name": ins.name, "currency": cur, "day": S["day"].isoformat(), "live": S["live"], "sim": sim, "source": f.source,
           "phase": phase, "verdict": {"code": verdict[0], "text": verdict[1]}, "can_approve": can, "stations": D.rows(), "plan": p, "size": size, "ticket": ticket,
           "or": {"high": st.get("or_high"), "low": st.get("or_low"), "bars": or_bars}, "entry_bar": k if p else None,
           "bars": [[dt._clock(b["t"], S["tz"]), b["o"], b["h"], b["l"], b["c"]] for b in bars], "created_ts": time.time(), "expires_ts": time.time() + RUN_TTL, "flat_by": ses["flat_by"],
           "disclaimer": "Kural tabanlı senaryo, sanal hesap. Yatırım tavsiyesi değildir." + (" Veri SİMÜLASYON: gerçek piyasa sonucu değildir." if sim else "")}
    back["b-yayin"] = back_office.summary(out, _f)
    out["back"] = [back[t[0]] for t in back_office.TEAMS]
    if can:
        st_ = terminal.store
        rid = f"{st_.next_id(RUN_KIND)}"
        st_.put(RUN_KIND, rid, {"id": rid, "user": user, "market": market, "symbol": symbol, "plan": p, "size": size, "account": account, "max_loss": max_loss,
                                "or_bars": or_bars, "stop_rule": stop_rule, "target_r": target_r, "created_ts": out["created_ts"], "source": f.source, "status": "ready"})
        out["run_id"] = rid
        for old in st_.list(RUN_KIND, limit=200):       # masa sürekli döndüğü için süresi çoktan geçmiş, kullanılmamış biletler birikmesin
            if old["status"] == "ready" and out["created_ts"] - old["created_ts"] > 2 * RUN_TTL:
                st_.delete(RUN_KIND, old["id"])
    return out


def approve(terminal, user: str, run_id: str) -> dict:
    """Kullanıcının açık onayı. Her şey ŞU ANKİ duruma göre yeniden denetlenir; tek kullanımlıktır. Sanal hesap."""
    from app.execution import paper_trading
    from app.risk import kill_switch
    from app.services import watch_tools
    store = terminal.store
    with store.lock:
        r = store.get(RUN_KIND, str(run_id))
        if not r or r["user"] != user:
            raise LookupError("Bilet bulunamadı")
        if r["status"] != "ready":
            raise ValueError("Bu bilet zaten kullanıldı")
        if time.time() - r["created_ts"] > RUN_TTL:
            raise ValueError("Bilet 15 dakikadan eski: yeni turu bekle")
        if kill_switch.status(store)["active"]:
            raise ValueError("Kill switch açık: yeni pozisyon açılamaz")
        m, sym, p, s = r["market"], r["symbol"], r["plan"], r["size"]
        if any(x["market"] == m and x["symbol"] == sym for x in paper_trading.positions(store, "open")):
            raise ValueError("Bu enstrümanda zaten açık sanal pozisyon var")
        cur = _setup(m, sym, r["or_bars"], r["stop_rule"], r["target_r"])
        if cur["phase"] != "enter" or not cur["fresh"]["fresh"]:
            raise ValueError("Kurulum artık geçerli değil: yeni turu bekle")
        if abs(cur["bars"][-1]["c"] - p["entry"]) > LATE_R * p["risk"]:
            raise ValueError("Fiyat biletten uzaklaştı: yeni turu bekle")
        used, n = _today_usage(store, m)
        chk = dt.risk_check(p, s, r["account"], {"max_loss": r["max_loss"], "daily_loss": r["max_loss"] * 3}, used, n)
        if chk["verdict"] != "GEÇTİ":
            raise ValueError("Risk Müdürü durdurdu: " + "; ".join(chk["fails"]))
        md = get_market(m)
        costs = {"commission_bps": md.commission_bps, "slippage_bps": md.base_slippage_bps, "half_spread_bps": 1.0}
        pos = paper_trading.open_position(store, {"id": f"masa-{run_id}", "market": m, "symbol": sym, "name": get_instrument(m, sym).name,
                                                  "plan": {"side": "long", "entry": p["entry"], "stop": p["stop"], "target": p["target"], "costs": costs},
                                                  "sizing": {"qty": s["qty"]}, "data": {"source": r["source"]}})
        r.update(status="used", position_id=pos["id"])
        store.put(RUN_KIND, str(run_id), r)
    rules = [watch_tools.add_rule(store, m, sym, "PRICE_BELOW", p["stop"]), watch_tools.add_rule(store, m, sym, "PRICE_ABOVE", p["target"])]
    terminal.add_alert("info", "paper_open", f"Çalışma Masası: {sym} sanal alış açıldı ({_qty(pos['qty'])} @ {_f(pos['entry'])}); {cur['ses']['flat_by']} öncesi kapat", m, sym)
    return {"opened": pos, "alarms": [x["id"] for x in rules], "flat_by": cur["ses"]["flat_by"]}
