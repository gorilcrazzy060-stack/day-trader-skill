import pytest

from app.services import telegram_link as tl, yayin_kanal as Y
from tests.test_public_channel import two
from tests.test_telegram_link import tg  # noqa: F401

E = """<entry><id>yt:video:{i}</id><yt:videoId>{i}</yt:videoId><title>Borsa saatleri ⏰ #shorts</title><link rel="alternate" href="https://www.youtube.com/shorts/{i}"/>
<published>{d}+00:00</published><media:group><media:description>Piyasa ne zaman hareketlenir?

Yoruma yaz 👇

Bilgi amaçlıdır.

#borsa #fed</media:description></media:group></entry>"""
XML = lambda *v: ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">' + "".join(E.format(i=i, d=d) for i, d in v) + "</feed>").encode()  # noqa: E731
OLD, A, B = ("eski", "2026-12-30T08:15:05"), ("aaa", "2026-12-30T13:00:05"), ("bbb", "2026-12-30T16:30:05")


@pytest.fixture(autouse=True)
def feed(monkeypatch):
    s = {"xml": XML(OLD)}; monkeypatch.setattr(Y, "_read", lambda: s["xml"]); Y._AT["t"] = 0
    return s


def out(tg):
    return [x["text"] for x in tg["sent"] if x["chat_id"] == "-1002" and "🎬" in x.get("text", "")]


def test_new_video_goes_once_with_links(tg, feed):
    two(tg); t = Y.START + 9000
    assert Y.tick(t) is None and not out(tg)                      # eski video gitmez
    feed["xml"] = XML(B, A, OLD)
    for i in range(1, 6):
        Y.tick(t + i * 200)
    a, b = out(tg)
    assert "shorts/aaa" in a and "shorts/bbb" in b                # eskiden yeniye
    assert a.startswith("🎬 Borsa saatleri ⏰\n") and Y.TIKTOK in a and "#" not in a and a.count(Y.END) == 1 and a.endswith(Y.END) and tl.NOTE not in a


def test_errors(tg, feed, monkeypatch):
    two(tg); t = Y.START + 9000; feed["xml"] = b"<bozuk"
    assert Y.tick(t) is None and Y.ST["hata"]
    feed["xml"] = XML(A); tg["fail"] = (429, {"ok": False})
    with pytest.raises(tl.TgError):
        Y.tick(t + 200)
    tg["fail"] = None; assert Y.tick(t + 400) and len(out(tg)) == 1 and not Y.ST["hata"]


def test_known_file_goes_as_video_and_past_only_if_still_live(tg, feed):
    two(tg); t = Y.START + 9000
    raw = XML(("0PNpJPwzV8A", "2026-12-29T21:00:05"), A).decode().replace("Borsa saatleri ⏰ #shorts", "Stop nedir? 🦍 #shorts", 1).replace("Bilgi amaçlıdır.", "Bilgi amaçlıdır, yatırım tavsiyesi değildir.", 1)
    feed["xml"] = raw.encode(); Y.tick(t); Y.tick(t + 200); Y.tick(t + 400)
    v = [x for x in tg["sent"] if "video" in x]
    assert len(v) == 1 and v[0]["chat_id"] == "-1002" and Y.FILES["Stop nedir? 🦍"] in v[0]["video"] and len(v[0]["caption"]) < 1000
    assert "/video/7724834618771393812" in v[0]["caption"] and "tavsiye" not in v[0]["caption"] and v[0]["caption"].endswith(Y.END)
    assert len(out(tg)) == 1                                      # dosyası bilinmeyen: önizlemeli yazı


def test_no_app_link_and_planned_video_goes_once(tg, feed):
    two(tg); t0, title, _, link = Y.PLAN[0]
    assert Y.tick(t0 - 60) is None
    Y._AT["t"] = 0; assert title in Y.tick(t0 + 5)
    feed["xml"] = XML(("yyy", "2026-12-30T13:30:00"), OLD).decode().replace("Borsa saatleri ⏰ #shorts", title + " #shorts", 1).encode()
    for i in range(1, 5):
        Y.tick(t0 + 5 + i * 200)                                  # sonradan YouTube'a da çıkarsa ikinci kez gitmez
    v = [x for x in tg["sent"] if "video" in x]
    assert len(v) == 1 and Y.FILES[title] in v[0]["video"] and link in v[0]["caption"] and not out(tg)
    m = Y.message({"id": "x", "title": "A", "url": "u", "text": f"Merhaba\nhttps://{Y.APP}/app/\nTikTok: x\nBilgi amaçlıdır."})
    assert Y.APP not in m and "Merhaba" in m and m.count("TikTok") == 1 and all(p[1] in Y.FILES for p in Y.PLAN)
