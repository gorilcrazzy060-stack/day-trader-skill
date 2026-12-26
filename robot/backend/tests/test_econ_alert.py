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
    assert A.outcome(e("Unemployment Rate", f="4.2%"), "4.3%")[1].startswith("dolar zayıflayabilir")


def test_failed_send_is_retried_and_noise_is_skipped(tg, monkeypatch):
    cal(monkeypatch, [e("GDP m/m", cur="CAD"), e("BOJ Gov Ueda Speaks", cur="JPY"), e("Richmond Manufacturing Index", imp="Medium")])
    A.tick(T - 1000); assert not tg
    cal(monkeypatch, [e("Core PCE Price Index m/m", f="0.2%", p="0.3%")])
    n = notifier.get_notifier(); ok = n.deliver
    n.deliver = lambda t: {"telegram": "hata"}; assert A.tick(T - 1000) == []
    n.deliver = ok; assert len(A.tick(T - 980)) == 1 and "Sonuç açıklanınca" not in tg[0]      # ücretsiz resmî kaynağı yok: söz verilmez
