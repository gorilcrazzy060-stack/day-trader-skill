"""Dip Ekibi: Borsa İstanbul'daki düşüşteki hisseleri CANLI tartışan 9 ajan (API anahtarı gerekmez).

Veri: tarayıcının günlük mumları (Yahoo, ücretsiz). Her ajan kendi uzmanlığıyla oy verir:
  Veri Toplayıcı · BIST 100 Analisti · Dip Dedektörü · Aşırı Satım · Hacim · Dönüş · Risk · Bilanço · Dip Hisse Avcısı (karar)
Bilanço Ajanı yalnız girilmiş bilanço verisiyle oy verir; veri yoksa bunu açıkça söyler (uydurma yok).
Karar etiketleri: ADAY / İZLE / DÜŞEN BIÇAK / DİP DEĞİL. Hiçbiri al-sat tavsiyesi değildir; gerçek emir gönderilmez.

Motor olay güdümlüdür: bir hissenin etiketi değişince (örn. İZLE -> ADAY) tartışma öne alınır; yoksa dip adayları sırayla
konuşulur; ara sıra BIST 100 okuması ve özet gelir. Satırlar insan hızında yayınlanır (sesli okunabilsin).
"""
from __future__ import annotations

import os
import re
import threading
import time
import zlib
from collections import deque

import numpy as np

from app.services import content_agents as ca
from app.services import dip_hunter as dh
from app.services import personas

TICK = float(os.environ.get("DIPCREW_TICK", "0.4"))
REFRESH_SEC = float(os.environ.get("DIPCREW_REFRESH", "90"))
MIN_DROP = 8.0           # panoya girmek için zirveden en az bu kadar aşağıda
BOARD_N = 30
LAYER = {"data": "Veri", "index": "Veri", "deep": "Uzman", "rsi": "Uzman", "vol": "Uzman", "turn": "Uzman", "fund": "Uzman", "risk": "Risk", "chair": "Karar"}
ROLE = {"data": "Veri Toplayıcı", "index": "BIST 100 Analisti", "deep": "Dip Dedektörü", "rsi": "Aşırı Satım Analisti", "vol": "Hacim Analisti", "turn": "Dönüş Analisti",
        "fund": "Bilanço Analisti", "risk": "Risk Yöneticisi", "chair": "Dip Hisse Avcısı"}
KEYS = {k: ("dip" if k == "chair" else f"dip.{k}") for k in ROLE}
VERDICT = {"aday": "ADAY", "izle": "İZLE", "bicak": "DÜŞEN BIÇAK", "uzak": "DİP DEĞİL"}
RANK = {"aday": 0, "izle": 1, "bicak": 2, "uzak": 3}
W = {"deep": .25, "rsi": .15, "vol": .15, "turn": .25, "risk": .20, "fund": .20}
SCORE = {"ok": 1.0, "wait": 0.5, "no": 0.0}


def _dur(text: str) -> float:
    return max(1.6, len(text) / 14.0 + 0.5)


def _pick(opts: list[str], seed: str) -> str:
    return opts[zlib.crc32(seed.encode()) % len(opts)]


