import http.server
import threading

from app.services import keep_awake as k


def test_only_on_render(monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert k.url() is None and k.start() is False and k.state()["on"] is False
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://ornek.test/")
    assert k.url() == "https://ornek.test/v1/terminal/health"
    monkeypatch.setenv("KEEP_AWAKE", "0")
    assert k.url() is None


def test_ping_counts(monkeypatch):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

        def log_message(self, *a): ...
    s = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    u = f"http://127.0.0.1:{s.server_port}/"
    assert k.ping(u) and k.state()["ping_s"] is not None and k.state()["fails"] == 0
    s.shutdown(); s.server_close()
    assert not k.ping(u) and k.state()["fails"] == 1


def test_loop_waits(monkeypatch):
    class Stop(Exception): ...
    seen, res = [], iter([True, False, True])

    def sleep(n):
        seen.append(n)
        if len(seen) == 4:
            raise Stop
    monkeypatch.setattr(k.time, "sleep", sleep)
    monkeypatch.setattr(k, "ping", lambda u: next(res))
    try:
        k._loop("x")
    except Stop:
        pass
    assert seen == [k.RETRY, k.EVERY, k.RETRY, k.EVERY] and k.EVERY < 15 * 60
