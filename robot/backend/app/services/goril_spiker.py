"""Goril spiker: CRAZZYGORİLLA piyasayı kamera karşısında anlatır, video Telegram kanalına kendiliğinden gider.

- Görüntü: gerçek goril fotoğrafı (static/spiker). Ağız sesin şiddetiyle açılır, göz kırpar, kafasını oynatır.
- Grafik: Ajan Masası'ndaki işlem görselinin aynısı (market_card.chart).
- Metin: yalnız canlı fiyat, ajan kararı ve sanal hesap kaydından yazılır. Kazanç vaadi yoktur.
- Ne zaman: 09:00, 15:00 ve 21:00 bülteni; robot ya da kullanıcı sanal işlem açınca kısa flaş; istenince hemen.
Çizim zayıf sunucuda yavaş yavaş yapılır (runtime.breathe), canlı fiyat ve sayfalar beklemez."""
from __future__ import annotations

import asyncio
import math
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from app.core import runtime
from app.markets.registry import get_instrument, venue_is_open
from app.services import market_card as mc
from app.services.trade_messages import FOOT, price

W, H, PH, SR = 720, 1280, 692, 24000        # PH: fotoğraf alanının yüksekliği
SPOTS = mc.DIR / "spiker"
HEAD = (130, 0, 610, 560)                   # yalnız bu alan her karede yeniden çizilir
MOUTH, EYES = (283, 256), (283, 159)        # tools/spiker_hazirla.py çıktısı
VOICE = ("tr-TR-AhmetNeural", "+6%", "-14Hz")
SLOTS = {9: "Sabah bülteni", 15: "Öğleden sonra bülteni", 21: "Akşam bülteni"}
HELLO = {9: "Günaydın", 15: "Merhaba", 21: "İyi akşamlar"}
SHARE, MEM_STOP, MEM_GO, WARM = .03, 420, 330, 300      # işlemci payı; bellek sınırları (MB); açılıştan sonra bekleme (sn)
FLASH_GAP, FLASH_DAY, KEEP = 20 * 60, 6, 6
DARK, CREAM, AMBER = "#12120d", "#f1ece0", "#e8953a"

_L = threading.RLock()
_T0 = time.time()
_S: dict = {"flash": None, "ask": 0.0, "busy": False, "last": None, "at": 0.0, "pct": 0}


def _mem() -> int | None:
    """Sunucudaki programların kullandığı bellek (MB). Dosya önbelleği sayılmaz: gerekince kendiliğinden boşalır."""
    for f, key in (("memory.stat", "anon "), ("memory/memory.stat", "total_rss ")):
        try:
            return next(int(x.split()[1]) >> 20 for x in (Path("/sys/fs/cgroup") / f).read_text().splitlines() if x.startswith(key))
        except (OSError, ValueError, StopIteration):
            pass
    return None


def _rest(cpu0: float) -> None:
    """Zayıf sunucuda (0,1 işlemci) her adımdan sonra dinlenir: canlı fiyat ve sayfalar beklemesin.
    ffmpeg de çizim kadar harcar, o yüzden iki katı sayılır. Uyku uzuyorsa işlemci sıkışmıştır, bir de fazladan beklenir."""
    if not runtime.light():
        return
    s = min(15.0, max(.05, (time.thread_time() - cpu0) * 2 / SHARE))
    t = time.monotonic()
    time.sleep(s)
    if time.monotonic() - t - s > .4:
        time.sleep(1)


# ------------------------------------------------------------------ metin
def _say(v: float) -> str:
    """Okunacak fiyat: büyük sayılarda kuruş söylenmez."""
    return price(round(v)).split(",")[0] if abs(v) >= 1000 else price(v)


def _unit(r: dict) -> str:
    return " dolar" if r["market"] in ("crypto", "us_equities", "commodities") else ""


def _name(r: dict) -> str:
    return get_instrument(r["market"], r["symbol"]).name.split(" (")[0]


def _pct(v: float) -> str:
    return "yüzde " + f"{abs(v):.1f}".replace(".", ",").replace(",0", "")


def _move(v: float) -> str:
    return "neredeyse yerinde sayıyor" if abs(v) < .1 else f"{_pct(v)} {'yukarıda' if v > 0 else 'aşağıda'}"


def _open(r: dict) -> bool:
    return venue_is_open(get_instrument(r["market"], r["symbol"]).venue)


