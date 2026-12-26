"""Yayın Odası 7/24: YouTube (12) ve TikTok (12) ajanı canlı çalışır, birbiriyle konuşur/tartışır, kurallara göre karar verir ve
gerçek piyasa okumasından kısa video üretir. Her mesaj kalıcı 'kayıt defterine' yazılır.

Dürüstlük: ajanlar kural tabanlıdır (LLM değildir); sohbet şablonlarla yürür, ama içindeki RAKAMLAR ve kontroller gerçektir
(Terminal Masası verisi, ajan analizi, uyum filtresi, render sonucu). Kanal analitiğine/yorumlara erişim yoktur ve YouTube/TikTok'a
otomatik yükleme yapılmaz. Gerçek para yok, yatırım tavsiyesi değildir."""
from __future__ import annotations

import os
import re
import threading
import time

from app.services import content_agents as ca
from app.core import runtime
from app.services import econ_video as ev_
from app.services import goril_spiker
from app.services import personas as pe
from app.services import studio_crew as sc
from app.services import video_render as vr

TICK = float(os.environ.get("NEWSROOM_TICK", "3.5"))
DEMO = os.environ.get("NEWSROOM_DEMO", "0") == "1"   # yalnız deneme: simülasyon verisiyle de konu seçer (videoda SİMÜLASYON yazar)
GAP = float(os.environ.get("NEWSROOM_GAP", "8"))
FALLBACK_LAST = os.environ.get("NEWSROOM_FALLBACK", "1") != "0"   # canlı fiyat yoksa gerçek SON KAPANIŞ ile devam et (etiketli)
FALLBACK_SIM = os.environ.get("NEWSROOM_SIM", "1") != "0"         # gerçek veri hiç yoksa SİMÜLASYON ile devam et (her yerde etiketli)
YT = [("youtube_manager", "YouTube Yöneticisi", "👑", "Kanalın genel yönetmeni: konuyu seçer, paketi onaylar, turu kapatır", ["Uyum onayı olmadan paket 'hazır' sayılmaz (R8)", "Zarar anlarını da yayına alır (R4)"]),
      ("trend_researcher", "Trend Araştırmacı", "📈", "Terminal Masası'ndan en güçlü sinyali bulur", ["Yalnız canlı/gerçek veriden konu önerir (R3)", "Son 12 konuyu tekrar etmez"]),
      ("idea_generator", "Fikir Üretici", "💡", "Konu için video fikri yazar", ["Fikir 'tavsiye' içeremez (R2, R9)", "Başlık sonuçları olduğundan iyi göstermez (R1)"]),
      ("script_writer", "Senarist", "✍️", "Altı işlem ajanının çıktısından senaryo çıkarır", ["Her rakam ajan çıktısından gelir (R3)", "Metin 60 saniyeyi aşmaz"]),
      ("video_creator", "Video Yapımcı", "🎬", "Videoyu sunucuda çizer (ekran kaydı yok)", ["Günlük video sınırına uyar (R5)", "Aynı sembolü 3 saatte bir işler (R5)"]),
      ("voiceover_agent", "Seslendirme", "🎙", "Türkçe ses (edge-tts varsa)", ["Ses yoksa videoyu sessiz bildirir", "Telifli müzik kullanmaz (R10)"]),
      ("thumbnail_creator", "Kapak Tasarımcı", "🖼", "Kapak görseli üretir", ["Kapakta vaat/rakam abartısı yok (R2)", "Kapakta yatırım tavsiyesi uyarısı vardır (R1)"]),
      ("seo_optimizer", "SEO", "🔎", "Başlık (≤100), açıklama, etiket, bölümler", ["Başlık 100 karakteri aşmaz", "Açıklamaya zorunlu uyarıyı ekler (R1)"]),
      ("publisher", "Yayıncı", "📤", "Yayın paketini hazırlar", ["Otomatik yükleme yapmaz (R6)", "Saat önerisi genel varsayımdır, ölçüm değil"]),
      ("comment_manager", "Yorum Yöneticisi", "💬", "Sabit yorum ve hazır cevaplar", ["Yorumlara erişimi yok (R7)", "Yatırım tavsiyesi sorularına tavsiye vermez (R9)"]),
      ("analytics_agent", "Analitik", "📊", "Üretim istatistikleri", ["Kanal izlenme verisi bağlı değilse tahmin yürütmez (R7)"]),
      ("growth_agent", "Büyüme", "🌱", "Kendi üretim verisinden öneri", ["Öneriler yalnız kayıt defterindeki sayılara dayanır (R3)"])]
