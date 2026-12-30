"""Herkese açık Telegram kanalı: ders, fiyat, sert hareket, haber ve ekonomik takvim. robot işlemleri ayrı dosyadan gider (acik_islem).

Bu dosyaya yalnız bilgi mesajları gelir (mirror),
yön söyleyen satırlar çıkarılır (clean) ve kalan metinde yine yön varsa gönderilmez (send)."""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from app.services import telegram_link as tl

LESSON_DAY, LESSON_HOUR = 6, 19             # pazar 19:00
PRICE_HOURS = {9: "Günaydın", 15: "Öğleden sonra", 21: "İyi akşamlar"}
RETRY, CAL_HOUR = 300, 9
DIRECTION = re.compile(r"(?<!kâr )\b(buy|sell|long|short|al|sat|alış|satış|sinyal\w*)\b", re.I)

LESSONS = (
    ("Risk nedir?", "Risk, bir işlem ters giderse kaybedeceğin paradır. İşe kazancı değil, kaybı hesaplayarak başla.",
     "Hesap 10.000 ₺ ve işlem başına risk %1 ise, ters giden bir işlemde kayıp 100 ₺ olur.", "Bir işlemde en çok ne kadar kaybetmeye razı olduğunu kâğıda yaz."),
    ("Zarar durdur (stop) ne işe yarar?", "Stop, fiyat ters gittiğinde işlemi kapatan emirdir. Zararı sınırlamaya yarar. Sert boşluklarda fiyat, yazdığın yerden daha kötü gerçekleşebilir.",
     "Giriş 100, stop 95 ise planlanan kayıp birim başına 5'tir.", "Stop yerini işlemden önce belirle, sonradan uzağa taşıma."),
    ("Kâr al seviyesi nasıl düşünülür?", "Kâr al, hedef fiyata gelince işlemi kapatan emirdir. Hedefi önceden yazmak, kararı heyecanla vermeni önler.",
     "Giriş 100, stop 95, hedef 110 ise 5 riske karşı 10 hedeflenir. Buna 1'e 2 oranı denir.", "Bir örnek için giriş, stop ve hedef yaz, oranı hesapla."),
    ("Lot nedir?", "Lot, işlemin büyüklüğüdür. Lot büyüdükçe aynı fiyat hareketi daha çok kazandırır ya da daha çok kaybettirir.",
     "Altında 1 lot genelde 100 ons sayılır. 0,10 lotta 1 dolarlık hareket yaklaşık 10 dolar eder.", "Önce riskini seç, lotu ona göre hesapla. Tersini yapma."),
    ("Kaldıraç neden tehlikeli?", "Kaldıraç, az parayla büyük işlem açtırır. Kazancı büyüttüğü kadar kaybı da büyütür.",
     "10 kat kaldıraçta fiyatın %5 ters gitmesi, yatırdığın teminatın yarısını götürür.", "Kaldıraçsız ve kaldıraçlı kaybı yan yana hesapla."),
    ("Trend nedir?", "Trend, fiyatın genel gidişidir. Tepeler ve dipler yükseliyorsa yukarı, alçalıyorsa aşağı trend denir.",
     "Günlük grafikte yukarı giden fiyat, 15 dakikalık grafikte düşüyor olabilir.", "Aynı grafiğe önce günlük, sonra saatlik bak. Farkı yaz."),
    ("Destek ve direnç", "Destek, fiyatın daha önce düşerken durduğu bölgedir. Direnç, yükselirken zorlandığı bölgedir. İkisi de kesin duvar değildir, kırılabilir.",
     "Fiyat üç kez 100 civarından döndüyse 100 bir destek bölgesidir.", "Bir grafikte fiyatın en az iki kez döndüğü yeri işaretle."),
    ("Faiz kararı piyasayı neden oynatır?", "Faiz, paranın maliyetidir. Beklenmeyen bir karar dövizi, altını ve borsayı dakikalar içinde sert oynatabilir.",
     "Herkesin beklediği bir karar çoğu zaman az oynatır. Asıl hareketi sürpriz yapar.", "Bu haftanın takviminde önemli bir veri var mı, bak."),
    ("Enflasyon verisi nasıl okunur?", "Enflasyon, fiyatların ne kadar arttığını gösterir. Açıklanan sayı tek başına yetmez, beklentiyle karşılaştırılır.",
     "Beklenti %3, gelen %3,4 ise veri beklenenden yüksektir.", "Son açıklanan enflasyonu ve beklentiyi yan yana yaz."),
    ("İşlem masrafları", "Her işlemin masrafı vardır: iki fiyat arasındaki fark (makas), komisyon ve gecelik taşıma. Çok sık işlem, masrafı büyütür.",
     "İşlem başına 5 ₺ masrafla günde 10 işlem, ayda 20 günde 1.000 ₺ eder.", "Bir ay boyunca ödenecek masrafı hesapla."),
    ("İşlem günlüğü tut", "Günlük, neyi neden yaptığını gösterir. Hatalar yazılınca görünür, yazılmayınca tekrar eder.",
     "Tarih, neden girdim, stop, hedef, sonuç ve ne öğrendim. Altı satır yeter.", "Sanal hesaptaki son üç işlemini bu altı satırla yaz."),
    ("Duyguyla işlem", "Kaybı hemen geri almaya çalışmak en sık yapılan hatalardandır. Kızgınken ya da heyecanlıyken plan bozulur.",
     "Kendine kural koy: iki zarardan sonra o gün ekran kapanır.", "Kendi mola kuralını tek cümleyle yaz."),
)


