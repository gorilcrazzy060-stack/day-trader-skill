"""Ücretsiz Render servisi 15 dakika dışarıdan istek almazsa uyur ve robotlar durur. Sunucu bu yüzden kendi genel adresini
10 dakikada bir yoklar (ayda en çok 744 saat; ücretsiz hak 750). RENDER_EXTERNAL_URL'i Render verir; başka yerde hiç çalışmaz.
Kapatmak için KEEP_AWAKE=0. Süreç durmuşsa kendini uyandıramaz: onu ancak dışarıdan gelen bir istek uyandırır."""
from __future__ import annotations

import logging
import os
import threading
import time
import urllib.request

EVERY, RETRY = 600, 60
log = logging.getLogger("keep-awake")
_T0 = time.time()
_S = {"on": False, "ok_ts": None, "fails": 0}
_th: threading.Thread | None = None


def url() -> str | None:
    u = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    return f"{u}/v1/terminal/health" if u.startswith("https://") and os.environ.get("KEEP_AWAKE", "1") != "0" else None


def ping(u: str) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "keep-awake"}), timeout=30) as r:
            r.read()
        _S.update(ok_ts=time.time(), fails=0)
        return True
    except Exception as exc:  # ağ hatası döngüyü durdurmasın
        _S["fails"] += 1
        log.warning("uyanık tutma isteği başarısız: %s", exc)
        return False


def _loop(u: str) -> None:
    time.sleep(RETRY)          # yayın sırasında adres önce eski sürüme gider
    while True:
        time.sleep(EVERY if ping(u) else RETRY)


def start() -> bool:
    global _th
    u = url()
    if not u or (_th and _th.is_alive()):
        return bool(u)
    _S["on"] = True
    _th = threading.Thread(target=_loop, args=(u,), daemon=True, name="keep-awake")
    _th.start()
    return True


def state() -> dict:
    return {"on": _S["on"], "up_s": int(time.time() - _T0), "ping_s": int(time.time() - _S["ok_ts"]) if _S["ok_ts"] else None, "fails": _S["fails"]}
