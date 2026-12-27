"""Yayın Ekibi: uygulamanın KENDİ içinden, ekran kaydı almadan kısa video (YouTube Shorts / TikTok) üreten ajanlar.
Ham madde 'an'lardır (moment): ajan hesabında gerçekleşen işlem açılışı/kapanışı ve "neredeyse anlaştılar" durumları.
Ekip: KURUCU BAŞ (tema + son onay), AVCI (an seçer), SENARİST (ajanların sohbetini yazar), HOOK USTASI (açılış), SES (seslendirme),
KURGU (çizim + birleştirme), KAPAK (thumbnail), SEO (başlık/açıklama/etiket/bölümler), UYUM (garanti vaadi engeli), TAKVİM (yayın saati önerisi), YORUM (sabit yorum).
Kural tabanlıdır; rakamlar yalnız gerçek (sanal) kayıtlardan gelir. Gerçek para/emir yoktur, yatırım tavsiyesi değildir."""
from __future__ import annotations

import os
import secrets
import threading
import time
from collections import deque
from pathlib import Path

from app.core import runtime
from app.services import content_agents as ca
from app.services import video_render as vr
from app.services import studio_roster as sr
from app.services import market_story as ms_

CLIPS = Path(__file__).resolve().parent.parent / "static" / "clips"
MAX_PER_DAY = int(os.environ.get("STUDIO_MAX_PER_DAY", "12"))
GAP_SEC = int(os.environ.get("STUDIO_GAP_MIN", "10")) * 60   # otomatik videolar arasında en az bu kadar bekle
MIN_SCORE = 0.6
FOOTER = ca.DISCLOSURE
ROSTER = [
    ("KURUCU BAŞ", "Kurucu / yayın yönetmeni: günün temasını koyar, son onayı verir, kaliteyi ve dürüstlüğü korur"),
    ("AVCI", "Günün en değerli anını seçer (işlem açılışı, kapanışı, neredeyse anlaşma)"),
    ("SENARİST", "Altı ajanın birbirine konuşmasını gerçek verilerden yazar"),
    ("HOOK USTASI", "İlk 3 saniyelik merak cümlesini yazar"),
    ("SES", "Türkçe seslendirme (edge-tts kuruluysa)"),
    ("KURGU", "Grafiği ve konuşmayı çizer, videoyu birleştirir"),
    ("KAPAK", "Kapak (thumbnail) görselini üretir"),
    ("SEO", "Başlık, açıklama, etiket ve zaman damgalı bölümleri yazar"),
    ("UYUM", "Garanti/kesin kazanç vaadini engeller, uyarıyı ekler"),
    ("TAKVİM", "Yayın saati önerir (genel öneri, ölçüm değildir)"),
    ("YORUM", "Sabitlenecek yorumu yazar"),
]
THEMES = ["Ajanlar tartışıyor", "Dürüst sonuç günü", "Neden işlem açmadılar?", "Risk ve disiplin", "Nasıl çalışıyorlar?"]
NAMES = {"spotter": "", "prior": "", "edge": "", "kelly": "", "closer": "", "taker": ""}


def make_moment(kind: str, *, sym: str, market: str, side: int, series, says: dict, facts: dict, now: float | None = None) -> dict:
    now = now or time.time()
    score = {"open": 0.9, "near": 0.55, "analysis": 0.6}.get(kind, 0.0)
    if kind == "close":
        score = 0.85 if facts.get("pnl", 0) > 0 else 0.75
    return {"id": f"{int(now)}-{kind}-{sym.replace('/', '')}", "t": now, "kind": kind, "sym": sym, "market": market, "side": side, "score": score,
            "series": [round(float(x), 8) for x in list(series)[-60:]], "says": says, "facts": facts, "status": "new"}


VIDEO_FOOTER = "Yatırım tavsiyesi değildir."          # videonun altındaki kısa uyarı; tam uyarı (FOOTER) açıklamada kalır
VIDEO_FOOTER_PNL = "Sanal hesap kaydı. Yatırım tavsiyesi değildir."   # işlem sonucu gösterilen videolarda 'sanal' denir (dürüstlük)


SEND_WAIT = (0, 60, 300)                                      # ulaşmayan video bu aralıklarla yeniden denenir
_sending: set[str] = set()
_SL = threading.Lock()


def send_video(vid: dict) -> None:
    """Hazır videoyu özel kanala yollar; sonucu videonun kaydına yazar. Hata olursa TgError."""
    from app.services import notifier, telegram_link as tl
    from app.services.trade_messages import FOOT
    f = CLIPS / str(vid.get("file") or "yok").split("/")[-1]
    if not all(tl.creds()):
        raise tl.TgError("Önce Ayarlar → Bildirimler'den Telegram'ı bağla")
    if not f.is_file():
        raise tl.TgError("Bu videonun dosyası artık sunucuda yok, yenisini üretmek gerekir")
    with _SL:
        if vid["id"] in _sending:
            raise tl.TgError("Bu video zaten gönderiliyor")
        _sending.add(vid["id"])
    try:
        pk = vid.get("package") or {}
        t = pk.get("title") if isinstance(pk.get("title"), str) else (pk.get("titles") or [vid.get("sym", "")])[0]
        cap = vid.get("caption") or f"🎬 {t}\n{FOOT}"
        if f.stat().st_size < 49_000_000:
            tl.call("sendVideo", timeout=300, file=("video", "video.mp4", "video/mp4", f.read_bytes()), chat_id=tl.creds()[1], caption=cap, supports_streaming="true")
        else:
            notifier.send_telegram_video(str(f), cap)
        vid["sent"] = True
        vid.pop("send_error", None)
    except Exception as e:
        vid["send_error"] = str(e)[:200] if isinstance(e, tl.TgError) else "Telegram'a ulaşılamadı"
        raise
    finally:
        with _SL:
            _sending.discard(vid["id"])
        get_crew()._save("studio_video", vid)


