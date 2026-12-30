import pytest

from app.services import kanal_video as K, public_channel as P, telegram_link as tl
from tests.test_public_channel import TZ, at, two
from tests.test_telegram_link import link, tg  # noqa: F401

NOW = at(2026, 12, 30, 10, 40)
vids = lambda tg: [x for x in tg["sent"] if "caption" in x]  # noqa: E731


@pytest.fixture(autouse=True)
def files(monkeypatch):
    monkeypatch.setattr(K, "_get", lambda n: b"0000ftypisom")


def test_each_video_goes_once_and_only_to_public(tg):
    link(tg); assert K.tick(NOW) is None
    two(tg)
    for _ in range(len(K.VIDEOS) + 1):                                    # her seferinde yeniden başlamış sunucu
        P.PublicDesk().tick(lambda: [], NOW, TZ)
    got = vids(tg)
    assert [x["chat_id"] for x in got] == ["-1002"] * len(K.VIDEOS) and len({x["caption"] for x in got}) == len(K.VIDEOS)
    assert all("Bilgi amaçlıdır." in x["caption"] and not P.DIRECTION.search(P._URL.sub("", x["caption"])) and tl.NOTE not in x["caption"] for x in got)


def test_new_link_edits_the_caption_once(tg, monkeypatch):
    two(tg); real = tl.call
    monkeypatch.setattr(tl, "call", lambda m, *a, **k: real(m, *a, **k) and {"message_id": 7})
    for _ in K.VIDEOS:
        K.tick(NOW)
    assert "tiktok.com" in vids(tg)[0]["caption"] and "youtube.com" in vids(tg)[0]["caption"] and "BHs1W2lO5B8" in vids(tg)[3]["caption"]
    K.tick(NOW); assert len(vids(tg)) == len(K.VIDEOS)                # değişen yoksa dokunulmaz
    monkeypatch.setattr(K, "VIDEOS", (*K.VIDEOS[:3], (*K.VIDEOS[3][:6], K.YT + "shorts/yeni"), *K.VIDEOS[4:]))
    K.tick(NOW); K.tick(NOW)
    assert len(vids(tg)) == len(K.VIDEOS) + 1 and vids(tg)[-1]["message_id"] == "7" and "shorts/yeni" in vids(tg)[-1]["caption"]


def test_refused_is_retried_unknown_is_not(tg, monkeypatch):
    two(tg); tg["fail"] = (429, {"ok": False})
    with pytest.raises(tl.TgError):
        K.tick(NOW)
    tg["fail"] = None; assert "Bitcoin" in K.tick(NOW)
    real = tl.call
    monkeypatch.setattr(tl, "call", lambda *a, **k: (_ for _ in ()).throw(tl.TgError("ulaşılamadı")))
    with pytest.raises(tl.TgError):
        K.tick(NOW)
    monkeypatch.setattr(tl, "call", real); assert "2027" in K.tick(NOW)
    assert K.tick(K.TILL) is None


def test_failed_download_is_retried(tg, monkeypatch):
    two(tg)
    monkeypatch.setattr(K, "_get", lambda n: (_ for _ in ()).throw(OSError()))
    tg["fail"] = (400, {"ok": False})                     # bağlantıyla alamadı, sunucu da indiremedi
    with pytest.raises(tl.TgError):
        K.tick(NOW)
    assert not tl.marks().get("kanal_video") and not vids(tg)


def test_links_message_goes_once(tg):
    two(tg)
    for _ in range(3):
        P.PublicDesk().tick(lambda: [], NOW, TZ)
    got = [x for x in tg["sent"] if "t.me/CRZGRLA" in x.get("text", "")]
    assert len(got) == 1 and got[0]["chat_id"] == "-1002"
