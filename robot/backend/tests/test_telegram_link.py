import http.server
import json
import re
import threading
import time
import urllib.parse

import pytest

from app.execution import paper_trading as pt
from app.services import notifier, telegram_link as tl
from app.services.terminal import Terminal, set_terminal
from app.storage.docstore import MemoryDocStore
from app.storage.sources import BaseSources

TOKEN = "123456789:" + "A" * 35
COSTS = {"half_spread_bps": 1, "slippage_bps": 1, "commission_bps": 10}


@pytest.fixture
def tg(monkeypatch):
    s = {"sent": [], "updates": [], "fail": None}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            q = dict(re.findall(r'name="(\w+)"\r\n\r\n(.*?)\r\n--', raw.decode("utf-8", "ignore"), re.S)) if b"Content-Disposition" in raw[:200] else dict(urllib.parse.parse_qsl(raw.decode()))
            tok, m = self.path[4:].split("/")
            code, d = 200, {"ok": True, "result": True}
            q["_tok"] = tok
            if tok != TOKEN and tok not in s.get("tokens", ()):
                code, d = 401, {"ok": False, "description": "Unauthorized"}
            elif m == "getMe":
                d["result"] = {"username": "goril_bot"}
            elif m == "getUpdates":
                d["result"] = s["updates"]
            elif m == "getChat":
                d["result"] = {"id": int(q["chat_id"]), "type": "channel", **({"username": "acik"} if q["chat_id"] in s.get("open", ()) else {})}
            elif s["fail"]:
                code, d = s["fail"]
            else:
                s["sent"].append(q)
            self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(d).encode())

        def log_message(self, *a): pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "CALLMEBOT_PHONE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TELEGRAM_API_BASE", f"http://127.0.0.1:{srv.server_port}"); monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    st = MemoryDocStore(); set_terminal(Terminal(st, BaseSources(st))); tl.load(st); s["store"] = st
    yield s
    srv.shutdown(); set_terminal(None); tl._L.clear(); tl._store = None


def chan(i=-1001, status="administrator", title="Robot Kanalı"):
    return {"my_chat_member": {"chat": {"id": i, "type": "channel", "title": title}, "new_chat_member": {"status": status}}}


def link(tg):
    tg["updates"] = [chan()]
    tl.connect(f"Done! Use this token:\n{TOKEN}\nKeep it secure"); tl.choose("-1001"); tl.mark(fill_ts=time.time())


def dec(sym="BTC/USDT"):
    return {"market": "crypto", "symbol": sym, "name": "Bitcoin", "id": 1, "data": {"source": "t"}, "plan": {"side": "long", "entry": 100.0, "stop": 95.0, "target": 110.0, "costs": COSTS}, "sizing": {"qty": 2.0}}


def fill(n, what, p):
    n.handle({"type": "fill", "data": {"what": what, "id": p["id"], "ts": p["opened_ts"] if what == "open" else p["closed_ts"]}})
    for q in n._queue:
        q["due"] = 0
    n._flush()


def test_link_flow_and_token_stays_inside(tg):
    with pytest.raises(tl.TgError):
        tl.connect("merhaba")
    with pytest.raises(tl.TgError, match="tanımadı"):
        tl.connect("987654321:" + "B" * 35)
    link(tg)
    assert tg["sent"][0]["chat_id"] == "-1001" and notifier.channels() == ["telegram"]
    from app.services import backup
    n = notifier.Notifier()
    assert TOKEN not in json.dumps([tl.view(), n.snapshot(), backup.export(tg["store"])])
    tl._L.clear(); assert notifier.channels() == []
    tl.load(tg["store"]); assert notifier.channels() == ["telegram"]            # yeniden başlatınca bağlı kalır
    tl.unlink(); assert notifier.channels() == [] and TOKEN not in json.dumps(tg["store"].get("meta", "telegram"))


def test_only_current_chats_can_be_chosen(tg):
    tg["updates"] = [chan(), chan(-1002, title="Eski"), chan(-1002, "left", "Eski"), {"message": {"chat": {"id": 7, "type": "private", "first_name": "Ali"}}}]
    tl.connect(TOKEN)
    assert [c["id"] for c in tl.chats()] == ["-1001", "7"]
    with pytest.raises(tl.TgError):
        tl.choose("-1002")
    tg["fail"] = (400, {"ok": False, "description": "Bad Request: need administrator rights in the channel chat"})
    with pytest.raises(tl.TgError, match="yönetici"):
        tl.choose("-1001")
    assert notifier.channels() == []


