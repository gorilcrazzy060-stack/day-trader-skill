"""Ajan kişilikleri: Türk isimleri (kadın/erkek), unvan, ses ve yüz görünümü. Sabit (deterministik) atama.
Bunlar kurgusal, kural tabanlı sunucu/ajan karakterleridir; gerçek kişi değildir. Videoda sunucu olarak görünür."""
from __future__ import annotations

import hashlib

# anahtar -> (ad soyad, cinsiyet K/E, ten, saç rengi, saç tipi, ekstra)
PEOPLE = {
    # --- 6 işlem ajanı
    "spotter": ("Selin Aydın", "K", 0, 1, "uzun", ""), "prior": ("Kerem Yıldız", "E", 1, 0, "kisa", "sakal"), "edge": ("Defne Korkmaz", "K", 2, 2, "topuz", "gozluk"),
    "kelly": ("Barış Çelik", "E", 0, 3, "kisa", ""), "closer": ("Ece Arslan", "K", 1, 0, "kisa", ""), "taker": ("Onur Demir", "E", 2, 1, "kisa", "sakal"),
    # --- Dip Avcısı (BIST dip hisse ajanı)
    "dip": ("Aylin Tan", "K", 1, 2, "kisa", "gozluk"),
    "dip.data": ("Hakan Eren", "E", 0, 1, "kisa", ""), "dip.index": ("Sevgi Ak", "K", 1, 0, "uzun", ""), "dip.deep": ("Taner Kurt", "E", 2, 2, "kisa", "sakal"),
    "dip.rsi": ("Nehir Aslan", "K", 0, 3, "topuz", "gozluk"), "dip.vol": ("Cenk Yurt", "E", 1, 0, "kisa", ""), "dip.turn": ("Buse Sönmez", "K", 2, 1, "uzun", ""),
    "dip.risk": ("Orhan Başar", "E", 0, 2, "kisa", "sakal"), "dip.fund": ("Gül Avcı", "K", 1, 3, "kisa", "gozluk"),
    # --- sunucular (video anlatıcısı)
    "narrator": ("Elif Yılmaz", "K", 1, 1, "uzun", ""), "host_m": ("Emre Kaya", "E", 0, 0, "kisa", ""),
    "host_f2": ("Zeynep Şahin", "K", 0, 2, "topuz", "gozluk"), "host_m2": ("Mert Özdemir", "E", 2, 3, "kisa", "sakal"),
    # --- YouTube ekibi
    "yt.youtube_manager": ("Ayşe Doğan", "K", 1, 0, "topuz", ""), "yt.trend_researcher": ("Cem Aksoy", "E", 0, 1, "kisa", "gozluk"), "yt.idea_generator": ("Naz Kılıç", "K", 0, 2, "uzun", ""),
    "yt.script_writer": ("Tolga Polat", "E", 1, 0, "kisa", ""), "yt.video_creator": ("Melis Erdoğan", "K", 2, 1, "uzun", ""), "yt.voiceover_agent": ("Kaan Güneş", "E", 0, 3, "kisa", ""),
    "yt.thumbnail_creator": ("İpek Tekin", "K", 1, 2, "topuz", "gozluk"), "yt.seo_optimizer": ("Murat Bulut", "E", 1, 1, "kisa", "sakal"), "yt.publisher": ("Gizem Yalçın", "K", 0, 0, "uzun", ""),
    "yt.comment_manager": ("Efe Karaca", "E", 2, 0, "kisa", ""), "yt.analytics_agent": ("Pınar Acar", "K", 1, 1, "kisa", "gozluk"), "yt.growth_agent": ("Arda Turan", "E", 0, 2, "kisa", ""),
    # --- TikTok ekibi
    "tt.tiktok_manager": ("Dilara Işık", "K", 0, 1, "uzun", ""), "tt.trend_agent": ("Berk Uçar", "E", 1, 0, "kisa", ""), "tt.viral_idea_agent": ("Irmak Sezer", "K", 2, 3, "uzun", ""),
    "tt.script_agent": ("Yiğit Bayraktar", "E", 0, 1, "kisa", "sakal"), "tt.video_agent": ("Aslı Çakır", "K", 1, 2, "topuz", ""), "tt.audio_agent": ("Volkan Tuna", "E", 2, 0, "kisa", ""),
    "tt.visual_effects_agent": ("Damla Ateş", "K", 0, 0, "uzun", "gozluk"), "tt.hashtag_agent": ("Doruk Bozkurt", "E", 1, 3, "kisa", ""), "tt.publishing_agent": ("Hande Kaplan", "K", 1, 1, "topuz", ""),
    "tt.comment_agent": ("Eren Yavuz", "E", 0, 2, "kisa", ""), "tt.analytics_agent": ("Simge Soylu", "K", 2, 0, "uzun", ""), "tt.monetization_agent": ("Levent Ergün", "E", 1, 1, "kisa", "gozluk"),
}
TITLES = {"dip": "Dip Hisse Avcısı", "spotter": "Keşif Analisti", "prior": "Olasılık Analisti", "edge": "Avantaj Analisti", "kelly": "Risk Yöneticisi", "closer": "Kapanış Analisti", "taker": "Karar Sorumlusu",
          "narrator": "Piyasa Sunucusu", "host_m": "Piyasa Sunucusu", "host_f2": "Piyasa Sunucusu", "host_m2": "Piyasa Sunucusu"}