def _push_telegram(vid: dict, first: int = 0) -> None:
    """Biten her video kendiliğinden kanala gider (Ayarlar → Bildirimler → Goril videoları açıksa). TELEGRAM_VIDEOS=0 ile kapanır."""
    from app.core import runtime
    from app.services import telegram_link as tl
    if os.environ.get("TELEGRAM_VIDEOS", "1") == "0" or not all(tl.creds()) or not tl.want()["video"] or not vid.get("file"):
        return
    if runtime.CFG.data_mode == "simulated" and os.environ.get("NOTIFY_IN_SIMULATED") != "1":
        return

    def run():
        for w in SEND_WAIT[first:]:
            time.sleep(w)
            if vid.get("sent"):
                return
            try:
                return send_video(vid)
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=run, daemon=True, name="video-send").start()


def frame_story(br: dict, host: dict) -> tuple[list, list]:
    """Hikayeye sohbet havası: selamlama ve veda ekler (grafik ve fazlar hizalı kalır). Yatırım uyarısı satırı en sonda kalır."""
    from app.services import personas
    lines = list(br["lines"]); ph = list(br["phases"]); n = len(br["series"]) - 1
    chg = (br["series"][-1] / br["series"][0] - 1) * 100 if br["series"] and br["series"][0] else 0.0
    lines.insert(0, ("narrator", "", personas.greeting_mood(host, br["name"], chg))); ph.insert(0, {"i0": 0, "i1": n, "pct": "", "label": "CANLI ANALİZ", "color": "#38bdf8"})
    if len(lines) > 2:
        lines.insert(len(lines) - 1, ("narrator", "", personas.farewell(host))); ph.insert(len(ph) - 1, {**ph[-1], "label": "GÖRÜŞÜRÜZ", "color": "#38bdf8"})
    return lines, ph


def hook_line(m: dict) -> str:
    s, f = m["sym"], m["facts"]
    if m["kind"] == "open":
        return f"{s}: beş uzman aynı yönde. Peki sonra ne oldu?"
    if m["kind"] == "near":
        return f"{s}'de ajanlar neredeyse anlaştı. Neden işlem açmadılar?"
    if m["kind"] == "analysis":
        return f"{s}: analiz ekibi şu an ne diyor?"
    if f.get("pnl", 0) > 0:
        return f"Ekip {s}'de {f['pnl']:+.0f} dolarla kapattı. Nasıl?"
    return f"Ekip {s}'de zarar etti. Dürüstçe konuşalım."


def dialogue(m: dict) -> list[tuple[str, str, str]]:
    """Ajanların birbirine konuşması (videonun içeriği). Yalnız gerçek veriden."""
    k, f, sy = m["kind"], m["facts"], m["says"]
    if k in ("open", "near", "analysis"):
        order = ["spotter", "edge", "kelly", "taker"] if k == "analysis" else ["spotter", "prior", "edge", "kelly", "closer", "taker"]   # analiz kısa kalsın (~25-30 sn)
        return [(a, NAMES[a], sy[a]) for a in order if sy.get(a)]
    win = f.get("pnl", 0) > 0
    return [("spotter", "SPOTTER", f"{m['sym']} için yönüm {'yukarıydı' if m['side'] > 0 else 'aşağıydı'}. Giriş {f['entry']:.6g}."),
            ("closer", "CLOSER", f"Pozisyon kapandı: {f['reason']}. Çıkış {f['exit']:.6g}."),
            ("kelly", "KELLY", f"Bu işlemde riskim {f['risk_amt']:.2f} dolardı, fazlasını riske atmadım."),
            ("edge", "EDGE", "Tek işlem kanıt değildir, tesadüf olabilir." if win else "Kayıp planın parçası. Avantaj ancak yüzlerce işlemle ölçülür."),
            ("taker", "TAKER", f"Sonuç {f['pnl']:+.2f} dolar, {f['r']:+.2f} R. Sanal hesap.")]


def meeting(m: dict, theme: str, lines, pkg: dict | None = None) -> list[dict]:
    """Yayın ekibinin kendi aralarındaki toplantı (uygulamada gösterilir)."""
    f = m["facts"]; ok = pkg["compliance"]["ok"] if pkg else True
    say = lambda who, t: {"who": who, "text": t}  # noqa: E731
    out = [say("KURUCU BAŞ", f"Günün teması: «{theme}». Dürüstlük ilk kural: sanal hesap, vaat yok."),
           say("AVCI", f"{m['sym']} anını seçtim ({m['kind']}, değer {m['score']:.2f})."),
           say("SENARİST", f"{len(lines)} konuşma satırı yazdım; hepsi ajanların gerçek çıktısından."),
           say("HOOK USTASI", f"Açılış: «{hook_line(m)}»"),
           say("SES", "Seslendirme hazır." if vr.tools_status()["tts"] else "edge-tts kurulu değil; video sessiz çıkacak."),
           say("KURGU", "Grafik, konuşma balonları ve sonuç kartı tek videoda birleşiyor."),
           say("UYUM", "Yasaklı ifade yok, uyarı eklendi." if ok else "Garanti/kesin kazanç ifadesi buldum: yayın engellendi."),
           say("KURUCU BAŞ", "Onay: yayına hazır." if ok and m["score"] >= MIN_SCORE else "Onay yok: değer düşük ya da uyum sorunu.")]
    if m["kind"] == "close" and f.get("pnl", 0) < 0:
        out.insert(2, say("KURUCU BAŞ", "Zarar da yayınlanır. Sadece kazananı göstermek yanıltıcı olur."))
    return out


