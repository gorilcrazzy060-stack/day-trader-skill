"""İçerik ajanları: uygulamanın kendi (sanal) gününden YouTube Shorts / TikTok videosu için senaryo üretir.
Ajanlar: HOOK (açılış), SCRIPT (sahneler), CAPTION (başlık/açıklama/etiket), COMPLIANCE (uyarı + yasaklı ifade denetimi).
Kural tabanlıdır; rakamlar yalnız ajan hesabının gerçek kayıtlarından gelir, hiçbir kazanç uydurulmaz.
Her video 'SANAL HESAP · yatırım tavsiyesi değil' uyarısı taşır; garanti/kesin kazanç vaat eden ifadeler engellenir."""
from __future__ import annotations

import re
import time

DISCLOSURE = "Sanal (paper) hesap. Gerçek para ve gerçek emir yok. Yatırım tavsiyesi değildir; geçmiş sonuç geleceği garanti etmez."
BANNED = [r"garanti", r"kesin\s+kazan", r"risksiz", r"zengin\s+ol", r"para\s+bas", r"%?\s*\d+\s*(?:kat|x)\s+kazan", r"hemen\s+al\b", r"kaçırma", r"son\s+fırsat"]
HASH = {"youtube": ["#shorts", "#borsa", "#yapayzeka", "#kriptopara", "#teknikanaliz"], "tiktok": ["#borsa", "#yapayzeka", "#trading", "#kripto", "#fyp"]}

EPISODES = [
    ("Ajanlar nasıl karar veriyor?", "Altı yapay zeka ajanı sırayla çalışır: yönü bulur, gücü ölçer, geçmişe bakar, boyutu seçer, çıkışı belirler ve ancak hepsi aynı fikirdeyse işlem açar.", "Ajan Masası: ortadaki yüz ve altı harfli ajan"),
    ("SPOTTER: Aroon ile yön", "SPOTTER önce yönü bulur: Aroon göstergesi fiyatın yeni zirve mi yeni dip mi yaptığına bakar. Sonra gücü ölçer ve zayıf sinyalleri eler.", "Ajan Masası: Fiyat ve Aroon grafiği"),
    ("PRIOR ve EDGE: Geçmiş ne diyor?", "Aynı durum geçmişte kaç kez oldu, kaç kez kazandırdı? Örnek azsa ajanlar 'kanıtlanmadı' der ve işlem açmaz. Bu, sistemin en önemli güvenlik kuralı.", "Ajan Masası: ajan kartları, PRIOR ve EDGE"),
    ("KELLY: Ne kadar risk?", "Avantaj kanıtlanmadıysa risk sıfır. Kanıtlandıysa bile çeyrek Kelly kullanılır ve tek işlem hesabın yüzde ikisini geçemez.", "Ajan Masası: KELLY kartı"),
    ("CLOSER ve TAKER: Çıkış ve karar", "CLOSER stop, hedef ve zaman sınırını koyar. TAKER ancak beş ajan da aynı yönü söylerse sanal hesapta işlemi açar.", "Ajan Masası: açık pozisyonlar"),
    ("Neden sanal hesap?", "Bu sistem gerçek para kullanmaz. Amaç, ajanların gerçek piyasa verisinde yüzlerce işlem sonunda gerçekten avantajı olup olmadığını dürüstçe ölçmek.", "Ajan Masası: hesap paneli"),
]


def _check(text: str) -> list[str]:
    return [p for p in BANNED if re.search(p, text, re.I)]


def _day(acc: dict, now: float) -> dict:
    cl = [t for t in acc["closed"] if now - t["closed"] <= 86400]
    wins = [t for t in cl if t["pnl"] > 0]
    ev = acc.get("events", [])
    return {"n": len(cl), "wins": len(wins), "pnl": round(sum(t["pnl"] for t in cl), 2), "best": max(cl, key=lambda t: t["pnl"], default=None), "worst": min(cl, key=lambda t: t["pnl"], default=None),
            "open": len(acc["open"]), "cycles": acc["scan"]["cycles"], "scanned": acc["scan"]["n"], "equity": acc["equity"], "sim": acc.get("simulated", False), "signals": sum(e["kind"] == "signal" for e in ev), "reliable": acc["stats"]["reliable"], "total_n": acc["stats"]["n"]}


