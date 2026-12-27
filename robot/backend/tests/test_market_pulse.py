from app.services import econ_alert, market_pulse as P, notifier, telegram_link as tl
from app.services.ticker import get_ticker
from tests.test_telegram_link import link, tg  # noqa: F401

T = 1798333200.0        # 27 Aralık 2026 04:00 Türkiye
TZ = "Europe/Istanbul"


def tk(now, btc=100.0, gold=None):
    d = {"crypto:BTC/USDT": [btc, 1.234, now]}
    return d | ({"commodities:GC=F": [gold, -.5, now]} if gold else {})


def test_move_alert_once_then_measures_again():
    p = P.Pulse()
    assert p.moves(tk(T), T) == [] and p.moves(tk(T + 600, 101.4), T + 600) == []
    (name, px, ch, mins, _), = p.moves(tk(T + 1200, 101.6), T + 1200)
    assert (name, px, round(ch, 2), mins) == ("Bitcoin", 101.6, 1.6, 20)
    assert p.moves(tk(T + 1230, 101.7), T + 1230) == []                              # aynı hareket tekrar yazılmaz
    assert round(p.moves(tk(T + 1800, 100.0), T + 1800)[0][2], 2) == -1.67           # ters hareket ayrı haber


def test_slow_move_and_stale_price_are_silent():
    p = P.Pulse()
    assert not any(p.moves(tk(T + i * 1800, 100 + i * .7), T + i * 1800) for i in range(8))   # saatte %1,4: sert değil
    assert P.Pulse().live(tk(T), T + 600) == []                                      # bayat fiyat canlı diye yazılmaz


def test_hourly_list_once_and_text(monkeypatch):
    monkeypatch.setattr(econ_alert, "_yon", {"Bitcoin": (T, "LONG"), "Altın": (T - 9000, "SHORT")})
    p = P.Pulse()
    (got,), slot = p.tick(tk(T, 65000.5, 2650.0), T, None, TZ)
    assert slot == "2026-12-27/4" and got[1] is True                                 # gece sessiz
    assert "📊 Piyasalar şu an, 04:00" in got[0] and "🟢 Bitcoin: 65.000,50 $ (+%1,23), Goril: BUY" in got[0]
    assert "🔴 Altın: 2.650,00 $ (-%0,50)\n" in got[0] and "http" not in got[0]       # eski yön yazılmaz
    assert p.tick(tk(T + 60), T + 60, slot, TZ)[1] is None
    (day,), _ = P.Pulse().tick(tk(T + 6 * 3600), T + 6 * 3600, slot, TZ)
    assert day[1] is False and "Öbür piyasalar şu an kapalı" in day[0]
    assert P.Pulse().tick({}, T, None, TZ) == ([], None)                             # fiyat yoksa mesaj yok, saat harcanmaz


def test_goes_to_channel_and_switch(tg, monkeypatch):  # noqa: F811
    link(tg); k = len(tg["sent"]); n = notifier.Notifier()
    monkeypatch.setattr(notifier.time, "time", lambda: T)
    monkeypatch.setattr(get_ticker(), "ticks", tk(T))
    n._maybe_pulse(); n._flush()
    assert len(tg["sent"]) == k + 1 and tg["sent"][-1]["text"].startswith("📊 Piyasalar") and tg["sent"][-1]["disable_notification"] == "true"
    m = notifier.Notifier(); m._maybe_pulse(); assert not m._queue                   # yeniden başlayınca aynı saat tekrar gitmez
    tl.set_want({"piyasa": False}); tl.mark(piyasa=None); m = notifier.Notifier(); m._maybe_pulse(); assert not m._queue
