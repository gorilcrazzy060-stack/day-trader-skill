import os
os.environ.setdefault("DATA_MODE", "simulated")
import json
from datetime import datetime, timezone

import pytest

from app.services import econ_alert as A, notifier, telegram_link as tl
from app.storage.docstore import MemoryDocStore

FED = "The Committee decided to {} percent, in support of the Federal Reserve's dual mandate."
T = datetime(2026, 12, 9, 19, 0, tzinfo=timezone.utc).timestamp()


def e(title, ts=T, cur="USD", imp="High", f="", p=""):
    return {"ts": ts, "title": title, "country": cur, "ctry": {"USD": "ABD", "GBP": "İngiltere"}.get(cur, cur), "impact": imp, "forecast": f, "previous": p, "actual": ""}


@pytest.fixture
def tg(monkeypatch):
    out = []
    monkeypatch.setattr(tl, "_store", MemoryDocStore())
    n = notifier.Notifier(); monkeypatch.setattr(notifier, "_N", n)
    monkeypatch.setattr(n, "deliver", lambda t, png=None: out.append(t) or {"telegram": "ok"})
    monkeypatch.setattr(A, "_fed_at", 0.0); A._tries.clear()
    monkeypatch.setattr(A, "_get", lambda *a: "")
    monkeypatch.setattr(A, "_tf", {"at": 0.0, "day": None, "next": (2020, 1, 1), "last": None})
    return out


def cal(monkeypatch, rows):
    monkeypatch.setattr(A.ev, "events", lambda force=False: {"events": rows, "error": None})


@pytest.mark.parametrize("txt,want", [
    ("raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4", (4, 4.25, 1, 25)),
    ("raise the target range for the federal funds rate by 1/4 percentage pointto 3-3/4to 4", (3.75, 4, 1, 25)),          # Eylül 2026 sayfasındaki yazım
    ("maintain the target range for the federal funds rate at 3&#8209;1/2 to 3&#8209;3/4", (3.5, 3.75, 0, None)),
    ("lower the target range for the federal funds rate by 1/2 percentage point, to 4-3/4 to 5", (4.75, 5, -1, 50))])
def test_fed_statement(txt, want):
    r = A.parse_fed("<p>" + FED.format(txt) + "</p>")
    assert (r["lo"], r["hi"], r["way"], r["bp"]) == want


def test_unknown_fed_text_never_invents_a_number():
    assert A.parse_fed("<p>The Committee discussed inflation of 2 to 3 percent.</p>") is None
    t = A.fed_text({"page": "x", "link": "https://www.federalreserve.gov/a.htm"}, None)
    assert "federalreserve.gov/a.htm" in t and "%" not in t


def test_fed_messages_day_hour_and_decision(tg, monkeypatch):
    cal(monkeypatch, [e("Federal Funds Rate", f="4.25%", p="4.00%"), e("FOMC Statement"), e("FOMC Press Conference", T + 1800)])
    A.tick(T - 30 * 3600); assert not tg
    A.tick(T - 20 * 3600); A.tick(T - 19 * 3600); assert len(tg) == 1 and "20 saat sonra: Fed faiz kararı" in tg[0]
    A.tick(T - 3000); A.tick(T - 2900); assert len(tg) == 2
    assert "50 dakika sonra" in tg[1] and "beklenti %4,25, önceki %4,00" in tg[1] and "bugün 22:00" in tg[1] and "Sonuç açıklanınca" in tg[1]
    link = A.FED + "/newsevents/pressreleases/monetary20261209a.htm"
    rss = f"<rss><item><title>Federal Reserve issues FOMC statement</title><link><![CDATA[{link}]]></link><pubDate><![CDATA[Wed, 9 Dec 2026 19:00:00 GMT]]></pubDate></item></rss>"
    monkeypatch.setattr(A, "_get", lambda u, d=None: rss if u.endswith(".xml") else FED.format("raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4"))
    A.tick(T + 20); A.tick(T + 40); A.tick(T + 1000)
    assert len(tg) == 3 and "25 baz puan ARTIRDI" in tg[2] and "%4,00 ile %4,25" in tg[2] and "beklendiği gibi" in tg[2]
    assert all(t.endswith("Goril sinyali") and "tavsiye" not in t.lower() for t in tg)