def _foot() -> list[str]:
    who = tl.contact()
    return ["", *([f"Eğitim için yaz: @{who}"] if who else []), tl.NOTE]


def lesson_text(i: int) -> str:
    title, what, ex, todo = LESSONS[i % len(LESSONS)]
    return "\n".join([f"📚 Haftanın dersi: {title}", "", what, "", f"Örnek: {ex}", "", f"Ödev: {todo}", *_foot()])


def price_text(rows: list[tuple], hour: int) -> str:
    from app.services.market_pulse import _px
    from app.services.trade_messages import pct
    out = [f"📊 {PRICE_HOURS.get(hour, 'Piyasalar')}, canlı fiyatlar", ""]
    for name, px, ch, _, cur in rows:
        icon = "⚪" if ch is None or abs(ch) < .005 else "🟢" if ch > 0 else "🔴"
        out.append(f"{icon} {name}: {_px(name, px, cur)}" + (f" ({pct(ch)})" if ch is not None else ""))
    return "\n".join([*out, "", "Yüzde, günlük değişimdir.", *_foot()])


_URL = re.compile(r"https?://\S+")              # bağlantının içindeki "-al-" yön sayılmaz
_SIG = re.compile(r"^(?:🟢 BUY|🔴 SELL|⚪ HOLD|Goril |Beklentiden \w+ gelirse:|Olası etki:)")


def clean(text: str) -> str | None:
    """Ana kanalın bilgi mesajından yön, Goril görüşü ve imza çıkar. Geriye yalnız başlık kalırsa None."""
    from app.services.trade_messages import SIGN
    t = re.sub(r", Goril: \w+", "", text).replace(" Olası etki:", "").replace(", yönler kesin değildir.", ".")
    t = "\n".join(x for x in t.split("\n") if x.strip() not in (SIGN, tl.NOTE) and not _SIG.match(x))
    got = [b.strip() for b in re.split(r"\n\s*\n", t) if b.strip()]
    out = [b for b in got if not DIRECTION.search(_URL.sub("", b))]      # yön söyleyen haber başlığı listeden düşer
    if not out or out[0] != got[0] or len(got) > 1 and len(out) == 1:
        return None
    return "\n\n".join(out)


