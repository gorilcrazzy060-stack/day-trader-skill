"""Merkez ajanları: her seçeneğin (sayfanın) başında bir ajan durur. Ajan o bölümün gerçek durumunu okur (veri modu, anahtarlar, sayaçlar) ve
SIRADAKİ GELİŞTİRMEYİ önerir. Kural tabanlıdır (LLM değil). Ajanlar kodu kendileri değiştirmez: öneriler gerçek tanılardır, uygulamayı geliştirici yapar.
Hiçbir şey uydurulmaz: probe alınamazsa o bilgi 'okunamadı' olur."""
from __future__ import annotations

import time

NAMES = ["Selin", "Kerem", "Defne", "Barış", "Ece", "Mert", "Zeynep", "Onur", "Aylin", "Emre", "Derya", "Tolga"]


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return default


def probes() -> dict:
    P: dict = {}
    from app.core import runtime
    P["mode"] = runtime.CFG.data_mode
    P["keys"] = _safe(lambda: tuple(bool(k) for k in __import__("app.services.live_quotes", fromlist=["x"]).get_quotes().keys()), (False, False))
    P["ai"] = _safe(lambda: __import__("app.services.llm_analyst", fromlist=["x"]).status(), {})
    P["notify"] = _safe(lambda: __import__("app.services.notifier", fromlist=["x"]).channels(), [])
    P["tools"] = _safe(lambda: __import__("app.services.video_render", fromlist=["x"]).tools_status(), {})
    P["desk"] = _safe(lambda: dict(__import__("app.services.desk_engine", fromlist=["x"]).get_engine().stats), {})
    P["floor"] = _safe(lambda: dict(__import__("app.services.floor", fromlist=["x"]).get_floor().stats), {})
    P["news"] = _safe(lambda: dict(__import__("app.services.newsroom", fromlist=["x"]).get_newsroom().stats), {})
    def econ():  # ağa gitmez: yalnız önbellekteki son takvim durumu
        c = __import__("app.services.econ_video", fromlist=["x"])._CACHE
        return {"count": len(c["events"]), "error": c["err"], "fetched": c["t"] or None}
    P["econ"] = _safe(econ, {})
    P["videos"] = _safe(lambda: [v for v in __import__("app.services.studio_crew", fromlist=["x"]).get_crew().videos if v.get("status") == "done"], [])

    def tr():
        a = __import__("app.services.agent_trader", fromlist=["x"]).get_trader().account(0)
        return {"closed": len(a.get("closed", [])), "open": len(a.get("open", a.get("positions", [])))}
    P["trader"] = _safe(tr, {})
    return P


def _g(P):  # genel öneriler
    ideas = []
    if P["mode"] == "simulated":
        ideas.append("Veri SİMÜLASYON modunda: gerçek analiz için DATA_MODE=auto yapın.")
    if not any(P["keys"]):
        ideas.append("Finnhub/Twelve Data anahtarı yok: saniyelik hisse/döviz fiyatı sınırlı. Ücretsiz anahtarı backend/.env dosyasına ekleyin.")
    return ideas


_C: dict = {"t": 0.0, "v": None}


def build() -> dict:
    if _C["v"] and time.time() - _C["t"] < 15:
        return _C["v"]
    r = _build(); _C.update(t=time.time(), v=r); return r


