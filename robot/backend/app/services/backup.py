"""Hesabın yedeği: ücretsiz veritabanının süresi dolunca sanal hesap, işlemler ve robot ayarları kaybolmasın.
İzin listesiyle çalışır: kullanıcı/şifre, oturum anahtarı ve yeniden üretilebilen analizler yedeğe hiç girmez."""
from __future__ import annotations

import hashlib
import json
import math
import time

FORMAT, VERSION = "gat-yedek", 1
MAX_ROWS = 20_000
# tür -> en çok kaç kayıt (yeniden eskiye); None: hepsi
KINDS: dict[str, int | None] = {"paper": None, "position": None, "lot": None, "lot_acc": None, "mum": None, "robot": None, "auto": None, "auto_done": 500, "crypto_meta": None, "agent_ledger": None,
                                "student": None, "price_rule": None, "kill": None, "prediction": 1000, "alert": 200}
COUNTERS = ("position", "lot", "mum", "student", "price_rule", "alert", "decision", "workdesk_run")
FREE_DB_DAYS = 30


def _kinds() -> dict[str, int | None]:
    from app.services.company_ai import COMPANIES
    return {**KINDS, **{f"co_{n}:{c}": 400 for c in COMPANIES for n in ("meta", "pred")}}


def _counters() -> tuple[str, ...]:
    from app.services.company_ai import COMPANIES
    return COUNTERS + tuple(f"co_pred:{c}" for c in COMPANIES)


def _safe(v):
    """JSON'da yeri olmayan NaN/sonsuz boş olur; diğer sayılar yuvarlanmadan aynen kalır."""
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {k: _safe(x) for k, x in v.items()}
    return [_safe(x) for x in v] if isinstance(v, list) else v


def _norm(v):
    """Telefon 1.0'ı 1 diye yazar; imza iki yazımda da aynı çıkmalı."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return [_norm(x) for x in v] if isinstance(v, list) else v


def _sum(rows: list) -> str:
    return hashlib.sha256(json.dumps(_norm(rows), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def summary(store) -> dict:
    """Telefonun 'bu hangi hesap, yedeğe değer mi' kararı için kısa özet."""
    from app.execution import paper_trading
    acc, pos, users = paper_trading.get_account(store), store.list("position"), store.list("user")
    born = min((u.get("created_ts") or time.time() for u in users), default=time.time())
    return {"account": str(int(acc.get("created_ts") or 0)), "positions": len(pos), "open": sum(p.get("status") == "open" for p in pos),
            "balance": round(acc["initial"] + acc["realized_pnl"], 2), "db_days_left": max(0, math.ceil(FREE_DB_DAYS - (time.time() - born) / 86400))}


def export(store) -> dict:
    with store.lock:
        info = summary(store)
        rows = [[k, key, _safe(doc)] for k, lim in _kinds().items() for key, doc in store.items(k, lim)]
        counters = {c: store.counter(c) for c in _counters()}
    info.pop("db_days_left")
    return {"format": FORMAT, "version": VERSION, "created_ts": time.time(), "summary": info, "counters": counters, "rows": rows, "sha256": _sum(rows)}


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check(b) -> tuple[list, dict]:
    if not isinstance(b, dict) or b.get("format") != FORMAT:
        raise ValueError("Bu dosya bir CRAZZYGORİLLA yedeği değil")
    if b.get("version") != VERSION:
        raise ValueError("Yedek başka bir sürümden, açılamıyor")
    rows, allowed = b.get("rows"), _kinds()
    if not isinstance(rows, list) or not rows or len(rows) > MAX_ROWS:
        raise ValueError("Yedek boş ya da çok büyük")
    bad, seen, acc = ValueError("Yedek dosyası bozuk"), set(), None
    for r in rows:
        if not (isinstance(r, list) and len(r) == 3 and r[0] in allowed and isinstance(r[1], str) and 0 < len(r[1]) <= 200 and isinstance(r[2], dict)) or (r[0], r[1]) in seen:
            raise bad
        seen.add((r[0], r[1]))
        if r[0] == "paper" and r[1] == "account":
            acc = r[2]
        if r[0] == "position" and not (r[2].get("status") in ("open", "closed") and str(r[2].get("id")) == r[1] and all(_num(r[2].get(x)) for x in ("qty", "entry", "stop", "target"))):
            raise bad
    if _sum(rows) != b.get("sha256") or not acc or not all(_num(acc.get(x)) for x in ("initial", "realized_pnl", "fees_paid", "peak_equity", "day_start_equity")):
        raise bad
    raw = b.get("counters") if isinstance(b.get("counters"), dict) else {}
    cnt = {c: int(raw[c]) for c in _counters() if _num(raw.get(c)) and 0 <= raw[c] < 1e12}
    for k, key, _ in rows:                       # sayaç eksikse bile yeni kayıt eskisinin üstüne yazmasın
        if k in _counters() and key.isdigit():
            cnt[k] = max(cnt.get(k, 0), int(key))
    return rows, cnt


def restore(store, b) -> dict:
    """Önce tümü denetlenir, sonra tek seferde yazılır: yarıda kalırsa eski veriler olduğu gibi durur."""
    rows, cnt = check(b)
    store.replace(list(_kinds()), rows, cnt)
    from app.services import agent_trader
    if agent_trader._AT is not None and agent_trader._AT.store is store:      # açık defterini bellekte tutan tek servis
        agent_trader._AT.reload()
    return {"ok": True, "rows": len(rows), "summary": summary(store)}