HOSTS = ["narrator", "host_m", "host_f2", "host_m2"]
SKIN = [(244, 206, 178), (226, 176, 140), (190, 134, 98)]
HAIR = [(40, 28, 22), (92, 58, 34), (22, 22, 26), (140, 96, 52)]
# edge-tts'te Türkçe yalnızca iki sinir sesi var: kadın Emel, erkek Ahmet. Kişiyi ayırmak için hız ve ton farkı verilir.
VOICE = {"K": "tr-TR-EmelNeural", "E": "tr-TR-AhmetNeural"}


def get(key: str) -> dict:
    """key: 'spotter', 'narrator', 'yt.script_writer' ... Bilinmeyen anahtar için sabit karma ile kişi üretir."""
    p = PEOPLE.get(key)
    if p is None:
        h = hashlib.md5(key.encode()).digest(); names = list(PEOPLE.values()); p = names[h[0] % len(names)]
    name, g, skin, hair, style, extra = p
    h = hashlib.md5(key.encode()).digest()
    rate = 12 + h[1] % 9 if g == "E" else 14 + h[1] % 9      # yüzde: akıcı, hevesli tempo
    pitch = 2 + (h[2] % 4)
    return {"key": key, "name": name, "first": name.split()[0], "gender": g, "title": TITLES.get(key, key.split(".")[-1].replace("_", " ").title()), "skin": SKIN[skin % 3], "hair": HAIR[hair % 4],
            "style": style, "extra": extra, "voice": VOICE[g], "rate": f"+{rate}%", "pitch": f"{pitch:+d}Hz"}


def host_for(sym: str, t: float = 0.0) -> dict:
    """Sembole göre sunucu seç (aynı sembol hep aynı yüz olmasın diye saat de karışır)."""
    h = int(hashlib.md5(f"{sym}{int(t // 3600)}".encode()).hexdigest(), 16)
    return get(HOSTS[h % len(HOSTS)])


def greeting(host: dict, name: str) -> str:
    return f"Merhaba, ben {host['first']}. {name} için grafiğe birlikte bakalım."


def farewell(host: dict) -> str:
    return "Takipte kalın, bir sonraki videoda görüşürüz."


def moodize(host: dict, chg_pct: float) -> dict:
    """Piyasa durumuna göre ses: yükselişte daha hevesli ve tiz, düşüşte biraz daha ciddi ama yine akıcı."""
    r = int(host["rate"].strip("+%")); pt = int(host["pitch"].replace("Hz", "").replace("+", ""))
    if chg_pct >= 1.5: r, pt, joy = r + 8, pt + 3, 1.0
    elif chg_pct >= 0.3: r, pt, joy = r + 4, pt + 1, 0.7
    elif chg_pct <= -1.5: r, pt, joy = r + 2, pt - 2, 0.1
    else: joy = 0.4
    return {**host, "rate": f"+{max(0, min(r, 35))}%", "pitch": f"{max(-6, min(pt, 8)):+d}Hz", "joy": joy}


def greeting_mood(host: dict, name: str, chg_pct: float) -> str:
    f = host["first"]
    if chg_pct >= 1.5: return f"Merhaba, ben {f}! {name} bugün hareketli, hemen grafiğe bakalım!"
    if chg_pct >= 0.3: return f"Selam, ben {f}! {name} yukarı bakıyor, birlikte inceleyelim!"
    if chg_pct <= -1.5: return f"Merhaba, ben {f}. {name} sert düştü, neler oluyor hemen bakalım."
    return f"Selam, ben {f}! {name} sakin görünüyor, ama detaylarda ilginç şeyler var."