def test_old_fed_statement_is_not_news(tg, monkeypatch):
    cal(monkeypatch, [])
    monkeypatch.setattr(A, "_get", lambda u, d=None: f"<item><title>FOMC statement</title><link>{A.FED}/x</link><pubDate>Wed, 9 Dec 2026 19:00:00 GMT</pubDate></item>")
    A.tick(T + 4 * 3600); assert not tg


def series(v):
    return json.dumps({"Results": {"series": [{"seriesID": k, "data": [{"year": y, "period": m, "value": x} for y, m, x in r]} for k, r in v.items()]}})


def test_cpi_result_waits_for_the_new_month(tg, monkeypatch):
    cal(monkeypatch, [e("CPI m/m", f="0.1%", p="0.3%"), e("CPI y/y", f="3.6%", p="3.7%"), e("CPI y/y", cur="GBP", f="3.0%")])
    old = {"CUSR0000SA0": [("2026", "M10", "337.476"), ("2026", "M09", "336.298")], "CUUR0000SA0": [("2026", "M10", "337"), ("2025", "M10", "-")]}
    monkeypatch.setattr(A, "_get", lambda u, d=None: series(old) if u == A.BLS else "")
    A.tick(T + 25); assert not tg                                       # eski ay yeni veri diye yazılmaz
    new = {"CUSR0000SA0": [("2026", "M11", "337.196"), *old["CUSR0000SA0"]], "CUUR0000SA0": [("2026", "M11", "336.9"), ("2025", "M11", "325.0")]}
    monkeypatch.setattr(A, "_get", lambda u, d=None: series(new) if u == A.BLS else "")
    A.tick(T + 30); assert not tg                                       # sıradaki deneme 60. saniyede
    A.tick(T + 61); A.tick(T + 130)
    assert len(tg) == 1 and "Enflasyon (aylık): -%0,1, beklentinin altında" in tg[0] and "Enflasyon (yıllık): %3,7, beklentinin üstünde" in tg[0] and "İngiltere" not in tg[0]


def test_jobs_numbers():
    r = [{"year": "2026", "period": "M11", "value": "159209"}, {"year": "2026", "period": "M10", "value": "159215"}]
    assert A.compute(r, "diff", T, 1) == "-6K" and A.val("-6K") == "-6 bin" and A.compute(r[1:], "diff", T, 1) is None
    assert A.compute([{"year": "2026", "period": "M10", "value": "7739"}], "mn", T, 2) == "7.74M"
    assert A.compute([{"year": "2026", "period": "M12", "value": "4.3"}], "level", datetime(2027, 1, 8, 13, 30, tzinfo=timezone.utc).timestamp(), 1) == "4.3%"
    assert A.outcome(e("Unemployment Rate", f="4.2%"), "4.3%")[1][0].startswith("🟢 BUY: Altın")


def test_failed_send_is_retried_and_noise_is_skipped(tg, monkeypatch):
    cal(monkeypatch, [e("GDP m/m", cur="CAD"), e("BOJ Gov Ueda Speaks", cur="JPY"), e("Richmond Manufacturing Index", imp="Medium")])
    A.tick(T - 1000); assert not tg
    cal(monkeypatch, [e("Core PCE Price Index m/m", f="0.2%", p="0.3%")])
    n = notifier.get_notifier(); ok = n.deliver
    n.deliver = lambda t: {"telegram": "hata"}; assert A.tick(T - 1000) == []
    n.deliver = ok; assert len(A.tick(T - 980)) == 1 and "Sonuç açıklanınca" not in tg[0]      # ücretsiz resmî kaynağı yok: söz verilmez


# --------------------------------------------------------------- TCMB
P = "Para Politikası Kurulu (Kurul), politika faizi olan bir hafta vadeli repo ihale faiz oranının {} karar vermiştir. Kurul ayrıca, borç verme faiz oranını yüzde 41’den yüzde 40’a indirmiştir."


