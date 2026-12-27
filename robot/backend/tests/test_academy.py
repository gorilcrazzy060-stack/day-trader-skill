import os

os.environ.setdefault("DATA_MODE", "simulated")
import pytest

from app.services import academy as A, backup, lot_desk as L, telegram_link as TL
from app.services.notifier import Notifier
from app.storage.docstore import MemoryDocStore
from tests.test_lot_desk import desk  # noqa: F401


def test_fee_ledger():
    st = MemoryDocStore(); s = A.add(st, "  Örnek   Öğrenci ", "", 5000)
    assert s["name"] == "Örnek Öğrenci" and s["package"] == "Temel eğitim"
    A.pay(st, 1, 2000.10); A.pay(st, "1", 1000)
    v = A.view(st)["students"][0]
    assert (v["paid"], v["left"]) == (3000.10, 1999.90)
    with pytest.raises(ValueError):
        A.pay(st, 1, 1999.91)
    A.unpay(st, 1); assert A.view(st)["left"] == 2999.90
    A.lesson(st, 1, "lot"); A.lesson(st, 1, "lot"); assert A.view(st)["students"][0]["done"] == ["lot"]
    A.remove(st, 1); assert A.view(st)["students"] == [] and A.add(st, "Yeni", "x", 0)["id"] == 2


@pytest.mark.parametrize("fee", [-1, None, "abc", float("nan"), float("inf"), 1e12])
def test_bad_fee(fee):
    with pytest.raises(ValueError):
        A.add(MemoryDocStore(), "Ali", "", fee)


def test_unknown_student_and_lesson():
    st = MemoryDocStore(); A.add(st, "Ali", "", 10)
    for f in (lambda: A.pay(st, 9, 1), lambda: A.lesson(st, 1, "yok"), lambda: A.remove(st, 9), lambda: A.add(st, " ", "", 1), lambda: A.unpay(st, 1)):
        with pytest.raises(ValueError):
            f()


def test_lesson_trade_is_not_sent_to_channel(desk, monkeypatch):  # noqa: F811
    t, k, _, _ = desk
    monkeypatch.setattr("app.services.terminal.get_terminal", lambda: t)
    a = L.open_trade(t, k, "btc", "buy", .1, 99_000, 102_000, "a", lesson="1")
    b = L.open_trade(t, k, "btc", "buy", .1, 99_000, 102_000, "b")
    n = Notifier(); text = lambda p: n._text({"lot": True, "id": p["id"], "what": "open"})
    assert text(a) is None and "BUY" in text(b) and "lesson" not in b
    A.add(t.store, "Ali", "", 1); assert A.view(t.store)["students"][0]["trades"] == 1


def test_students_are_in_backup():
    assert "student" in backup.KINDS and "student" in backup.COUNTERS


def test_note_only_on_directional_posts():
    assert TL.noted("🟢 BUY 0,10 lot\nGoril sinyali", 1024).endswith("\n" + TL.NOTE)
    assert TL.noted("Piyasalar şu an", 1024) == "Piyasalar şu an"
    assert len(TL.noted("BUY " + "x" * 2000, 1024)) <= 1024 and TL.noted("BUY " + "x" * 2000, 1024).endswith(TL.NOTE)
    assert TL.noted(TL.noted("SELL", 1024), 1024).count(TL.NOTE) == 1
