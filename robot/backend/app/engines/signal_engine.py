import time
from datetime import datetime, timezone


def calculate_signal(
    symbol: str,
    price: float,
    previous_price: float,
    volume: float,
    average_volume: float,
    bid_volume: float,
    ask_volume: float,
    data_timestamp_ms: int,
):
    started = time.perf_counter_ns()

    now_ms = int(time.time() * 1000)
    data_age_ms = now_ms - data_timestamp_ms

    if price <= 0 or previous_price <= 0:
        return {"symbol": symbol, "signal": "NO_DATA"}

    if data_age_ms < 0 or data_age_ms > 2000:
        return {"symbol": symbol, "signal": "NO_SIGNAL", "reason": "STALE_MARKET_DATA", "data_age_ms": data_age_ms}

    if average_volume <= 0:
        return {"symbol": symbol, "signal": "NO_SIGNAL", "reason": "INVALID_VOLUME"}

    total_book = bid_volume + ask_volume

    if total_book <= 0:
        return {"symbol": symbol, "signal": "NO_SIGNAL", "reason": "EMPTY_ORDER_BOOK"}

    momentum = (price - previous_price) / previous_price
    volume_ratio = volume / average_volume
    imbalance = (bid_volume - ask_volume) / total_book

    score = 0.0
    score += max(-1, min(1, momentum * 1000)) * 30      # fiyat momentumu
    score += max(-1, min(1, (volume_ratio - 1))) * 20  # hacim teyidi
    score += imbalance * 50                             # emir defteri dengesizliği

    if score >= 35:
        signal = "BUY"
    elif score <= -35:
        signal = "SELL"
    else:
        signal = "HOLD"

    processing_ms = (time.perf_counter_ns() - started) / 1_000_000

    return {
        "symbol": symbol,
        "signal": signal,
        "score": round(score, 2),
        "momentum": round(momentum, 6),
        "volume_ratio": round(volume_ratio, 2),
        "order_book_imbalance": round(imbalance, 4),
        "data_age_ms": data_age_ms,
        "processing_ms": round(processing_ms, 4),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "execution_authorized": False,
    }
