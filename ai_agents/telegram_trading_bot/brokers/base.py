"""Broker-agnostic interface implemented by every adapter (paper, Robinhood, Schwab)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from models import Order, Position, Side, TradeSignal


class BrokerClient(ABC):
    """Common contract every broker adapter must implement.

    Implementations must raise BrokerError (or a subclass) on failure rather than
    letting SDK-specific exceptions leak into the pipeline.
    """

    name: str = "base"

    @abstractmethod
    def get_quote(self, symbol: str) -> float:
        """Return the latest tradable price for `symbol`."""

    @abstractmethod
    def get_buying_power(self) -> float:
        """Return available cash/buying power in USD."""

    @abstractmethod
    def get_positions(self) -> list[Position]:
        """Return currently held positions."""

    @abstractmethod
    def place_order(self, signal: TradeSignal) -> Order:
        """Submit an order for the given signal and return the resulting Order."""


class BrokerError(RuntimeError):
    """Raised when a broker adapter fails to complete an operation."""


def resolve_quantity(signal: TradeSignal, reference_price: float) -> float:
    """Turn a TradeSignal's quantity-or-notional into a concrete share quantity."""
    if signal.quantity is not None:
        return signal.quantity
    if signal.notional_usd is not None and reference_price > 0:
        return round(signal.notional_usd / reference_price, 4)
    raise BrokerError("Cannot resolve order quantity: no quantity, notional, or price available")
