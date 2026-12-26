"""Broker adapter contract. v0.3 intentionally ships NO real broker implementation (rule 10).

A future live adapter (v1.0) must: (1) require an explicit per-order human approval, (2) pass the Risk Gate,
(3) respect the Kill Switch, (4) log the order with the decision id. Until then every call raises."""
from __future__ import annotations

from abc import ABC, abstractmethod


class LiveTradingDisabled(RuntimeError):
    pass


class BrokerAdapter(ABC):
    @abstractmethod
    def place_order(self, *args, **kwargs):  # pragma: no cover - interface
        ...


class DisabledBroker(BrokerAdapter):
    def place_order(self, *args, **kwargs):
        raise LiveTradingDisabled("Gerçek emir gönderimi bu sürümde kapalıdır. Yalnızca simülasyon / paper trading çalışır.")
