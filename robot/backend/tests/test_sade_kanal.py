import json
import re
import time

import pytest

from app.execution import paper_trading as pt
from app.services import notifier, sade_kanal as S, telegram_link as tl
from tests.test_telegram_link import chan, dec, link, tg  # noqa: F401

T2 = "987654321:" + "B" * 35


def two(tg):
    S._Q.clear(); S._LAST.clear()
    link(tg)
    tg["tokens"] = [T2]; tg["updates"] = [chan(), chan(-1005, title="İşlemler")]
    S.connect(f"Use this token: {T2}"); S.choose("-1005")


def to(tg):
    return [x.get("text") or x["caption"] for x in tg["sent"] if x["chat_id"] == "-1005"]


def go(n, d):
    ok = n._sade.add(d)
    for q in S._Q:
        q["due"] = 0
    n._sade.flush()
    return ok


P = {"symbol": "XAUUSD", "name": "Altın", "entry": 100.0, "stop": 95.0, "target": 110.0, "qty": 2.0, "exit": 110.0, "pnl": 20.0}


@pytest.mark.parametrize("side,word,why,end", [("long", "BUY", "hedef", "TP oldu"), ("short", "SELL", "stop-loss", "SL oldu"), (1, "BUY", "Hedefe ulaştı", "TP oldu"), (-1, "SELL", "Zaman stopu", "İşlem kapandı"), ("long", "BUY", "manuel: ali", "İşlem kapandı")])
def test_plain_text(monkeypatch, side, word, why, end):
    a, b = S.text("open", {**P, "side": side}), S.text("close", {**P, "side": side, "reason": why})
    assert a.startswith(f"{word} XAUUSD (Altın)\nİşlem açıldı\n\nTutar: 200,00 $\n") and "Giriş: 100,00\nTP: 110,00\nSL: 95,00\n" in a and "Sanal hesap" in a
    up = word == "BUY"; assert f"TP gelirse: {'+' if up else '-'}20,00 $\nSL gelirse: {'-' if up else '+'}10,00 $" in a
    assert b.split("\n")[1] == end and "Sonuç: +20,00 $ (+%10,00)" in b
    for t in (a, b):
        assert not re.search("goril|robot|ajan|ali", t, re.I) and not re.search("[\U0001F000-\U0001FFFF\u2600-\u27BF]", t)
    monkeypatch.delenv("NOTIFY_IN_SIMULATED", raising=False); assert S.text("open", {**P, "side": side, "sim": True}) is None


def test_trade_goes_to_both_channels_each_with_own_bot(tg):
    two(tg); n = notifier.Notifier(); s = tg["store"]
    p = pt.open_position(s, dec()); d = {"what": "open", "id": p["id"], "ts": p["opened_ts"]}
    assert go(n, d) and not go(n, d)
    assert len(to(tg)) == 2 and to(tg)[1].startswith("BUY BTC/USDT (Bitcoin)")
    assert {x["_tok"] for x in tg["sent"] if x["chat_id"] == "-1005"} == {T2} and T2 not in {x["_tok"] for x in tg["sent"] if x["chat_id"] == "-1001"}
    n.handle({"type": "fill", "data": d}); n._queue[0]["due"] = 0; n._flush()
    assert "Goril sinyali" in [x["text"] for x in tg["sent"] if x["chat_id"] == "-1001"][-1]
    p = pt.close_position(s, p["id"], 110.0, "hedef"); go(n, {"what": "close", "id": p["id"], "ts": p["closed_ts"]})
    assert "TP oldu" in to(tg)[-1]


def test_missed_trades_after_restart_and_retry(tg):
    two(tg); s = tg["store"]; p = pt.open_position(s, dec()); n = notifier.Notifier(); n._catch_up()
    tg["fail"] = (403, {"ok": False}); [q.update(due=0) for q in S._Q]; n._sade.flush()
    assert len(to(tg)) == 1 and S.view()["error"] and len(S._Q) == 1
    tg["fail"] = None; S._Q[0]["due"] = 0; n._sade.flush()
    assert len(to(tg)) == 2 and not S.view()["error"]
    n = notifier.Notifier(); n._catch_up(); assert not S._Q                 # aynı işlem ikinci kez gitmez
    assert p["id"]