def test_open_and_close_messages(tg):
    link(tg); st, n = tg["store"], notifier.Notifier()
    p = pt.open_position(st, dec()); p["robot"] = {"horizon": "kısa"}; st.put("position", "1", p)
    fill(n, "open", p); fill(n, "open", p)
    c = pt.close_position(st, 1, 110.0, "hedef"); fill(n, "close", c)
    a, b = [x["text"] for x in tg["sent"][1:]]
    assert "İşlem açıldı: Bitcoin (BTC/USDT)" in a and "robotu, kısa vade" in a and "Stop: 95,00" in a and "Sanal hesap" in a
    assert b.startswith("✅ Kârla kapandı") and "hedefe ulaştı" in b and f"{c['pnl']:.2f}".replace(".", ",") in b
    p2 = pt.open_position(st, dec("ETH/USDT")); c2 = pt.close_position(st, 2, 90.0, "manuel kapatma (gizliad)"); fill(n, "close", c2)
    assert "🔻 Zararla" in tg["sent"][-1]["text"] and "gizliad" not in tg["sent"][-1]["text"]


def test_retry_keeps_order_and_restart_catches_up(tg):
    link(tg); st, n = tg["store"], notifier.Notifier()
    tg["fail"] = (429, {"ok": False, "parameters": {"retry_after": 40}})
    p = pt.open_position(st, dec()); fill(n, "open", p)
    assert len(n._queue) == 1 and n._queue[0]["due"] - time.time() > 35
    c = pt.close_position(st, 1, 90.0, "stop-loss"); tg["fail"] = None
    m = notifier.Notifier(); m._catch_up()                                       # sunucu yeniden başladı
    for q in m._queue:
        q["due"] = 0
    m._flush()
    assert [x["text"][:2] for x in tg["sent"][1:]] == ["🟢 ", "🔻 "[:2]]
    k = notifier.Notifier(); k._catch_up(); assert not k._queue                   # ikinci kez yazılmaz
    assert c["pnl"] < 0


def test_switches_and_noise(tg):
    link(tg); n = notifier.Notifier(); al = lambda i, k, lv="warn": {"type": "alert", "data": {"id": i, "kind": k, "level": lv, "message": "m"}}
    assert not n.handle(al(1, "stale")) and not n.handle(al(2, "paper_exit")) and n.handle(al(3, "kill_switch", "critical"))
    tl.set_want({"signals": False, "trades": False, "token": "x"})
    assert not n.handle(al(4, "signal", "signal")) and not n.handle({"type": "fill", "data": {"what": "open", "id": 1, "ts": 1}})
    news = [n.handle({"type": "news", "data": {"title": f"Bitcoin {i}", "link": f"l{i}", "source": "x"}}) for i in range(2)]
    assert news == [False] * 2 and "news" not in tl.want()          # dış haber başlıkları hiç gitmez


def test_summary_once_per_slot(tg, monkeypatch):
    link(tg); st = tg["store"]; pt.open_position(st, dec())
    import datetime as D
    real = D.datetime

    class Fake(real):
        @classmethod
        def now(cls, tz=None):
            return real(2027, 1, 5, 21, 4, tzinfo=tz)
    monkeypatch.setattr(D, "datetime", Fake)
    for _ in range(2):                                                            # ikinci: yeniden başlatma
        n = notifier.Notifier(); n._maybe_summary(); n._maybe_summary(); n._flush()
    t = [x["text"] for x in tg["sent"][1:]]
    assert len(t) == 1 and t[0].startswith("📊 Akşam özeti") and "Açık işlemler (1)" in t[0]


def test_lot_messages_and_fast_steps_once(tg, monkeypatch):
    from app.services import events, lot_desk as L
    monkeypatch.setattr(L, "quote", lambda t, k, i, net=True: {"mid": px[0], "bid": px[0], "ask": px[0], "live": True, "open": True})
    link(tg); st, n = tg["store"], notifier.Notifier(); got = []
    monkeypatch.setattr(events, "publish", lambda k, d: got.append({"type": k, "data": d}))

    class T:
        store = st
        price_of = staticmethod(lambda m, s: px[0])
    px = [4000.0]; L.open_trade(T, {}, "gold", "buy", 0.1, 3900, 4100)
    for px[0] in (4030.0, 4055.0, 4060.0):
        L.check(T, {})
    assert [g["data"]["step"] for g in got] == [0, 25, 50]
    for g in got:
        n.handle(g); n.handle(g)
    for q in n._queue:
        q["due"] = 0
    n._flush(); t = [x["text"] for x in tg["sent"][1:]]
    assert len(t) == 2 and t[0].startswith("🟢 BUY 0,10 lot Altın") and "yol: %50" in t[1]
