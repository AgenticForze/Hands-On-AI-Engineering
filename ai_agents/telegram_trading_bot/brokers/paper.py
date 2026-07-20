"""Simulated broker: fills orders against live quotes without touching a real account."""

from __future__ import annotations

from typing import Callable, Optional

from models import Order, OrderType, Position, Side, TradeSignal
from storage import Storage

from .base import BrokerClient, BrokerError, resolve_quantity

DEFAULT_STARTING_CASH = 100_000.0


def _yfinance_quote(symbol: str) -> float:
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    price = ticker.fast_info.get("lastPrice") if hasattr(ticker, "fast_info") else None
    if not price:
        history = ticker.history(period="1d")
        if history.empty:
            raise BrokerError(f"No quote available for {symbol}")
        price = float(history["Close"].iloc[-1])
    return float(price)


class PaperBroker(BrokerClient):
    name = "paper"

    def __init__(
        self,
        storage: Storage,
        starting_cash: float = DEFAULT_STARTING_CASH,
        quote_fn: Optional[Callable[[str], float]] = None,
    ):
        self.storage = storage
        self.cash = starting_cash
        self.positions: dict[str, Position] = {}
        self._quote_fn = quote_fn or _yfinance_quote

    def get_quote(self, symbol: str) -> float:
        return self._quote_fn(symbol)

    def get_buying_power(self) -> float:
        return self.cash

    def get_positions(self) -> list[Position]:
        return list(self.positions.values())

    def place_order(self, signal: TradeSignal) -> Order:
        price = signal.limit_price if signal.order_type == OrderType.LIMIT else self.get_quote(signal.symbol)
        quantity = resolve_quantity(signal, price)

        cost = price * quantity
        if signal.side == Side.BUY and cost > self.cash:
            raise BrokerError(f"Insufficient paper cash: need ${cost:,.2f}, have ${self.cash:,.2f}")

        if signal.side == Side.BUY:
            self.cash -= cost
            self._add_to_position(signal.symbol, quantity, price)
        else:
            held = self.positions.get(signal.symbol)
            if not held or held.quantity < quantity:
                raise BrokerError(f"Cannot sell {quantity} {signal.symbol}: no sufficient paper position")
            self.cash += cost
            self._reduce_position(signal.symbol, quantity)

        order = Order(
            signal_id=signal.signal_id,
            symbol=signal.symbol,
            side=signal.side,
            order_type=signal.order_type,
            quantity=quantity,
            broker=self.name,
            limit_price=signal.limit_price,
            fill_price=price,
            status="filled",
        )
        self.storage.save_order(order)
        return order

    def _add_to_position(self, symbol: str, quantity: float, price: float) -> None:
        existing = self.positions.get(symbol)
        if existing is None:
            self.positions[symbol] = Position(symbol=symbol, quantity=quantity, average_price=price)
            return
        total_cost = existing.average_price * existing.quantity + price * quantity
        new_quantity = existing.quantity + quantity
        self.positions[symbol] = Position(
            symbol=symbol, quantity=new_quantity, average_price=total_cost / new_quantity
        )

    def _reduce_position(self, symbol: str, quantity: float) -> None:
        existing = self.positions[symbol]
        remaining = existing.quantity - quantity
        if remaining <= 0:
            del self.positions[symbol]
        else:
            self.positions[symbol] = Position(symbol=symbol, quantity=remaining, average_price=existing.average_price)