def test_rules_and_token_stays_inside(tg):
    link(tg)
    with pytest.raises(tl.TgError): S.connect("yok")
    with pytest.raises(tl.TgError, match="ana kanalda"): S.connect(tl.creds()[0])
    with pytest.raises(tl.TgError): S.chats()
    two(tg)
    with pytest.raises(tl.TgError, match="ana bot"): S.choose("-1001")
    with pytest.raises(tl.TgError, match="işlem kanalın"): tl.choose_public("-1005")
    assert T2 not in json.dumps(notifier.get_notifier().snapshot(), default=str)
    from app.services import backup
    assert "meta" not in backup.KINDS
    d = S.durum(); assert d["adim"] == "bagli" and not {"987654321", "İşlemler", "goril_bot"} & set(re.findall(r"[\w]+", json.dumps(d, ensure_ascii=False)))
    S.unlink(); assert S.durum()["adim"] == "bot yok" and not S.linked() and tl.creds()[1] == "-1001"


def test_same_news_plain_words(tg):
    two(tg); n = notifier.Notifier()
    lst = "📊 Piyasalar şu an, 14:00\n\n🟢 Bitcoin: 48.265 $ (+%1,20), Goril: BUY\n🔴 Altın: 3.613,66 $ (-%0,40)\n\nYüzde, günlük değişimdir.\n\nGoril sinyali"
    n.deliver(lst); n.deliver(lst); n._sade.flush()                                # yeniden deneme ikinci mesaj doğurmaz
    n.deliver("🏦 Fed faizi 25 baz puan İNDİRDİ\n\nOlası etki:\n🟢 BUY: Altın\n🔴 SELL: Dolar\n\nGoril grafiklerde şu an ne görüyor:\n🟢 BUY yönü: Bitcoin\n\nGoril sinyali"); n._sade.flush()
    a, b = to(tg)[1:]
    assert "Bitcoin: 48.265 $ (+%1,20), yön: BUY" in a and "BUY: Altın" in b and "Grafiklerde şu an:\nBUY yönü: Bitcoin" in b
    for t in (a, b):
        assert "goril" not in t.lower() and not re.search("[\U0001F000-\U0001FFFF\u2600-\u27BF]", t)
    assert any("Goril sinyali" in x.get("text", "") for x in tg["sent"] if x["chat_id"] == "-1001")


def test_every_picture_draws(monkeypatch):
    import io
    from PIL import Image
    monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    from app.services import agent_desk, market_feed
    e = float(market_feed.get_frame("crypto", "BTC/USDT", "15m", 96).c[-1])
    p = {"market": "crypto", "symbol": "BTC/USDT", "name": "Bitcoin", "side": 1, "qty": 1, "plan": e, "entry": e, "stop": e * .99, "target": e * 1.2, "exit": e * 1.01, "pnl": e * .01, "reason": "hedef"}
    for w in ("open", "plan", "close"):
        assert Image.open(io.BytesIO(S.picture(w, p))).size == (1080, 1000)
    assert Image.open(io.BytesIO(S.picture("open", {**p, "entry": 1.0, "stop": .9, "target": 1.2}))).size == (1080, 520)      # veri kopuksa çizgi yok
    t, png = S.card(agent_desk.run("crypto", "BTC/USDT", "1h"), None)
    assert t.split(" ")[0] in ("BUY", "SELL") and png
    r = agent_desk.run("crypto", "BTC/USDT", "1h")
    for sd, w in (("LONG", "BUY"), ("SHORT", "SELL")):                             # onay yoksa da yön söylenir, işlem açılmadığı yazılır
        t = S.card({**r, "side": sd, "go": False}, None)[0]; assert t.startswith(w + " ") and "işlem açılmadı (" in t
    pos = {"side": "long", "entry": 1.0, "stop": .9, "target": 1.2}
    with monkeypatch.context() as m:
        m.setattr(S, "own_chat", lambda: True)
        assert "onay" not in S.card({**r, "side": "SHORT", "go": False}, None)[0] and "İşlem açık" in S.card(r, pos)[0]
    for up, dn, w in ((60, 40, "BUY"), (40, 60, "SELL")):
        t = S.card({**r, "side": "FLAT", "go": False, "series": {**r["series"], "aroon_up": [up], "aroon_down": [dn]}}, None)[0]; assert t.startswith(w + " ") and "Zayıf yön" in t and "TP" not in t
    assert S.picture("step", p) is None


def dm(i=77, name="Ali"):
    return {"message": {"chat": {"id": i, "type": "private", "first_name": name}, "text": "/start"}}