def market_lines(r: dict, first: bool) -> list[str]:
    nm, n, L = _name(r), mc.agent(r, "taker")["metrics"]["agree"], mc.levels(r)
    out = [f"{'Önce ' if first else 'Sırada '}{nm}. Fiyat {_say(r['price'])}{_unit(r)}, son yirmi dört mumda {_move(mc.change(r))}."]
    if not L:
        return out + ["Yön belli değil. Ajanlar bekliyor, ben de bekliyorum."]
    way = "alış" if L["side"] == "LONG" else "satış"
    if r["go"]:
        return out + [f"Ve beş ajanın beşi de aynı fikirde: yön {way}.", f"Stop {_say(L['stop'])}, hedef {_say(L['target'])}."]
    if first:
        return out + [f"Yön {way} tarafında ama beş ajandan sadece {n} tanesi hemfikir. Yani şimdilik işlem yok.",
                      f"Yön bozulmazsa baktığımız yerler şunlar: stop {_say(L['stop'])}, hedef {_say(L['target'])}."]
    return out + [f"Burada {way} yönü var ama oylar beşte {n}, işlem yok. Stop {_say(L['stop'])}, hedef {_say(L['target'])}."]


def bulletin(hour: int | None = None) -> dict:
    """Açık piyasaların bülteni. Dönen: {title, badge, lines: [(metin, sahne)], scenes: {ad: r}, account}."""
    from app.services import agent_desk
    got = {}
    for k, (m, s) in mc.rows().items():
        try:
            cpu = time.thread_time()
            got[k] = agent_desk.run(m, s, "1h")
            _rest(cpu)
        except Exception:  # noqa: BLE001  (veri gelmeyen piyasa anlatılmaz)
            pass
    live = {k: r for k, r in got.items() if _open(r)}
    if not live:
        raise RuntimeError("Şu an anlatılacak açık piyasa ya da canlı fiyat yok")
    pick = sorted(live, key=lambda k: (not live[k]["go"], k != "Kripto", -abs(mc.change(live[k]))))[:3]
    h = hour if hour is not None else mc.now().hour
    slot = max((s for s in SLOTS if s <= h), default=9 if h >= 5 else 21)
    acc = _account()
    lines = [(f"{HELLO[slot]}, ben Kreyzi Gorilla. {SLOTS[slot]} başlıyor.", "giris")]
    for i, k in enumerate(pick):
        lines += [(t, k) for t in market_lines(live[k], i == 0)]
    shut = [k for k in got if k not in live]
    if len(shut) >= 3:
        lines.append(("Borsa ve diğer piyasalar şu an kapalı. Açılınca onları da konuşuruz.", "son"))
    if acc:
        op, day = acc["open"], acc["today"]
        lines.append((f"Robotların sanal hesabında {op or 'hiç'} açık işlem {'var' if op else 'yok'}." + (f" Bugün kapanan işlemlerin sonucu {_pct(day / acc['initial'] * 100)} {'artıda' if day > 0 else 'ekside'}." if abs(day / acc["initial"]) >= .0005 else ""), "son"))
    lines.append(("Bunlar Goril sinyali, işlemlerin hepsi sanal hesapta. Ben Kreyzi Gorilla, görüşürüz!", "son"))
    return {"title": SLOTS[slot], "badge": "BÜLTEN", "lines": lines, "scenes": {k: live[k] for k in pick}, "account": acc, "pos": None}


def flash(pos: dict) -> dict:
    """Az önce açılmış sanal işlemin kısa haberi."""
    from app.services import agent_desk, lot_desk
    market, symbol = pos.get("market"), pos["symbol"]
    if pos.get("item"):
        it = lot_desk.ITEMS[pos["item"]]
        market, symbol = it["market"], it["symbol"]
    r = agent_desk.run(market, symbol, "1h")
    nm, buy = _name(r), pos["side"] == "long"
    who = "Sanal lot hesabında yeni bir işlem açıldı" if pos.get("item") else "Robotlar sanal hesapta yeni bir işlem açtı"
    lines = [(f"Flaş, flaş! Ben Kreyzi Gorilla. {who}.", "giris"),
             (f"{nm}, yön {'alış' if buy else 'satış'}. Giriş fiyatı {_say(pos['entry'])}{_unit(r)}.", nm)]
    if pos.get("stop") and pos.get("target"):
        lines.append((f"Stop {_say(pos['stop'])}, hedef {_say(pos['target'])}. Hedefe giderse kâr {_pct((pos['target'] / pos['entry'] - 1) * 100)}, stopa giderse zarar {_pct((pos['stop'] / pos['entry'] - 1) * 100)}.", nm))
    lines.append(("Kapanınca sonucu buradan yazacağım. Bu bir Goril sinyali, işlem sanal hesapta. Görüşürüz!", "son"))
    return {"title": f"{nm}: {'AL' if buy else 'SAT'} işlemi açıldı", "head": "Yeni işlem açıldı", "badge": "FLAŞ", "lines": lines, "scenes": {nm: r}, "account": _account(),
            "pos": pos if pos.get("stop") and pos.get("target") else None}


