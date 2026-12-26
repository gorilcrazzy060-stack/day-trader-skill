"""Canlı Borsa Katı 7/24: piyasa ajanları gerçek veriye TEPKİ vererek birbirine konuşur, tartışır, karar verir.

Eski yayın odası sabit turlarla (tur -> adım -> bekle) çalışıyordu: veri yoksa bekler, veri varsa 20 sn aralıkla konuşurdu.
Bu motor olay güdümlüdür:
  - SİNYAL DEĞİŞİMİ (desk_engine uyarısı)  -> tam tartışma: veri, uzman, boğa, ayı, risk, karar
  - ANİ HAREKET (canlı fiyat eşiği aştı)   -> kısa tepki: veri, uzman, risk
  - NÖBET (10 sn olay yoksa)               -> sıradaki piyasadan kısa okuma (kapalı seansta 'son kapanış' diye söyler)
  - ÖZET (≈3 dk)                           -> Ana Yapay Zeka piyasa nabzını toplar
Döngü 0,25 sn'de bir uyanır; fiyat kaynağı (Binance/Yahoo) saniyelik olduğundan 'milisaniye' ancak tepki gecikmesi
(react_ms: veri hesaplandı -> mesaj üretildi) olarak ölçülür ve arayüzde gösterilir. Her satır insan hızında (okuma süresi kadar
aralıkla) yayınlanır ki sesli okunabilsin.

Dürüstlük: ajanlar kural tabanlıdır (LLM değil). Cümleler şablondur, içindeki RAKAMLAR terminal masasının gerçek çıktısıdır.
Canlı olmayan veri 'son kapanış', simülasyon verisi 'SİMÜLASYON' diye ETİKETLENİR; veri uydurulmaz. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import hashlib
import os
import random
import threading
import time

from app.core import runtime
from app.services import content_agents as ca

TICK = float(os.environ.get("FLOOR_TICK", "0.25"))
PULSE_SEC = float(os.environ.get("FLOOR_PULSE_SEC", "10"))
WRAP_SEC = float(os.environ.get("FLOOR_WRAP_SEC", "180"))
MOVE_WINDOW = 60.0
MOVE_PCT = {"crypto": 0.15}          # diğer piyasalar için DEFAULT_MOVE
DEFAULT_MOVE = 0.08
MOVE_COOLDOWN = 90.0
PULSE_COOLDOWN = 300.0
MIN_CONF = 0.55
LOW = ("pulse", "wrap", "sys")   # sinyal değişimi bu olayları keser

# Motorun piyasa kimlikleri (yalnız nöbet sırası ve etiket için). Konuşan kadro aşağıdaki 100 ajandır.
MK: dict[str, tuple[str, list[str]]] = {
    "crypto": ("Kripto", []), "forex": ("Forex", []), "us_equities": ("ABD Hisse", []), "indices": ("Endeks", []),
    "commodities": ("Emtia", []), "bist": ("BIST", []), "europe": ("Avrupa", []), "asia": ("Asya", []), "etf": ("ETF", []),
}
LAYER_N = ["Veri", "Uzman", "Sentez", "Risk", "Karar"]
GLOBAL = ("global", "Ana Yapay Zeka")

# 100 ajanlık kadro: Ajan Ordusu sayfasındaki liste (swarm.js) ile AYNI isim ve AYNI sıra numarası.
SW_GROUPS = [("kripto", "Kripto", "Kripto"), ("forex", "Forex", "Forex"), ("hisse", "Hisse", "Hisse"),
             ("endeks", "Endeksler", "Endeks"), ("emtia", "Emtia", "Emtia"), ("vadeli", "Vadeli", "Vadeli")]
GLABEL = {"kripto": "Kripto", "forex": "Forex", "hisse": "Hisse", "endeks": "Endeksler", "emtia": "Emtia", "vadeli": "Vadeli", "global": "Küresel"}
SW_EXPERTS = {
    "Kripto": ["BTC Trend Avcısı", "ETH Akış Analisti", "Altcoin Rotasyon Kaşifi", "Zincir Üstü Balina İzleyici", "Fonlama Oranı Analisti", "Likidasyon Isı Haritası Okuyucu", "DeFi TVL Takipçisi"],
    "Forex": ["EUR/USD Stratejisti", "GBP/USD Analisti", "USD/JPY Carry Tüccarı", "DXY Dolar Endeksi Takipçisi", "Merkez Bankası Çözümleyici", "Faiz Farkı Analisti", "Para Birimi Güç Ölçer"],
    "Hisse": ["Bilanço Sürprizi Analisti", "Teknoloji Sektörü Kaşifi", "Değer Tarayıcı", "Büyüme Momentum Sıralayıcı", "Açığa Satış Sıkışması Dedektörü", "Sektör Rotasyon Haritacısı", "Borsa İstanbul Uzmanı"],
    "Endeksler": ["S&P 500 Pusulası", "NASDAQ 100 Analisti", "DAX ve Avrupa İzleyici", "Nikkei ve Asya Kaşifi", "VIX Korku Endeksi Okuyucu", "BIST 100 Analisti", "Piyasa Genişliği Analisti"],
    "Emtia": ["Altın Güvenli Liman Analisti", "Gümüş Sanayi Takipçisi", "Ham Petrol Arz Analisti", "Doğalgaz Hava Durumu İzleyici", "Bakır Talep Göstergesi", "OPEC Karar İzleyici", "Tarım Tahıl Kaşifi"],
    "Vadeli": ["Vadeli Eğri Analisti", "Contango/Backwardation Dedektörü", "Açık Pozisyon Takipçisi", "Hacim Profili Analisti", "Emir Akışı Okuyucu", "Takvim Spread Stratejisti", "Vade Sonu Risk İzleyici"],
}
VADELI_SYM = {"CL=F", "NG=F", "BZ=F", "ZW=F", "ZC=F"}   # enerji ve tarım vadelileri 'Vadeli' grubuna, madenler 'Emtia' grubuna konuşur


def _voice(key: str) -> dict:
    """Her ajana sabit bir ses kimliği: perde, hız, tarayıcıdaki Türkçe seslerden hangisi."""
    h = hashlib.md5(key.encode()).digest()
    return {"pitch": round(0.8 + h[0] / 255 * 0.6, 2), "rate": round(0.95 + h[1] / 255 * 0.2, 2), "v": h[2] % 4}


def _px(x: float) -> str:
    return f"{x:,.2f}" if abs(x) >= 100 else f"{x:.5g}"


def _dur(text: str) -> float:
    """Satırın okunma/söylenme süresi (sn): sonraki satır bu kadar sonra çıkar, sesler üst üste binmesin."""
    return max(1.6, len(text) / 14.0 + 0.5)


def _hits(text: str) -> list[str]:
    import re
    return [m.group(0) for p in ca.BANNED if (m := re.search(p, text, re.I))]


class Floor:
    def __init__(self, store=None) -> None:
        self.lock = threading.RLock(); self.store = store
        self.msgs: list[dict] = []; self.seq = 0; self.pending: list[dict] = []
        self.last_said: dict[str, dict] = {}
        self.stats = {"msgs": 0, "debates": 0, "reactions": 0, "pulses": 0, "wraps": 0, "vetoes": 0, "errors": 0, "started": time.time(),
                      "react_ms": None, "react_ms_avg": None, "mode": "başlıyor", "cycles": 0}
        self.paused = False; self._stop = threading.Event(); self._th: threading.Thread | None = None
        self.alert_seq = 0; self.base: dict[str, tuple[float, float]] = {}; self.cool: dict[str, float] = {}
        self.last_event = time.time(); self.last_wrap = time.time(); self.rr = 0; self.busy_until = 0.0
        self.roster = self._roster(); self.rot: dict[str, int] = {}; self.npulse = 0
        if store:
            try:
                for d in reversed(store.list("floor_log", 80, True)):
                    self.msgs.append(d); self.seq = max(self.seq, d["id"])
            except Exception:  # noqa: BLE001
                pass

    # ---------------------------------------------------------------- kadro
    def _roster(self) -> dict[str, dict]:
        raw: list[tuple[int, str, str, str, str]] = []   # (katman, anahtar, grup, etiket, rol)
        for gid, gname, pre in SW_GROUPS:
            raw += [(0, f"{gid}.data", gid, f"{pre} Veri Toplayıcı", "Veri Toplayıcı"), (0, f"{gid}.news", gid, f"{pre} Haber Duyarlılık Analisti", "Haber Duyarlılık"),
                    (0, f"{gid}.audit", gid, f"{pre} Veri Bütünlüğü Denetçisi", "Veri Denetçisi")]
            raw += [(1, f"{gid}.expert{i}", gid, nm, "Uzman Analiz") for i, nm in enumerate(SW_EXPERTS[gname])]
            raw += [(2, f"{gid}.fuser", gid, f"{pre} Sinyal Füzyoncusu", "Sinyal Füzyoncusu"), (2, f"{gid}.debater", gid, f"{pre} Boğa-Ayı Tartışmacısı", "Boğa-Ayı Tartışmacısı")]
            raw += [(3, f"{gid}.risk", gid, f"{pre} Risk Yöneticisi", "Risk Yöneticisi"), (3, f"{gid}.sizer", gid, f"{pre} Pozisyon Boyutlandırıcı", "Pozisyon Boyutlandırıcı"),
                    (3, f"{gid}.guard", gid, f"{pre} Düşüş Koruyucusu", "Düşüş Koruyucusu"), (4, f"{gid}.decide", gid, f"{pre} Karar Ajanı", "Karar Ajanı")]
        raw += [(0, "global.macro", "global", "Küresel Bağlam (Makro)", "Makro bağlam ve veri durumu"), (2, "global.tuner", "global", "Kendi Kendine Öğrenen Ayarlayıcı", "Eşik ve ayar"),
                (3, "global.auditor", "global", "Bağımsız Denetçi", "Bağımsız denetim"), (4, "global.main", "global", GLOBAL[1], "Piyasa nabzı ve son söz")]
        r: dict[str, dict] = {}
        # sıra numarası swarm.js ile aynı: önce katman, sonra ekleme sırası
        for num, (_, (lay, key, gid, label, role)) in enumerate(sorted(enumerate(raw), key=lambda t: (t[1][0], t[0])), 1):
            r[key] = {"key": key, "num": num, "market": gid, "label": label, "role": role, "layer": LAYER_N[lay], "voice": _voice(key)}
        return r

    # ---------------------------------------------------------------- mesaj
    def _say(self, key: str, text: str, kind: str = "say", to: str | None = None, **extra) -> dict:
        bad = _hits(text)
        if bad:   # uyum filtresi gerçekten çalışır: vaat ifadesi içeren cümle yayına çıkmaz
            self.stats["vetoes"] += 1
            text = f"[UYUM] «{', '.join(bad)}» ifadesi vaat içerdiği için bu cümle yayından çıkarıldı."; kind = "veto"
        a = self.roster[key]
        with self.lock:
            self.seq += 1; self.stats["msgs"] += 1
            m = {"id": self.seq, "t": time.time(), "agent": key, "label": a["label"], "role": a["role"], "layer": a["layer"], "market": a["market"],
                 "text": text, "kind": kind, "voice": a["voice"], "dur": round(_dur(text), 1), "num": a["num"],
                 **({"to": self.roster[to]["label"], "to_num": self.roster[to]["num"]} if to in self.roster else {}), **extra}
            self.msgs.append(m); del self.msgs[:-300]; self.last_said[key] = m
        if self.store:
            try:
                self.store.put("floor_log", f"{int(m['t'] * 1000):013d}-{m['id']}", m)
                if m["id"] % 300 == 0:
                    for old in self.store.list("floor_log", None, False)[:-4000]:
                        self.store.delete("floor_log", f"{int(old['t'] * 1000):013d}-{old['id']}")
            except Exception:  # noqa: BLE001
                pass
        return m

    def _queue(self, lines: list[tuple], now: float | None = None, **extra) -> None:
        """Satırları insan hızında sıraya koyar (her satır öncekinin okunma süresi kadar sonra çıkar)."""
        t = max(now if now is not None else time.time(), self.busy_until)
        with self.lock:
            for ln in lines:
                key, text, kind = ln[:3]
                self.pending.append({"due": t, "key": key, "text": text, "kind": kind, "to": ln[3] if len(ln) > 3 else None, "extra": extra})
                t += _dur(text) + random.uniform(0.2, 0.7)
            self.busy_until = t

    # ---------------------------------------------------------------- veri
    def _rows(self) -> tuple[dict, dict, list[dict]]:
        from app.services import desk_engine as de
        eng = de.get_engine()
        if not eng.stats.get("started"):
            eng.start()
        with eng._lock:
            rows = dict(eng.rows); st = dict(eng.stats); al = [a for a in eng.alerts if a["id"] > self.alert_seq]
        return rows, st, al

    @staticmethod
    def _tag(r: dict) -> str:
        return " [SİMÜLASYON]" if r.get("sim") else "" if r.get("lv") else " [son kapanış, canlı fiyat yok]"

    # ---------------------------------------------------------------- konuşma şablonları (rakamlar gerçek)
    @staticmethod
    def _grp(r: dict) -> str:
        m = r["m"]
        if m == "crypto": return "kripto"
        if m == "forex": return "forex"
        if m in ("us_equities", "bist", "etf"): return "hisse"
        if m == "commodities": return "vadeli" if r["s"] in VADELI_SYM else "emtia"
        return "endeks"

    def _experts(self, g: str, n: int) -> list[str]:
        """Gruptaki 7 uzmandan sıradaki n tanesi: zamanla hepsi konuşur."""
        b = self.rot.get(g, 0); self.rot[g] = b + n
        return [f"{g}.expert{(b + i) % 7}" for i in range(n)]

    @staticmethod
    def _state(r: dict) -> str:
        return "SİMÜLASYON verisi" if r.get("sim") else "canlı fiyat" if r.get("lv") else "son kapanış, canlı fiyat yok"

    def debate(self, r: dict) -> list[tuple]:
        g = self._grp(r); s = r["s"]; px = r["px"]; plan = r.get("plan") or {}; buy = r["a"] == "BUY"; act = "AL" if buy else "SAT"; risk = runtime.CFG.risk_per_trade_pct
        e0, e1, e2 = self._experts(g, 3)
        out: list[tuple] = [
            (f"{g}.data", f"{s} şu an {_px(px)}, gün içi %{r['chg']:+.2f}. Kaynak {r['src']}{self._tag(r)}. Denetçi, uzmanlar: veriyi doğrulayın.", "data"),
            (f"{g}.audit", f"Veri denetimi: kaynak {r['src']}, durum: {self._state(r)}. Bu etiketle konuşuyoruz.", "say", f"{g}.data"),
            (f"{g}.news", "Haber tarafı: bu sinyalde haber verisi girdi değil; yalnız fiyat ve indikatör kullanıldı.", "say", f"{g}.audit"),
            (e0, f"Trend: EMA9 ile EMA21 farkı {r['d']:+.2f} ATR. {r['why']}. Yeni sinyal: {act}.", "say", f"{g}.data"),
            (e1, f"Momentum: RSI {r['rsi']:.0f}, gün içi %{r['chg']:+.2f}. Okumam {act} yönünü " + ("destekliyor." if (buy and r["rsi"] < 70) or (not buy and r["rsi"] > 30) else "zorluyor, aşırı bölgeye yakın."), "say", e0),
            (e2, f"Güven: model güveni %{r['c'] * 100:.0f}, eşik %{MIN_CONF * 100:.0f}. " + ("Eşiğin üstünde." if r["c"] >= MIN_CONF else "Eşiğin altında."), "say", e1),
            (f"{g}.fuser", f"Üç uzmanı birleştirdim: yön {act}, güven %{r['c'] * 100:.0f}. Boğa-Ayı, tartışmayı aç.", "say", e2)]
        if plan:
            st, tg = plan["st"], plan["tg"]; dst = abs(px - st) / px * 100; dtg = abs(tg - px) / px * 100; rr = dtg / dst if dst else 0
            out += [(f"{g}.debater", f"{'Boğa' if buy else 'Ayı'} tarafı: trend {'yukarı' if buy else 'aşağı'}, fiyat EMA50'nin {'üstünde' if buy else 'altında'}. Hedef {_px(tg)}, yaklaşık %{dtg:.1f} uzakta.", "say", f"{g}.fuser"),
                    (f"{g}.debater", ("Ayı" if buy else "Boğa") + " tarafı: " + (f"RSI {r['rsi']:.0f} ve fiyat zaten hareket etti, geç kalmış olabiliriz. " if (buy and r["rsi"] > 60) or (not buy and r["rsi"] < 40) else f"ivme tek başına yetmez, güven %{r['c'] * 100:.0f} orta seviyede. ") + f"Stop {_px(st)} kırılırsa görüş geçersiz.", "say"),
                    (f"{g}.risk", f"Stop mesafesi %{dst:.2f}, hedef mesafesi %{dtg:.2f}, risk-ödül 1:{rr:.1f}. İşlem başına sanal risk %{risk:g}.", "say", f"{g}.debater"),
                    (f"{g}.sizer", f"Boyut: %{risk:g} risk ÷ %{dst:.2f} stop mesafesi ile sanal hesabın yaklaşık %{(risk / dst * 100) if dst else 0:.0f} kadarı pozisyona girer.", "say", f"{g}.risk"),
                    (f"{g}.guard", f"Düşüş koruması: {_px(st)} kırılırsa çıkılır, zarar işlem başına %{risk:g} ile sınırlı. Teyit gelmeden pozisyon büyütülmez.", "say", f"{g}.sizer")]
        else:
            out.append((f"{g}.risk", f"Plan üretilemedi; işlem başına sanal risk %{risk:g}. Plan gelmeden büyütme yok.", "say", f"{g}.fuser"))
        out.append(("global.auditor", f"Bağımsız denetim: bu tartışmadaki rakamlar terminal masasından; şimdiye kadar {self.stats['vetoes']} cümle uyum filtresine takıldı.", "say", f"{g}.risk"))
        ok = r["c"] >= MIN_CONF and r.get("lv") and not r.get("sim")
        out.append((f"{g}.decide", (f"Karar: {act}, güven %{r['c'] * 100:.0f}. Sanal hesapta uygulanabilir. Yatırım tavsiyesi değil." if ok else
                                    f"Karar: BEKLE. Güven %{r['c'] * 100:.0f}" + ("" if r["c"] < MIN_CONF else ", fakat veri canlı/gerçek değil") + f"{self._tag(r)}. Uygulamıyorum."), "decision", f"{g}.fuser"))
        return out

    def reaction(self, r: dict, pct: float) -> list[tuple]:
        g = self._grp(r); s = r["s"]; (e0,) = self._experts(g, 1)
        return [(f"{g}.data", f"Dikkat: {s} son dakikada %{pct:+.2f} oynadı, şimdi {_px(r['px'])}.{self._tag(r)}", "alert"),
                (e0, f"Mevcut okuma {'AL' if r['a'] == 'BUY' else 'SAT' if r['a'] == 'SELL' else 'BEKLE'}, RSI {r['rsi']:.0f}, EMA farkı {r['d']:+.2f} ATR. {r['why']}.", "say", f"{g}.data"),
                (f"{g}.risk", "Ani harekette stop dar kalabilir; yeni sinyal teyit edilmeden pozisyon büyütülmez." if r["a"] != "HOLD" else "Henüz sinyal yok; hareket tek başına giriş sebebi değil.", "say", e0),
                (f"{g}.guard", "Düşüş koruması açık; fiyat hareketi bitene kadar yeni giriş yok.", "say", f"{g}.risk")]

    def pulse(self, r: dict) -> list[tuple]:
        g = self._grp(r); s = r["s"]; act = {"BUY": "AL", "SELL": "SAT", "HOLD": "BEKLE"}[r["a"]]; self.npulse += 1
        e0, e1 = self._experts(g, 2)
        out = [(f"{g}.data", f"Nöbet okuması: {s} {_px(r['px'])}, gün içi %{r['chg']:+.2f}.{self._tag(r)}", "data"),
               (e0, f"{r['why']}. Karar {act}" + (f", güven %{r['c'] * 100:.0f}" if r["a"] != "HOLD" else "") + f", RSI {r['rsi']:.0f}.", "say", f"{g}.data"),
               (e1, f"Benim okumam da aynı yönde: EMA farkı {r['d']:+.2f} ATR, gün içi %{r['chg']:+.2f}.", "say", e0)]
        if self.npulse % 3 == 0:
            out.append((f"{g}.audit", f"Veri denetimi: {s} için durum {self._state(r)}.", "say", e1))
        elif self.npulse % 3 == 1:
            out.append((f"{g}.fuser", f"Birleşik okuma: {act}" + (f", güven %{r['c'] * 100:.0f}" if r["a"] != "HOLD" else "") + ". Yeni bir değişiklik yok.", "say", e1))
        return out

    # ---------------------------------------------------------------- olay döngüsü
    def step(self, now: float | None = None) -> None:
        now = now or time.time()
        t0 = time.time()
        rows, st, alerts = self._rows()
        self.stats["cycles"] += 1
        live_n = sum(1 for r in rows.values() if r.get("lv") and not r.get("sim")); sim_n = sum(1 for r in rows.values() if r.get("sim"))
        self.stats["mode"] = "veri bekleniyor" if not rows else "canlı" if live_n else "son kapanış (canlı fiyat yok)" if sim_n < len(rows) else "simülasyon"
        self.stats["live"], self.stats["rows"], self.stats["ready"], self.stats["total"] = live_n, len(rows), st.get("ready"), st.get("total")
        self._release(now)
        if self.paused:
            return
        queued = bool(self.pending) or now < self.busy_until
        low = all(p["extra"].get("event") in LOW for p in self.pending)   # yalnız nöbet/özet/sistem satırları bekliyorsa sinyal onları keser
        # 1) sinyal değişimi -> tam tartışma (meşgulse kuyrukta bekler, kaybolmaz; 2 dk'dan eskiyse düşer)
        for a in sorted(alerts, key=lambda x: x["id"]):
            if now - a["t"] > 120:
                self.alert_seq = max(self.alert_seq, a["id"]); continue
            if queued and not low:
                break
            r = rows.get(f"{a['m']}:{a['s']}")
            self.alert_seq = max(self.alert_seq, a["id"])
            if not r or r["a"] != a.get("side"):
                continue   # sinyal tartışma sırası gelmeden geri döndü: 'yeni sinyal' demek yanlış olur
            with self.lock:
                if queued:   # düşük öncelikli satırları at, sinyal öne geçsin
                    self.pending = [p for p in self.pending if p["extra"].get("event") not in LOW]; self.busy_until = now
            self._queue(self.debate(r), now=now, event="flip", inst=r["k"], side=r["a"]); queued, low = True, False
            self.stats["debates"] += 1; self.last_event = now; self._react(st, t0)
            break
        # 2) ani hareket: taban HER adımda güncellenir; tepki yalnız boştayken
        for k, r in rows.items():
            if not (r.get("lv") and not r.get("sim")):
                continue
            b = self.base.get(k)
            if not b or now - b[1] > MOVE_WINDOW:
                self.base[k] = (r["px"], now); continue
            pct = (r["px"] / b[0] - 1) * 100 if b[0] else 0
            if not queued and abs(pct) >= MOVE_PCT.get(r["m"], DEFAULT_MOVE) and now - self.cool.get(f"mv:{k}", 0) > MOVE_COOLDOWN:
                self.cool[f"mv:{k}"] = now; self.base[k] = (r["px"], now)
                self._queue(self.reaction(r, pct), now=now, event="move", inst=k, side=r["a"]); queued = True
                self.stats["reactions"] += 1; self.last_event = now; self._react(st, t0)
        # 3) özet
        if not queued and now - self.last_wrap > WRAP_SEC and rows:
            self.last_wrap = now; self._queue(self.wrap(rows, live_n), now=now, event="wrap"); queued = True; self.stats["wraps"] += 1; self.last_event = now
        # 4) nöbet: sessizliği bitir
        if not queued and now - self.last_event > PULSE_SEC:
            self.last_event = now
            if not rows:
                self._queue([("global.macro", f"Taban verisi yükleniyor: {st.get('ready', 0)}/{st.get('total', '?')} enstrüman hazır. Canlı fiyat gelen: {st.get('live', 0)}. Veri gelince tartışma başlar.", "data")], now=now, event="sys")
            else:
                r = self._choose(rows, now)
                if r:
                    self._queue(self.pulse(r), now=now, event="pulse", inst=r["k"], side=r["a"]); self.stats["pulses"] += 1

    def _react(self, st: dict, t0: float) -> None:
        ts = st.get("ts") or t0
        ms = max(0.0, (time.time() - ts) * 1000)   # fiyat döngüsü bitti -> mesaj üretildi
        self.stats["react_ms"] = round(ms, 1)
        a = self.stats["react_ms_avg"]; self.stats["react_ms_avg"] = round(ms if a is None else a * 0.9 + ms * 0.1, 1)

    def _choose(self, rows: dict, now: float | None = None) -> dict | None:
        now = now if now is not None else time.time()
        """Sıradaki piyasadan, canlı ve sinyali güçlü olanı seç; yakın zamanda konuşulanı tekrar etme."""
        mids = [m for m in MK if any(r["m"] == m for r in rows.values())]
        if not mids:
            return None
        for _ in range(len(mids)):
            mid = mids[self.rr % len(mids)]; self.rr += 1
            cand = [r for r in rows.values() if r["m"] == mid and now - self.cool.get(f"pl:{r['k']}", 0) > PULSE_COOLDOWN]
            if not cand:
                continue
            cand.sort(key=lambda r: (not r.get("lv"), bool(r.get("sim")), r["a"] == "HOLD", -r["c"], -abs(r["chg"])))
            self.cool[f"pl:{cand[0]['k']}"] = now
            return cand[0]
        return None

    def wrap(self, rows: dict, live_n: int) -> list[tuple]:
        v = list(rows.values()); b = sum(r["a"] == "BUY" for r in v); s = sum(r["a"] == "SELL" for r in v); h = len(v) - b - s
        sim_n = sum(1 for r in v if r.get("sim")); off_n = sum(1 for r in v if not r.get("lv") and not r.get("sim"))
        top = sorted((r for r in v if r["a"] != "HOLD"), key=lambda r: -r["c"])[:3]
        t = ", ".join(f"{r['s']} {'AL' if r['a'] == 'BUY' else 'SAT'} %{r['c'] * 100:.0f}" for r in top) or "güçlü sinyal yok"
        mv = sorted((r for r in v if r.get("lv") and not r.get("sim")), key=lambda r: r["chg"])
        mvt = f" En çok yükselen {mv[-1]['s']} %{mv[-1]['chg']:+.2f}, en çok düşen {mv[0]['s']} %{mv[0]['chg']:+.2f}." if len(mv) >= 2 else ""
        return [("global.main", f"Piyasa nabzı: {len(v)} enstrümanın {live_n} tanesi canlı. {b} AL, {s} SAT, {h} BEKLE. En güçlü: {t}.", "wrap"),
                ("global.macro", f"Küresel bağlam:{mvt or ' canlı fiyatlı yeterli enstrüman yok.'} Veri sağlığı: tepki gecikmesi ortalama {self.stats['react_ms_avg'] if self.stats['react_ms_avg'] is not None else 'ölçülmedi'} ms, {self.stats['msgs']} mesaj.", "data", "global.main"),
                ("global.auditor", f"Bağımsız denetim: {sim_n} simülasyon ve {off_n} canlı olmayan satır etiketli konuşuldu; {self.stats['vetoes']} cümle uyum filtresine takıldı. Yatırım tavsiyesi değildir.", "say", "global.macro"),
                ("global.tuner", f"Ayarlayıcı: güven eşiği %{MIN_CONF * 100:.0f} sabit, bu turda ayar değişmedi.", "say", "global.auditor")]

    def _release(self, now: float) -> None:
        with self.lock:
            due = [p for p in self.pending if p["due"] <= now]
            self.pending = [p for p in self.pending if p["due"] > now]
        for p in due:
            self._say(p["key"], p["text"], p["kind"], p.get("to"), **p["extra"])

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            except Exception as exc:  # noqa: BLE001 - tek hata döngüyü öldürmesin
                self.stats["errors"] += 1; self.stats["last_err"] = f"{type(exc).__name__}: {exc}"[:160]
            self._stop.wait(TICK)

    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear(); self._th = threading.Thread(target=self._loop, daemon=True, name="floor"); self._th.start()

    def stop(self) -> None:
        self._stop.set()

    # ---------------------------------------------------------------- okuma
    def state(self, after: int = 0) -> dict:
        self.start(); now = time.time()
        with self.lock:
            msgs = [m for m in self.msgs if m["id"] > after][-60:]
            ag = [{"key": k, "num": a["num"], "label": a["label"], "role": a["role"], "layer": a["layer"], "market": a["market"],
                   "speaking": bool((ls := self.last_said.get(k)) and now - ls["t"] < ls.get("dur", 4)), "last": ls["text"] if ls else ""} for k, a in self.roster.items()] if after == 0 else \
                  [{"key": k, "num": a["num"], "speaking": bool((ls := self.last_said.get(k)) and now - ls["t"] < ls.get("dur", 4)), "last": self.last_said[k]["text"]} for k, a in self.roster.items() if self.last_said.get(k)]
            return {"running": bool(self._th and self._th.is_alive()) and not self.paused, "paused": self.paused, "stats": {**self.stats, "pending": len(self.pending)},
                    "agents": ag, "messages": msgs, "markets": {k: v for k, v in GLABEL.items() if k != "global"},
                    "note": "Ajanlar kural tabanlıdır (LLM değil). Cümleler şablon, rakamlar gerçek terminal verisidir; canlı olmayan veri etiketlenir. Gerçek emir yok, yatırım tavsiyesi değildir."}

    def journal(self, limit: int = 1000) -> list[dict]:
        if self.store:
            try:
                return list(reversed(self.store.list("floor_log", limit, True)))
            except Exception:  # noqa: BLE001
                pass
        return list(self.msgs)[-limit:]


_F: Floor | None = None


def get_floor() -> Floor:
    global _F
    if _F is None:
        try:
            from app.storage.docstore import get_store
            _F = Floor(get_store())
        except Exception:  # noqa: BLE001
            _F = Floor()
    return _F


def maybe_start() -> None:
    if os.environ.get("FLOOR", "1") != "0":
        get_floor().start()