def test_links_itself_after_start(tg, monkeypatch):
    S._Q.clear(); S._AUTO["at"] = 0; link(tg); assert not S.auto()
    tg["tokens"] = [T2]; tg["updates"] = []; S.connect(T2)
    S._AUTO["at"] = 0; assert not S.auto() and not S.linked()                     # kimse başlatmadı
    assert S.durum()["neden"] == "özel 0, kanal 0, ana kanal 0"; tg["tokens"] = []; S._AUTO["at"] = 0; assert not S.auto() and S.durum()["neden"] and T2 not in S.durum()["neden"]; tg["tokens"] = [T2]
    tg["updates"] = [chan(-1005, title="A"), dm(), dm()]
    assert not S.auto(); S._AUTO["at"] = 0; assert S.auto() and S._doc()["chat"] == "77" and S.view()["title"] == "Ali"
    n = notifier.Notifier(); n.deliver("📅 Haber\n\nGoril sinyali"); n._sade.flush()
    assert [x["text"] for x in tg["sent"] if x["chat_id"] == "77"][-1] == "Haber"
    for ups, ok in (([dm(), dm(78, "Veli")], False), ([chan(-1005)], True), ([chan(-1005), chan(-1006)], False), ([chan(-1001)], False)):
        S.unlink(); S.connect(T2); tg["updates"] = ups; S._AUTO["at"] = 0; assert S.auto() is ok, ups
    monkeypatch.setattr(S.tl, "creds", lambda: ("t", "77")); S.unlink(); S.connect(T2); tg["updates"] = [dm()]; S._AUTO["at"] = 0
    assert S.auto()                                                              # ana bot da özel sohbete yazıyorsa numara aynıdır


def test_no_footer_in_own_chat_only(tg):
    two(tg); FEW = "🟢 BUY yönü: Bitcoin\n\nGoril sinyali · Sanal hesap\nGenel bilgidir, yatırım danışmanlığı değildir."
    n = notifier.Notifier(); n.deliver(FEW); n._sade.flush(); assert S.FOOT in to(tg)[-1]
    S.unlink(); S.connect(T2); tg["updates"] = [dm()]; S._AUTO["at"] = 0; S._LAST.clear(); assert S.auto()
    n.deliver(FEW); n._sade.flush()
    assert [x["text"] for x in tg["sent"] if x["chat_id"] == "77"][-1] == "BUY yönü: Bitcoin" and S.own_chat()


def test_every_detail_for_each_desk():
    t = 1798453000.0; sell = {**P, "side": "short", "stop": 105.0, "target": 90.0, "lot": .1, "opened_ts": t}
    a = S.text("open", sell); assert "Miktar: 0,10 lot\nAçılış: 28.12.2026 13:16 (Türkiye saati)" in a and "TP gelirse: +20,00 $\nSL gelirse: -10,00 $" in a
    assert "Şu anki kâr: +9,50 $" in S.text("step", {**sell, "step": 50, "step_px": 95.0, "step_pnl": 9.5})
    for o, c in (("opened_ts", "closed_ts"), ("opened", "ended"), ("opened", "closed")):          # emir masası, mum talebi, ajan masası
        b = S.text("close", {**P, "side": 1, "reason": "stop", "pnl": -5.0, "balance": 99.0, o: t, c: t + 5000})
        assert "Sonuç: -5,00 $" in b and "Süre: 1 sa 23 dk" in b and "Sanal bakiye: 99,00 $" in b
    assert "TRY" in S.text("open", {**P, "side": "long", "currency": "TRY"})


def test_own_chat_and_private_channel_together(tg):
    S._Q.clear(); S._K.clear(); S._LAST.clear(); link(tg); tg["tokens"] = [T2]; tg["updates"] = [dm()]; S.connect(T2); S._AUTO["at"] = 0; assert S.auto() and not S.kanal()
    tg["updates"] = [dm(), chan(-1001)]; S._AUTO["at"] = 0; assert not S.auto()              # ana kanal kendiliğinden bağlanmaz
    tg["updates"] = [dm(), chan(-1009, title="Sinyal")]; S._AUTO["at"] = 0; assert S.auto() and S.kanal() == "-1009" and S.view()["kanal_ad"] == "Sinyal"
    at = lambda c: [x["text"] for x in tg["sent"] if x["chat_id"] == c and "text" in x]
    n = notifier.Notifier(); n.deliver("🟢 BUY yönü: Bitcoin\n\nGoril sinyali · Sanal hesap"); n._sade.flush()
    assert at("77")[-1] == "BUY yönü: Bitcoin" and at("-1009")[-1].startswith("BUY yönü: Bitcoin") and S.FOOT not in at("-1009")[-1]
    p = pt.open_position(tg["store"], dec()); go(n, {"what": "open", "id": p["id"], "ts": p["opened_ts"]})
    got = lambda c: [x for x in tg["sent"] if x["chat_id"] == c][-1]
    assert got("77").get("caption", got("77").get("text")).startswith("BUY BTC/USDT") and got("-1009").get("caption", got("-1009").get("text")).startswith("BUY BTC/USDT")
    S.drop_channel(); S._AUTO["at"] = 0; assert not S.auto() and not S.kanal() and S.own_chat()          # ayrılan kanal geri gelmez
    tl.load(tg["store"]); tl._save(pub="-1010")
    tg["updates"] = [dm(), chan(-1010)]
    with pytest.raises(tl.TgError, match="ders kanal"): S.add_channel("-1010")


