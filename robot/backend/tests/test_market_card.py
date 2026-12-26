import io

import pytest

from app.services import agent_desk, market_card as C, telegram_link as tl


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(tl, "creds", lambda: ("t", "-1"))
    monkeypatch.setattr(tl, "call", lambda m, **k: out.append((m, k)))
    C._sent.clear()
    return out


@pytest.mark.parametrize("name", list(C.rows()))
def test_every_row_sends_its_own_picture(sent, name):
    from PIL import Image
    C.send(name); C.send(name)                      # üst üste dokunuş tek resim
    assert len(sent) == 1
    m, k = sent[0]
    assert m == "sendPhoto" and k["caption"].split(":")[0].endswith(name) and "SİMÜLASYON" in k["caption"] and len(k["caption"]) < 1024
    assert Image.open(io.BytesIO(k["file"][3])).size == (C.W, C.H)


def test_buy_picture_has_levels_and_failure_can_be_retried(sent, monkeypatch):
    r = agent_desk.run("crypto", "BTC/USDT", "1h"); r.update(go=True, side="SHORT")
    next(a for a in r["agents"] if a["id"] == "closer")["metrics"].update(stop=r["price"] * 1.02, target=r["price"] * .95)
    monkeypatch.setattr(agent_desk, "run", lambda *a: r)
    ok = tl.call
    monkeypatch.setattr(tl, "call", lambda m, **k: (_ for _ in ()).throw(tl.TgError("x")))
    with pytest.raises(tl.TgError):
        C.send("Kripto")
    monkeypatch.setattr(tl, "call", ok); C.send("Kripto")
    t = sent[0][1]["caption"]; assert t.startswith("🔴 Kripto") and "kararı: SAT" in t and "TP: " in t and "SL: " in t


def test_needs_link_and_known_name(sent, monkeypatch):
    with pytest.raises(ValueError):
        C.send("Tahvil")
    monkeypatch.setattr(tl, "creds", lambda: ("", ""))
    with pytest.raises(tl.TgError, match="bağla"):
        C.send("Forex")


def test_multipart_body():
    b, kind = tl._form({"chat_id": "-1", "caption": "Şu an"}, ("photo", "a.png", "image/png", b"\x89PNG\r\n"))
    mark = kind.split("boundary=")[1].encode()
    assert b.startswith(b"--" + mark) and b.endswith(b"\r\n--" + mark + b"--\r\n") and "Şu an".encode() in b and b"\r\n\r\n\x89PNG\r\n" in b
