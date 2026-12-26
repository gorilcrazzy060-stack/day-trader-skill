"""Eulerpool şirket profili (ISIN ile). Anahtar YALNIZ ortam değişkeninden (EULERPOOL_API_KEY) okunur; günlüğe/yanıta yazılmaz.
Şema sağlayıcıya aittir; yanıt olduğu gibi (temizlenip) iletilir, uydurma alan eklenmez."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.eulerpool.com/api/1"
_CACHE: dict[str, tuple[float, dict]] = {}
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def enabled() -> bool:
    return bool(os.environ.get("EULERPOOL_API_KEY", "").strip())


def profile(isin: str) -> dict:
    isin = (isin or "").strip().upper()
    if not ISIN.match(isin):
        raise ValueError("Geçersiz ISIN (örn. US0378331005)")
    key = os.environ.get("EULERPOOL_API_KEY", "").strip()
    if not key:
        raise PermissionError("EULERPOOL_API_KEY tanımlı değil (.env dosyasına ekleyin).")
    hit = _CACHE.get(isin)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    url = f"{BASE}/equity/profile/{isin}?token={urllib.parse.quote(key)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "GlobalAITrading"}), timeout=12) as r:  # noqa: S310 - sabit https
            data = json.loads(r.read(2_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Eulerpool HTTP {e.code}") from None   # URL (anahtar) hataya sızmasın
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise RuntimeError(f"Eulerpool erişilemedi: {type(e).__name__}") from None
    out = {"isin": isin, "source": "Eulerpool", "profile": data, "ts": time.time()}
    _CACHE[isin] = (time.time(), out)
    return out