def calendar_text(now: float) -> str | None:
    """Bugün kalan önemli veriler: saat, beklenti, önceki."""
    from app.services import econ_alert as E
    day = lambda t: datetime.fromtimestamp(t, ZoneInfo("Europe/Istanbul"))  # noqa: E731
    gs = [g for g in E.groups(E.rows(now)) if g["ts"] > now and day(g["ts"]).date() == day(now).date()]
    if not gs:
        return None
    out = ["📅 Bugünün önemli verileri"]
    for g in gs[:8]:
        out += ["", f"{E.FLAG[g['country']]} {day(g['ts']):%H:%M}, {g['ctry']}", *map(E._line, g["items"][:4])]
    return clean("\n".join([*out, "", "Saatler Türkiye saatidir."]))


def send(text: str, quiet: bool = False) -> None:
    chat = tl.public()
    if not chat:
        raise tl.TgError("Önce herkese açık kanalı bağla")
    who = tl.contact()
    if DIRECTION.search(_URL.sub("", text.replace(f"@{who}", "") if who else text)):
        raise tl.TgError("Yön söyleyen mesaj herkese açık kanala gönderilmez")
    tl.call("sendMessage", chat_id=chat, text=text[:4000], disable_web_page_preview="true", **({"disable_notification": "true"} if quiet else {}))
    ST.update(giden=ST["giden"] + 1, son=round(time.time()), hata=None)


def _next() -> int:
    return int(tl.marks().get("ders_no") or 0)


def send_lesson() -> dict:
    """Sıradaki dersi şimdi paylaşır."""
    if time.time() - (tl.marks().get("ders_ts") or 0) < 10:
        return {"ok": True, "again": True}
    i = _next()
    send(lesson_text(i))
    tl.mark(ders_no=i + 1, ders_ts=time.time())
    return {"ok": True, "title": LESSONS[i % len(LESSONS)][0]}


ST: dict = {"giden": 0, "son": None, "hata": None}        # sunucu açıldığından beri


ACIK = "@CRZGRLA"                                         # videolarda ve yazılarda paylaşılan adres
KIM: dict = {}


def kontrol() -> None:
    """Bağlı kanal, paylaşılan adresteki kanal mı? Sunucu açılınca bir kez; ad ve numara yazılmaz, yalnız evet / hayır."""
    if KIM or not tl.public():
        return
    KIM["bakildi"] = True
    from app.services import sade_kanal
    try:
        c = tl.call("getChat", chat_id=tl.public()) or {}
        KIM.update(bagli_adresli=bool(c.get("username")), bagli_crazzy="crazzy" in str(c.get("title")).lower())
        a = tl.call("getChat", chat_id=ACIK) or {}
        KIM.update(adres_var=True, adres_turu=a.get("type"), adres_crazzy="crazzy" in str(a.get("title")).lower(), ayni=str(a.get("id")) == tl.public(), adres_ana=str(a.get("id")) == tl.creds()[1], adres_sade=str(a.get("id")) in (sade_kanal.kanal(), str(sade_kanal._doc().get("chat"))))
        me = tl.call("getChatMember", chat_id=ACIK, user_id=tl.creds()[0].split(":")[0]) or {}
        KIM.update(bot_durumu=me.get("status"))
    except tl.TgError as e:
        KIM["hata"] = str(e)


def durum() -> dict:
    """Açık durum sayfası için; kanalın adı ve numarası yazılmaz."""
    from app.services import acik_islem, kanal_video, yayin_kanal
    return {"bagli": bool(tl.public()), **ST, "video": kanal_video.ST, "islem": acik_islem.ST, "yayin": yayin_kanal.ST, "kim": KIM, "duyuru": tl.marks().get("acik_duyuru") == DUYURU[0]}