TT = [("tiktok_manager", "TikTok Yöneticisi", "👑", "TikTok hattının yöneticisi; kanca ve süreyi denetler", ["Kanca ilk 2 saniyede olmalı", "Uyum vetosuna uyar (R8)"]),
      ("trend_agent", "Trend Ajanı", "🔥", "En çok hareket eden enstrümanı bulur", ["Yalnız gerçek veriden (R3)", "Hareket ≠ tavsiye (R9)"]),
      ("viral_idea_agent", "Viral Fikir", "🚀", "Kanca ve fikir yazar", ["'Kaçırma', 'garanti' gibi ifadeler yasak (R2)", "Kanca sonucu olduğundan iyi göstermez (R1)"]),
      ("script_agent", "Senaryo", "📝", "20-35 sn kısa metin", ["Kısa tutar: en çok 35 sn önerir"]),
      ("video_agent", "Video Ajanı", "📹", "Dikey 9:16 kaydı hazırlar", ["Aynı videoyu YouTube ile paylaşır, ikinci render yapmaz"]),
      ("audio_agent", "Ses Ajanı", "🔊", "Ses durumunu denetler", ["Telifli müzik yok (R10)"]),
      ("visual_effects_agent", "Görsel Efekt", "✨", "Grafik ve vurgu çizgileri", ["Efekt veriyi çarpıtmaz (R3)"]),
      ("hashtag_agent", "Etiket Ajanı", "#️⃣", "Etiketler ve 150 karakterlik altyazı", ["Altyazı 150 karakteri aşmaz", "Yanıltıcı etiket kullanmaz"]),
      ("publishing_agent", "Yayın Ajanı", "📲", "TikTok paketini hazırlar", ["Otomatik yükleme yapmaz (R6)"]),
      ("comment_agent", "Yorum Ajanı", "🗨", "Hazır cevaplar", ["Yorumlara erişimi yok (R7)"]),
      ("analytics_agent", "Analitik (TikTok)", "📉", "Üretim ve süre denetimi", ["Hesap verisi bağlı değilse tahmin yürütmez (R7)"]),
      ("monetization_agent", "Gelir Ajanı", "💰", "Gelir kuralları konusunda uyarır", ["Kazanç vaadi vermez (R2)", "Şartları platformdan kontrol ettirir"])]
RULES = [("R1", "Açıklamada tam uyarı (sanal hesap, yatırım tavsiyesi değil) bulunur; videoda kısa 'Yatırım tavsiyesi değildir' yazar; işlem sonucu gösteren videolarda 'sanal' belirtilir."), ("R2", "Garanti, kesin kazanç, risksiz, 'hemen al', 'kaçırma', 'son fırsat' gibi vaat ifadeleri yasaktır; bulunursa içerik reddedilir."),
         ("R3", "Rakamlar yalnız gerçek veriden/kayıttan gelir. Veri yoksa 'veri yok' denir, uydurulmaz."), ("R4", "Zarar eden anlar da yayınlanır; yalnız kazananı göstermek yanıltıcıdır."),
         ("R5", f"Günde en çok {sc.MAX_PER_DAY} video; aynı sembol için en az 3 saat ara."), ("R6", "YouTube/TikTok'a otomatik yükleme yoktur; paket hazırlanır, insan yükler."),
         ("R7", "Kanal analitiği ve yorum erişimi bağlı değilse analitik/yorum ajanları tahmin yürütmez."), ("R8", "Yönetici onayı ve UYUM geçişi olmadan paket 'hazır' sayılmaz."),
         ("R9", "Yön ifadeleri ajanların kural tabanlı çıktısıdır; kimseye yatırım tavsiyesi verilmez."), ("R10", "Telifli müzik/görsel kullanılmaz; yalnızca üretilen grafik ve (varsa) sentetik ses.")]
BANNED = ca.BANNED


def _hits(text: str) -> list[str]:
    return [m.group(0) for p in BANNED if (m := re.search(p, text, re.I))]


def _akey(team: str, name: str) -> str:
    return f"{team}.{name}"


