import http.server, os, threading

os.environ.setdefault("DATA_MODE", "simulated")
from app.services import notifier


def test_video_and_chat_id_via_fake_telegram(tmp_path):
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers["Content-Length"]); got["path"] = self.path; got["body"] = self.rfile.read(n); self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok":true}')

        def do_GET(self):
            got["get"] = self.path; self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok":true,"result":[{"message":{"chat":{"id":4242}}}]}')

        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.environ.update(TELEGRAM_API_BASE=f"http://127.0.0.1:{srv.server_port}", TELEGRAM_BOT_TOKEN="TESTTOKEN", TELEGRAM_CHAT_ID="1")
    f = tmp_path / "v.mp4"; f.write_bytes(b"\x00\x00fakevideo")
    notifier.send_telegram_video(str(f), "başlık")
    assert got["path"].endswith("/botTESTTOKEN/sendVideo") and b"fakevideo" in got["body"] and "başlık".encode() in got["body"]
    assert notifier.telegram_chat_id() == "4242"
    srv.shutdown()


def test_big_video_is_shrunk_below_limit(tmp_path, monkeypatch):
    import subprocess
    from app.services.video_render import ffmpeg_exe
    f = tmp_path / "big.mp4"
    subprocess.run([ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=15", "-t", "6", "-c:v", "libx264", "-crf", "10", str(f)], check=True)
    size = f.stat().st_size; monkeypatch.setenv("TELEGRAM_MAX_MB", str(round(size / 1048576 * 0.5 + 0.2, 2)))
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers["Content-Length"]); got["n"] = n; self.rfile.read(n); self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("TELEGRAM_API_BASE", f"http://127.0.0.1:{srv.server_port}"); monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    notifier.send_telegram_video(str(f), "x"); srv.shutdown()
    assert got["n"] < size
