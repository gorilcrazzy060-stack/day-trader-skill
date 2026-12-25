"""Kendini geliştirme (DENETİMLİ): ileri doğrulama sonuçlarından motor ağırlığı ÖNERİSİ üretir; kendiliğinden uygulamaz.
Az örnek → küçük düzeltme (daralma / shrinkage). 30 kapanmış tahminden az olan motor için öneri verilmez."""
from __future__ import annotations

MIN_N = 30


def suggest(board: list[dict], weights: dict[str, float]) -> list[dict]:
    out = []
    for b in board:
        n, acc = b["n"], b["accuracy"]
        if n < MIN_N:
            out.append({"engine": b["engine"], "n": n, "accuracy": acc, "suggest": None, "why": f"{n}/{MIN_N} örnek — öneri için yetersiz"})
            continue
        shrunk = (acc * n + 0.5 * 20) / (n + 20)
        mult = max(0.7, min(1.3, 0.5 + shrunk))
        w0 = weights.get(b["engine"])
        out.append({"engine": b["engine"], "n": n, "accuracy": acc, "multiplier": round(mult, 2), "suggest": round(w0 * mult, 3) if w0 else None,
                    "why": f"doğruluk %{acc * 100:.0f} ({n} örnek) → ağırlık ×{mult:.2f} öner (uygulama için elle onay)"})
    return out
