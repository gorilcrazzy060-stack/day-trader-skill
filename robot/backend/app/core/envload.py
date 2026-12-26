"""`.env` dosyasını ortam değişkenlerine yükler (python-dotenv gerekmez). Var olan ortam değişkeni ASLA ezilmez.
Aranan yerler: çalışma klasörü, backend klasörü, proje kökü."""
from __future__ import annotations

import os
from pathlib import Path


def _parse(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].rstrip()
        if k:
            out[k] = v
    return out


def load_env(extra: list[Path] | None = None) -> list[str]:
    here = Path(__file__).resolve()
    cands = [Path.cwd() / ".env", here.parents[2] / ".env", here.parents[3] / ".env"] + list(extra or [])
    loaded: list[str] = []
    for p in cands:
        try:
            if p.is_file():
                for k, v in _parse(p.read_text(encoding="utf-8-sig")).items():
                    if v != "" and k not in os.environ:
                        os.environ[k] = v
                loaded.append(str(p))
        except OSError:
            pass
    return loaded
