"""Dip Avcısı ajanı (Borsa İstanbul): düşüşteki hisseleri 4 kriterle süzer.

Mantık (finans videosundaki yöntem):
  1. price    Uygun fiyat     : hisse 52 hafta zirvesinden en az `drop` % aşağıda (GERÇEK günlük mumlardan, tarayıcıdan).
  2. multiples Çarpanlar      : F/K, PD/DD, FD/FAVÖK değerlerinin geneli sektör ortalamasının altında.
  3. growth   Çeyreklik artış : satış, FAVÖK, net kâr değerlerinin geneli bir önceki döneme göre artışta.
  4. cash     Nakit > net kâr : işletme faaliyetlerinden nakit akışı net kârdan büyük (kâr nakde dönüyor).

Dürüstlük kuralı: 2-4. kriterler bilanço verisi ister. Uygulamada BIST için ücretsiz bir bilanço kaynağı yoktur; veri
`backend/universe/bist_fundamentals.csv` dosyasından (ya da arayüzden yapıştırılan CSV'den) okunur. Veri olmayan
kriter "veri yok" sayılır, ASLA geçti/kaldı diye uydurulmaz. Yatırım tavsiyesi değildir; gerçek emir gönderilmez.
"""
from __future__ import annotations

import csv
import io
import math
import os
import threading
import time
from pathlib import Path

CRITERIA = {
    "price": ("Uygun fiyat", "Zirveden belirlenen oranda aşağıda (dipte)"),
    "multiples": ("Çarpanlar < sektör", "F/K, PD/DD, FD/FAVÖK'ün geneli sektör ortalamasının altında"),
    "growth": ("Çeyreklik artış", "Satış, FAVÖK ve net kârın geneli önceki döneme göre artışta"),
    "cash": ("Nakit > net kâr", "İşletme nakit akışı net kârdan büyük"),
}
ORDER = list(CRITERIA)
DEFAULT_DROP = 15.0
FUND_PATH = Path(os.environ.get("DIP_FUNDAMENTALS") or Path(__file__).resolve().parents[2] / "universe" / "bist_fundamentals.csv")
COLS = ["symbol", "sector", "fk", "pddd", "fd_favok", "sector_fk", "sector_pddd", "sector_fd_favok", "satis", "satis_prev", "favok", "favok_prev",
        "net_kar", "net_kar_prev", "isletme_nakit", "net_kar_donem", "updated"]
TEXT_COLS = {"symbol", "sector", "updated"}
MAX_BYTES, MAX_ROWS = 1_000_000, 1500
SAMPLE = ("TTKOM", "TRGYO", "ISMEN", "ISDMR", "AGHOL")          # videodaki 5 hisse: yalnız sembol, değerleri sen doldurursun

_LOCK = threading.Lock()
_CACHE: dict = {"mtime": None, "rows": {}, "path": None}