def test_channel_failure_never_delays_the_bot(tg, monkeypatch):
    S._Q.clear(); S._K.clear(); S._LAST.clear(); link(tg); tg["tokens"] = [T2]; tg["updates"] = [dm()]; S.connect(T2); S._AUTO["at"] = 0; S.auto()
    tg["updates"] = [dm(), chan(-1009)]; S.add_channel("-1009"); real, sent = S._deliver, []
    def d(doc, t, png, quiet):
        if doc["chat"] == "-1009": raise tl.TgError("Bot bu kanala yazamıyor")
        sent.append(t)
    monkeypatch.setattr(S, "_deliver", d); n = notifier.Notifier()
    n.deliver("bir"); n._sade.flush(); n.deliver("iki"); n._sade.flush()
    assert sent == ["bir", "iki"] and len(S._K) == 2 and S.view()["kanal_hata"] and not S.view()["error"]
    S._K[0]["due"] = 0; monkeypatch.setattr(S, "_deliver", real); n._sade.flush(); assert not S._K and not S.view()["kanal_hata"]


def test_new_channel_gets_todays_messages_one_by_one(tg, monkeypatch):
    from app.services import terminal
    S._Q.clear(); S._K.clear(); S._H.clear(); S._LAST.clear(); link(tg); tg["tokens"] = [T2]; tg["updates"] = [dm()]; S.connect(T2); S._AUTO["at"] = 0; S.auto()
    s = tg["store"]; monkeypatch.setattr(terminal, "get_terminal", lambda: type("T", (), {"store": s})())
    now = time.time(); p = pt.open_position(s, dec())
    for i in range(6):
        s.put("alert", str(i), {"id": i, "ts": now - 1 + i / 10, "level": "signal", "kind": "signal", "message": f"TLT{i} (Tahvil): SAT sinyali — güven %55"})
    s.put("alert", "e", {"id": 98, "ts": now - 90000, "level": "signal", "kind": "signal", "message": "DÜN: AL sinyali"})
    s.put("alert", "k", {"id": 99, "ts": now, "level": "signal", "kind": "robot_close", "message": "gizli"})
    n = notifier.Notifier(); n._history(); assert not S._H                    # kanal yokken gitmez
    tg["updates"] = [dm(), chan(-1009)]; S.add_channel("-1009")
    s.put("alert", "y", {"id": 100, "ts": time.time() + 1, "level": "signal", "kind": "signal", "message": "SONRA: AL sinyali"})
    n._history(); assert len(S._H) == 7
    got = lambda: [x.get("text") or x["caption"] for x in tg["sent"] if x["chat_id"] == "-1009"][1:]
    n._sade.flush(); n._sade.flush(); assert len(got()) == 1                   # arada bekler
    def drain(k):
        for _ in range(k): S._HN["due"] = 0; n._sade.flush()
    drain(2); assert len(got()) == 3
    n = notifier.Notifier(); S._H.clear(); n._history(); drain(9)              # yeniden başlayınca kaldığı yerden
    j = "\n".join(got())
    assert len(got()) == 7 and all(x.startswith("Bugün saat ") and "anışmanlığı" not in x and "Sanal hesap" not in x for x in got())
    assert all(j.count(f"TLT{i} ") == 1 for i in range(6)) and j.count("BUY BTC/USDT") == 1 and not any(w in j for w in ("DÜN", "gizli", "SONRA")) and p["id"]
    assert "TLT" not in "".join(x.get("text", "") for x in tg["sent"] if x["chat_id"] == "77")
    notifier.Notifier()._history(); assert not S._H
