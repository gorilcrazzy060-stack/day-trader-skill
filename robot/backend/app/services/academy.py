"""Eğitim: öğrenciler, bitirdikleri dersler ve SABİT eğitim ücreti defteri.

Ücret işlemlere, kâra ya da hacme bağlanmaz: izinsiz komisyonlu al-sat yönlendirmesi yasaktır. Ödeme uygulamadan
alınmaz; kullanıcı elden ya da havaleyle aldığını buraya yazar. Ders işlemleri lot hesabında, sanal parayla açılır."""
from __future__ import annotations

import math
import time

LESSONS = ("yon", "lot", "sl", "tp", "risk", "robot")
MAX_STUDENTS, MAX_MONEY = 500, 10_000_000


def _money(v, name: str, zero: bool = False) -> float:
    try:
        x = round(float(v), 2)
    except (TypeError, ValueError, OverflowError):
        x = math.nan
    if not math.isfinite(x) or x < 0 or (x == 0 and not zero) or x > MAX_MONEY:
        raise ValueError(f"{name} geçerli bir tutar olmalı")
    return x


def _get(store, sid) -> dict:
    s = store.get("student", str(sid))
    if not s:
        raise ValueError("Bu öğrenci kayıtlı değil")
    return s


def exists(store, sid) -> bool:
    return store.get("student", str(sid)) is not None


def _row(s: dict, trades: dict) -> dict:
    paid = round(sum(p["amount"] for p in s["payments"]), 2)
    return {**s, "paid": paid, "left": round(s["fee"] - paid, 2), "trades": trades.get(str(s["id"]), 0)}


def view(store) -> dict:
    trades: dict[str, int] = {}
    for p in store.list("lot"):
        if p.get("lesson"):
            trades[p["lesson"]] = trades.get(p["lesson"], 0) + 1
    st = sorted((_row(s, trades) for s in store.list("student")), key=lambda s: s["name"].casefold())
    return {"students": st, "paid": round(sum(s["paid"] for s in st), 2), "left": round(sum(s["left"] for s in st), 2), "lessons": list(LESSONS)}


def add(store, name, package, fee) -> dict:
    name, package = " ".join(str(name or "").split())[:60], " ".join(str(package or "").split())[:60]
    if len(name) < 2:
        raise ValueError("Öğrencinin adını yaz")
    fee = _money(fee, "Eğitim ücreti", zero=True)
    with store.lock:
        if len(store.list("student")) >= MAX_STUDENTS:
            raise ValueError("Öğrenci listesi dolu")
        sid = store.next_id("student")
        s = {"id": sid, "name": name, "package": package or "Temel eğitim", "fee": fee, "payments": [], "done": [], "created_ts": time.time()}
        store.put("student", str(sid), s)
    return s


def pay(store, sid, amount) -> dict:
    amount = _money(amount, "Ödeme")
    with store.lock:
        s = _get(store, sid)
        if amount > round(s["fee"] - sum(p["amount"] for p in s["payments"]), 2):
            raise ValueError("Ödeme kalan borçtan büyük olamaz")
        s["payments"].append({"ts": time.time(), "amount": amount})
        store.put("student", str(s["id"]), s)
    return s


def unpay(store, sid) -> dict:
    """Yanlış yazılan son ödemeyi geri alır."""
    with store.lock:
        s = _get(store, sid)
        if not s["payments"]:
            raise ValueError("Geri alınacak ödeme yok")
        s["payments"].pop()
        store.put("student", str(s["id"]), s)
    return s


def lesson(store, sid, key) -> dict:
    if key not in LESSONS:
        raise ValueError("Böyle bir ders yok")
    with store.lock:
        s = _get(store, sid)
        if key not in s["done"]:
            s["done"].append(key)
            store.put("student", str(s["id"]), s)
    return s


def remove(store, sid) -> None:
    with store.lock:
        store.delete("student", str(_get(store, sid)["id"]))