def duyuru(txt, day="21 Ocak 2027", title="Faiz Oranlarına İlişkin Basın Duyurusu (2027-03)"):
    return f"<html><head><title>TCMB - {title}</title></head><body><nav>5 Mart 2020</nav><p>Sayı: 2027-03</p><p>{day}</p><p>{P.format(txt)}</p></body></html>"


def ppk(rows_):
    return "<table>" + "".join(f'<tr><td><a href="/x/basin/{n[:4]}/duy{n}">{a}</a></td><td>{b}</td></tr>' if n else f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b, n in rows_) + "</table>"


@pytest.fixture
def tcmb(monkeypatch):
    monkeypatch.setattr(A, "_tc", {"at": 0.0, "day": None, "meet": {2027: [(2027, *d) for d in A.PPK_2027]}, "rate": "", "skip": set()})
    site = {"home": "", 2027: ppk([(f"{g} 2027", "28 Ocak 2027", None) for g in ("21 Ocak", "18 Mart", "22 Nisan", "10 Haziran")]),
            2026: ppk([("22&nbsp;Ekim 2026", "30 Ekim 2026", "2026-45"), ("10 Aralık 2026", "17 Aralık 2026", "2026-53")]), "2026-53": duyuru("yüzde 36’da sabit tutulmasına", "10 Aralık 2026")}

    def get(u, d=None):
        if u == A.TCMB + "/":
            return site["home"]
        k = u.rsplit("/", 1)[1].removeprefix("duy")
        return site.get(int(k) if k.isdigit() else k, "")
    monkeypatch.setattr(A, "_get", get)
    return site


@pytest.mark.parametrize("txt,want", [("yüzde 36’da sabit tutulmasına", (36, 36, 0)), ("yüzde 38’den yüzde 37’ye indirilmesine", (38, 37, -1)), ("yüzde 42,5'ten yüzde 46'ya yükseltilmesine", (42.5, 46, 1)),
                                      ("yüzde 39,5’ten yüzde 38’e indirilmesine", (39.5, 38, -1))])
def test_tcmb_statement(txt, want):
    r = A.parse_tcmb(duyuru(txt))
    assert (r["old"], r["new"], r["way"]) == want


def test_tcmb_text_that_does_not_fit_is_not_guessed():
    for t in ("gözden geçirilmesine", "yüzde 36’dan yüzde 37’ye indirilmesine"):
        assert A.parse_tcmb(duyuru(t)) is None
    assert "%" not in A.tcmb_text({"page": duyuru("gözden geçirilmesine"), "link": "https://www.tcmb.gov.tr/a"})


def test_tcmb_day_hour_and_decision(tg, tcmb, monkeypatch):
    cal(monkeypatch, [])
    t = datetime(2027, 1, 21, 11, 0, tzinfo=timezone.utc).timestamp()          # 14.00 Türkiye
    A.tick(t - 40 * 3600); assert not tg and A._tc["rate"] == "36%" and A.src["tcmb"] == "ok"
    A.tick(t - 20 * 3600); A.tick(t - 19 * 3600)
    assert len(tg) == 1 and "20 saat sonra: TCMB faiz kararı" in tg[0] and "beklenti %36, şu an %36" in tg[0]
    A.tick(t - 3000); assert len(tg) == 2 and "bugün 14:00" in tg[1] and "Sonuç açıklanınca" in tg[1]
    A.tick(t + 5); assert len(tg) == 2
    tcmb["home"] = '<a href="/x/Basin/2027/DUY2027-04"></a><a href="/x/Basin/2027/DUY2027-03"></a>'
    tcmb["2027-04"] = duyuru("yüzde 1’de sabit tutulmasına", title="Para Politikası Kurulu Toplantı Özeti (2027-04)")       # karar değil, özet
    tcmb["2027-03"] = duyuru("yüzde 36’dan yüzde 34,5’e indirilmesine")
    for k in (30, 60, 90, 5000):
        A.tick(t + k)
    assert len(tg) == 3 and "150 baz puan İNDİRDİ" in tg[2] and "Politika faizi: %34,5" in tg[2] and "Önceki: %36" in tg[2] and tg[2].endswith("Goril sinyali")


