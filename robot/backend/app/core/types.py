"""Framework-independent data types shared by all engines (numpy only)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}


@dataclass
class Frame:
    """OHLCV candles (closed candles only). Arrays are float64, time is epoch seconds (candle OPEN)."""

    market: str
    symbol: str
    timeframe: str
    source: str  # "binance" | "yahoo" | "simulated"
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    is_simulated: bool = False
    delayed: bool = False
    has_volume: bool = True
    fetched_at: float = field(default_factory=time.time)
    note: str = ""

    def __len__(self) -> int:
        return int(len(self.t))

    @property
    def tf_sec(self) -> int:
        return TF_SECONDS[self.timeframe]

    @property
    def last_open(self) -> float:
        return float(self.t[-1])

    @property
    def last_close_time(self) -> float:
        return float(self.t[-1]) + self.tf_sec

    def upto(self, end: int) -> "Frame":
        """View of the first `end` candles (used by backtests: no look-ahead)."""
        s = slice(0, end)
        return Frame(self.market, self.symbol, self.timeframe, self.source, self.t[s], self.o[s], self.h[s],
                     self.l[s], self.c[s], self.v[s], self.is_simulated, self.delayed, self.has_volume,
                     self.fetched_at, self.note)

    def tail(self, n: int) -> "Frame":
        s = slice(max(0, len(self) - n), None)
        return Frame(self.market, self.symbol, self.timeframe, self.source, self.t[s], self.o[s], self.h[s],
                     self.l[s], self.c[s], self.v[s], self.is_simulated, self.delayed, self.has_volume,
                     self.fetched_at, self.note)

    def candles(self, limit: int = 300) -> list[list[float]]:
        n = len(self)
        a = max(0, n - limit)
        return [[float(self.t[i]), float(self.o[i]), float(self.h[i]), float(self.l[i]), float(self.c[i]),
                 float(self.v[i])] for i in range(a, n)]


@dataclass
class EngineSignal:
    """Output of one analysis engine ("AI"). score in [-1, 1] (bearish..bullish); None when abstaining."""

    engine: str
    label: str
    score: float | None
    confidence: float
    summary: str
    evidence: list[str] = field(default_factory=list)
    lineage: list[str] = field(default_factory=list)  # data sources this engine used (for independence audit)
    directional: bool = True
    abstain: bool = False
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "engine": self.engine, "label": self.label,
            "score": None if self.score is None else round(float(self.score), 4),
            "confidence": round(float(self.confidence), 4), "summary": self.summary,
            "evidence": self.evidence, "lineage": self.lineage, "directional": self.directional,
            "abstain": self.abstain, "metrics": _clean(self.metrics),
        }


def abstain(engine: str, label: str, why: str, lineage: list[str] | None = None, directional: bool = True) -> EngineSignal:
    return EngineSignal(engine, label, None, 0.0, why, [], lineage or [], directional, True, {})


def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if (f != f or f in (float("inf"), float("-inf"))) else round(f, 6)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


clean = _clean


def clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return float(max(lo, min(hi, x)))
