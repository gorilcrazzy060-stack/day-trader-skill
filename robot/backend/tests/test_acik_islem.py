import pytest

from app.execution import paper_trading as pt
from app.services import acik_islem as A, notifier, sade_kanal as S, telegram_link as tl
from tests.test_public_channel import two
from tests.test_telegram_link import dec, tg  # noqa: F401


@pytest.fixture(autouse=True)
def now_start(monkeypatch):
    monkeypatch.setattr(A, "START", 10)


def out(tg):
    return [x for x in tg["sent"] if x["chat_id"] == "-1002"][1:]


def run(n):
    for _ in range(4):
        for q in n._acik._q:
            q["due"] = 0
        n._acik.flush()


def test_open_and_close_go_public_with_picture(tg):
    two(tg); n = notifier.Notifier(); s = tg["store"]
    p = pt.open_position(s, dec()); d = {"what": "open", "id": p["id"], "ts": p["opened_ts"]}
    assert n._acik.add(d) and not n._acik.add(d); run(n)
    a = out(tg)[0]
    assert a["caption"].startswith("BUY BTC/USDT") and "TP:" in a["caption"] and a["caption"].endswith(A.NOTE)      # caption: resimli mesaj
    assert "Goril" not in a["caption"] and tl.NOTE not in a["caption"]
    p = pt.close_position(s, p["id"], 90.0, "stop-loss"); n._acik.add({"what": "close", "id": p["id"], "ts": p["closed_ts"]}); run(n)
    assert "SL oldu" in out(tg)[1]["caption"] and len(out(tg)) == 2       # zararla kapanan da gider


def test_restart_sends_missed_once_and_retries(tg):
    two(tg); pt.open_position(tg["store"], dec()); n = notifier.Notifier(); n._catch_up()
    tg["fail"] = (403, {"ok": False}); [q.update(due=0) for q in n._acik._q]; n._acik.flush()
    assert not out(tg) and A.ST["hata"] and A.ST["sirada"] == 1
    tg["fail"] = None; run(n); assert len(out(tg)) == 1 and not A.ST["hata"]
    n = notifier.Notifier(); n._catch_up(); assert not n._acik._q


def test_nothing_without_public_channel_or_before_start(tg, monkeypatch):
    from tests.test_telegram_link import link
    link(tg); n = notifier.Notifier(); d = {"what": "open", "id": "x", "ts": 20}
    assert not n._acik.add(d)
    two(tg); assert not n._acik.add({**d, "ts": 8}) and n._acik.add(d)
