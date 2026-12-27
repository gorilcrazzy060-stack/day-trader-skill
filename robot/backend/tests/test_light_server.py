"""Zayıf sunucu (Render ücretsiz): ağır sayfalar sunucuyu kilitlemesin."""
import threading
import time
from types import SimpleNamespace as NS

from app.api import terminal_api as api
from app.core import runtime
from app.services import screener


def test_heavy_pages_take_turns_and_are_reused(monkeypatch):
    monkeypatch.setattr(runtime, "light", lambda: True)
    api._FRESH.clear()
    n = {"now": 0, "max": 0, "calls": 0}

    def agents_army(ctx):
        n["now"] += 1; n["calls"] += 1; n["max"] = max(n["max"], n["now"])
        time.sleep(.05); n["now"] -= 1
        return {"tf": ctx.q["tf"]}
    out = []
    ask = lambda tf: out.append(api._turn(agents_army, NS(q={"tf": tf}, user="a"), NS(method="GET", url=NS(path="/agents/army")))["tf"])
    ts = [threading.Thread(target=ask, args=(tf,)) for tf in ("1h", "4h", "1h", "4h")]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert n["max"] == 1 and n["calls"] == 2 and sorted(out) == ["1h", "1h", "4h", "4h"]
    api._FRESH.clear()


def test_scanner_uses_one_worker_and_rests(monkeypatch):
    monkeypatch.setattr(runtime, "light", lambda: True)
    rest, names = [], set()
    monkeypatch.setattr(runtime, "breathe", lambda c, s=0: rest.append(s))
    monkeypatch.setattr(screener, "universe", lambda: [("crypto", NS(symbol=f"S{i}")) for i in range(9)])
    monkeypatch.setattr(screener, "_ST", {"rows": {}, "failed": {}, "scanning": False, "done": 0, "total": 0, "ts": 0.0, "started": 0.0})
    monkeypatch.setattr(screener.feed, "get_frame", lambda *a: names.add(threading.current_thread().name) or 1 / 0)
    screener._run()
    assert len(names) == 1 and len(rest) == 9 and screener._ST["done"] == 9
    monkeypatch.undo()
    monkeypatch.setenv("LIGHT", "0")
    assert runtime.workers(12) == 12


def test_bulletin_loop_runs_without_anyone_opening_the_page():
    """STUDIO_AUTO=0 (ücretsiz sunucu) goril bültenlerini durdurmamalı; 27 Aralık 09:00 bülteni bu yüzden kaçmıştı."""
    import os
    import subprocess
    import sys
    code = ("import threading, os; from app.services import bootstrap, studio_crew as s; bootstrap.startup(start_monitor=True); "
            "print('LOOP', any(t.name == 'studio-crew' and t.is_alive() for t in threading.enumerate()), s.get_crew().auto, flush=True); os._exit(0)")
    env = {**os.environ, "DATA_MODE": "simulated", "STUDIO_AUTO": "0", "LIGHT": "1", "DOCSTORE": "memory", "NEWS_ENABLED": "0", "HORIZON_ENABLED": "0", "COMMENTARY_ENABLED": "0"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert "LOOP True False" in out.stdout, out.stderr[-500:]