def test_old_tcmb_decision_is_not_news_and_outage_does_not_stop_fed(tg, tcmb, monkeypatch):
    cal(monkeypatch, [])
    tcmb["home"] = '<a href="/x/Basin/2027/DUY2027-03"></a>'; tcmb["2027-03"] = duyuru("yüzde 36’da sabit tutulmasına")
    A.tick(datetime(2027, 1, 22, 11, 0, tzinfo=timezone.utc).timestamp()); assert not tg
    monkeypatch.setattr(A, "tcmb_latest", lambda now: 1 / 0)
    A.tick(datetime(2027, 1, 23, 11, 0, tzinfo=timezone.utc).timestamp()); assert A.src["tcmb"] == "ZeroDivisionError" and A.src["fed"] == "ok"


def test_next_meeting_is_always_listed(tg, tcmb, monkeypatch):
    now = datetime(2027, 1, 4, tzinfo=timezone.utc).timestamp()
    cal(monkeypatch, [e("GDP q/q", now + 3600 * i, f="1%") for i in range(1, 9)])
    g = A._next(now); assert len(g) == 7 and g[-1]["tcmb"] and g[-1]["title"] == "TCMB faiz kararı"


# --------------------------------------------------------------- Türkiye enflasyonu
def bulten(period, date, y, m, nxt, old, w=("arttı", "arttı")):
    c = f"<strong>Tüketici fiyat endeksi (TÜFE) yıllık %{y} {w[0]}, aylık %{m} {w[1]}</strong>\r\n<br>TÜFE gıdada yıllık %31,50 arttı <strong>Bu konu ile ilgili bir sonraki haber bülteninin yayımlanma tarihi: {nxt}</strong>"
    return {"id": 1, "date": date + "T10:00:00", "title": "Tüketici Fiyat Endeksi", "period": period, "content": c, "previousPresses": [{"url": f"/tr/press/{old}"}]}


@pytest.fixture
def tuik(tg, monkeypatch):
    monkeypatch.setattr(A, "_tf", {"at": 0.0, "day": None, "next": (2027, 1, 4), "last": None})
    monkeypatch.setattr(A, "_tcmb", lambda *a: [])
    cal(monkeypatch, [])
    api = {"press/latest": [{"name": "Yurt Dışı Üretici Fiyat Endeksi", "url": "/tr/press/5"}], "indicators": [{"title": "Tüketici Fiyat Endeksi", "pressUrl": "/tr/press/58299"}],
           "press/58299": bulten("Kasım 2026", "2026-12-03", "30,08", "1,11", "04 Ocak 2027", 58291)}
    monkeypatch.setattr(A, "_get", lambda u, d=None: json.dumps({"data": api[u.split("/api/tr/")[1]]}) if u.startswith(A.TUIK) else "")
    return api


def test_turkish_inflation_day_hour_and_result(tg, tuik):
    t = datetime(2027, 1, 4, 7, 0, tzinfo=timezone.utc).timestamp()            # 10.00 Türkiye
    A.tick(t - 3 * 86400); assert not tg and A._tf["last"]["year"] == 30.08
    A.tick(t - 20 * 3600); A.tick(t - 3000)
    assert len(tg) == 2 and "Türkiye enflasyonu (TÜFE)" in tg[0] and "Kasım 2026 yıllık %30,08, aylık %1,11" in tg[0] and "bugün 10:00" in tg[1]
    A.tick(t + 20); assert len(tg) == 2                                        # eski ay yeni diye yazılmaz
    tuik["press/latest"].append({"name": "Tüketici Fiyat Endeksi", "url": "/tr/press/60001"})
    tuik["press/60001"] = bulten("Aralık 2026", "2027-01-04", "29,95", "0,80", "03 Şubat 2027", 58299)
    for k in (45, 90, 5000):
        A.tick(t + k)
    assert len(tg) == 3 and "Yıllık: %29,95 (önceki %30,08)" in tg[2] and "Aylık: %0,80 (önceki %1,11)" in tg[2] and "düştü" in tg[2] and tg[2].endswith("Goril sinyali")
    assert A._tf["next"] == (2027, 2, 3)


