import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.services import notifier, public_channel as P, telegram_link as tl
from tests.test_telegram_link import TOKEN, chan, link, tg  # noqa: F401

TZ = "Europe/Istanbul"
ROWS = [("Bitcoin", 90000.0, 1.2, 1.5, "$"), ("Altın", 4000.0, -.4, .7, "$")]


def at(*a):
    return datetime(*a, tzinfo=ZoneInfo(TZ)).timestamp()


def two(tg):
    link(tg)
    tg["updates"] = [chan(), chan(-1002, title="Ders")]
    tl.choose_public("-1002")


def to(tg, c):
    return [x["text"] for x in tg["sent"] if x["chat_id"] == c and "text" in x]


def test_lessons_never_name_a_direction(tg):
    two(tg); tl.set_contact("@gorilhoca")
    for i in range(len(P.LESSONS)):
        t = P.lesson_text(i)
        assert not P.DIRECTION.search(t), t
        assert tl.NOTE in t and "@gorilhoca" in t and len(t) < 1500
    for bad in ("🟢 BUY 0,10 lot Altın", "Goril: SELL", "Hemen al", "Goril sinyali", "SHORT"):
        with pytest.raises(tl.TgError):
            P.send(bad)
    assert len(to(tg, "-1002")) == 1                 # yalnız karşılama


def test_trades_stay_private(tg):
    two(tg); n = notifier.Notifier()
    n.deliver("🟢 BUY 0,10 lot Altın"); n.deliver("özet", quiet=True)
    assert len(to(tg, "-1002")) == 1 and any("BUY" in t for t in to(tg, "-1001"))
    tl.swap(); n.deliver("🔴 SELL Bitcoin")
    assert "SELL" in to(tg, "-1002")[-1] and tl.public() == "-1001"


def test_schedule_once_and_after_restart(tg):
    two(tg); live = lambda: ROWS
    assert P.PublicDesk().tick(live, at(2027, 1, 3, 18, 59), TZ) == []          # pazar, ders saatinden önce
    a = P.PublicDesk().tick(live, at(2027, 1, 3, 19, 0), TZ)
    assert len(a) == 1 and P.LESSONS[0][0] in a[0]
    b = P.PublicDesk().tick(live, at(2027, 1, 3, 21, 0), TZ)                     # yeniden başladı: ders tekrar gitmez, fiyat gider
    assert len(b) == 1 and "Bitcoin: 90.000" in b[0] and "Goril:" not in b[0]
    assert P.PublicDesk().tick(live, at(2027, 1, 3, 21, 30), TZ) == []
    assert P.LESSONS[1][0] in P.PublicDesk().tick(live, at(2027, 1, 10, 20, 0), TZ)[0]
    assert P.PublicDesk().tick(lambda: [], at(2027, 1, 11, 9, 0), TZ) == []      # veri yoksa mesaj yok
    assert len(P.PublicDesk().tick(live, at(2027, 1, 11, 9, 5), TZ)) == 1


def test_failed_send_is_retried(tg):
    two(tg); d = P.PublicDesk(); t0 = at(2027, 1, 11, 9, 0)
    tg["fail"] = (403, {"ok": False})
    with pytest.raises(tl.TgError):
        d.tick(lambda: ROWS, t0, TZ)
    tg["fail"] = None
    assert d.tick(lambda: ROWS, t0 + 60, TZ) == [] and len(d.tick(lambda: ROWS, t0 + 301, TZ)) == 1


def test_rules(tg):
    with pytest.raises(tl.TgError):
        tl.choose_public("-1002")
    link(tg)
    with pytest.raises(tl.TgError, match="BUY"):
        tl.choose_public("-1001")
    assert P.PublicDesk().tick(lambda: ROWS, time.time(), TZ) == []
    two(tg)
    for bad in ("ali", "a b c d e", "<b>gorilhoca"):
        with pytest.raises(tl.TgError):
            tl.set_contact(bad)
    assert tl.set_contact("https://t.me/gorilhoca")["contact"] == "gorilhoca"
    assert P.send_lesson()["title"] == P.LESSONS[0][0] and P.send_lesson().get("again")
    tl.load(tg["store"]); assert tl.public() == "-1002"
    tl.drop_public(); assert not tl.public() and tl.creds()[1] == "-1001"
    two(tg); tl.choose("-1002"); assert not tl.public()                         # aynı kanal iki iş yapmaz
    tl.unlink(); assert not tl.public()


def test_open_main_channel_is_flagged(tg):
    link(tg); assert tl.view()["main_open"] is False
    tg["open"] = {"-1001"}; tl.check_main(); assert tl.view()["main_open"] is True
    tg["updates"] = [chan(), chan(-1002, title="Ders")]; tl.choose_public("-1002"); assert tl.view()["main_open"] is True
    tl.swap(); assert tl.view()["main_open"] is False
    from app.services import backup
    assert "-1001" not in __import__("json").dumps(backup.export(tg["store"]))