# kullanıcının istediği tek seferlik yazı: kimlik, son gönderim zamanı (1 Ocak 2027 00:00 TSİ), metin
DUYURU = ("linkler-3012", 1798750800, """🦍 CrazzyGorilla'yı takip et!

Telegram: https://t.me/CRZGRLA
YouTube: https://www.youtube.com/channel/UCJWXG5iV33dwM-iH3Ziz8_Q
TikTok: https://www.tiktok.com/@crazzygoril

Bilgi amaçlıdır.""")


class PublicDesk:
    """Bildirim döngüsünden çağrılır; gönderilemeyen mesaj beş dakika sonra yeniden denenir."""

    def __init__(self) -> None:
        self._at = 0.0
        self._q: list[tuple[str, bool, float]] = []
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()               # takvim mesajları ayrı iş parçacığından gelir

    def mirror(self, text: str, quiet: bool = False) -> None:
        """Ana kanala giden bilgi mesajı buraya da gider. Aynı yazı yarım saat içinde ikinci kez gitmez."""
        if not tl.public() or not (t := clean(text)):
            return
        now = time.time()
        with self._lock:
            self._last = {k: v for k, v in self._last.items() if now - v < 1800}
            if t not in self._last:
                self._last[t] = now
                self._q = [*self._q, (t, quiet, now)][-20:]

    def _flush(self, now: float) -> list[str]:
        done = []
        while self._q:
            t, quiet, at = q = self._q[0]
            if now - at < 1800:                     # Telegram uzun süre kapalı kaldıysa bayat fiyat gitmez
                send("\n".join([t, *_foot()]), quiet)
                done.append(t)
            with self._lock:
                if q in self._q:
                    self._q.remove(q)
        return done

    def tick(self, live, now: float, tz: str, hourly: bool = False) -> list[str]:
        if now < self._at or not tl.public():
            return []
        self._at = now + (3 if self._q else 20)
        d, m, done = datetime.fromtimestamp(now, ZoneInfo(tz)), tl.marks(), []
        week, slot = f"{d:%G-%V}", f"{d:%Y-%m-%d}/{d.hour}"
        try:
            kontrol()
            if d.weekday() == LESSON_DAY and d.hour >= LESSON_HOUR and m.get("ders") != week:
                i = _next()
                send(t := lesson_text(i))
                tl.mark(ders=week, ders_no=i + 1, ders_ts=now)
                done.append(t)
            if d.hour in PRICE_HOURS and m.get("acik_fiyat") != slot and (rows := live()):
                send(t := price_text(rows, d.hour))
                tl.mark(acik_fiyat=slot)
                done.append(t)
            if d.hour not in PRICE_HOURS and hourly and m.get("acik_liste") != slot and (rows := live()):       # kendi işareti var: sunucu yeniden başlasa da saat atlanmaz
                from app.services.market_pulse import list_text
                if t := clean(list_text(rows, d, now)):
                    send("\n".join([t, *_foot()]), True)
                    tl.mark(acik_liste=slot)
                    done.append(t)
            if d.hour == CAL_HOUR and m.get("acik_takvim") != f"{d:%Y-%m-%d}":
                try:
                    t = calendar_text(now)
                except Exception:  # noqa: BLE001 (takvim okunamadı: sonraki turda yine)
                    t = None
                if t:
                    send("\n".join([t, *_foot()]))
                    tl.mark(acik_takvim=f"{d:%Y-%m-%d}")
                    done.append(t)
            done += self._flush(now)
            if m.get("acik_duyuru") != DUYURU[0] and now < DUYURU[1]:
                send(DUYURU[2])
                tl.mark(acik_duyuru=DUYURU[0])
                done.append(DUYURU[2])
            from app.services import kanal_video
            if v := kanal_video.tick(now):
                done.append(v)
            from app.services import yayin_kanal
            if v := yayin_kanal.tick(now):
                done.append(v)
        except tl.TgError as e:
            self._at = now + max(RETRY, e.wait)
            ST["hata"] = str(e)
            raise
        return done


def view() -> dict:
    return {"next": LESSONS[_next() % len(LESSONS)][0], "count": len(LESSONS)}