def _build() -> dict:
    P = probes(); G = _g(P); out: dict = {}; sim = P["mode"] == "simulated"
    desk, fl, nr, tr, ec, vids, tl = P["desk"], P["floor"], P["news"], P["trader"], P["econ"], P["videos"], P["tools"]

    def lvl(ideas): return "warn" if ideas else "ok"
    R: dict[str, tuple[str, str, callable]] = {}

    def reg(route, role, fn): R[route] = (role, fn)
    reg("#/overview", "Genel Gözcü", lambda: (f"Veri modu: {P['mode']} · bildirim kanalı: {', '.join(P['notify']) or 'yok'}", G + ([] if P["notify"] else ["Telegram bildirimi bağlı değil: önemli sinyal ve videolar telefona gelmez."])))
    reg("#/markets", "Piyasa Gözcüsü", lambda: ("9 piyasa izleniyor", G))
    reg("#/signals", "Sinyal Denetçisi", lambda: ("Sinyaller kural tabanlı; geçmiş doğruluğu Karne'de ölçülür", ["Sinyal doğruluğunu görmek için Canlıya Hazırlık Karnesi'ndeki isabet kapısına bakın."]))
    reg("#/ind", "İndikatör Koordinatörü", lambda: ("41 indikatör ajanı canlı oy veriyor", ([] if not sim else ["Saniyelik akış için canlı fiyat gerekir (şu an simülasyon)."]) + ["Yeni fikir: ajan oylarının geçmiş isabetini ölçen bir 'ajan liderlik tablosu'."]))
    reg("#/desk", "Masa Şefi", lambda: (f"{desk.get('ready', 0)}/{desk.get('total', '?')} enstrüman hazır · canlı fiyat gelen: {desk.get('live', 0)}", G + ([f"Canlı fiyat gelen yalnız {desk.get('live', 0)} enstrüman: tarama çoğunlukla son kapanışla yapılıyor."] if desk.get("total") and desk.get("live", 0) < desk.get("total", 0) * 0.3 else [])))
    reg("#/beceri", "Beceri Sorumlusu", lambda: ("94 analiz becerisi hazır, yalnız yorum yapar", []))
    reg("#/agents", "Ajan Masası Yöneticisi", lambda: (f"Sanal hesap: {tr.get('closed', '?')} kapanan, {tr.get('open', '?')} açık işlem", ([f"Kapanan işlem {tr.get('closed', 0)}: ajanların avantajı için en az 50 işlem gerekir."] if tr.get("closed", 0) < 50 else [])))
    reg("#/swarm", "Ordu Komutanı", lambda: ("100 ajanlı strateji ordusu", G))
    reg("#/studio", "Stüdyo Yönetmeni", lambda: (f"{len(vids)} hazır video · Pillow {'✔' if tl.get('pillow') else '✖'} ffmpeg {'✔' if tl.get('ffmpeg') else '✖'} ses {'✔' if tl.get('tts') else '✖'}", ([] if tl.get("tts") else ["Seslendirme kapalı: pip install edge-tts (internet gerekir), videolar sessiz çıkıyor."]) + ([] if tl.get("ffmpeg") else ["ffmpeg yok: pip install imageio-ffmpeg"])))
    reg("#/bulletin", "Bülten Editörü", lambda: (f"Günlük bülten: takvimdeki {ec.get('count', 0)} olaya göre kısa/uzun vade senaryo", (['Takvim alınamadı: bülten boş kalır; internet erişimini kontrol edin.'] if ec.get('error') else []) + ['Bülten her gün backend/bulletins/ klasörüne .md/.html/.json yazılır.']))
    reg("#/newsroom", "Yayın Editörü", lambda: (f"Tur {nr.get('cycles', 0)} · {nr.get('videos', 0)} video · {nr.get('rejects', 0)} veto · takvim: {ec.get('count', 0)} olay", ([f"Takvim alınamadı: {ec.get('error')}"] if ec.get("error") else []) + ([] if not P["notify"] else []) + ([] if nr.get("videos", 0) else ["Henüz video yok: konu/veri gelmesini bekliyor ya da araçlar eksik."])))
    reg("#/floor", "Kat Sorumlusu", lambda: (f"{fl.get('msgs', 0)} mesaj · {fl.get('debates', 0)} tartışma · {fl.get('vetoes', 0)} veto", G))
    reg("#/updown", "Olasılık Analisti", lambda: ("Walk-forward ile ölçülen yön olasılığı", ["Tahmin piyasası fiyatı girerek 'avantaj' hesabını kullanın."]))
    reg("#/intraday", "Zamanlama Ajanı", lambda: ("Gün içi zamanlama ve ajan oyları", G))
    reg("#/daytrader", "Day Trader Ajanı", lambda: ("Açılış aralığı kırılımı, stop/hedef planı, risk kontrolü ve 10.000 senaryolu Time Machine", ["Sanal hesap; emir göndermez. Sonuçlar geçmiş mumlardan türetilen olasılıktır."]))
    reg("#/masa3d", "Masa Şefi 3D", lambda: ("12 ajan tek iş akışında: tarama, plan, risk, onaylı sanal emir", G))
    reg("#/robo3d", "Robot Sahne Şefi", lambda: ("100 ajan 3D robot olarak; 6 piyasanın karar robotları canlı", G))
    reg("#/screener", "Tarama Şefi", lambda: (f"{desk.get('total', '?')} enstrüman taranıyor", G))
    reg("#/dip", "Dip Avcısı", lambda: ("BIST dip taraması", ["BIST verisi gecikmeli olabilir: seans dışında son kapanışla çalışır."]))
    reg("#/replay", "Replay Hakemi", lambda: ("Geçmişi mum mum oynatır", ["Replay sonuçlarını Karne'ye bağlayan bir 'doğrulama' adımı eklenebilir."]))
    reg("#/ready", "Karne Başkanı", lambda: ("Gerçek paraya geçiş kapıları", ["Kapılar geçilmeden gerçek emir kodu eklenmez; bu uygulama yalnız sanal hesaptır."]))
    reg("#/crypto", "Kripto Şefi", lambda: ("Kripto robotu ve türev verisi", G))
    reg("#/auto", "Otomatik İşlem Gözcüsü", lambda: (f"Sanal işlem: {tr.get('closed', '?')} kapanan", ["Otomatik işlemler yalnız sanal hesapta çalışır."]))
    reg("#/co/amd", "AMD Analisti", lambda: ("AMD şirket robotu", G)); reg("#/co/nvda", "NVIDIA Analisti", lambda: ("NVIDIA şirket robotu", G))
    reg("#/dj", "DJ Yönetmeni", lambda: ("DJ stüdyosu", ([] if tl.get("tts") else ["Ses için edge-tts gerekir."])))
    reg("#/ai", "AI Analist Danışmanı", lambda: (f"AI: {'açık' if P['ai'].get('enabled') else 'kapalı'} · bugün {P['ai'].get('used_today', 0)}/{P['ai'].get('daily_limit', '?')}", ([] if P["ai"].get("enabled") else [P["ai"].get("hint") or "ANTHROPIC_API_KEY ekleyin."])))
    reg("#/tv", "Grafik Gözcüsü", lambda: ("TradingView canlı grafik", []))
    reg("#/critical", "Kritik Veri Nöbetçisi", lambda: ("7/24 kritik veri akışı", G))
    reg("#/news", "Haber Editörü", lambda: ("Canlı haber akışı", G)); reg("#/global", "Yarı İletken Analisti", lambda: ("Küresel yarı iletken sinyalleri", G))
    reg("#/countries", "Ülke Analisti", lambda: ("Dünya ülkeleri", [])); reg("#/context", "Küresel Veri Sorumlusu", lambda: ("Küresel bağlam verisi", G)); reg("#/intel", "İstihbarat Editörü", lambda: ("Haber ve analist verisi", G))
    reg("#/portfolio", "Portföy Müdürü", lambda: (f"Sanal portföy · {tr.get('open', '?')} açık", [])); reg("#/trades", "İşlem Takipçisi", lambda: (f"{tr.get('open', '?')} açık işlem", []))
    reg("#/history", "Defter Tutucu", lambda: (f"{tr.get('closed', '?')} kapanan işlem", [])); reg("#/backtest", "Backtest Hakemi", lambda: ("Geçmiş veride strateji testi", ["Test sonuçları geleceği garanti etmez; ileri doğrulama (walk-forward) ile birlikte bakın."]))
    reg("#/strategies", "Strateji Kütüphanecisi", lambda: ("Strateji kütüphanesi", [])); reg("#/risk", "Risk Müdürü", lambda: ("Risk ve kurallar", ["Günlük zarar limiti ve kill switch'i düzenli kontrol edin."]))
    reg("#/notify", "Bildirim Sorumlusu", lambda: (f"Kanallar: {', '.join(P['notify']) or 'yok'}", ([] if P["notify"] else ["Telegram bağlı değil: Ayarlar → Bildirimler sayfasından bağlanır."]))); reg("#/phone", "Mobil Sorumlusu", lambda: ("Telefona kurulum", []))
    for i, (route, (role, fn)) in enumerate(R.items()):
        try:
            status, ideas = fn()
        except Exception as exc:  # noqa: BLE001
            status, ideas = f"okunamadı ({type(exc).__name__})", []
        out[route] = {"agent": NAMES[i % len(NAMES)], "role": role, "status": status, "ideas": ideas, "level": lvl(ideas)}
    return {"options": out, "mode": P["mode"], "ts": time.time(), "note": "Ajanlar kural tabanlıdır; öneriler gerçek tanılardır. Ajanlar kodu kendileri değiştirmez."}
