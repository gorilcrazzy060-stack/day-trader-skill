import http.server, json, threading, time, urllib.parse

import pytest

from app.services import notifier, sade_kanal as S, telegram_link as tl, whatsapp as W


class Mem(dict):
    def get(self, k, i=None): return dict.get(self, (k, i))
    def put(self, k, i, v): self[(k, i)] = v
    def delete(self, k, i): self.pop((k, i), None)


@pytest.fixture
def wa(monkeypatch):
    s = {"sent": [], "body": "Message queued", "code": 200}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            s["sent"].append(dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query)))
            self.send_response(s["code"]); self.end_headers(); self.wfile.write(s["body"].encode())

        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("CALLMEBOT_API_BASE", f"http://127.0.0.1:{srv.server_port}"); monkeypatch.setattr(tl, "_store", Mem())
    W._Q.clear(); W._ST.update(next=0.0, tries=0, sent=0)
    yield s
    srv.shutdown(); W._Q.clear()


P = {"market": "crypto", "symbol": "BTC/USDT", "name": "Bitcoin", "side": "long", "qty": 1, "entry": 100.0, "stop": 95.0, "target": 110.0, "exit": 110.0, "pnl": 10.0, "reason": "hedef"}


def on(s):
    v = W.connect("+90 555 000 00 42", "123456"); W._ST["next"] = 0; assert v["on"] and v["tail"] == "42"
    s["sent"].clear()


def test_link_checks_and_no_leak(wa):
    for ph, k in (("0555 000 00 42", "123456"), ("+905550000042", ""), ("abc", "123456")):
        with pytest.raises(tl.TgError): W.connect(ph, k)
    assert not wa["sent"]
    wa["body"] = "APIKey is invalid"
    with pytest.raises(tl.TgError) as e: W.connect("+905550000042", "123456")
    assert "555" not in str(e.value) and not W.linked()
    wa["body"] = "Message queued"; on(wa)
    assert not any(x in json.dumps(W.view()) for x in ("5550000", "123456"))
    W.unlink(); assert not W.linked()


def test_trades_go_by_themselves_joined(wa):
    on(wa); row = lambda d: P  # noqa: E731
    W.add({"what": "open", "id": 1}, row); W.add({"what": "step", "id": 1}, row)
    assert W.flush() == 1 and wa["sent"][0]["text"].startswith("BUY BTC/USDT (Bitcoin)\nİşlem açıldı") and "Genel bilgidir" not in wa["sent"][0]["text"]
    W.add({"what": "close", "id": 1}, row); W.post("📅 Haber\n\nGoril sinyali"); W.post("📅 Haber\n\nGoril sinyali")
    assert W.flush() == 0                                                            # dakikada bir mesaj
    W._ST["next"] = 0; assert W.flush() == 1 and len(wa["sent"]) == 2 and not W._Q
    t = wa["sent"][1]["text"]; assert "TP oldu" in t and "+%10" in t and t.count("Haber") == 1 and "goril" not in t.lower()


def test_retry_then_stale_dropped(wa):
    on(wa); W.post("Haber"); wa["code"] = 500
    assert W.flush() == 0 and W._Q and W.view()["error"]
    wa["code"] = 200; W._ST["next"] = 0; assert W.flush() == 1 and not W._Q and not W.view()["error"]
    W.post("Eski"); W._Q[0]["at"] = time.time() - W.KEEP_S - 1; W._ST["next"] = 0; n = len(wa["sent"]); W.flush(); assert not W._Q and len(wa["sent"]) == n


def test_simulated_trade_and_quiet_list_stay_out(wa, monkeypatch):
    monkeypatch.delenv("NOTIFY_IN_SIMULATED", raising=False); on(wa)
    W.add({"what": "open", "id": 1}, lambda d: {**P, "sim": True}); W.flush(); assert not wa["sent"]
    n = notifier.Notifier(); n.deliver("Liste", quiet=True); assert not W._Q
    n.deliver("Özet"); assert W._Q[0]["t"] == "Özet"
