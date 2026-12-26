"""Runtime configuration for the trading terminal (plain environment variables, no framework imports)."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass


def _f(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


def _b(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class RuntimeConfig:
    app_env: str
    data_mode: str  # auto | live | simulated
    jwt_secret: str
    jwt_expire_minutes: int
    monitor_enabled: bool
    monitor_interval_sec: int
    crypto_fast_sec: int
    seed_demo: bool
    paper_initial_equity: float
    risk_per_trade_pct: float
    max_position_pct: float
    max_daily_loss_pct: float
    max_drawdown_pct: float
    max_open_positions: int
    max_market_exposure_pct: float
    min_net_reward_risk: float
    min_confidence: float
    max_data_age_factor: float
    document_store_path: str  # used only when the SQL document store is not configured


def load() -> RuntimeConfig:
    return RuntimeConfig(
        app_env=os.environ.get("APP_ENV", "development"),
        data_mode=os.environ.get("DATA_MODE", "auto").lower(),
        jwt_secret=os.environ.get("JWT_SECRET", ""),
        jwt_expire_minutes=int(_f("JWT_EXPIRE_MINUTES", 720)),
        monitor_enabled=_b("MONITOR_ENABLED", True),
        monitor_interval_sec=int(_f("MONITOR_INTERVAL_SEC", 300)),
        crypto_fast_sec=int(_f("CRYPTO_FAST_SEC", 30)),
        seed_demo=_b("SEED_DEMO", True),
        paper_initial_equity=_f("PAPER_INITIAL_EQUITY", 100000),
        risk_per_trade_pct=_f("RISK_PER_TRADE_PCT", 0.5),
        max_position_pct=_f("MAX_POSITION_PCT", 10),
        max_daily_loss_pct=_f("MAX_DAILY_LOSS_PCT", 2.0),
        max_drawdown_pct=_f("MAX_DRAWDOWN_PCT", 10.0),
        max_open_positions=int(_f("MAX_OPEN_POSITIONS", 8)),
        max_market_exposure_pct=_f("MAX_MARKET_EXPOSURE_PCT", 40),
        min_net_reward_risk=_f("MIN_NET_REWARD_RISK", 1.5),
        min_confidence=_f("MIN_CONFIDENCE", 0.55),
        max_data_age_factor=_f("MAX_DATA_AGE_FACTOR", 3.0),
        document_store_path=os.environ.get("DOCUMENT_STORE_PATH", ""),
    )


CFG = load()


def light() -> bool:
    """Zayıf sunucu kipi (Render ücretsiz plan: 0,1 işlemci). LIGHT=0/1 ile elle seçilir; verilmezse Render'da açıktır."""
    return _b("LIGHT", bool(os.environ.get("RENDER")))


def workers(n: int) -> int:
    """Hesap havuzunun genişliği. Zayıf sunucuda tek: 12 iş birden dönünce sağlık kontrolü bile cevap alamıyor, Render sunucuyu yeniden başlatıyordu."""
    return 1 if light() else n


VIDEO = False                    # video yapılırken doğru olur: arka plan işleri işlemciyi videoya bırakır


def breathe(cpu0: float, share: float = 0.02) -> None:
    """Hafif kipte arka plan işi: harcanan işlemci süresinin karşılığı kadar uyur ki canlı fiyat ve sayfalar beklemesin.
    cpu0 = işten önceki time.thread_time()."""
    if light():
        time.sleep(min(20.0, max(0.05, (time.thread_time() - cpu0) / share * (2 if VIDEO else 1))))


def reload() -> RuntimeConfig:
    global CFG
    CFG = load()
    return CFG