def test_turkish_inflation_never_guessed(tg, tuik):
    tuik["press/9"] = bulten("Ocak 2027", "2027-02-03", "28,10", "0,40", "03 Mart 2027", 58299, ("arttı", "azaldı"))
    b = A.tufe_bulletin("9"); assert b["month"] == -.4 and "Aylık: -%0,40" in A.tufe_text(b, None) and "önceki" not in A.tufe_text(b, None)
    tuik["press/9"]["content"] = "Metin değişti"
    t = A.tufe_text(A.tufe_bulletin("9"), None); assert "%" not in t and "press/9" in t


def test_turkish_inflation_falls_back_to_central_bank_table(tg, tuik, monkeypatch):
    row = "<tr><td style='x'>{}</td><td>{}</td>\n<td>{}</td></tr>"
    table = [row.format("11-2026", "30.08", "1.11"), row.format("10-2026", "29.77", "2.58")]

    def get(u, d=None):
        if u.startswith(A.TUIK):
            raise A.urllib.request.HTTPError(u, 403, "", {}, None)
        return "".join(table) if "Tuketici" in u else ""
    monkeypatch.setattr(A, "_get", get)
    t = datetime(2027, 1, 4, 7, 0, tzinfo=timezone.utc).timestamp()
    A.tick(t - 86400 * 3); assert not tg and A._tf["next"] == (2027, 1, 4) and A.src["tufe"] == "ok (TCMB; TÜİK HTTPError 403)"
    A.tick(t + 30); assert not tg
    table.insert(0, row.format("12-2026", "31.00", "1.50"))
    A.tick(t + 60); A.tick(t + 90); A.tick(t + 7200)
    assert len(tg) == 1 and "Aralık 2026" in tg[0] and "Yıllık: %31,00 (önceki %30,08)" in tg[0] and "yükseldi" in tg[0] and "Merkez Bankası tablosu" in tg[0]
    assert A._tf["next"] == (2027, 2, 3) and A._cikis(2027, 3) == (2027, 4, 5) and A._cikis(2026, 4) == (2026, 5, 4)


def test_turkish_inflation_late_table_is_still_sent_once(tg, tuik, monkeypatch):
    row = "<tr><td>{}</td><td>{}</td><td>{}</td></tr>"
    table = [row.format("11-2026", "30.08", "1.11")]
    monkeypatch.setattr(A, "_get", lambda u, d=None: "".join(table) if "Tuketici" in u else "{}")
    t = datetime(2027, 1, 4, 7, 0, tzinfo=timezone.utc).timestamp()
    A.tick(t + 7200); A.tick(t + 10 * 3600); assert not tg
    table.insert(0, row.format("12-2026", "31.00", "1.50"))
    for k in (26, 27, 50, 74, 200):
        A.tick(t + k * 3600)
    assert len(tg) == 1 and "Aralık 2026" in tg[0]


# --------------------------------------------------------------- beklenti ve BUY / SELL
ANKET = """Piyasa Katılımcıları Anketi | Aralık 2026
Aralık ayı Para Politikası Kurulu toplantısı için TCMB politika faiz oranı beklentisi yüzde 36,00
Tüketici enflasyonu beklentiniz nedir? (%) 0,79 3,85 2,26 29,93 24,11 24,11 18,58 12,32
İlk Toplantı İkinci Toplantı Üçüncü Toplantı Cari Yıl Sonu 12 Ay Sonrası Gelecek Yıl Sonu 24 Ay Sonrası
36,00 35,00 34,82 36,00 29,23 29,23 23,11"""


