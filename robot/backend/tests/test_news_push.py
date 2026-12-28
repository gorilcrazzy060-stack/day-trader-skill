from app.services import news_push as N, notifier, sade_kanal as S, telegram_link as tl
from tests.test_whatsapp import Mem

T = 1798459000.0


def it(title, ts=T - 60, src="Bloomberg HT", link=None):
    return {"title": title, "ts": ts, "source": src, "link": link or "https://x.test/" + str(abs(hash(title)))}


def test_filter_and_duplicates():
    assert N.wanted("ALTIN FİYATLARI YÜKSELDİ") and N.wanted("Yen, Temmuz ayından beri en düşük seviyesinde") and N.wanted("Fed faizi indirdi")
    assert all(map(N.wanted, ("BIST 100 rekor kırdı", "NVIDIA hisseleri düştü", "FAİZ kararı", "Altın geriledi", "Avrupa'da işsizlik arttı")))
    assert not N.wanted("Milyon dolarlık mirası iki oyuncuya kaldı") and not N.wanted("Bakanlık baskı altında") and not N.wanted("Made with Europe çağrısı")
    assert not N.wanted("Z kuşağı kısa iznini tercih etti") and not N.wanted("Altın fiyatları: gram altın ne kadar oldu?")
    a = [it("Merkez Bankası faizi sabit tuttu"), it("Merkez Bankası faizi sabit bıraktı", T - 90, "Dünya"), it("Oil prices jump", src="CNBC"), it("Petrol eski haber", T - 12000), it("Petrol&#39;de yükseliş", T - 100)]
    got, m = N.pick(a, {}, T)
    assert [x["title"] for x in got] == ["Merkez Bankası faizi sabit tuttu", "Petrol'de yükseliş"]
    assert N.pick(a, m, T + 20)[0] == []


def test_paced_and_survives_restart(monkeypatch):
    monkeypatch.setattr(tl, "_store", Mem())
    t = N.tick([it("Borsa rekor kırdı")], T); assert "Borsa rekor kırdı\nBloomberg HT: https://x.test/" in t
    two = [it("Borsa rekor kırdı"), it("Dolar güne yükselişle başladı", T + 50)]
    assert N.tick(two, T + 60) is None
    assert "Dolar" in (x := N.tick(two, T + 901)) and "Borsa" not in x
    s = S.plain(t); assert s.startswith("Canlı haberler, ") and "📰" not in s and "goril" not in s.lower()


def test_goes_to_both_bots_silently(monkeypatch):
    monkeypatch.setattr(tl, "_store", Mem()); monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    monkeypatch.setattr(notifier, "ready", lambda: True); monkeypatch.setattr(N, "tick", lambda items: "📰 Canlı haberler\n\nDolar")
    n = notifier.Notifier(); n._maybe_news(); n._maybe_news(); assert len(n._queue) == 1 and n._queue[0]["quiet"]
    monkeypatch.setattr(tl, "want", lambda: {**tl.WANT, "haber": False}); n._news_at = 0; n._maybe_news(); assert len(n._queue) == 1