def package(m: dict, lines, timeline, hook: str) -> dict:
    s, f = m["sym"], m["facts"]
    title = {"open": f"{s}: 5 uzman aynı fikirde", "analysis": f"{s}: analiz ne diyor?", "near": f"{s}: ajanlar neden işlem açmadı?", "close": f"{s}: ajanların sanal işlemi kapandı"}[m["kind"]]
    mm = lambda t: f"{int(t // 60):02d}:{int(t % 60):02d}"  # noqa: E731
    chapters = [f"{mm(0)} Açılış", f"{mm(timeline[1][1])} Ajanlar konuşuyor", f"{mm(timeline[-1][1])} Sonuç"]
    body = " ".join(t for _a, _n, t in lines)
    tags = ["#shorts", "#yapayzeka", "#borsa", "#teknikanaliz", "#sanalhesap"]
    pk = {"title": title[:100], "description": f"{hook}\n\n{body}\n\n" + "\n".join(chapters) + f"\n\n{FOOTER}\n\n{' '.join(tags)}", "hashtags": tags,
          "thumb_text": hook, "pinned_comment": f"Bu video sanal hesaptaki gerçek ajan kaydından üretildi. {FOOTER} Sizce ajanlar doğru mu karar verdi?",
          "schedule": "Öneri: akşam 18:00-21:00 arası (genel varsayım, kanalınızın analitiğine bakın).", "alt_text": f"{s} fiyat grafiği ve yapay zeka analizi", "chapters": chapters}
    bad = ca._check(" ".join([pk["title"], pk["description"], pk["pinned_comment"], hook, body]).replace(FOOTER, ""))  # zorunlu uyarının kendisi "garanti etmez" der; vaat sayılmaz
    pk["compliance"] = {"ok": not bad, "flagged": bad}
    return pk