def test_survey_is_read_from_its_own_table(monkeypatch):
    d = A.parse_anket(ANKET); k = 2026 * 12 + 11
    assert d == {"ay": k, "m": (.79, 3.85, 2.26), "son": 29.93, "faiz": (36.0, 35.0), "ilk": k}
    monkeypatch.setattr(A, "_pk", {"at": 0.0, **d})
    assert A.tufe_bek(k) == (.79, 29.93) and A.tufe_bek(k + 1) == (3.85, None) and A.tufe_bek(k + 3) == (None, None) and A.tufe_bek(k - 1) == (None, None)
    assert A.faiz_bek(2026, 12) == 36 and A.faiz_bek(2027, 1) == 35 and A.faiz_bek(2027, 3) is None
    assert A.parse_anket(ANKET.replace("Tüketici enflasyonu", "Enflasyon")) is None and A.parse_anket("") is None


@pytest.mark.parametrize("ev_,above,buy,sell", [
    (e("Turkish CPI", cur="TRY"), True, "Dolar/TL", "GARAN"), (e("Turkish CPI", cur="TRY"), False, "GARAN", "Dolar/TL"),
    (e("One-Week Repo Rate", cur="TRY"), True, "", "BIST 100"), (e("One-Week Repo Rate", cur="TRY"), False, "BIST 100", ""),
    (e("CPI m/m"), True, "Dolar", "Altın"), (e("Unemployment Rate"), True, "Altın", "Dolar"), (e("Federal Funds Rate"), False, "Bitcoin", "Dolar"),
    (e("Official Bank Rate", cur="GBP"), True, "GBP/USD", ""), (e("BOJ Policy Rate", cur="JPY"), True, "", "USD/JPY"), (e("Flash Manufacturing PMI", cur="JPY"), True, "", "USD/JPY"), (e("Fed Chair Speaks"), True, "", "")])
def test_buy_sell_directions(ev_, above, buy, sell):
    b, s = A.etki(ev_, above)
    assert buy in b and sell in s and bool(buy) == bool(b) and bool(sell) == bool(s)


def test_result_says_buy_sell_only_against_a_real_expectation():
    b = {"period": "Aralık 2026", "year": 29.6, "month": .6, "src": "TÜİK"}
    t = A.tufe_text(b, None); assert "Beklentinin altında" in t and "🟢 BUY: BIST 100" in t and "Aylık beklenti: %0,79" in t
    assert "Beklendiği gibi" in A.tufe_text({**b, "month": .8}, None) and "BUY" not in A.tufe_text({**b, "month": .8}, None)
    assert "BUY" not in A.tufe_text({**b, "period": "Aralık 2028"}, None)


def test_gorilla_view_uses_real_prices_only(monkeypatch):
    from app.services import agent_desk
    monkeypatch.setattr(A, "_yon", {}); monkeypatch.setattr(A, "_yon_at", 0.0)
    monkeypatch.setattr(agent_desk, "run", lambda m, s, tf: {"simulated": s == "GARAN", "side": "LONG" if s == "XU100" else "SHORT"})
    for i in range(10):
        A.yon_tick(T + i * 91); A.yon_tick(T + i * 91 + 5)
    y = A.yonler({"TRY"}, T + 1000)
    assert y == ["🟢 BUY yönü: BIST 100", "🔴 SELL yönü: AKBNK, EKGYO, Dolar/TL"] and len(A._yon) == 10 and A.yonler({"TRY"}, T + 9 * 3600) == []


@pytest.mark.parametrize("h", ['<a href="/wps/wcm/connect/08/PKA_Rapor.pdf?MOD=AJPERES&amp;C=1">', "<a href='https://www.tcmb.gov.tr/wps/wcm/connect/08/PKA_Rapor.pdf?MOD=AJPERES&amp;C=1'>"])
def test_survey_link_forms(h):
    assert A._anket_link(h) == A.TCMB + "/wps/wcm/connect/08/PKA_Rapor.pdf?MOD=AJPERES&C=1" and A._anket_link("<a href='/x/PKA-Metaveri.pdf'>") is None


def test_survey_failure_keeps_last_expectation(monkeypatch):
    monkeypatch.setattr(A, "_pk", {**A._pk, "at": 0.0}); monkeypatch.setattr(A, "_get", lambda *a, **k: "")
    A._anket([], T); assert A.src["anket"] == "ValueError bağlantı" and A._pk["m"][0] == .79