def day_script(acc: dict, now: float | None = None) -> dict:
    now = now or time.time()
    d = _day(acc, now)
    usd = lambda x: f"{abs(x):,.2f} dolar".replace(",", ".")  # noqa: E731
    hook = (f"Bugün altı yapay zeka ajanı {d['scanned']} enstrümanı taradı ve {d['n']} sanal işlem kapattı." if d["n"] else f"Bugün altı yapay zeka ajanı {d['scanned']} enstrümanı taradı ve hiç işlem açmadı. Sebebini anlatıyorum.")
    scenes = [{"sec": 4, "say": hook, "text": "6 AJAN · GÜNÜN ÖZETİ", "screen": "Ajan Masası: yüz ve ajan düğümleri"},
              {"sec": 8, "say": "Bu bir sanal hesap. Ajanlar sırayla yönü, gücü, geçmişteki başarıyı ve riski kontrol ediyor. Beşi de aynı fikirde değilse işlem açılmıyor.", "text": "5/5 UYUŞMA YOKSA İŞLEM YOK", "screen": "Ajan Masası: ajan akışı"}]
    if d["n"]:
        w = d["best"]; ls = d["worst"]
        scenes.append({"sec": 10, "say": f"Son yirmi dört saatte {d['n']} işlem kapandı, {d['wins']} tanesi artıda. Toplam sonuç {'artı' if d['pnl'] >= 0 else 'eksi'} {usd(d['pnl'])}.", "text": f"{d['n']} İŞLEM · {d['wins']} KAZANAN · {d['pnl']:+.2f} $", "screen": "Ajan Masası: kapanan işlemler listesi"})
        scenes.append({"sec": 8, "say": f"En iyisi {w['symbol']}, {w['pnl']:+.2f} dolar. En kötüsü {ls['symbol']}, {ls['pnl']:+.2f} dolar. Kayıplar da bu kaydın parçası.", "text": f"EN İYİ {w['symbol']} · EN KÖTÜ {ls['symbol']}", "screen": "Kapanan işlemler: ilk ve son satır"})
    else:
        scenes.append({"sec": 12, "say": "Ajanlar işlem açmadı, çünkü avantajı kanıtlanmış bir durum bulamadılar. Bu bir hata değil: sistem emin olmadan işlem yapmıyor.", "text": "KANITLANMADI → İŞLEM YOK", "screen": "Ajan kartları: EDGE ve KELLY"})
    scenes.append({"sec": 8, "say": (f"Toplam {d['total_n']} kapanan işlemle sonuçlar henüz kanıt sayılmaz; en az yüz işlem gerekir." if not d["reliable"] else "Yüzden fazla işlem birikti ama geçmiş sonuç geleceği garanti etmez."), "text": f"{d['total_n']}/100 İŞLEM · HENÜZ KANIT DEĞİL" if not d["reliable"] else "GEÇMİŞ ≠ GELECEK", "screen": "Hesap paneli: istatistikler"})
    scenes.append({"sec": 5, "say": "Sanal hesap, yatırım tavsiyesi değildir. Yarın yine kaydedeceğim.", "text": "SANAL HESAP · YATIRIM TAVSİYESİ DEĞİL", "screen": "Ajan Masası"})
    return _pack("Günün özeti", scenes, d)


def series_script(ep: int) -> dict:
    ep = max(0, min(len(EPISODES) - 1, ep))
    title, body, screen = EPISODES[ep]
    scenes = [{"sec": 4, "say": title + " Kırk saniyede anlatıyorum.", "text": title.upper(), "screen": screen},
              {"sec": 20, "say": body, "text": "NASIL ÇALIŞIR?", "screen": screen},
              {"sec": 8, "say": "Hepsi sanal hesapta çalışır; amaç kazanç vaadi değil, ölçmek.", "text": "ÖLÇÜM · VAAT DEĞİL", "screen": "Ajan Masası"},
              {"sec": 5, "say": "Sanal hesap, yatırım tavsiyesi değildir. Serinin devamı için takipte kal.", "text": "SANAL HESAP · TAVSİYE DEĞİL", "screen": "Ajan Masası"}]
    return _pack(f"Seri {ep + 1}/{len(EPISODES)}: {title}", scenes, None, ep)


def _pack(title: str, scenes: list[dict], day: dict | None, ep: int | None = None) -> dict:
    full = " ".join(s["say"] for s in scenes)
    issues = _check(full + " " + title + " " + " ".join(s["text"] for s in scenes))
    caps = {}
    for pf, lim in (("youtube", 100), ("tiktok", 150)):
        t = (f"{title} | 6 yapay zeka ajanı sanal hesapta" if pf == "youtube" else f"{title}: ajanlar sanal hesapta")[:lim]
        desc = f"{full}\n\n{DISCLOSURE}\n\n{' '.join(HASH[pf])}"
        caps[pf] = {"title": t, "description": desc[:2200], "hashtags": HASH[pf]}
    return {"title": title, "total_sec": sum(s["sec"] for s in scenes), "scenes": scenes, "captions": caps, "disclosure": DISCLOSURE, "compliance": {"ok": not issues, "flagged": issues, "note": "Yasaklı ifade bulunmadı; yine de platformun finans içeriği kurallarını kontrol edin." if not issues else "Metinde garanti/kesin kazanç ifadesi var, yayınlamayın."},
            "day": {k: v for k, v in (day or {}).items() if k not in ("best", "worst")}, "episode": ep, "agents": {"HOOK": scenes[0]["say"], "SCRIPT": f"{len(scenes)} sahne", "CAPTION": "YouTube Shorts + TikTok", "COMPLIANCE": "temiz" if not issues else "engellendi"},
            "episodes": [e[0] for e in EPISODES]}