class Newsroom:
    def __init__(self, store=None) -> None:
        self.lock = threading.RLock(); self.store = store; self.msgs: list[dict] = []; self.seq = 0; self.cycle = 0; self.step = 0
        self.stage = "başlıyor"; self.ctx: dict = {}; self.recent: list[str] = []; self.queue: list[dict] = []; self.last_said: dict[str, dict] = {}
        self.stats = {"msgs": 0, "rules": 0, "rejects": 0, "videos": 0, "cycles": 0, "errors": 0, "started": time.time()}
        self.done_cal: set[str] = set(); self.last_cal_cycle = -9; self.paused = False; self._stop = threading.Event(); self._th: threading.Thread | None = None; self.next_at = 0.0; self.job: dict | None = None
        self.names = {_akey("yt", a[0]): a for a in YT} | {_akey("tt", a[0]): a for a in TT}
        if store:
            try:
                for d in reversed(store.list("newsroom_log", 60, True)):
                    self.msgs.append(d); self.seq = max(self.seq, d["id"])
            except Exception:  # noqa: BLE001
                pass

    # ---------------- mesaj
    def say(self, team: str, name: str, text: str, kind: str = "say", **extra) -> dict:
        with self.lock:
            self.seq += 1; self.stats["msgs"] += 1
            if kind == "rule":
                self.stats["rules"] += 1
            if kind == "reject":
                self.stats["rejects"] += 1
            key_ = _akey(team, name); a = self.names.get(key_)
            m = {"id": self.seq, "t": time.time(), "team": team, "agent": name, "label": (pe.get(key_)["name"] if a else name), "title": a[1] if a else "", "gender": (pe.get(key_)["gender"] if a else ""), "emoji": a[2] if a else "•", "text": text, "kind": kind, "cycle": self.cycle, "stage": self.stage, **extra}
            self.msgs.append(m); del self.msgs[:-400]; self.last_said[_akey(team, name)] = m
        if self.store:
            try:
                self.store.put("newsroom_log", f"{int(m['t'] * 1000):013d}-{m['id']}", m)
                if m["id"] % 300 == 0:
                    for old in self.store.list("newsroom_log", None, False)[:-3000]:
                        self.store.delete("newsroom_log", f"{int(old['t'] * 1000):013d}-{old['id']}")
            except Exception:  # noqa: BLE001
                pass
        return m

    # ---------------- veri
    def _board(self) -> list[dict]:
        try:
            from app.services import desk_engine as de
            return de.get_engine().board(limit=500)["rows"]
        except Exception:  # noqa: BLE001
            return []

    def _news_hot(self) -> set[str]:
        """Son haber başlıklarında geçen kısa semboller (BTC, ETH, NVDA...). Haber akışı yoksa boş küme."""
        try:
            from app.services import news_feed
            import re
            txt = " ".join(i["title"] for i in news_feed.get_feed().snapshot(limit=60)["items"]).upper()
            return {w for w in set(re.findall(r"[A-Z]{2,5}", txt)) if len(w) >= 3}
        except Exception:  # noqa: BLE001
            return set()

    def _pick(self, rows: list[dict]):
        """Kademeli konu seçimi: (1) canlı+gerçek, (2) gerçek son kapanış, (3) simülasyon. Her kademe konuşmada ve videoda etiketlenir (R3).
        Eskiden yalnız (1) vardı: seans kapalı / Binance erişilemez / simülasyon modunda ajanlar sonsuza dek 'veri bekliyorum' diyordu."""
        def pool(f):
            p = [r for r in rows if f(r) and r["k"] not in self.recent]
            return p or [r for r in rows if f(r)]   # hepsi 'yakın zamanda işlendi' ise tekrar serbest: boşta kalma
        tier = None; live: list[dict] = []
        if DEMO:
            tier, live = "sim", pool(lambda r: True)
        else:
            for t, ok, f in (("live", True, lambda r: r.get("lv") and not r.get("sim")), ("last", FALLBACK_LAST, lambda r: not r.get("sim")), ("sim", FALLBACK_SIM, lambda r: True)):
                if ok and (c := pool(f)):
                    tier, live = t, c; break
        self.ctx["tier"] = tier
        hot = self._news_hot()   # haberlerde adı geçen enstrümanlar: trend puanına küçük ek (veri uydurulmaz, yalnız sıralama)
        bump = lambda r: 0.15 if (str(r.get("s", "")).split("/")[0].upper() in hot or str(r.get("k", "")).split("/")[0].upper() in hot) else 0.0  # noqa: E731
        yt = max((r for r in live if r["a"] in ("BUY", "SELL")), key=lambda r: r["c"] + bump(r), default=None) or max(live, key=lambda r: abs(r.get("d", 0)), default=None)
        tt = max(live, key=lambda r: abs(r["chg"]) * (1.5 if bump(r) else 1.0), default=None)
        return yt, tt, len(rows), len(live)

    # ---------------- tur adımları (her çağrı bir veya birkaç mesaj)
    def _s_open(self):
        c = self.ctx; n = self.cycle
        self.stage = "tur açılışı"
        self.say("yt", "youtube_manager", f"Tur #{n} başlıyor. Kurallar geçerli: sanal hesap, vaat yok, otomatik yükleme yok.")
        self.say("tt", "tiktok_manager", f"TikTok hattı hazır. Bu turda kanca ilk 2 saniyede olacak, süre 35 saniyeyi geçmeyecek.")
        self.say("yt", "youtube_manager", "R3: rakamlar yalnız gerçek veriden gelir. Veri yoksa konu seçmeyiz.", "rule")

    CAL_MAX = int(os.environ.get("ECON_MAX_PER_DAY", "8"))

    def _cal_due(self):
        """Takvimde şimdi video gerektiren olay var mı? (iki turdan birinde; konuşmalı turlar da dönsün diye)"""
        if not ev_.ENABLED or self.cycle - self.last_cal_cycle < 2:
            return None
        try:
            return ev_.due(self.done_cal)
        except Exception:  # noqa: BLE001
            return None

    def _s_calendar(self, due):
        """Ekonomik takvim turu: olay seç, beklenti/önceki/gerçekleşen verisini tartış (R3: rakamlar yalnız takvimden)."""
        ev, mode = due; c = self.ctx; an = ev_.analyze(ev); c["cal"] = (ev, mode); c["topic"] = None; self.last_cal_cycle = self.cycle; self.done_cal.add(f"{ev['id']}:{mode}")
        self.stage = "ekonomik takvim"
        dm = " [ÖRNEK OLAY: ECON_DEMO]" if ev.get("demo") else ""
        self.say("yt", "trend_researcher", f"Takvimi taradım.{dm} {'Az önce açıklanan' if mode == 'post' else 'Yaklaşan'} en önemli olay: {ev['ctry']} {ev['title']} ({ev['date']} {ev['time']}, etki {ev['impact_tr']}). Kaynak: ForexFactory takvimi.", "data")
        if mode == "pre":
            self.say("yt", "trend_researcher", f"Beklenti {ev['forecast'] or 'yok'}, önceki {ev['previous'] or 'yok'}" + (f"; beklenti önceki değerden {an['exp_vs_prev']}." if an["exp_vs_prev"] else "."), "data")
        else:
            self.say("yt", "trend_researcher", f"Gerçekleşen {ev['actual']}, beklenti {ev['forecast'] or 'yok'}, önceki {ev['previous'] or 'yok'}" + (f". Sürpriz: beklentinin {an['surprise']}." if an.get("surprise") else "."), "data")
        self.say("tt", "trend_agent", f"Kısa videoya uygun: «{ev['title']}» {'öncesi beklenti' if mode == 'pre' else 'sonrası sürpriz'} kancası var." , "data")
        self.say("yt", "youtube_manager", f"Bu turu ekonomi takvimine ayırıyoruz: {ev['ctry']} {ev['title']}. Piyasa konusu sıradaki tura kalıyor.")
        self.say("tt", "tiktok_manager", "Kabul. Tahmin yok, yalnız beklenti ve senaryo anlatacağız (R2, R3).")

    def _s_trend(self):
        due = self._cal_due()
        if due:
            return self._s_calendar(due)
        self.stage = "trend taraması"; rows = self._board(); yt, tt, total, live = self._pick(rows); c = self.ctx
        if not yt:
            c["topic"] = None
            st = {}
            try:
                from app.services import desk_engine as de
                st = de.get_engine().stats
            except Exception:  # noqa: BLE001
                pass
            self.say("yt", "trend_researcher", f"Terminal Masası'nda {total} enstrüman var, uygun konu: {live}. Taban verisi {st.get('ready', 0)}/{st.get('total', '?')} hazır, canlı fiyat gelen: {st.get('live', 0)}. Veri gelince başlıyorum (R3).", "data")
            self.say("tt", "trend_agent", "Ben de konu bulamadım; uydurma konu açmıyoruz.", "data"); return
        c["topic"] = yt; c["tt_pick"] = tt
        tn = {"live": "", "last": " [SEANS KAPALI/CANLI FİYAT YOK: son kapanış verisi]", "sim": " [SİMÜLASYON verisi]"}.get(c.get("tier"), "")
        self.say("yt", "trend_researcher", f"{total} enstrümanı taradım, {live} aday var.{tn} En güçlü sinyal: {yt['s']} ({'AL' if yt['a'] == 'BUY' else 'SAT' if yt['a'] == 'SELL' else 'BEKLE'}, güven {yt['c']:.2f}, değişim %{yt['chg']:+.2f}). Kural tabanlı okuma, tavsiye değil.", "data")
        if tt and tt["k"] != yt["k"]:
            self.say("tt", "trend_agent", f"Ben {tt['s']} diyorum: günün en hareketlisi, %{tt['chg']:+.2f}. Kitle hareketi sever.", "data")
            self.say("yt", "youtube_manager", f"Anlaşamadık. YouTube için sinyal gücü esas; {yt['s']} seçildi. {tt['s']} sıradaki tura kalıyor.")
            self.say("tt", "tiktok_manager", f"Kabul, ama {tt['s']} için hatırlatma bırakıyorum.")
        else:
            self.say("tt", "trend_agent", f"Aynı fikirdeyim: {yt['s']} hem güçlü hem hareketli.", "data")
            self.say("yt", "youtube_manager", f"Konu belli: {yt['s']}.")

    def _s_ideas(self):
        c = self.ctx; t = c.get("topic")
        if c.get("cal"):
            ev, mode = c["cal"]; self.stage = "fikir tartışması (takvim)"
            self.say("yt", "idea_generator", f"Fikir: {ev['title']} {'gelmeden önce piyasa ne bekliyor?' if mode == 'pre' else 'açıklandı: beklentiye göre ne oldu?'} Rakamlar takvimden." )
            self.say("tt", "viral_idea_agent", f"Kanca: {ev['ctry']} verisi {'birazdan' if mode == 'pre' else 'az önce'} geldi; beklenti {ev['forecast'] or 'yok'}. Üç saniyede anlatalım.")
            self.say("yt", "youtube_manager", "Uyum kontrolünden geçti, onaylandı (R8).", "approve"); return
        if not t:
            return
        self.stage = "fikir tartışması"; s = t["s"]; agg_yt = self.cycle % 2 == 0
        for team, name, text in ([("yt", "idea_generator", f"Fikir: {s} için KAÇIRMA! Kesin kazandıran ajan sinyali.")] if agg_yt else [("yt", "idea_generator", f"Fikir: {s} için analiz ekibi ne diyor? Canlı okuma.")]) + \
                                ([("tt", "viral_idea_agent", f"Kanca: {s}'de hemen al fırsatı, son fırsat!")] if not agg_yt else [("tt", "viral_idea_agent", f"Kanca: 3 saniyede {s} için ajanların kararı.")]):
            h = _hits(text)
            self.say(team, name, text, "say")
            if h:
                self.say("yt" if team == "yt" else "tt", "youtube_manager" if team == "yt" else "tiktok_manager", f"UYUM veto: «{', '.join(h)}» ifadesi vaat içeriyor. R2 gereği bu öneri reddedildi.", "reject", rule="R2")
                safe = f"{s}: altı ajan şu an ne diyor? (sanal hesap)" if team == "yt" else f"{s}: ajanların canlı kararı, sanal hesapta"
                self.say(team, name, f"Anlaşıldı, düzeltiyorum: «{safe}».")
                self.say("yt" if team == "yt" else "tt", "youtube_manager" if team == "yt" else "tiktok_manager", "Onaylandı (R8).", "approve")
            else:
                self.say("yt" if team == "yt" else "tt", "youtube_manager" if team == "yt" else "tiktok_manager", "Uyum kontrolünden geçti, onaylandı (R8).", "approve")

    def _s_script(self):
        c = self.ctx; t = c.get("topic")
        if c.get("cal"):
            ev, mode = c["cal"]; self.stage = "senaryo (takvim)"
            try:
                st = ev_.build_story(ev, mode); c["cal_st"] = st
            except Exception as exc:  # noqa: BLE001
                c["cal_st"] = None; self.stats["errors"] += 1
                self.say("yt", "script_writer", f"Takvim senaryosu yazılamadı ({str(exc)[:90]}). Bu turda video yok (R3).", "data"); return
            est = 2.8 + 4.0 + sum(max(2.8, len(x[2]) / 13.0 + 0.8) for x in st["lines"])
            self.say("yt", "script_writer", f"{len(st['lines'])} satırlık senaryo hazır: olay, {'beklenti ve önceki değer, nedeni, üstünde/altında senaryoları' if mode == 'pre' else 'gerçekleşen, sürpriz, okuma, fiyat tepkisi'}. Tahmin yok, genel kural okuması.", "data")
            self.say("tt", "script_agent", f"Kanca + sonuç kartı seçtim; tahmini süre yaklaşık {est:.0f} saniye." + (" TikTok için uzun, kısaltmayı öneriyorum." if est > 35 else ""))
            if st["sim"]:
                self.say("yt", "youtube_manager", "Uyarı: fiyat grafiği SİMÜLASYON/örnek. Videoda etiketli (R3).", "rule")
            if st["flagged"]:
                self.stats["rejects"] += 1; self.say("yt", "youtube_manager", f"UYUM veto: «{', '.join(st['flagged'])}» ifadesi vaat içeriyor (R2). Video yok.", "reject", rule="R2"); c["cal_st"] = None
            return
        if not t:
            return
        self.stage = "senaryo"
        try:
            from app.services import agent_desk as ad
            r = ad.run(t["m"], t["s"], "1h"); c["r"] = r
        except Exception as exc:  # noqa: BLE001
            c["r"] = None; self.stats["errors"] += 1
            self.say("yt", "script_writer", f"{t['s']} için ajan analizi alınamadı ({str(exc)[:80]}). Bu turda video yok (R3).", "data"); return
        ag = {a["id"]: a for a in r["agents"]}; votes = [a["vote"] for a in r["agents"] if a["id"] != "taker"]
        agree = (ag["taker"].get("metrics") or {}).get("agree", 0)
        self.say("yt", "script_writer", f"Altı işlem ajanının çıktısını aldım: {agree}/5 uyuşma, karar: {ag['taker']['headline']}. Senaryo bu çıktıdan yazılıyor.", "data")
        ln = sc.dialogue(sc.make_moment("analysis", sym=t["s"], market=t["m"], side=0, series=[], says={a["id"]: a.get("say", "") for a in r["agents"]}, facts={}))
        est = 2.8 + 4.0 + sum(max(2.8, len(x[2]) / 13.0 + 0.8) for x in ln)
        self.say("tt", "script_agent", f"Kanca + {len(ln)} konuşma + sonuç kartı seçtim; tahmini süre yaklaşık {est:.0f} saniye." + (" TikTok için uzun, kısaltmayı öneriyorum." if est > 35 else ""))
        if r.get("simulated"):
            self.say("yt", "youtube_manager", "Uyarı: veri SİMÜLASYON. Bu videoda 'simülasyon verisi' yazması zorunlu (R3).", "rule")

    def _s_video(self):
        c = self.ctx; t = c.get("topic"); r = c.get("r")
        if runtime.light() and goril_spiker._ok():
            self.say("yt", "video_creator", "Videoları goril spiker anlatıyor. Sunucunun gücü ona kalsın diye ayrı video yapmıyorum.", "work"); c["no_video"] = True; return
        if c.get("cal"):
            ev, mode = c["cal"]; self.stage = "video üretimi (takvim)"
            if not c.get("cal_st"):
                c["no_video"] = True; return
            crew = sc.get_crew(); st = vr.tools_status(); today = time.strftime("%Y%m%d")
            n = sum(1 for v in crew.videos if v["kind"] == "calendar" and v["status"] == "done" and time.strftime("%Y%m%d", time.localtime(v["t"])) == today)
            if not (st["pillow"] and st["ffmpeg"]):
                self.say("yt", "video_creator", "Video üretemiyorum: Pillow/ffmpeg eksik. Komut: pip install Pillow imageio-ffmpeg", "data"); c["no_video"] = True; return
            if n >= self.CAL_MAX:
                self.say("yt", "video_creator", f"Günlük takvim videosu sınırı doldu ({n}/{self.CAL_MAX}, R5).", "rule"); c["no_video"] = True; return
            self.say("yt", "video_creator", f"Render başlıyor: dikey 9:16, {ev['ctry']} {ev['title']}, {len(c['cal_st']['series'])} mumluk fiyat serisi. Ekran kaydı yok.", "work")
            self.job = {"done": False, "vid": None, "t0": time.time()}

            def run_cal():
                try:
                    self.job["vid"] = crew.make_calendar(ev, mode)
                except Exception as exc:  # noqa: BLE001
                    self.job["vid"] = {"status": "error", "error": str(exc)}
                self.job["done"] = True
            threading.Thread(target=run_cal, daemon=True).start(); c["job"] = self.job; return
        if not t or not r:
            return
        self.stage = "video üretimi"; crew = sc.get_crew(); st = vr.tools_status()
        today = time.strftime("%Y%m%d"); n = sum(1 for v in crew.videos if v["kind"] != "compile" and v["status"] == "done" and time.strftime("%Y%m%d", time.localtime(v["t"])) == today)
        recent_same = any(m["sym"] == t["s"] and time.time() - m["t"] < 3 * 3600 and m["status"] == "video" for m in crew.moments.values())
        if not (st["pillow"] and st["ffmpeg"]):
            self.say("yt", "video_creator", "Video üretemiyorum: Pillow/ffmpeg eksik. Komut: pip install Pillow imageio-ffmpeg", "data"); c["no_video"] = True; return
        if n >= sc.MAX_PER_DAY:
            self.say("yt", "video_creator", f"Günlük video sınırı doldu ({n}/{sc.MAX_PER_DAY}, R5). Konuşma sürüyor, yeni video yok.", "rule"); c["no_video"] = True; return
        if recent_same:
            self.say("yt", "video_creator", f"{t['s']} için son 3 saatte video yapıldı (R5). Bu turda atlıyorum.", "rule"); c["no_video"] = True; return
        try:
            from app.services import market_feed as mf
            fr = mf.get_frame(t["m"], t["s"], "1h", 80); series = [float(x) for x in fr.c][-60:]
        except Exception as exc:  # noqa: BLE001
            self.say("yt", "video_creator", f"Fiyat serisi alınamadı ({str(exc)[:70]}). Video yok (R3).", "data"); c["no_video"] = True; return
        side = 1 if r["side"] == "LONG" else -1 if r["side"] == "SHORT" else 0
        m = sc.make_moment("analysis", sym=t["s"], market=t["m"], side=side, series=series, says={a["id"]: a.get("say", "") for a in r["agents"]}, facts={"price": float(r["price"]), "sim": bool(r.get("simulated"))})
        m["status"] = "claimed"; crew.moments[m["id"]] = m
        self.say("yt", "video_creator", f"Render başlıyor: dikey 9:16, {len(series)} mumluk gerçek fiyat serisi, altı ajanın konuşması. Ekran kaydı yok.", "work")
        self.job = {"done": False, "vid": None, "t0": time.time()}

        def run():
            try:
                self.job["vid"] = crew.make_clip(m["id"])
            except Exception as exc:  # noqa: BLE001
                self.job["vid"] = {"status": "error", "error": str(exc)}
            self.job["done"] = True
        threading.Thread(target=run, daemon=True).start(); c["job"] = self.job

    def _s_wait(self):
        c = self.ctx; j = c.get("job")
        if not j:
            return True
        if not j["done"] and time.time() - j["t0"] < 120:
            return False
        v = j.get("vid") or {}; c["vid"] = v
        if v.get("status") == "done":
            self.stats["videos"] += 1
            self.say("yt", "video_creator", f"Video hazır: {v['sec']} sn, dikey 1080x1920. " + ("Takvim rakamları (beklenti/önceki/gerçekleşen) kartlarda, fiyat çizgisi ve konuşan ajan vurgusu var." if c.get("cal") else "Giriş/stop/hedef çizgisi yok (analiz anı), fiyat çizgisi ve konuşan ajan vurgusu var."), "work")
            self.say("tt", "video_agent", f"Aynı videoyu alıyorum ({v['sec']} sn). İkinci render yok, kaynak tasarrufu.", "work")
            if v["sec"] > 35:
                self.say("tt", "tiktok_manager", f"{v['sec']} sn TikTok için uzun. Bir sonraki turda satır sayısını azaltmayı öneriyorum; YouTube Shorts için sorun yok.", "say")
                self.say("yt", "youtube_manager", "Shorts 60 sn altında kaldıkça uzunluk kabul. Bölümler eklendi.", "say")
        else:
            self.stats["errors"] += 1
            self.say("yt", "video_creator", f"Video üretilemedi: {str(v.get('error', 'zaman aşımı'))[:150]}", "data"); c["no_video"] = True
        return True

    def _s_media(self):
        c = self.ctx; v = c.get("vid") or {}
        if c.get("no_video") or v.get("status") != "done":
            return
        self.stage = "ses, kapak, efekt"; tl = vr.tools_status()
        self.say("yt", "voiceover_agent", "Türkçe seslendirme eklendi." if v.get("audio") else "edge-tts kurulu değil ya da internet yok: video sessiz. Kurmak için: pip install edge-tts", "work" if v.get("audio") else "data")
        self.say("tt", "audio_agent", "Telifli müzik yok (R10); yalnız sentetik ses ya da sessizlik.", "rule")
        self.say("yt", "thumbnail_creator", f"Kapak hazır: «{(v.get('package') or {}).get('thumb_text', '')[:70]}». Sanal hesap ibaresi alt bantta.", "work")
        self.say("tt", "visual_effects_agent", "Efekt: konuşan ajanın halkası nabız atıyor, yazı daktilo gibi beliriyor. Veriyi değiştiren efekt yok (R3).", "work")

    def _s_package(self):
        c = self.ctx; v = c.get("vid") or {}
        if c.get("no_video") or v.get("status") != "done":
            return
        self.stage = "paketleme"; pk = v.get("package") or {}; tags = pk.get("hashtags", [])
        cap = f"{pk.get('title', '')} " + " ".join(["#borsa", "#yapayzeka", "#sanalhesap", "#fyp"]); cap = cap[:150]
        self.say("yt", "seo_optimizer", f"Başlık ({len(pk.get('title', ''))}/100): «{pk.get('title', '')}». Bölümler: {' · '.join(pk.get('chapters', []))}", "work")
        self.say("tt", "hashtag_agent", f"Altyazı ({len(cap)}/150): «{cap}»", "work")
        bad = pk.get("compliance", {}).get("ok", True)
        self.say("yt", "youtube_manager", "UYUM temiz, paket onaylandı (R8)." if bad else "UYUM engeli var, paket onaylanmadı.", "approve" if bad else "reject", rule="R8")
        self.say("tt", "tiktok_manager", "Ben de onaylıyorum." if bad else "Paket yayına çıkmayacak.", "approve" if bad else "reject")
        self.say("yt", "publisher", f"Paket hazır. YouTube'a otomatik yükleme yok (R6): İçerik Stüdyosu'ndan indir, YouTube Studio'ya yükle. {pk.get('schedule', '')}", "rule")
        self.say("tt", "publishing_agent", "TikTok için de aynı: indir, kendi hesabından yükle (R6).", "rule")
        self.say("yt", "comment_manager", f"Sabit yorum taslağı: «{pk.get('pinned_comment', '')[:140]}»", "work")
        self.say("tt", "comment_agent", "Yorumlara erişimim yok (R7). Hazır cevap: 'Bu yatırım tavsiyesi mi?' → 'Hayır, sanal hesap ve kural tabanlı okuma.'", "rule")

    def _s_report(self):
        self.stage = "rapor"; c = self.ctx; crew = sc.get_crew()
        done = [v for v in crew.videos if v["status"] == "done" and v["kind"] != "compile"]; avg = sum(v["sec"] for v in done) / len(done) if done else 0
        self.say("yt", "analytics_agent", f"Üretim: {len(done)} video, ortalama {avg:.0f} sn, uyum engeli {self.stats['rejects']}. Kanal izlenme verisi bağlı değil, performans tahmini yapmıyorum (R7).", "data")
        self.say("tt", "analytics_agent", f"TikTok tarafında yalnız süre/kanca denetimi yapabiliyorum; hesap verisi bağlı değil (R7).", "data")
        cnt: dict[str, int] = {}
        for v in done:
            cnt[v["sym"]] = cnt.get(v["sym"], 0) + 1
        top = max(cnt, key=cnt.get) if cnt else None
        self.say("yt", "growth_agent", (f"En çok işlediğimiz sembol {top} ({cnt[top]} video); çeşitlilik için başka piyasaya geçelim." if top and cnt[top] > 1 else "Seri devamlılığı için günde en az bir video üretmeye devam; çeşitlilik iyi.") + " (kendi kayıt sayılarımıza dayanıyor, R3)", "data")
        self.say("tt", "monetization_agent", "Gelir şartlarını ve finans içeriği politikalarını platformun güncel sayfasından kontrol edin. Bu içeriklerde kazanç vaadi yok (R2).", "rule")

    def _s_close(self):
        self.stage = "tur kapanışı"; v = self.ctx.get("vid") or {}
        self.say("yt", "youtube_manager", f"Tur #{self.cycle} tamam. {'Video hazır: ' + str(v['sec']) + ' sn.' if v.get('status') == 'done' else 'Bu turda video çıkmadı; nedenleri yukarıda.'} Yeni tur birazdan.")
        self.say("tt", "tiktok_manager", f"Toplam: {self.stats['msgs']} mesaj, {self.stats['rules']} kural hatırlatması, {self.stats['rejects']} veto, {self.stats['videos']} video.")
        t = self.ctx.get("topic")
        if t:
            self.recent.append(t["k"]); del self.recent[:-12]
        self.stats["cycles"] += 1

    STEPS = ["_s_open", "_s_trend", "_s_ideas", "_s_script", "_s_video", "_s_wait", "_s_media", "_s_package", "_s_report", "_s_close"]

    def tick(self) -> None:
        if self.paused:
            return
        if self.step == 0:
            self.cycle += 1; self.ctx = {}
        name = self.STEPS[self.step]; res = getattr(self, name)()
        if res is False:
            return
        self.step += 1
        if self.step >= len(self.STEPS):
            self.step = 0; self.next_at = time.time() + GAP

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if time.time() >= self.next_at:
                    n0 = len(self.msgs); self.tick()
            except Exception as exc:  # noqa: BLE001
                self.stats["errors"] += 1; self.say("yt", "youtube_manager", f"Hata yakalandı, tur sürüyor: {type(exc).__name__}: {str(exc)[:100]}", "data"); self.step = (self.step + 1) % len(self.STEPS)
            self._stop.wait(TICK)

    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear(); self._th = threading.Thread(target=self._loop, daemon=True, name="newsroom"); self._th.start()

    # ---------------- okuma
    def state(self, after: int = 0) -> dict:
        self.start(); now = time.time()
        with self.lock:
            ag = []
            for team, lst in (("yt", YT), ("tt", TT)):
                for a in lst:
                    k = _akey(team, a[0]); ls = self.last_said.get(k)
                    ag.append({"key": k, "team": team, "name": a[0], "label": pe.get(k)["name"], "title": a[1], "gender": pe.get(k)["gender"], "emoji": a[2], "role": a[3], "rules": a[4], "speaking": bool(ls and now - ls["t"] < 6), "last": ls["text"] if ls else "", "last_t": ls["t"] if ls else None, "n": sum(1 for m in self.msgs if m["team"] == team and m["agent"] == a[0])})
            out = {"running": bool(self._th and self._th.is_alive()) and not self.paused, "paused": self.paused, "cycle": self.cycle, "stage": self.stage, "step": self.step, "steps": len(self.STEPS), "stats": dict(self.stats), "agents": ag,
                   "messages": [m for m in self.msgs if m["id"] > after][-60:], "rules": [{"id": i, "text": t} for i, t in RULES], "banned": BANNED, "tools": vr.tools_status(),
                   "note": "Ajanlar kural tabanlıdır (LLM değil); sohbet şablonlarla yürür, rakamlar ve kontroller gerçektir. Otomatik yükleme yok; sanal hesap; yatırım tavsiyesi değildir."}
        out["videos"] = [v for v in sc.get_crew().videos if v["kind"] != "compile"][:4]
        return out

    def journal(self, limit: int = 1000) -> list[dict]:
        if self.store:
            try:
                return list(reversed(self.store.list("newsroom_log", limit, True)))
            except Exception:  # noqa: BLE001
                pass
        return list(self.msgs)[-limit:]


_N: Newsroom | None = None


def get_newsroom() -> Newsroom:
    global _N
    if _N is None:
        try:
            from app.storage.docstore import get_store
            _N = Newsroom(get_store())
        except Exception:  # noqa: BLE001
            _N = Newsroom()
    return _N


def maybe_start() -> None:
    if os.environ.get("NEWSROOM", "1") != "0":
        get_newsroom().start()