def _account() -> dict | None:
    try:
        from app.execution import paper_trading
        from app.services.terminal import get_terminal
        st = get_terminal().store
        d0 = mc.now().replace(hour=0, minute=0, second=0).timestamp()
        return {"open": len(paper_trading.positions(st, "open")), "initial": paper_trading.get_account(st)["initial"],
                "today": sum(p.get("pnl") or 0 for p in paper_trading.positions(st, "closed") if (p.get("closed_ts") or 0) >= d0)}
    except Exception:  # noqa: BLE001
        return None


def shown(t: str) -> str:
    """Altyazı: okunuş yerine doğru yazım."""
    return t.replace("Kreyzi Gorilla", "CRAZZYGORİLLA")


# ------------------------------------------------------------------ ses
def _pcm(path: str) -> np.ndarray:
    from app.services.video_render import ffmpeg_exe
    r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, timeout=60)
    _rest(time.thread_time() - .04)                      # ffmpeg de işlemci harcadı
    a = np.frombuffer(r.stdout, np.int16).astype("float32") / 32768
    on = np.flatnonzero(np.abs(a) > .01)                 # baş ve sondaki sessizlik atılır, cümleler akar
    if not len(on):
        raise RuntimeError("ses boş geldi")
    return a[max(0, on[0] - SR // 40): on[-1] + SR // 12]


def speak(lines: list[str], work: str) -> tuple[list[np.ndarray] | None, str]:
    """Türkçe erkek sesi; internet sesi alınamazsa sunucudaki espeak-ng, o da yoksa sessiz (altyazılı)."""
    try:
        import edge_tts

        async def one(i: int, t: str) -> None:
            p = os.path.join(work, f"s{i}.mp3")
            for k in range(3):
                try:
                    await asyncio.wait_for(edge_tts.Communicate(t, VOICE[0], rate=VOICE[1], pitch=VOICE[2], proxy=os.environ.get("HTTPS_PROXY") or None).save(p), 40)
                    return
                except Exception:  # noqa: BLE001
                    if k == 2:
                        raise
                    await asyncio.sleep(2 + 3 * k)

        async def every() -> None:
            for i, t in enumerate(lines):
                await one(i, t)
        asyncio.run(every())
        return [_pcm(os.path.join(work, f"s{i}.mp3")) for i in range(len(lines))], "spiker"
    except Exception:  # noqa: BLE001
        pass
    exe = shutil.which("espeak-ng")
    if exe:
        try:
            out = []
            for i, t in enumerate(lines):
                p = os.path.join(work, f"e{i}.wav")
                subprocess.run([exe, "-v", "tr", "-s", "150", "-p", "18", "-w", p, t], check=True, timeout=60, capture_output=True)
                out.append(_pcm(p))
            return out, "yedek"
        except Exception:  # noqa: BLE001
            pass
    return None, "sessiz"


def _sting() -> np.ndarray:
    """Haber açılış sesi: kendi ürettiğimiz iki kısa nota (telifsiz)."""
    t = np.arange(int(SR * 1.1)) / SR
    out = np.zeros_like(t)
    for at, f in ((0, 392.0), (.16, 587.3)):
        k = np.clip(t - at, 0, None)
        out += (t >= at) * np.exp(-k * 5) * (np.sin(2 * np.pi * f * k) + .35 * np.sin(4 * np.pi * f * k) + .5 * np.sin(np.pi * f * k))
    return (.11 * out).astype("float32")


def soundtrack(lines: list[str], work: str, fps: int) -> dict:
    """Bütün cümleler tek ses kaydı olur. Dönen: {wav, starts, ends, total, env, kind}."""
    import wave
    voices, kind = speak(lines, work)
    durs = [len(v) / SR for v in voices] if voices else [max(2.0, len(t) / 15 + .5) for t in lines]
    at, starts, ends = .75, [], []
    for x in durs:
        starts.append(at)
        ends.append(at + x)
        at += x + .28
    total = at + .7
    mix = np.zeros(int(total * SR) + 1, "float32")
    if voices:
        ref = max(float(np.percentile(np.abs(np.concatenate(voices)), 99.5)), .05)
        for s, v in zip(starts, voices):
            i = int(s * SR)
            mix[i:i + len(v)] += v * (.8 / ref)
    env = np.zeros(int(total * fps) + 2)
    if voices:
        w = SR // fps
        m = len(mix) // w
        e = np.sqrt((mix[:m * w].reshape(m, w) ** 2).mean(1))
        e = np.clip((e / (np.percentile(e[e > .02], 88) if (e > .02).any() else 1) - .12) / .88, 0, 1) ** .85
        env[:len(e)] = e[:len(env)]
        st = _sting()
        mix[:len(st)] += st
    mix = np.tanh(mix * 1.1) * .88
    p = os.path.join(work, "ses.wav")
    with wave.open(p, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((mix * 32000).astype("<i2").tobytes())
    return {"wav": p, "starts": starts, "ends": ends, "total": total, "env": env, "kind": kind}


# ------------------------------------------------------------------ görüntü
class Presenter:
    """Goril fotoğrafı: ağız ve göz parçaları yapıştırılır, kafa ağ bükmesiyle oynar (boyun ve omuzlar sabit kalır)."""

    def __init__(self) -> None:
        from PIL import Image
        op = lambda n: Image.open(SPOTS / n).convert("RGB")
        self.base, self.m, self.e = op("taban.jpg"), [None] + [op(f"agiz-{i}.jpg") for i in range(1, 7)], [None, op("goz-1.jpg"), op("goz-2.jpg")]
        self.head, self.cache = self.base.crop(HEAD), {}
        x0, y0, x1, y1 = HEAD
        self.xs, self.ys = np.linspace(x0, x1, 12).astype(int), np.linspace(y0, y1, 13).astype(int)
        self.gx, self.gy = np.meshgrid(self.xs.astype(float), self.ys.astype(float))
        edge = np.minimum(np.minimum(self.gx - x0, x1 - self.gx) / 95, (y1 - self.gy) / 130)      # kenarda sıfır: duran fotoğrafla birleşir
        e = np.clip(edge, 0, 1)
        self.w = e * e * (3 - 2 * e)
        self.level, self.next, self.nod = 0.0, 1.6, 0.0

    def frame(self, t: float, loud: float):
        from PIL import Image
        self.level += (loud - self.level) * (.75 if loud > self.level else .5)          # ağız hızlı açılır, yumuşak kapanır
        self.nod += (loud - self.nod) * .12
        k = min(6, int(round(self.level * 6)))
        if t > self.next + .22:
            self.next = t + 2.1 + 2.3 * abs(math.sin(t * 7.3))
        b = t - self.next
        g = 0 if b < 0 else 1 if b < .06 or b > .15 else 2
        im = self.cache.get((k, g))
        if im is None:
            im = self.head.copy()
            if self.m[k]:
                im.paste(self.m[k], (MOUTH[0] - HEAD[0], MOUTH[1] - HEAD[1]))
            if self.e[g]:
                im.paste(self.e[g], (EYES[0] - HEAD[0], EYES[1] - HEAD[1]))
            if len(self.cache) > 7:
                self.cache.clear()                                     # 512 MB sunucu
            self.cache[(k, g)] = im
        a = .016 * math.sin(t * .9) + .010 * math.sin(t * 2.3 + 1) + .012 * (self.nod - .3)      # kafa eğimi (radyan)
        dx, dy = 5 * math.sin(t * .63), 3.5 * math.sin(t * 1.7) + 9 * (self.nod - .3)
        px, py = 380, 560
        X = self.gx - self.w * (dx - a * (self.gy - py)) - HEAD[0]
        Y = np.maximum(self.gy - self.w * (dy + a * (self.gx - px)), 0) - HEAD[1]
        x, y, q = self.xs - HEAD[0], self.ys - HEAD[1], []
        for i in range(len(y) - 1):
            for j in range(len(x) - 1):
                q.append(((int(x[j]), int(y[i]), int(x[j + 1]), int(y[i + 1])),
                          (X[i, j], Y[i, j], X[i + 1, j], Y[i + 1, j], X[i + 1, j + 1], Y[i + 1, j + 1], X[i, j + 1], Y[i, j + 1])))
        return im.transform(im.size, Image.MESH, q, Image.BILINEAR)


def _wrap(d, t: str, f, w: int) -> list[str]:
    out, cur = [], ""
    for x in t.split():
        if cur and d.textlength(f"{cur} {x}", font=f) > w:
            out.append(cur)
            cur = x
        else:
            cur = f"{cur} {x}".strip()
    return out + [cur]


def _card(im, y0: int, y1: int):
    from PIL import Image, ImageDraw
    w, h = W - 40, y1 - y0
    m = Image.new("L", (w * 2, h * 2))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 44, fill=255)
    im.paste(Image.new("RGB", (w, h), mc.CARD), (20, y0), m.resize((w, h), Image.LANCZOS))


CH = (40, 772, 640, 330)          # grafiğin yeri: x, y, genişlik, yükseklik


def scenes(sc: dict) -> dict:
    """Her sahnenin alt yarısı önceden çizilir: {ad: (boş, mumlu, planlı)}; kare çizerken yalnız yapıştırılır."""
    from PIL import Image, ImageDraw
    out = {}
    for k, r in sc["scenes"].items():
        cpu, pos = time.thread_time(), sc["pos"]
        im = Image.new("RGB", (W, H), DARK)
        _card(im, 712, 1118)
        d = ImageDraw.Draw(im)
        mc.spaced(d, 42, 752, "FİYAT · İŞLEM NOKTASI", mc.font(20, 800), mc.MUTED, 2)
        v, col = mc.verdict(r, pos)
        mc.pill(d, W - 40, 744, v, col, 18)
        three = []
        for a, b in ((False, False), (True, False), (True, True)):
            c = mc.chart(r, CH[2], CH[3], .82, pos, a, b)
            three.append(c)
            _rest(cpu)
            cpu = time.thread_time()
        out[k] = (im, three)
        _rest(cpu)
    im = Image.new("RGB", (W, H), DARK)
    _card(im, 712, 1118)
    d = ImageDraw.Draw(im)
    mc.spaced(d, 48, 758, "BUGÜN NE KONUŞUYORUZ" if len(sc["scenes"]) > 1 else "PİYASA", mc.font(20, 800), mc.MUTED, 2)
    y = 790
    for k, r in sc["scenes"].items():
        ch = mc.change(r)
        d.text((48, y + 44), _name(r), font=mc.font(32, 700), fill=mc.INK, anchor="ls")
        d.text((W - 190, y + 44), price(r["price"]), font=mc.font(32, 700), fill=mc.INK, anchor="rs")
        d.text((W - 48, y + 44), mc.pc(ch), font=mc.font(28, 700), fill=mc.UP if ch > 0 else mc.DOWN if ch < 0 else mc.MUTED, anchor="rs")
        y += 66
        d.line((48, y, W - 48, y), fill=mc.LINE, width=2)
    if sc["account"]:
        d.text((48, y + 44), "Robotların sanal hesabı", font=mc.font(28, 500), fill=mc.MUTED, anchor="ls")
        d.text((W - 48, y + 44), f"{sc['account']['open']} açık işlem", font=mc.font(28, 700), fill=mc.INK, anchor="rs")
    out["giris"] = out["son"] = (im, None)
    return out


def _overlay(sc: dict, name: str, r: dict | None):
    """Fotoğrafın üstündeki yazılar: marka, saat, program adı ve o an konuşulan piyasa."""
    from PIL import Image, ImageDraw
    top, low = Image.new("RGBA", (W, 130)), Image.new("RGBA", (W, 190))
    g = np.zeros((130, W, 4), "uint8")
    g[..., 3] = (150 * (1 - np.arange(130) / 130) ** 1.3).astype("uint8")[:, None]
    top = Image.fromarray(g)
    d = ImageDraw.Draw(top)
    mc.title(d, 28, 66, "CRAZZYGORİLLA", 46, CREAM)
    d.text((W - 28, 62), mc.now().strftime("%H:%M"), font=mc.font(28, 700), fill=CREAM, anchor="rs")
    g = np.zeros((190, W, 4), "uint8")
    g[..., :3] = (18, 18, 13)
    g[..., 3] = (255 * np.clip(np.arange(190) / 150, 0, 1) ** 1.2).astype("uint8")[:, None]
    low = Image.fromarray(g)
    d = ImageDraw.Draw(low)
    x = 28 + d.textlength(sc["badge"], font=mc.font(20, 800)) + 28
    d.rounded_rectangle((28, 64, x, 98), 7, fill="#dc2626" if sc["badge"] == "FLAŞ" else AMBER)
    d.text(((28 + x) / 2, 81), sc["badge"], font=mc.font(20, 800), fill="#fff" if sc["badge"] == "FLAŞ" else "#14140d", anchor="mm")
    tag = "SİMÜLASYON" if any(v["simulated"] for v in sc["scenes"].values()) else ""
    d.text((x + 14, 81), tag or mc.now().strftime("%d.%m.%Y"), font=mc.font(20, 600), fill=CREAM, anchor="lm")
    if r:
        ch = mc.change(r)
        e = mc.title(d, 28, 164, _name(r).upper(), 58, CREAM)
        d.text((W - 28, 162), price(r["price"]), font=mc.font(40, 800), fill=CREAM, anchor="rs")
        w = d.textlength(price(r["price"]), font=mc.font(40, 800))
        if W - 28 - w - 130 > e:
            d.text((W - 44 - w, 160), mc.pc(ch), font=mc.font(26, 700), fill="#3ddc84" if ch > 0 else "#ff7b7b" if ch < 0 else CREAM, anchor="rs")
    else:
        mc.title(d, 28, 164, sc.get("head", sc["title"]).replace("i", "İ").replace("ı", "I").upper(), 58, CREAM)
    return top, low


def chunks(t: str, d, f) -> list[list[str]]:
    """Altyazı: en çok iki satırlık parçalar; cümle sonunda bölünür."""
    out = []
    for s in re.split(r"(?<=[.!?:]) (?=[A-ZÇĞİÖŞÜ])", t):
        ln = _wrap(d, s, f, W - 72)
        out += [ln[i:i + 2] for i in range(0, len(ln), 2)]
    return out


def render(sc: dict, out: str, work: str, progress=None) -> dict:
    from app.services.video_render import ONE
    with ONE:                                                        # başka video yapılıyorsa bitmesi beklenir
        runtime.VIDEO = True
        try:
            return _render(sc, out, work, progress)
        finally:
            runtime.VIDEO = False


def _render(sc: dict, out: str, work: str, progress=None) -> dict:
    from PIL import Image, ImageDraw

    from app.services.video_render import ffmpeg_exe
    light = runtime.light()
    fps = 12 if light else 24
    lines = [t for t, _ in sc["lines"]]
    a = soundtrack(lines, work, fps)
    art, who, fsub = scenes(sc), Presenter(), mc.font(34, 700)
    over = {k: _overlay(sc, k, sc["scenes"].get(k)) for k in art}
    for k, (b, ch) in list(art.items()):                          # duran her şey baştan birleştirilir
        b = b.copy()
        b.paste(who.base, (0, 0))
        for o, y in ((over[k][0], 0), (over[k][1], PH - 190)):
            b.paste(o, (0, y), o)
        ImageDraw.Draw(b).text((W / 2, 1260), FOOT, font=mc.font(20), fill="#aca692", anchor="ms")
        art[k] = (b, ch)
        _rest(time.thread_time() - .02)
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    subs = []
    for (t, k), s, e in zip(sc["lines"], a["starts"], a["ends"]):
        cs = chunks(shown(t), probe, fsub)
        n = [sum(map(len, c)) for c in cs]
        for i, c in enumerate(cs):
            subs.append((s + (e - s) * sum(n[:i]) / sum(n), c))
    cuts = []
    for (t, k), s in zip(sc["lines"], a["starts"]):
        if not cuts or cuts[-1][1] != k:
            cuts.append((s - .2 if cuts else 0.0, k))
    cmd = [ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-thread_queue_size", "1", "-i", "-", "-i", a["wav"],
           "-c:v", "libx264", "-preset", "ultrafast" if light else "veryfast", "-tune", "zerolatency", "-crf", "27" if light else "25", "-threads", "1", "-x264-params", "ref=1", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", out]
    if shutil.which("nice"):
        cmd = ["nice", "-n", "15", *cmd]
    err = open(os.path.join(work, "ff.txt"), "w+b")
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
    total = int(a["total"] * fps)
    subim: dict = {}
    try:
        for i in range(total):
            cpu, t = time.thread_time(), i / fps
            at, k = [c for c in cuts if c[0] <= t][-1]
            base, ch = art[k]
            im = base.copy()
            im.paste(who.frame(t, float(a["env"][i])), HEAD[:2])
            for o, y in ((over[k][0], 0), (over[k][1], PH - 190)):
                box = (HEAD[0], 0, HEAD[2], min(o.height, HEAD[3] - y))
                p1 = o.crop(box)
                im.paste(p1, (HEAD[0], y), p1)
            if ch:
                u = t - at
                f = min(1.0, u / 1.3)                                       # mumlar soldan sağa gelir, sonra bölgeler ve etiketler
                c = ch[1] if f >= 1 else ch[0].copy()
                if f < 1:
                    c.paste(ch[1].crop((0, 0, max(1, int(CH[2] * f)), CH[3])), (0, 0))
                elif u > 1.4:
                    c = ch[2] if u > 1.9 else Image.blend(ch[1], ch[2], (u - 1.4) / .5)
                im.paste(c, CH[:2])
            now = [j for j, x in enumerate(subs) if x[0] <= t]
            if now:
                j = now[-1]
                if j not in subim:
                    subim.clear()
                    s = Image.new("RGB", (W, 112), DARK)
                    d = ImageDraw.Draw(s)
                    for n, ln in enumerate(subs[j][1]):
                        d.text((W / 2, 38 + 44 * n + (22 if len(subs[j][1]) == 1 else 0)), ln, font=fsub, fill=CREAM, anchor="ms")
                    subim[j] = s
                im.paste(subim[j], (0, 1130))
            p.stdin.write(im.tobytes())
            if i % 30 == 0:
                _S["pct"] = round(100 * i / total)
            if progress and i % 30 == 0:
                progress(i / total)
            _rest(cpu)
            if light and i % 15 == 0 and (_mem() or 0) > MEM_STOP:
                raise RuntimeError("Sunucunun belleği doldu, video yarıda bırakıldı")
        p.stdin.close()
        if p.wait(300):
            raise RuntimeError("video birleştirilemedi")
    except BrokenPipeError:
        err.seek(0)
        raise RuntimeError("video birleştirilemedi: " + err.read(200).decode("utf-8", "replace")) from None
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        err.close()
    return {"sec": round(a["total"], 1), "voice": a["kind"]}


# ------------------------------------------------------------------ üretim ve gönderim
def produce(sc: dict, crew=None) -> dict:
    """Videoyu yapar, Telegram'a yollar, Yayın Ekibi listesine yazar."""
    from app.services import studio_crew, telegram_link
    studio_crew.CLIPS.mkdir(parents=True, exist_ok=True)
    vid = {"id": f"v{int(time.time())}-{secrets.token_hex(3)}", "t": time.time(), "sym": sc["title"], "kind": "goril", "status": "rendering", "theme": "Goril spiker"}
    tok, work = secrets.token_hex(8), tempfile.mkdtemp(prefix="goril_")
    mp4 = studio_crew.CLIPS / f"{tok}.mp4"
    if crew:
        with crew.lock:
            crew.videos.insert(0, vid)
            crew.busy = True
        crew.stage(vid, "SENARİST", f"{len(sc['lines'])} cümlelik metni gorile verdi", 10)
        crew.stage(vid, "SES", "Goril konuşuyor", 20)
    try:
        info = render(sc, str(mp4), work, (lambda f: crew.stage(vid, "KURGU", "Goril kamera karşısında", 25 + 65 * f) if int(f * 100) % 10 == 0 else None) if crew else None)
        text = " ".join(shown(t) for t, _ in sc["lines"])
        vid.update(status="done", caption=caption(sc), file=f"clips/{tok}.mp4", sec=info["sec"], audio=info["voice"] != "sessiz", voice=info["voice"], script=[{"t": 0, "text": text}],
                   package={"title": sc["title"], "description": f"{text}\n\n{FOOT}", "compliance": {"ok": True, "flagged": []}})
        telegram_link.call("sendVideo", timeout=300, file=("video", "goril.mp4", "video/mp4", mp4.read_bytes()), chat_id=telegram_link.creds()[1],
                           caption=caption(sc), supports_streaming="true", width=W, height=H, duration=int(info["sec"]))
        vid["sent"] = True
    except Exception as e:  # noqa: BLE001
        vid["error"] = str(e)[:200] if isinstance(e, (telegram_link.TgError, RuntimeError)) else type(e).__name__
        if vid["status"] == "done":                             # video hazır, yalnız gönderim takıldı: birazdan yeniden denenir
            vid["send_error"] = vid["error"]
            studio_crew._push_telegram(vid, 1)
        else:
            vid["status"] = "error"
            mp4.unlink(missing_ok=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if crew:
            crew.busy = False
            crew._finish(vid)
            crew._save("studio_video", vid)
            mine = [v for v in crew.videos if v["kind"] == "goril" and v.get("file")]
            for v in mine[KEEP:]:                                  # disk dolmasın: eski videolar kanalda durur
                (studio_crew.CLIPS / Path(v["file"]).name).unlink(missing_ok=True)
                with crew.lock:
                    crew.videos.remove(v)
                if crew.store:
                    crew.store.delete("studio_video", v["id"])
    _S["last"] = {"t": time.time(), "title": sc["title"], "sec": vid.get("sec"), "voice": vid.get("voice"), "sent": bool(vid.get("sent")), "error": vid.get("error"), "took": round(time.time() - vid["t"])}
    return vid


def caption(sc: dict) -> str:
    out = [("🚨 " if sc["badge"] == "FLAŞ" else "🎙 ") + sc["title"], ""]
    for r in sc["scenes"].values():
        L = mc.levels(r, sc["pos"])
        out.append(f"{_name(r)}: {price(r['price'])} ({mc.verdict(r, sc['pos'])[0]})" + (f"\nGiriş {price(L['entry'])} | Stop {price(L['stop'])} | Hedef {price(L['target'])}" if L and (r["go"] or sc["pos"]) else ""))
    if any(r["simulated"] for r in sc["scenes"].values()):
        out.append("SİMÜLASYON: fiyatlar gerçek değil")
    return "\n".join([*out, "", FOOT])[:1000]


def _ok(want: bool = True) -> bool:
    from app.services import telegram_link
    if not all(telegram_link.creds()) or want and not telegram_link.want()["video"]:
        return False
    return runtime.CFG.data_mode != "simulated" or os.environ.get("NOTIFY_IN_SIMULATED") == "1"


def note(p: dict) -> None:
    """Yeni açılan sanal işlem: sırası gelince flaş video olur (sırada en yenisi durur)."""
    if _ok():
        with _L:
            _S["flash"] = dict(p, _t=time.time())


def ask() -> dict:
    """«Goril şimdi anlatsın» düğmesi."""
    mc.ready()
    from app.services import studio_crew, telegram_link
    if not _ok(False):
        raise telegram_link.TgError("Deneme verisiyle video gönderilmez")
    with _L:
        if _S["busy"] or _S["ask"]:
            return {"ok": True, "again": True}
        _S["ask"] = time.time()
    studio_crew.get_crew().start()
    return {"ok": True}


def _store():
    from app.services.terminal import get_terminal
    return get_terminal().store


def due(now=None) -> tuple[str, dict | None] | None:
    """Sırada ne var: istek, bülten ya da flaş."""
    now = now or mc.now()
    if _S["ask"]:
        return "ask", None
    if not _ok():
        return None
    m, ts = _store().get("meta", "goril") or {}, now.timestamp()
    h = next((s for s in SLOTS if s <= now.hour < s + 2), None)
    slot = f"{now:%Y-%m-%d}/{h}"
    if h is not None and not (m.get("slot") == slot and (m.get("done") or m.get("tries", 0) >= 2 or ts - m.get("ts", 0) < 300)):
        return slot, None
    f = _S["flash"]
    if f and ts - f["_t"] > 3600:
        _S["flash"] = f = None                                       # bayat haber verilmez
    today = [x for x in m.get("flash", []) if ts - x < 86400]
    if f and len(today) < FLASH_DAY and (not today or ts - today[-1] >= FLASH_GAP):
        return "flash", f
    return None


def tick(crew=None) -> dict | None:
    """Yayın Ekibi döngüsü 10 saniyede bir çağırır; iş varsa bir video yapar."""
    if runtime.light() and (time.time() - _T0 < WARM or (_mem() or 0) > MEM_GO):
        return None                                                  # sunucu yeni açıldı ya da dolu: sırası gelince yapılır
    d = due()
    if not d:
        return None
    what, pos = d
    st, now = _store(), mc.now()
    m = st.get("meta", "goril") or {}
    with _L:
        _S.update(busy=True, at=time.time(), pct=0)
    try:
        if what == "flash":
            _S["flash"] = None
            m["flash"] = [x for x in m.get("flash", []) if now.timestamp() - x < 86400] + [now.timestamp()]
        elif what != "ask":                                          # önce yazılır: sunucu yarıda kapanırsa sonsuza kadar denemesin
            m.update(slot=what, tries=m.get("tries", 0) + 1 if m.get("slot") == what else 1, ts=now.timestamp(), done=False)
        st.put("meta", "goril", m)
        try:
            sc = flash(pos) if what == "flash" else bulletin(int(what.split("/")[1]) if "/" in what else None)
        except Exception as e:  # noqa: BLE001
            _S["last"] = {"t": time.time(), "sent": False, "error": str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__}
            return None
        v = produce(sc, crew)
        if "/" in what and v["status"] == "done":                       # gönderim takıldıysa aynı video yeniden yollanır
            st.put("meta", "goril", {**(st.get("meta", "goril") or {}), "done": True})
        return v
    finally:
        with _L:
            _S["busy"] = False
            if what == "ask":
                _S["ask"] = 0.0


def view() -> dict:
    return {"busy": _S["busy"] or bool(_S["ask"]), "sn": round(time.time() - _S["at"]) if _S["busy"] else None, "yuzde": _S["pct"] if _S["busy"] else None, "last": _S["last"], "mem_mb": _mem(), "slots": [f"{h:02d}:00" for h in SLOTS]}