def num(x):
    """Sayı ayrıştırır: '1.234,5' (TR), '1,234.5' (EN), '12,5', '-3'. Boş/bozuk → None."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x) if math.isfinite(x) else None
    s = str(x).strip().replace(" ", "").replace("\u00a0", "").replace("%", "")
    if not s or s in ("-", "—", "n/a", "N/A", "nan"):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def norm_symbol(s) -> str:
    s = str(s or "").strip().upper()
    return s[:-3] if s.endswith(".IS") else s


def parse_csv(text: str) -> tuple[dict, list[str]]:
    """CSV metni → ({SEMBOL: satır}, uyarılar). Ayraç ; , veya sekme olabilir. Bilinmeyen sütunlar yok sayılır."""
    text = (text or "").lstrip("\ufeff")
    if len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise ValueError("CSV çok büyük (en fazla 1 MB)")
    first = next((ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")), "")
    delim = max((";", ",", "\t"), key=first.count)
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise ValueError("CSV boş")
    rd = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delim)
    heads = [(h or "").strip().lower() for h in (rd.fieldnames or [])]
    if "symbol" not in heads:
        raise ValueError("İlk satır başlık olmalı ve 'symbol' sütunu içermeli")
    rows, warn = {}, []
    for i, raw in enumerate(rd, start=2):
        r = {(k or "").strip().lower(): v for k, v in raw.items()}
        sym = norm_symbol(r.get("symbol"))
        if not sym:
            warn.append(f"satır {i}: sembol boş, atlandı")
            continue
        if len(rows) >= MAX_ROWS:
            warn.append(f"en fazla {MAX_ROWS} satır okunur; kalanlar atlandı")
            break
        out = {"symbol": sym}
        for c in COLS[1:]:
            v = r.get(c)
            if c in TEXT_COLS:
                out[c] = (v or "").strip() or None
            else:
                n = num(v)
                out[c] = n
                if v and str(v).strip() and n is None:
                    warn.append(f"{sym}.{c}: '{str(v).strip()[:20]}' sayı değil, boş sayıldı")
        rows[sym] = out
    return rows, warn[:30]


def load_fundamentals() -> dict:
    try:
        mt = FUND_PATH.stat().st_mtime
    except OSError:
        return {}
    with _LOCK:
        if _CACHE["mtime"] == mt and _CACHE["path"] == str(FUND_PATH):
            return _CACHE["rows"]
    try:
        rows, _ = parse_csv(FUND_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = {}
    with _LOCK:
        _CACHE.update(mtime=mt, rows=rows, path=str(FUND_PATH))
    return rows


def save_csv(text: str) -> dict:
    rows, warn = parse_csv(text)
    if not rows:
        raise ValueError("CSV'de geçerli satır yok")
    FUND_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = FUND_PATH.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLS)
        for r in rows.values():
            w.writerow(["" if r.get(c) is None else r.get(c) for c in COLS])
    os.replace(tmp, FUND_PATH)
    with _LOCK:
        _CACHE.update(mtime=None, rows={}, path=None)
    return {"saved": len(rows), "warnings": warn}


def template_csv() -> str:
    lines = [";".join(COLS)] + [";".join([s] + [""] * (len(COLS) - 1)) for s in SAMPLE]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ kriterler
def _res(cid, state, detail, **vals):
    return {"id": cid, "name": CRITERIA[cid][0], "state": state, "detail": detail, **vals}


def _price(row, drop):
    if not row:
        return _res("price", "nodata", "fiyat verisi alınamadı")
    d = row.get("below_hi52")
    if d is None:
        return _res("price", "nodata", "52 hafta zirvesi hesaplanamadı")
    ok = d <= -drop
    return _res("price", "pass" if ok else "fail", f"zirveden %{abs(d):.1f} aşağıda (eşik %{drop:g})", below_hi52=d)


def _multiples(f):
    pairs = [("F/K", f.get("fk"), f.get("sector_fk")), ("PD/DD", f.get("pddd"), f.get("sector_pddd")), ("FD/FAVÖK", f.get("fd_favok"), f.get("sector_fd_favok"))]
    av = [(n, v, s) for n, v, s in pairs if v is not None and s is not None]
    if not av:
        return _res("multiples", "nodata", "çarpan veya sektör ortalaması girilmemiş")
    below = [n for n, v, s in av if v > 0 and v < s]      # zarar eden şirketin (F/K ≤ 0) çarpanı ucuz sayılmaz
    need = math.ceil(len(av) * 2 / 3)
    txt = ", ".join(f"{n} {v:g} / sektör {s:g}" for n, v, s in av)
    return _res("multiples", "pass" if len(below) >= need else "fail", f"{len(below)}/{len(av)} çarpan sektörün altında ({txt})", below=below)


def _growth(f):
    pairs = [("satış", f.get("satis"), f.get("satis_prev")), ("FAVÖK", f.get("favok"), f.get("favok_prev")), ("net kâr", f.get("net_kar"), f.get("net_kar_prev"))]
    av = [(n, a, b) for n, a, b in pairs if a is not None and b is not None]
    if not av:
        return _res("growth", "nodata", "dönem verisi girilmemiş")
    up = [n for n, a, b in av if a > b]
    need = math.ceil(len(av) * 2 / 3)
    return _res("growth", "pass" if len(up) >= need else "fail", f"{len(up)}/{len(av)} kalem artışta ({', '.join(up) or 'hiçbiri'})", rising=up)


def _cash(f):
    cash, prof = f.get("isletme_nakit"), f.get("net_kar_donem") if f.get("net_kar_donem") is not None else f.get("net_kar")
    if cash is None or prof is None:
        return _res("cash", "nodata", "işletme nakit akışı veya net kâr girilmemiş")
    ok = cash > 0 and cash > prof
    return _res("cash", "pass" if ok else "fail", f"işletme nakdi {cash:,.0f} · net kâr {prof:,.0f}".replace(",", "."), cash=cash, profit=prof)


def evaluate(sym: str, row: dict | None, fund: dict | None, enabled: list[str], drop: float) -> dict:
    f = fund or {}
    fn = {"price": lambda: _price(row, drop), "multiples": lambda: _multiples(f), "growth": lambda: _growth(f), "cash": lambda: _cash(f)}
    cr = [fn[c]() for c in ORDER if c in enabled]
    n = {s: sum(x["state"] == s for x in cr) for s in ("pass", "fail", "nodata")}
    verdict = "elendi" if n["fail"] else "gecti" if n["pass"] == len(cr) and cr else "veri_eksik"
    r = row or {}
    return {"symbol": sym, "name": r.get("name") or sym, "sector": f.get("sector"), "price": r.get("price"), "chg": r.get("chg"), "chg5": r.get("chg5"),
            "rsi": r.get("rsi"), "below_hi52": r.get("below_hi52"), "criteria": cr, "pass": n["pass"], "fail": n["fail"], "nodata": n["nodata"], "total": len(cr),
            "verdict": verdict, "has_fundamentals": bool(fund), "fund_updated": f.get("updated"), "simulated": bool(r.get("simulated")), "say": _say(sym, r, cr, n, verdict)}


def _say(sym, r, cr, n, verdict) -> str:
    d = r.get("below_hi52")
    head = f"{sym}: zirveden %{abs(d):.1f} aşağıda. " if d is not None else f"{sym}: "
    if verdict == "gecti":
        return head + f"seçtiğin {len(cr)} kriterin hepsinden geçti."
    if verdict == "elendi":
        return head + "elendi: " + "; ".join(x["name"] for x in cr if x["state"] == "fail") + "."
    miss = [x["name"] for x in cr if x["state"] == "nodata"]
    return head + f"{n['pass']}/{len(cr)} kriter geçti, kalanlar için veri yok: " + ", ".join(miss) + "."


# ------------------------------------------------------------------ ajan
def _bist_rows(wait_s: float = 8.0) -> tuple[dict, dict]:
    from app.services import screener
    q = screener.query(market="bist", wait_s=wait_s)
    return {r["symbol"]: r for r in q["rows"] if r.get("market") == "bist"}, q


def _index_context() -> dict | None:
    """BIST 100 bağlamı (videodaki 'borsa düşüşte' çerçevesi): 5 gün ve zirveden uzaklık; alınamazsa None."""
    try:
        import numpy as np
        from app.services import market_feed as feed
        f = feed.get_frame("indices", "XU100", "1d", 300)
        c = np.asarray(f.c, float)
        if len(c) < 10:
            return None
        return {"symbol": "XU100", "price": float(c[-1]), "chg5": round(float(c[-1] / c[-6] - 1) * 100, 2),
                "below_hi52": round(float(c[-1] / np.nanmax(c[-252:]) - 1) * 100, 1), "simulated": bool(f.is_simulated)}
    except Exception:  # noqa: BLE001 - bağlam isteğe bağlıdır
        return None


def parse_opts(q: dict) -> tuple[list[str], float, str]:
    raw = (q.get("c") or "").strip()
    enabled = [c for c in raw.split(",") if c in CRITERIA] if raw else list(ORDER)
    if not enabled:
        raise ValueError("En az bir kriter seçili olmalı")
    try:
        drop = float(q.get("drop") or DEFAULT_DROP)
    except ValueError:
        raise ValueError("drop sayı olmalı") from None
    if not 0 <= drop <= 90:
        raise ValueError("drop 0-90 arası olmalı")
    show = q.get("show") or "aday"
    if show not in ("aday", "hepsi", "gecen"):
        raise ValueError("show aday/hepsi/gecen olmalı")
    return enabled, drop, show


def run(enabled: list[str] | None = None, drop: float = DEFAULT_DROP, show: str = "aday", rows: dict | None = None, fund: dict | None = None, scan: dict | None = None,
        index: dict | None = None) -> dict:
    enabled = enabled or list(ORDER)
    if rows is None:
        rows, scan = _bist_rows()
        index = _index_context()
    fund = load_fundamentals() if fund is None else fund
    scan = scan or {}
    syms = sorted(set(rows) | set(fund))
    res = [evaluate(s, rows.get(s), fund.get(s), enabled, drop) for s in syms]
    counts = {"gecti": sum(r["verdict"] == "gecti" for r in res), "veri_eksik": sum(r["verdict"] == "veri_eksik" for r in res), "elendi": sum(r["verdict"] == "elendi" for r in res)}
    keep = res if show == "hepsi" else [r for r in res if r["verdict"] == "gecti"] if show == "gecen" else [r for r in res if r["verdict"] != "elendi"]
    rank = {"gecti": 0, "veri_eksik": 1, "elendi": 2}
    keep = sorted(keep, key=lambda r: (rank[r["verdict"]], -r["pass"], r["below_hi52"] if r["below_hi52"] is not None else 0))
    need = [c for c in enabled if c != "price"]
    n_fund = sum(1 for r in res if r["has_fundamentals"])
    return {"agent": {"id": "dip", "name": "Dip Avcısı", "role": "Borsa İstanbul dip hisse tarayıcısı"}, "criteria": [{"id": c, "name": CRITERIA[c][0], "desc": CRITERIA[c][1], "on": c in enabled} for c in ORDER],
            "drop": drop, "show": show, "rows": keep[:100], "counts": counts, "universe": len(syms), "scanned": scan.get("scanned"), "scanning": bool(scan.get("scanning")), "index": index,
            "fundamentals": {"loaded": len(fund), "matched": n_fund, "needed": bool(need), "path": "backend/universe/bist_fundamentals.csv", "columns": COLS},
            "simulated": any(r["simulated"] for r in res), "ts": time.time(),
            "note": "Fiyat kriteri gerçek günlük mumlardan hesaplanır. Bilanço kriterleri yalnız girdiğin veriyle çalışır; veri yoksa 'veri yok' denir, uydurulmaz. Yatırım tavsiyesi değildir; gerçek emir gönderilmez."}