def _px(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _ema(a: np.ndarray, n: int) -> np.ndarray:
    k, out = 2 / (n + 1), np.empty_like(a)
    out[0] = a[0]
    for i in range(1, len(a)):
        out[i] = a[i] * k + out[i - 1] * (1 - k)
    return out



def trade_plan(price: float | None, atr: float | None, verdict: str, votes: dict) -> dict:
    """Sanal işlem planı: giriş = güncel fiyat, stop = 1,5 ATR altı, hedef = 3 ATR üstü (R/R ≈ 2). Yalnız ATR ve ajan oylarından hesaplanır.
    durum: go (ajanlar onayladı: sanal işleme girilebilir) · wait (teyit bekleniyor) · no (girme). Yatırım tavsiyesi değildir; gerçek emir gönderilmez."""
    ok = [k for k, v in votes.items() if v == "ok"]
    missing = [k for k in ("turn", "risk", "vol") if votes.get(k) != "ok"]
    if not price or not atr:
        return {"state": "no", "label": "PLAN YOK", "reason": "fiyat ya da ATR yok; plan hesaplanamadı", "entry": None, "stop": None, "target": None, "rr": None, "signals": len(ok), "voters": len(votes), "ok_by": ok}
    stop, target = price * (1 - 1.5 * atr / 100), price * (1 + 3.0 * atr / 100)
    if verdict == "aday" and votes.get("turn") == "ok" and votes.get("risk") == "ok":
        st, lb, why = "go", "SANAL İŞLEME UYGUN", "dip skoru yüksek, dönüş ve risk ajanları onayladı"
    elif verdict in ("aday", "izle") and votes.get("risk") != "no" and votes.get("turn") != "no":
        nm = {"turn": "dönüş", "risk": "risk", "vol": "hacim"}
        st, lb, why = "wait", "TEYİT BEKLE", "eksik onay: " + (", ".join(nm[k] for k in missing) or "skor")
    else:
        st, lb, why = "no", "GİRME", "düşen bıçak riski var" if verdict == "bicak" else "dip koşulları oluşmadı" if verdict == "uzak" else "dönüş işareti yok"
    return {"state": st, "label": lb, "reason": why, "entry": round(price, 2), "stop": round(stop, 2), "target": round(target, 2), "rr": 2.0, "stop_pct": round(1.5 * atr, 1), "target_pct": round(3.0 * atr, 1),
            "signals": len(ok), "voters": len(votes), "ok_by": ok}

# ------------------------------------------------------------------ analiz (saf fonksiyon, test edilebilir)
def analyze(row: dict, arr: dict | None, fund: dict | None = None, drop: float = 20.0) -> dict:
    """row: tarayıcı satırı; arr: {c,h,l,v} numpy dizileri (yoksa mum tabanlı oylar 'wait' + not). Dönüş: oylar, skor, etiket."""
    sym, d = row["symbol"], row.get("below_hi52")
    rsi, vx, atr = row.get("rsi"), row.get("vol_x"), row.get("atr_pct")
    chg5 = row.get("chg5") or 0.0
    ex = {"above_ema20": None, "higher_low": None, "bounce": None, "vol5": None}
    if arr is not None and len(arr["c"]) >= 30:
        c, l, v = arr["c"], arr["l"], arr["v"]
        e20 = _ema(c, 20)
        ex["above_ema20"] = bool(c[-1] > e20[-1])
        ex["higher_low"] = bool(np.nanmin(l[-5:]) > np.nanmin(l[-15:-5]))
        ex["bounce"] = round(float(c[-1] / np.nanmin(c[-10:]) - 1) * 100, 1)
        base = np.nanmean(v[-25:-5]) if len(v) >= 25 else 0
        ex["vol5"] = round(float(np.nanmean(v[-5:]) / base), 2) if base and base > 0 else None
    votes, why = {}, {}
    # dip dedektörü
    if d is None:
        votes["deep"] = "no"; why["deep"] = "zirve mesafesi hesaplanamadı"
    elif d <= -drop:
        votes["deep"] = "ok"; why["deep"] = f"zirveden %{abs(d):.1f} aşağıda (eşik %{drop:g})"
    elif d <= -MIN_DROP:
        votes["deep"] = "wait"; why["deep"] = f"zirveden %{abs(d):.1f} aşağıda, eşiğe (%{drop:g}) yaklaşıyor"
    else:
        votes["deep"] = "no"; why["deep"] = f"zirveden yalnız %{abs(d):.1f} aşağıda, dip sayılmaz"
    # aşırı satım
    if rsi is None:
        votes["rsi"] = "wait"; why["rsi"] = "RSI hesaplanamadı"
    elif rsi <= 35:
        votes["rsi"] = "ok"; why["rsi"] = f"RSI {rsi:.0f}, aşırı satım bölgesinde"
    elif rsi <= 45:
        votes["rsi"] = "wait"; why["rsi"] = f"RSI {rsi:.0f}, zayıf ama aşırı satım değil"
    else:
        votes["rsi"] = "no"; why["rsi"] = f"RSI {rsi:.0f}, satış baskısı bitmiş görünüyor"
    # hacim
    v5 = ex["vol5"]
    if (vx or 0) >= 1.5 or (v5 or 0) >= 1.3:
        votes["vol"] = "ok"; why["vol"] = f"hacim ilgisi var (bugün {vx if vx is not None else '—'}×, 5 gün {v5 if v5 is not None else '—'}× ortalama)"
    elif (vx or 0) >= 1.0 or (v5 or 0) >= 1.0:
        votes["vol"] = "wait"; why["vol"] = f"hacim normal (bugün {vx if vx is not None else '—'}×)"
    else:
        votes["vol"] = "no" if vx is not None else "wait"; why["vol"] = f"hacim ortalamanın altında (bugün {vx if vx is not None else '—'}×), alıcı ilgisi zayıf"
    # dönüş
    a, b = ex["above_ema20"], ex["higher_low"]
    if a is None:
        votes["turn"] = "wait"; why["turn"] = "mum verisi yetersiz, dönüş okunamadı"
    elif a and b:
        votes["turn"] = "ok"; why["turn"] = f"fiyat EMA20 üstünde ve dipler yükseliyor (son 10 günün dibinden %{ex['bounce']} yukarıda)"
    elif a or b:
        votes["turn"] = "wait"; why["turn"] = ("fiyat EMA20 üstünde ama dipler henüz yükselmedi" if a else "dipler yükseliyor ama fiyat EMA20 altında")
    else:
        votes["turn"] = "no"; why["turn"] = "fiyat EMA20 altında ve yeni dip yapıyor; dönüş işareti yok"
    # risk
    knife = bool(row.get("broke_down")) and chg5 <= -6
    if knife or (atr or 0) >= 7:
        votes["risk"] = "no"; why["risk"] = (f"20 günlük dibi kırdı, 5 günde %{chg5:.1f}; düşen bıçak riski" if knife else f"ATR %{atr}, aşırı oynak")
    elif row.get("broke_down") or (atr or 0) >= 4.5:
        votes["risk"] = "wait"; why["risk"] = ("20 günlük dibi kırdı" if row.get("broke_down") else f"ATR %{atr}, oynak")
    else:
        votes["risk"] = "ok"; why["risk"] = f"oynaklık makul (ATR %{atr if atr is not None else '—'})"
    # bilanço (yalnız veri varsa)
    fres = None
    if fund:
        fr = [x for x in (dh._multiples(fund), dh._growth(fund), dh._cash(fund)) if x["state"] != "nodata"]
        if fr:
            npass = sum(x["state"] == "pass" for x in fr)
            votes["fund"] = "ok" if npass == len(fr) else "no" if npass == 0 else "wait"
            why["fund"] = f"{len(fr)} bilanço kriterinden {npass} tanesi geçti"
            fres = fr
    wt = {k: W[k] for k in votes}
    score = sum(wt[k] * SCORE[votes[k]] for k in votes) / sum(wt.values())
    verdict = "bicak" if votes["risk"] == "no" else "aday" if score >= .7 and votes["deep"] == "ok" else "izle" if score >= .45 and votes["deep"] != "no" else "uzak"
    n = {s: sum(x == s for x in votes.values()) for s in SCORE}
    return {"symbol": sym, "name": row.get("name") or sym, "price": row.get("price"), "chg": row.get("chg"), "chg5": row.get("chg5"), "below_hi52": d, "rsi": rsi, "vol_x": vx, "atr_pct": atr,
            "votes": votes, "why": why, "score": round(score, 3), "verdict": verdict, "label": VERDICT[verdict], "n": n, "extra": ex, "has_fund": fres is not None,
            "src": row.get("source"), "simulated": bool(row.get("simulated")), "delayed": bool(row.get("delayed")),
            "plan": trade_plan(row.get("price"), atr, verdict, votes), "tv": f"BIST:{sym}"}


def _hits(text: str) -> list[str]:
    return [m.group(0) for p in ca.BANNED if (m := re.search(p, text, re.I))]


class DipCrew:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.msgs: list[dict] = []; self.seq = 0; self.pending: list[dict] = []; self.last_said: dict[str, dict] = {}
        self.board: dict[str, dict] = {}; self.board_ts = 0.0; self.index: dict | None = None; self.scan: dict = {}
        self.events: deque = deque(maxlen=20); self.rr = 0; self.debates = 0
        self.stats = {"msgs": 0, "debates": 0, "changes": 0, "vetoes": 0, "errors": 0, "started": time.time(), "mode": "başlıyor", "cycles": 0, "refreshes": 0}
        self.paused = False; self._stop = threading.Event(); self._th: threading.Thread | None = None
        self.busy_until = 0.0; self.next_refresh = 0.0; self.next_idle = 0.0; self.last_err = ""
        self.roster = {}
        for k, role in ROLE.items():
            p = personas.get(KEYS[k])
            self.roster[KEYS[k]] = {"key": KEYS[k], "kind": k, "label": f"{p['first']} · {role}", "name": p["name"], "role": role, "layer": LAYER[k], "market": "bist",
                                    "voice": {"pitch": round(0.8 + (zlib.crc32(KEYS[k].encode()) % 100) / 100 * 0.6, 2), "rate": round(0.95 + (zlib.crc32(KEYS[k][::-1].encode()) % 100) / 100 * 0.2, 2),
                                              "v": zlib.crc32(KEYS[k].encode()) % 4}}

    # ---------------------------------------------------------------- mesaj
    def _say(self, kind_key: str, text: str, kind: str = "say", **extra) -> dict:
        bad = _hits(text.replace(extra.get("name") or "\0", ""))      # hisse adı ("Garanti BBVA") yanlış uyum vetosu üretmesin
        if bad:
            self.stats["vetoes"] += 1
            text = f"[UYUM] «{', '.join(bad)}» ifadesi vaat içerdiği için bu cümle yayından çıkarıldı."; kind = "veto"
        a = self.roster[KEYS[kind_key]]
        with self.lock:
            self.seq += 1; self.stats["msgs"] += 1
            m = {"id": self.seq, "t": time.time(), "agent": a["key"], "label": a["label"], "role": a["role"], "layer": a["layer"], "market": "bist", "text": text, "kind": kind,
                 "voice": a["voice"], "dur": round(_dur(text), 1), **extra}
            self.msgs.append(m); del self.msgs[:-300]; self.last_said[a["key"]] = m
        return m

    def _queue(self, lines: list[tuple[str, str, str]], now: float, **extra) -> None:
        t = max(now, self.busy_until)
        with self.lock:
            for k, text, kind in lines:
                self.pending.append({"due": t, "k": k, "text": text, "kind": kind, "extra": extra})
                t += _dur(text) + 0.3
            self.busy_until = t

    def _release(self, now: float) -> None:
        while True:
            with self.lock:
                if not self.pending or self.pending[0]["due"] > now:
                    return
                p = self.pending.pop(0)
            self._say(p["k"], p["text"], p["kind"], **p["extra"])

    # ---------------------------------------------------------------- veri
    def refresh(self) -> None:
        import numpy as _np
        from app.services import market_feed as feed
        rows, scan = dh._bist_rows(wait_s=0.5)
        fund = dh.load_fundamentals()
        cands = sorted([r for r in rows.values() if r.get("below_hi52") is not None and r["below_hi52"] <= -MIN_DROP], key=lambda r: r["below_hi52"])[:BOARD_N]
        board = {}
        for r in cands:
            arr = None
            try:
                f = feed.get_frame("bist", r["symbol"], "1d", 400)
                arr = {"c": _np.asarray(f.c, float), "l": _np.asarray(f.l, float), "v": _np.asarray(f.v, float)}
            except Exception:  # noqa: BLE001 - tek hisse ekibi durdurmasın
                arr = None
            board[r["symbol"]] = analyze(r, arr, fund.get(r["symbol"]))
        self.apply_board(board, scan, dh._index_context(), len(rows))

    def apply_board(self, board: dict, scan: dict, index: dict | None, n_rows: int) -> None:
        with self.lock:
            for s, b in board.items():
                old = self.board.get(s)
                if old and old["verdict"] != b["verdict"]:
                    self.events.append({"sym": s, "old": old["label"], "new": b["label"], "t": time.time()}); self.stats["changes"] += 1
            self.board, self.board_ts, self.scan, self.index = board, time.time(), scan, index
            sim = any(b["simulated"] for b in board.values())
            self.stats.update(rows=n_rows, scanned=scan.get("scanned"), total=scan.get("total"), scanning=bool(scan.get("scanning")), refreshes=self.stats["refreshes"] + 1,
                              mode="simülasyon" if sim else "canlı" if board else "veri bekleniyor" if not n_rows else "dip yok")

    # ---------------------------------------------------------------- konuşma
    @staticmethod
    def _tag(b: dict) -> str:
        return " [SİMÜLASYON]" if b["simulated"] else " [gecikmeli veri]" if b["delayed"] else ""

    def debate(self, b: dict, change: dict | None = None) -> list[tuple[str, str, str]]:
        s, w, v, x = b["symbol"], b["why"], b["votes"], b["extra"]
        out = []
        if change:
            out.append(("data", f"Değişiklik: {s} etiketi {change['old']} → {change['new']} oldu.", "alert"))
        out.append(("data", f"{s} ({b['name']}) {_px(b['price'])} ₺, gün içi %{b['chg']:+.2f}, 5 günde %{b['chg5']:+.1f}. Kaynak {'simülasyon' if b['src'] == 'simulated' else (b['src'] or 'bilinmiyor')}{self._tag(b)}.", "data"))
        mark = {"ok": "olumlu", "wait": "kararsız", "no": "olumsuz"}
        out.append(("deep", f"{_pick(['Dip okuması', 'Zirve mesafesi', 'Derinlik'], s + 'd')}: {w['deep']}. Oyum {mark[v['deep']]}.", "say"))
        out.append(("rsi", f"{w['rsi']}. Oyum {mark[v['rsi']]}.", "say"))
        out.append(("vol", f"{w['vol']}. Oyum {mark[v['vol']]}.", "say"))
        out.append(("turn", f"{w['turn']}. Oyum {mark[v['turn']]}.", "say"))
        if b["atr_pct"]:
            stop = b["atr_pct"] * 1.5
            out.append(("risk", f"{w['risk']}. 1,5 ATR'lik stop mesafesi yaklaşık %{stop:.1f}; bu bir öneri değil, oynaklık ölçüsüdür. Oyum {mark[v['risk']]}.", "say"))
        else:
            out.append(("risk", f"{w['risk']}. Oyum {mark[v['risk']]}.", "say"))
        out.append(("fund", (f"{w['fund']}. Oyum {mark[v['fund']]}." if "fund" in v else f"{s} için bilanço verisi girilmemiş; çarpan, çeyreklik artış ve nakit kriterlerini oylamıyorum. Veri eklenince oy veririm."), "say"))
        pl = b.get("plan") or {}
        if pl.get("entry"):
            lead = {"go": "Sanal işlem planı hazır", "wait": "Plan taslağı (henüz onaysız)", "no": "Plan, girilmemesi yönünde"}[pl["state"]]
            out.append(("risk", f"{lead}: giriş {_px(pl['entry'])} ₺, stop {_px(pl['stop'])} ₺ (%{pl['stop_pct']:.1f} aşağı), hedef {_px(pl['target'])} ₺ (%{pl['target_pct']:.1f} yukarı), R/R {pl['rr']:.1f}. {pl['signals']}/{pl['voters']} ajan sinyal verdi, durum: {pl['label']}. Bu bir öneri değil, sanal plandır.", "say"))
        n = b["n"]
        out.append(("chair", f"Karar: {b['label']}, dip skoru {b['score'] * 100:.0f}/100 · oylar: {n['ok']} olumlu, {n['wait']} kararsız, {n['no']} olumsuz. "
                             + {"aday": "Dip adayı olarak izleme listesine alındı. Eğitim amaçlı, sanal hesap.", "izle": "Henüz teyit yok, izlemeye devam. Eğitim amaçlı, sanal hesap.",
                                "bicak": "Düşüş sürüyor; dip olduğu doğrulanmadı.", "uzak": "Dip koşulları oluşmadı."}[b["verdict"]], "decision"))
        return out

    def summary(self) -> list[tuple[str, str, str]]:
        with self.lock:
            bs = sorted(self.board.values(), key=lambda b: (RANK[b["verdict"]], -b["score"]))
        cnt = {k: sum(b["verdict"] == k for b in bs) for k in RANK}
        top = ", ".join(f"{b['symbol']} (%{abs(b['below_hi52']):.0f} aşağıda, skor {b['score'] * 100:.0f})" for b in bs if b["verdict"] == "aday")[:200]
        go = ", ".join(b["symbol"] for b in bs if (b.get("plan") or {}).get("state") == "go")[:160]
        return [("chair", f"Özet: {len(bs)} dip hissesi izleniyor; {cnt['aday']} aday, {cnt['izle']} izle, {cnt['bicak']} düşen bıçak. " + (f"Adaylar: {top}." if top else "Şu an teyitli aday yok.")
                 + (f" Ajanların onayladığı sanal işlem planları: {go}." if go else " Onaylı sanal işlem planı yok."), "wrap")]

    def index_read(self) -> list[tuple[str, str, str]]:
        ix = self.index
        if not ix:
            return [("index", "BIST 100 verisi şu an alınamadı; endeks bağlamı olmadan hisse okuyorum.", "say")]
        tone = "zayıf" if ix["chg5"] < -2 else "güçlü" if ix["chg5"] > 2 else "yatay"
        return [("index", f"BIST 100 5 günde %{ix['chg5']:+.1f}, 52 hafta zirvesinden %{abs(ix['below_hi52']):.1f} aşağıda: genel görünüm {tone}.{' [SİMÜLASYON]' if ix.get('simulated') else ''} "
                          + ("Endeks düşerken hisselerin dibi de aşağı kayabilir; teyit için sabırlı olalım." if ix["chg5"] < -2 else "Endeks desteği hisse dönüşlerini kolaylaştırabilir."), "say")]

    # ---------------------------------------------------------------- döngü
    def step(self, now: float | None = None) -> None:
        now = now or time.time(); self.stats["cycles"] += 1
        self._release(now)
        if self.paused or now < self.busy_until or self.pending:
            return
        if now >= self.next_refresh:
            self.next_refresh = now + REFRESH_SEC
            try:
                self.refresh(); self.last_err = ""
            except Exception as exc:  # noqa: BLE001
                self.stats["errors"] += 1; self.last_err = f"{type(exc).__name__}: {str(exc)[:80]}"
        with self.lock:
            board = dict(self.board)
        if not board:
            if now >= self.next_idle:
                self.next_idle = now + 12
                sc = self.scan
                txt = (f"BIST taraması sürüyor: {sc.get('done', 0)}/{sc.get('total', '?')} sembol okundu. Dip adayları çıkınca ekip tartışmaya başlar." if sc.get("scanning") or not sc
                       else "Taramada dip bölgesinde (zirveden %8+ aşağıda) hisse bulunamadı; veri gelişini izliyorum.")
                self._queue([("data", txt, "data")], now)
            return
        change = None
        while self.events:
            ev = self.events.popleft()
            if ev["sym"] in board and now - ev["t"] < 300:
                change = ev; break
        order = sorted(board.values(), key=lambda b: (RANK[b["verdict"]], -b["score"], b["below_hi52"] or 0))
        if change:
            b = board[change["sym"]]
        else:
            self.rr += 1
            if self.rr % 7 == 0:
                self._queue(self.summary(), now); return
            if self.rr % 11 == 0:
                self._queue(self.index_read(), now); return
            b = order[(self.rr - 1) % len(order)]
        self.debates += 1; self.stats["debates"] = self.debates
        self._queue(self.debate(b, change), now, sym=b["symbol"], name=b["name"], verdict=b["verdict"])

    def _loop(self) -> None:
        while not self._stop.wait(TICK):
            try:
                self.step()
            except Exception as exc:  # noqa: BLE001
                self.stats["errors"] += 1; self.last_err = f"{type(exc).__name__}: {str(exc)[:80]}"

    def start(self) -> None:
        if os.environ.get("DIPCREW", "1") == "0" or (self._th and self._th.is_alive()):
            return
        self._stop.clear(); self._th = threading.Thread(target=self._loop, daemon=True, name="dipcrew"); self._th.start()

    def stop(self) -> None:
        self._stop.set()

    def state(self, after: int = 0) -> dict:
        self.start(); now = time.time()
        with self.lock:
            msgs = [m for m in self.msgs if m["id"] > after][-60:]
            sp = lambda k: bool((ls := self.last_said.get(k)) and now - ls["t"] < ls.get("dur", 4))   # noqa: E731
            ag = ([{"key": k, "label": a["label"], "name": a["name"], "role": a["role"], "layer": a["layer"], "market": "bist", "speaking": sp(k),
                    "last": self.last_said[k]["text"] if k in self.last_said else ""} for k, a in self.roster.items()] if after == 0
                  else [{"key": k, "speaking": sp(k)} for k in self.roster if k in self.last_said])
            board = sorted(self.board.values(), key=lambda b: (RANK[b["verdict"]], -b["score"]))
            return {"running": bool(self._th and self._th.is_alive()) and not self.paused, "paused": self.paused, "stats": {**self.stats, "pending": len(self.pending), "err": self.last_err},
                    "agents": ag, "markets": {"bist": "Dip Ekibi"}, "messages": msgs, "board": board, "board_ts": self.board_ts, "index": self.index,
                    "note": "Ajanlar kural tabanlıdır (LLM değil). Cümleler şablon, rakamlar gerçek günlük mumlardan hesaplanır; bilanço verisi yoksa Bilanço Analisti oy vermez. "
                            "Hiçbiri al-sat tavsiyesi değildir; gerçek emir gönderilmez."}


_C: DipCrew | None = None


def get_crew() -> DipCrew:
    global _C
    if _C is None:
        _C = DipCrew()
    return _C


def maybe_start() -> None:
    if os.environ.get("DIPCREW", "1") != "0":
        get_crew().start()
