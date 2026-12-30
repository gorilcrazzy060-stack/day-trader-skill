"""Robotların işlemleri herkese açık kanalda (kullanıcı 30.12.2026'da istedi): açılış ve kapanış, BUY / SELL, klasik resim; goril yok.

Yazı ve resim sade kanalla aynıdır, mesajı ana bot yollar. Kapanış da gider: yalnız açılanları göstermek kaybedenleri saklardı.
Kendi kuyruğu ve işareti vardır; burada hata olursa öbür kanallar beklemez."""
from __future__ import annotations

import time

from app.services import sade_kanal as S, telegram_link as tl

START = 1798616880                  # 30.12.2026 10:48 TSİ: açılmadan önceki işlemler topluca dökülmez
NOTE = "Sanal hesap. Bilgi amaçlıdır."
ST: dict = {"giden": 0, "sirada": 0, "hata": None}


def since() -> float:
    return float(tl.marks().get("acik_islem_ts") or START - 1)


class Desk:
    """row(d): olayın kayıttaki işlemi ya da None."""

    def __init__(self, row) -> None:
        self._row, self._q, self._seen = row, [], set()

    def add(self, d: dict) -> bool:
        key = (bool(d.get("lot")), bool(d.get("mum")), bool(d.get("agent")), str(d["id"]), d["what"], d.get("step"))
        if d["what"] not in ("open", "close", "step", "cancel") or key in self._seen or not tl.public() or d["ts"] <= since():
            return False
        self._seen.add(key)
        self._q = [*self._q, {"d": d, "due": time.time() + 2, "tries": 0}][-60:]
        ST["sirada"] = len(self._q)
        return True

    def _make(self, d: dict) -> tuple[str, bytes | None] | None:
        p = self._row(d)
        t = S.text(d["what"], p) if p else None
        return (t.replace(S.FOOT, NOTE), S._safe(S.picture, d["what"], p)) if t else None

    def flush(self) -> int:
        """Her turda en çok bir mesaj."""
        if not self._q or time.time() < self._q[0]["due"]:
            return 0
        q, sent = self._q[0], 0
        try:
            if "got" not in q:
                q["got"] = self._make(q["d"])
            if q["got"] and (to := tl.public()):
                t, png = q["got"]
                if png:
                    tl.call("sendPhoto", timeout=40, file=("photo", "islem.png", "image/png", png), note=False, chat_id=to, caption=t[:1000])
                else:
                    tl.call("sendMessage", note=False, chat_id=to, text=t[:4000], disable_web_page_preview="true")
                sent = 1
                ST.update(giden=ST["giden"] + 1, hata=None)
        except tl.TgError as e:
            ST["hata"] = str(e)
            if q["tries"] < len(S.RETRY_S):
                q["due"] = time.time() + max(S.RETRY_S[q["tries"]], e.wait)
                q["tries"] += 1
                return 0
        except Exception:
            self._drop()                            # bozuk kayıt sırayı tıkamaz
            raise
        self._drop()
        return sent

    def _drop(self) -> None:
        d = self._q.pop(0)["d"]
        ST["sirada"] = len(self._q)
        if d["ts"] > since():
            tl.mark(acik_islem_ts=d["ts"])