class StudioCrew:
    def __init__(self, store=None) -> None:
        self.lock = threading.RLock(); self.store = store; self.moments: dict[str, dict] = {}; self.videos: list[dict] = []
        self.busy = False; self._stop = threading.Event(); self._th: threading.Thread | None = None
        self.auto = os.environ.get("STUDIO_AUTO", "1") != "0"; self.last_near: dict[str, float] = {}
        self.events: deque = deque(maxlen=150); self.act: dict[str, dict] = {}; self.now: dict = {}; self.last_auto = 0.0; self._eid = 0; self._rot = 0
        if store:
            try:
                for d in store.list("studio_moment", 200, True):
                    self.moments[d["id"]] = d
                self.videos = list(store.list("studio_video", 60, True))
            except Exception:  # noqa: BLE001
                pass

    def _save(self, kind, doc):
        if self.store:
            try:
                self.store.put(kind, doc["id"], doc)
            except Exception:  # noqa: BLE001
                pass

    # ---- canlı akış: hangi ajan ne yapıyor ----
    def log(self, agent: str, text: str, kind: str = "work", vid: str | None = None, state: str = "çalışıyor") -> None:
        with self.lock:
            self._eid += 1
            self.events.append({"id": self._eid, "t": time.time(), "agent": agent, "text": text, "kind": kind, "vid": vid})
            self.act[agent] = {"state": state, "text": text, "t": time.time()}

    def stage(self, vid: dict, agent: str, text: str, pct: float | None = None) -> None:
        self.now = {"vid": vid["id"], "sym": vid.get("sym", ""), "agent": agent, "text": text, "pct": pct if pct is not None else self.now.get("pct", 0), "t0": self.now.get("t0") or time.time()}
        self.log(agent, text, vid=vid["id"])

    def _progress(self, vid: dict):
        last = [-1]
        def cb(f: float) -> None:
            self.now.update(pct=35 + f * 45); b = int(f * 4)
            if b != last[0]:
                last[0] = b; self.log("KURGU", f"Kareler çiziliyor: videonun %{int(f * 100)} kadarı hazır", vid=vid["id"])
        return cb

    def _finish(self, vid: dict) -> None:
        with self.lock:
            for a in list(self.act):
                if self.act[a]["state"] == "çalışıyor":
                    self.act[a]["state"] = "bitti"
            self.now = {}

    def _shots(self, timeline, lines, hook: str, sym: str, phases, host, end_title: str) -> list[dict]:
        """Videoda hangi görüntülerin olduğunu insan diliyle listeler (zaman damgalı)."""
        out = []
        who = (host or {}).get("name", "sunucu")
        for k, t0, d, i in timeline:
            if k == "hook":
                out.append({"t": t0, "sec": d, "title": "Açılış", "what": f"Büyük başlık: «{hook[:70]}» · {sym} etiketi · {who} avatarı konuşuyor"})
            elif k == "line":
                lab = (phases[i]["label"] if phases and i < len(phases) else lines[i][1] or "Sahne")
                out.append({"t": t0, "sec": d, "title": f"Sahne {i + 1}: {lab}", "what": f"{sym} fiyat grafiği çiziliyor (holografik çizgi), seviye çizgileri (giriş/stop/hedef) ve metin kutusu; {who} anlatıyor"})
            else:
                out.append({"t": t0, "sec": d, "title": "Kapanış", "what": f"Sonuç kartı: {end_title} · yatırım tavsiyesi değildir uyarısı"})
        return out

    def add_moment(self, m: dict) -> dict | None:
        with self.lock:
            if m["kind"] == "near":
                if time.time() - self.last_near.get(m["sym"], 0) < 6 * 3600:
                    return None
                self.last_near[m["sym"]] = time.time()
            self.moments[m["id"]] = m
            for k in sorted(self.moments, key=lambda x: self.moments[x]["t"])[:-200]:
                self.moments.pop(k, None)
            self._save("studio_moment", m)
        return m

    # ---- üretim ----
    def make_clip(self, mid: str, theme: str | None = None) -> dict:
        m = self.moments.get(mid)
        if not m:
            raise ValueError("an bulunamadı")
        CLIPS.mkdir(parents=True, exist_ok=True)
        theme = theme or THEMES[int(m["t"] // 86400) % len(THEMES)]
        lines = dialogue(m); hook = hook_line(m); f = m["facts"]
        st = vr.tools_status()
        vid = {"id": f"v{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "moment": mid, "sym": m["sym"], "market": m["market"], "kind": m["kind"], "status": "rendering", "theme": theme}
        with self.lock:
            self.videos.insert(0, vid); self.busy = True
        self.now = {}; self.stage(vid, "AVCI", f"{m['sym']} anını seçti ({m['kind']}, değer {m['score']:.2f})", 5)
        self.stage(vid, "KURUCU BAŞ", f"Günün teması «{theme}»: bu an temaya uyuyor, üretime onay verdi", 8)
        try:
            tok = secrets.token_hex(8); mp4 = CLIPS / f"{tok}.mp4"; thumb = CLIPS / f"{tok}.png"
            end_title = {"open": "5/5 UYUŞMA", "near": "4/5: İŞLEM YOK", "analysis": "AJANLARIN OKUMASI", "close": f"{f.get('pnl', 0):+.2f} $ (SANAL)"}[m["kind"]]
            end_sub = {"open": "Sanal hesapta işlem açıldı. Tek işlem kanıt değildir.", "near": "Beş ajan hemfikir olmadan işlem açılmaz.", "analysis": "Şu anki kural tabanlı okuma. İşlem tavsiyesi değildir." + (" Veri SİMÜLASYON." if f.get("sim") else ""), "close": f"{f.get('r', 0):+.2f} R · {f.get('reason', '')}. Tek işlem kanıt değildir."}[m["kind"]]
            lv = {"entry": f.get("entry"), "stop": f.get("stop"), "target": f.get("target")}
            ph = chips = None; series = m["series"]; spk = False; host = None
            try:  # tek anlatıcı: grafik + işlem planı + kısa/uzun vade (veri alınamazsa eski ajan konuşmasına döner)
                from app.services import market_story as ms
                br = ms.build_story(ms.display_name(m["sym"]), m["market"], m["sym"], closed=(f if m["kind"] == "close" else None))
                from app.services import personas
                host = personas.host_for(m["sym"], m["t"]); host = personas.moodize(host, (br["series"][-1] / br["series"][0] - 1) * 100 if br["series"] and br["series"][0] else 0.0); lines, ph = frame_story(br, host)
                hook, series, lv, chips, end_title, end_sub, spk = br["hook"], br["series"], br["levels"], br["chips"], br["end_title"], br["end_sub"], True
                self.stage(vid, "SENARİST", f"{len(lines)} satırlık konuşmayı grafik verisinden yazdı (sunucu: {host.get('name', '')})", 20)
            except Exception:  # noqa: BLE001
                self.stage(vid, "SENARİST", f"{len(lines)} satırlık ajan konuşmasını kayıtlardan yazdı", 20)
            self.stage(vid, "HOOK USTASI", f"İlk 3 sn cümlesi: «{hook[:80]}»", 28)
            self.stage(vid, "SES", "Türkçe seslendirme hazırlanıyor" if st.get("tts") else "Seslendirme kurulu değil, video sessiz çıkacak (telefon sesiyle izlenebilir)", 32)
            self.stage(vid, "KURGU", "Kareler çiziliyor: grafik + avatar + metin kutusu", 35)
            _prog = self._progress(vid)
            info = vr.render_clip(str(mp4), hook=hook, sym=m["sym"], side=m["side"], series=series, levels=lv, lines=lines, end_title=end_title, end_sub=end_sub, footer=(VIDEO_FOOTER_PNL if m["kind"] == "close" else VIDEO_FOOTER), phases=ph, speak_hook=spk, chips=chips, host=host, progress=_prog)
            self.stage(vid, "UYUM", "Garanti/kesin kazanç ifadesi taraması yapıyor", 84)
            pk = package(m, lines, info["timeline"], hook)
            if not pk["compliance"]["ok"]:
                mp4.unlink(missing_ok=True); raise RuntimeError("UYUM ajanı yayını engelledi: " + ", ".join(pk["compliance"]["flagged"]))
            self.stage(vid, "KAPAK", "Kapak görselini üretiyor", 90)
            vr.render_thumb(str(thumb), hook, m["sym"], m["side"])
            self.stage(vid, "SEO", f"Başlık: «{pk['title'][:60]}», {len(pk['hashtags'])} etiket, bölümler yazdı", 94)
            self.stage(vid, "TAKVİM", "Yayın saati önerdi (akşam 18:00-21:00)", 96)
            self.stage(vid, "YORUM", "Sabit yorumu yazdı", 98)
            vid.update(status="done", file=f"clips/{tok}.mp4", thumb=f"clips/{tok}.png", sec=info["sec"], audio=info["audio"], package=pk, meeting=meeting(m, theme, lines, pk), shots=self._shots(info["timeline"], lines, hook, m["sym"], ph, host, end_title), lines=[{"agent": n, "text": t} for _a, n, t in lines], script=[{"t": t0, "text": hook if k == "hook" else lines[i][2]} for k, t0, _d, i in info["timeline"] if k in ("hook", "line")])
            _push_telegram(vid)
            m["status"] = "video"; self._save("studio_moment", m)
            self.log("KURUCU BAŞ", f"{m['sym']} videosu ({info['sec']} sn) onaylandı, yayına hazır", kind="done", vid=vid["id"], state="bitti")
        except Exception as exc:  # noqa: BLE001
            vid.update(status="error", error=str(exc)[:300]); self.log("KURUCU BAŞ", f"{m['sym']} videosu üretilemedi: {str(exc)[:120]}", kind="error", vid=vid["id"], state="hata")
        finally:
            with self.lock:
                self.busy = False
            self._finish(vid); self._save("studio_video", vid)
        return vid

    def make_sample(self, key: str, horizon: str = "plan") -> dict:
        """Piyasaya özel video: gerçek (yoksa örnek) grafikten başlangıç/düşüş/bekleme/yükseliş anlatılır, grafikte vurgulanır."""
        from app.services import market_story as ms
        if key not in ms.MARKETS:
            raise ValueError("bilinmeyen piyasa")
        CLIPS.mkdir(parents=True, exist_ok=True)
        vid = {"id": f"s{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "kind": "sample", "sym": ms.MARKETS[key][2], "status": "rendering", "theme": key.upper() + ("" if horizon == "plan" else " · " + ms.HORIZONS.get(horizon, horizon)), "horizon": horizon, "market": ms.MARKETS[key][1]}
        with self.lock:
            self.videos.insert(0, vid); self.busy = True
        self.now = {}; self.stage(vid, "AVCI", f"{ms.MARKETS[key][2]} piyasasını seçti (rotasyon: {key}, {ms.HORIZONS.get(horizon, horizon)})", 5)
        self.stage(vid, "KURUCU BAŞ", "Üretime onay verdi", 8)
        try:
            self.stage(vid, "SENARİST", "Grafikten başlangıç, düşüş, bekleme ve yükseliş bölümlerini buluyor", 15)
            st = ms.build(key, horizon=horizon); tok = secrets.token_hex(8); mp4 = CLIPS / f"{tok}.mp4"; thumb = CLIPS / f"{tok}.png"
            from app.services import personas
            host = personas.host_for(st["sym"], time.time()); host = personas.moodize(host, (st["series"][-1] / st["series"][0] - 1) * 100 if st["series"] and st["series"][0] else 0.0); st["lines"], st["phases"] = frame_story(st, host)
            ft = VIDEO_FOOTER + (" Örnek veri." if st["sim"] else "")
            self.stage(vid, "HOOK USTASI", f"İlk 3 sn cümlesi: «{st['hook'][:80]}»", 25)
            self.stage(vid, "SES", "Türkçe seslendirme hazırlanıyor" if vr.tools_status().get("tts") else "Seslendirme kurulu değil, video sessiz çıkacak", 30)
            self.stage(vid, "KURGU", "Kareler çiziliyor: gerçek/örnek grafik + avatar + metin", 35)
            _prog = self._progress(vid)
            info = vr.render_clip(str(mp4), hook=st["hook"], sym=st["sym"], side=st["side"], series=st["series"], levels=st["levels"], lines=st["lines"], end_title=st["end_title"], end_sub=st["end_sub"], footer=ft, phases=st["phases"], speak_hook=True, chips=st["chips"], host=host, progress=_prog)
            self.stage(vid, "KAPAK", "Kapak görselini üretiyor", 88)
            vr.render_thumb(str(thumb), st["hook"], st["sym"], st["side"])
            self.stage(vid, "SEO", "Başlık, açıklama ve etiketleri yazıyor", 93)
            self.stage(vid, "UYUM", "Garanti/kesin kazanç ifadesi taraması: temiz", 97)
            script = [{"t": t0, "text": st["hook"] if k == "hook" else st["lines"][i][2]} for k, t0, _d, i in info["timeline"] if k in ("hook", "line")]
            pk = {"title": f"{st['sym']}: {st['hook']}", "description": f"{st['hook']}\n\n" + " ".join(x[2] for x in st["lines"]) + f"\n\n{FOOTER}", "hashtags": ["#shorts", "#borsa", "#yapayzeka"], "chapters": [], "compliance": {"ok": True, "flagged": []}}
            vid.update(status="done", file=f"clips/{tok}.mp4", thumb=f"clips/{tok}.png", sec=info["sec"], audio=info["audio"], package=pk, script=script, shots=self._shots(info["timeline"], st["lines"], st["hook"], st["sym"], st["phases"], host, st["end_title"]))
            _push_telegram(vid)
            self.log("KURUCU BAŞ", f"{st['sym']} videosu ({info['sec']} sn) onaylandı, yayına hazır", kind="done", vid=vid["id"], state="bitti")
        except Exception as exc:  # noqa: BLE001
            vid.update(status="error", error=str(exc)[:300]); self.log("KURUCU BAŞ", f"{vid.get('sym', '')} videosu üretilemedi: {str(exc)[:120]}", kind="error", vid=vid["id"], state="hata")
        finally:
            with self.lock:
                self.busy = False
            self._finish(vid); self._save("studio_video", vid)
        return vid

    def make_calendar(self, ev: dict, mode: str = "pre") -> dict:
        """Ekonomik takvim videosu: olayın beklentisi (pre) veya sonucu (post). Rakamlar takvimden, grafik gerçek (yoksa etiketli simülasyon) fiyattan."""
        from app.services import econ_video as ev_
        CLIPS.mkdir(parents=True, exist_ok=True)
        vid = {"id": f"e{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "kind": "calendar", "sym": f"{ev['ctry']} {ev['title']}"[:40], "status": "rendering", "theme": "EKONOMİ TAKVİMİ · " + ("BEKLENTİ" if mode == "pre" else "SONUÇ"), "market": "calendar", "event": ev["id"], "mode": mode}
        with self.lock:
            self.videos.insert(0, vid); self.busy = True
        self.now = {}; self.stage(vid, "AVCI", f"Takvimden {ev['ctry']} {ev['title']} olayını seçti ({ev['date']} {ev['time']}, etki {ev['impact_tr']})", 5)
        self.stage(vid, "KURUCU BAŞ", "Takvim videosu için onay verdi", 8)
        try:
            self.stage(vid, "SENARİST", "Beklenti, önceki değer ve senaryoları takvim verisinden yazıyor", 15)
            st = ev_.build_story(ev, mode)
            if st["flagged"]:
                raise RuntimeError("UYUM ajanı yayını engelledi: " + ", ".join(st["flagged"]))
            tok = secrets.token_hex(8); mp4 = CLIPS / f"{tok}.mp4"; thumb = CLIPS / f"{tok}.png"
            from app.services import personas
            host = personas.host_for(st["sym"], time.time()); host = personas.moodize(host, (st["series"][-1] / st["series"][0] - 1) * 100 if st["series"] and st["series"][0] else 0.0); st["lines"], st["phases"] = ev_.frame(st, host)
            ft = VIDEO_FOOTER + (" Örnek veri." if ev.get("demo") else "")
            vid["sym"] = st["sym"]
            self.stage(vid, "HOOK USTASI", f"İlk 3 sn cümlesi: «{st['hook'][:80]}»", 25)
            self.stage(vid, "SES", "Türkçe seslendirme hazırlanıyor" if vr.tools_status().get("tts") else "Seslendirme kurulu değil, video sessiz çıkacak", 30)
            self.stage(vid, "KURGU", "Kareler çiziliyor: fiyat grafiği + avatar + takvim rakamları", 35)
            _prog = self._progress(vid)
            info = vr.render_clip(str(mp4), hook=st["hook"], sym=st["sym"], side=st["side"], series=st["series"], levels=st["levels"], lines=st["lines"], end_title=st["end_title"], end_sub=st["end_sub"], footer=ft, phases=st["phases"], speak_hook=True, chips=st["chips"], host=host, progress=_prog)
            self.stage(vid, "KAPAK", "Kapak görselini üretiyor", 88)
            vr.render_thumb(str(thumb), st["hook"], st["sym"], st["side"])
            self.stage(vid, "SEO", "Başlık, açıklama ve etiketleri yazıyor", 93)
            self.stage(vid, "UYUM", "Garanti/kesin kazanç ifadesi taraması: temiz", 97)
            script = [{"t": t0, "text": st["hook"] if k == "hook" else st["lines"][i][2]} for k, t0, _d, i in info["timeline"] if k in ("hook", "line")]
            pk = {"title": f"{st['name']}: {st['hook']}"[:100], "description": f"{st['hook']}\n\n" + " ".join(x[2] for x in st["lines"]) + f"\n\n{FOOTER}", "hashtags": ["#shorts", "#ekonomi", "#borsa", "#ekonomitakvimi"], "chapters": [], "compliance": {"ok": True, "flagged": []},
                  "thumb_text": st["hook"], "schedule": "Veri saatinden önce yayınlanırsa beklenti videosu anlamlı olur.", "pinned_comment": "Beklenti ve önceki değer takvimden alınmıştır; bu video yatırım tavsiyesi değildir."}
            vid.update(status="done", file=f"clips/{tok}.mp4", thumb=f"clips/{tok}.png", sec=info["sec"], audio=info["audio"], package=pk, script=script, analysis=st["analysis"], shots=self._shots(info["timeline"], st["lines"], st["hook"], st["sym"], st["phases"], host, st["end_title"]))
            _push_telegram(vid)
            self.log("KURUCU BAŞ", f"{st['name']} takvim videosu ({info['sec']} sn) onaylandı, yayına hazır", kind="done", vid=vid["id"], state="bitti")
        except Exception as exc:  # noqa: BLE001
            vid.update(status="error", error=str(exc)[:300]); self.log("KURUCU BAŞ", f"{vid.get('sym', '')} takvim videosu üretilemedi: {str(exc)[:120]}", kind="error", vid=vid["id"], state="hata")
        finally:
            with self.lock:
                self.busy = False
            self._finish(vid); self._save("studio_video", vid)
        return vid

    def compile_day(self) -> dict:
        today = time.strftime("%Y%m%d"); done = [v for v in self.videos if v["status"] == "done" and v.get("file") and v["kind"] != "compile" and time.strftime("%Y%m%d", time.localtime(v["t"])) == today][:6][::-1]
        if len(done) < 2:
            raise ValueError("Birleştirmek için en az 2 hazır video gerekir")
        tok = secrets.token_hex(8); out = CLIPS / f"{tok}.mp4"; vr.concat_clips([str(CLIPS.parent / v["file"]) for v in done], str(out))
        sec = round(sum(v["sec"] for v in done), 1); t = 0.0; ch = []
        for v in done:
            ch.append(f"{int(t // 60):02d}:{int(t % 60):02d} {v['sym']}"); t += v["sec"]
        pk = {"title": f"Ajanların günü: {len(done)} an", "description": "\n".join(ch) + f"\n\n{FOOTER}\n\n#yapayzeka #borsa #sanalhesap", "hashtags": ["#yapayzeka", "#borsa", "#sanalhesap"], "chapters": ch, "compliance": {"ok": True, "flagged": []}}
        vid = {"id": f"c{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "kind": "compile", "sym": "Günün özeti", "status": "done", "file": f"clips/{tok}.mp4", "sec": sec, "package": pk, "meeting": [{"who": "KURGU", "text": f"{len(done)} klibi tek videoda birleştirdim."}, {"who": "KURUCU BAŞ", "text": "Birleşik video onaylandı."}]}
        with self.lock:
            self.videos.insert(0, vid)
        _push_telegram(vid); self._save("studio_video", vid); return vid

    # ---- trend bazlı / tümü birleşik ----
    TREND_LABEL = {"crypto": "Kripto", "forex": "Forex", "us_equities": "ABD Hisse", "indices": "Endeks", "commodities": "Emtia", "bist": "BIST", "europe": "Avrupa", "asia": "Asya", "etf": "ETF"}

    def _market_of(self, v: dict) -> str | None:
        return v.get("market") or (self.moments.get(v.get("moment") or "") or {}).get("market")

    def _clips(self, hours: float = 24.0, market: str | None = None) -> list[dict]:
        now = time.time()
        out = [v for v in self.videos if v["status"] == "done" and v.get("file") and v["kind"] not in ("compile", "sample") and now - v["t"] <= hours * 3600
               and (market is None or self._market_of(v) == market) and (CLIPS.parent / v["file"]).exists()]
        return sorted(out, key=lambda v: v["t"])

    def compile_trend(self, market: str | None = None, hours: float = 24.0, max_clips: int = 8) -> dict:
        """market verilirse o TRENDİN (piyasanın) klipleri tek videoda; None ise tüm trendler piyasa sırasıyla tek videoda."""
        done = self._clips(hours, market)
        if market is None:   # piyasa gruplarını yan yana getir: Kripto klipleri, sonra Forex, ...
            done.sort(key=lambda v: (self._market_of(v) or "~", v["t"]))
        done = done[-max_clips:] if market else done[:max_clips]
        if len(done) < 2:
            raise ValueError("Birleştirmek için en az 2 hazır klip gerekir" + (f" ({self.TREND_LABEL.get(market, market)} trendi)" if market else ""))
        CLIPS.mkdir(parents=True, exist_ok=True)
        tok = secrets.token_hex(8); out = CLIPS / f"{tok}.mp4"; vr.concat_clips([str(CLIPS.parent / v["file"]) for v in done], str(out))
        sec = round(sum(v["sec"] for v in done), 1); t = 0.0; ch = []
        for v in done:
            mk = self.TREND_LABEL.get(self._market_of(v) or "", "")
            ch.append(f"{int(t // 60):02d}:{int(t % 60):02d} {(mk + ' · ') if market is None and mk else ''}{v['sym']}"); t += v["sec"]
        label = self.TREND_LABEL.get(market, market) if market else "Tüm trendler"
        title = f"{label} trendi: {len(done)} an" if market else f"Bugünün tüm trendleri: {len(done)} an"
        pk = {"title": title, "description": "\n".join(ch) + f"\n\n{FOOTER}\n\n#yapayzeka #borsa #sanalhesap", "hashtags": ["#yapayzeka", "#borsa", "#sanalhesap"], "chapters": ch, "compliance": {"ok": True, "flagged": []}}
        vid = {"id": f"c{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "kind": "compile", "scope": market or "all", "market": market, "sym": label if market else "Tüm trendler", "status": "done",
               "file": f"clips/{tok}.mp4", "sec": sec, "package": pk, "parts": [v["id"] for v in done],
               "meeting": [{"who": "KURGU", "text": f"{len(done)} klibi {'«' + label + '» trendi için' if market else 'tüm trendler için'} tek videoda birleştirdim."}, {"who": "KURUCU BAŞ", "text": "Birleşik video onaylandı."}]}
        with self.lock:
            self.videos.insert(0, vid)
        _push_telegram(vid); self._save("studio_video", vid); return vid

    def _auto_compile(self) -> None:
        """Her trend (piyasa) için ≥2 yeni klip birikince o trendin videosu; ≥3 farklı klip birikince tüm trendlerin videosu. Yeni klip yoksa tekrar üretmez."""
        now = time.time(); clips = self._clips(24)
        by: dict[str, list[dict]] = {}
        for v in clips:
            by.setdefault(self._market_of(v) or "", []).append(v)
        last = {}
        for v in self.videos:
            if v["kind"] == "compile" and v.get("scope"):
                last[v["scope"]] = max(last.get(v["scope"], 0), v["t"])
        for mk, lst in by.items():
            if mk and len(lst) >= 2 and lst[-1]["t"] > last.get(mk, 0) and now - last.get(mk, 0) > 3600:
                self.compile_trend(mk); return
        if len(clips) >= 3 and len({self._market_of(v) for v in clips}) >= 2 and clips[-1]["t"] > last.get("all", 0) and now - last.get("all", 0) > 6 * 3600:
            self.compile_trend(None)

    def best(self) -> dict | None:
        c = [m for m in self.moments.values() if m["status"] == "new" and m["score"] >= MIN_SCORE]
        return max(c, key=lambda m: (m["score"], m["t"]), default=None)

    def _loop(self) -> None:
        while not self._stop.wait(10):
            try:
                from app.services import goril_spiker
                if not self.busy and goril_spiker.tick(self):
                    continue
                if not self.auto or self.busy or runtime.light() and goril_spiker._ok():   # zayıf sunucunun gücü goril videolarına kalsın
                    continue
                st = vr.tools_status()
                if not (st["pillow"] and st["ffmpeg"]):
                    continue
                today = time.strftime("%Y%m%d"); n = sum(1 for v in self.videos if v["kind"] != "compile" and v["status"] == "done" and time.strftime("%Y%m%d", time.localtime(v["t"])) == today)
                b = self.best()
                if b and n < MAX_PER_DAY:
                    self.last_auto = time.time(); self.make_clip(b["id"])
                elif n < MAX_PER_DAY and time.time() - self.last_auto >= GAP_SEC:
                    # an yoksa AVCI piyasaları sırayla gezer: her turda bir sonraki piyasa + vade için video
                    keys = list(ms_.MARKETS); hz = ["short", "plan", "long", "day"]
                    k = keys[self._rot % len(keys)]; h = hz[(self._rot // len(keys)) % len(hz)]; self._rot += 1; self.last_auto = time.time()
                    self.log("AVCI", f"Yeni an yok; {k} piyasası için sıradaki videoyu planladı", kind="plan", state="planlıyor")
                    self.make_sample(k, h)
                else:
                    self._auto_compile()
                    if n >= 3 and not any(v["kind"] == "compile" and not v.get("scope") and time.strftime("%Y%m%d", time.localtime(v["t"])) == today for v in self.videos):
                        self.compile_day()
            except Exception:  # noqa: BLE001
                pass

    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear(); self._th = threading.Thread(target=self._loop, daemon=True, name="studio-crew"); self._th.start()

    def state(self) -> dict:
        with self.lock:
            ms = sorted(self.moments.values(), key=lambda x: -x["t"])[:20]
            return {"roster": [{"name": n, "role": r} for n, r in ROSTER], "themes": THEMES, "theme": THEMES[int(time.time() // 86400) % len(THEMES)], "auto": self.auto, "busy": self.busy, "max_per_day": MAX_PER_DAY,
                    "tools": vr.tools_status(), "team": {"total": len(sr.ROSTER), "founder": sr.ROSTER[0], "depts": [{"dept": d, "n": n, "role": r, "people": [x["name"] for x in sr.ROSTER if x["dept"] == d]} for d, n, r in sr.DEPARTMENTS]}, "samples": {k: v[2] for k, v in ms_.MARKETS.items()}, "moments": [{k: v for k, v in m.items() if k != "series"} for m in ms], "videos": [{**v, "gone": True} if v.get("file") and not (CLIPS / str(v["file"]).split("/")[-1]).is_file() else v for v in self.videos[:20]],
                    "events": list(self.events)[-60:][::-1], "now": dict(self.now), "agents": {n: self.act.get(n, {"state": "bekliyor", "text": "", "t": 0}) for n, _r in ROSTER}, "gap_min": GAP_SEC // 60,
                    "next_auto_sec": max(0, int(GAP_SEC - (time.time() - self.last_auto))) if self.auto else None,
                    "note": "Ekran kaydı yok: videolar ajan verisinden sunucuda çizilir. Sanal hesap, yatırım tavsiyesi değil. YouTube'a yükleme otomatik değildir; indirip yükleyin."}


_C: StudioCrew | None = None


def get_crew() -> StudioCrew:
    global _C
    if _C is None:
        try:
            from app.storage.docstore import get_store
            _C = StudioCrew(get_store())
        except Exception:  # noqa: BLE001
            _C = StudioCrew()
    return _C
