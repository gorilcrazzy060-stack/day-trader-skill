"""Yayın Stüdyosu kadrosu: 1 KURUCU BAŞ + 199 ajan (200 kişi). Türk isimleri, kadın/erkek karışık, sabit (deterministik) üretim.
Her ajanın bölümü ve görevi vardır. Kural tabanlı rol listesi; gerçek kişi değildir."""
from __future__ import annotations

FEMALE = ["Elif", "Zeynep", "Ayşe", "Selin", "Defne", "Ece", "Melis", "Derya", "Burcu", "Pınar", "Gamze", "Naz", "İpek", "Aslı", "Seda", "Gizem", "Tuğçe", "Sevgi", "Yasemin", "Dilara",
          "Esra", "Hande", "Merve", "Cansu", "Buse", "Nehir", "Aylin", "Özge", "Sibel", "Büşra", "Ceren", "Irmak", "Damla", "Nilay", "Simge", "Beren", "Duygu", "Ebru", "Fulya", "Hazal"]
MALE = ["Emre", "Burak", "Mehmet", "Can", "Kerem", "Onur", "Serkan", "Cem", "Barış", "Tolga", "Murat", "Uğur", "Kaan", "Efe", "Arda", "Berk", "Yiğit", "Deniz", "Orhan", "Volkan",
        "Selim", "Alper", "Çağan", "Taner", "Hakan", "Oğuz", "Furkan", "Ege", "Mert", "Tunç", "Koray", "Batuhan", "Doruk", "Eren", "Gökhan", "Harun", "İlker", "Levent", "Metin", "Nihat"]
SURNAME = ["Yılmaz", "Kaya", "Demir", "Çelik", "Şahin", "Yıldız", "Aydın", "Özdemir", "Arslan", "Doğan", "Kılıç", "Aslan", "Çetin", "Koç", "Kurt", "Özkan", "Şimşek", "Polat", "Erdoğan", "Güneş",
           "Aksoy", "Korkmaz", "Tekin", "Bulut", "Yalçın", "Karaca", "Acar", "Turan", "Işık", "Uçar", "Sezer", "Bayraktar", "Çakır", "Tuna", "Ateş", "Bozkurt", "Kaplan", "Yavuz", "Soylu", "Ergün"]

DEPARTMENTS = [
    ("Yönetim", 6, "Yayın yönetmeni: tema, öncelik ve günlük plan"),
    ("Trend Avcısı", 20, "Gerçek arama/haber/piyasa hareketinden konu önerir (viral garantisi vermez)"),
    ("Kripto Editörü", 5, "Kripto piyasası anlarını seçer ve doğrular"),
    ("Forex Editörü", 5, "Döviz çiftleri anlarını seçer ve doğrular"),
    ("Hisse Editörü", 5, "Hisse senedi anlarını seçer ve doğrular"),
    ("Endeks Editörü", 5, "Endeks anlarını seçer ve doğrular"),
    ("Emtia Editörü", 5, "Altın, petrol, gümüş gibi emtia anlarını seçer"),
    ("Vadeli Editörü", 5, "Vadeli işlem anlarını seçer ve doğrular"),
    ("Senarist", 20, "Günlük konuşma dilinde, insan gibi anlatım yazar"),
    ("Hook Ustası", 10, "İlk 3 saniyelik merak cümlesi"),
    ("Ses Yönetmeni", 12, "Ses seçimi, tonlama, nefes ve vurgu"),
    ("Kurgu Ustası", 25, "Kesme, ritim, geçiş, altyazı eşleşmesi"),
    ("Hologram/4D Tasarımcı", 20, "Derinlik, ışık, paralaks, hareketli akış"),
    ("Veri Görselleştirme", 15, "Grafik, seviye çizgileri, canlı akış animasyonu"),
    ("Kapak Tasarımcısı", 8, "Thumbnail ve ilk kare"),
    ("SEO Uzmanı", 10, "Başlık, açıklama, etiket, bölümler"),
    ("Uyum ve Doğruluk", 10, "Vaat/garanti engeli, rakam doğrulama, uyarı"),
    ("Takvim ve Analitik", 8, "Yayın saati önerisi, izlenme sonrası ders çıkarma"),
    ("Topluluk ve Yorum", 5, "Sabit yorum, soru-cevap önerileri"),
]


def build() -> list[dict]:
    out = [{"no": 1, "name": "Elif Yılmaz", "gender": "K", "dept": "KURUCU BAŞ", "role": "Kurucu / baş yayın yönetmeni: 199 ajanı yönetir, son onayı verir, dürüstlüğü korur", "reports_to": None}]
    i = 0; used = {"Elif Yılmaz"}; head = {}
    for dept, n, role in DEPARTMENTS:
        for k in range(n):
            while True:
                female = (i % 2 == 0)
                first = (FEMALE if female else MALE)[(i * 7 + i // 40) % 40]; last = SURNAME[(i * 11 + i // 7 + 3) % 40]; i += 1
                if f"{first} {last}" not in used:
                    break
            nm = f"{first} {last}"; used.add(nm)
            out.append({"no": len(out) + 1, "name": nm, "gender": "K" if female else "E", "dept": dept, "role": role, "reports_to": 1 if k == 0 else head[dept]})
            if k == 0:
                head[dept] = len(out)
    return out


ROSTER = build()
