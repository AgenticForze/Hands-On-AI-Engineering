"""Robinhood adapter, built on the unofficial `robin_stocks` library.

Robinhood has no official public trading API. `robin_stocks` reverse-engineers
Robinhood's private mobile API, which:
  - can break without notice when Robinhood changes their app backend
  - may violate Robinhood's Terms of Service
  - requires handling login MFA (an authenticator TOTP secret, not a bot token)

Use at your own risk, and always validate against BROKER=paper first. See the
project README's "Risk & Compliance" section before enabling this in TRADING_MODE=live.
"""

from __future__ import annotations

from typing import Optional

from models import Order, OrderType, Position, Side, TradeSignal

from .base import BrokerClient, BrokerError, resolve_quantity


class RobinhoodBroker(BrokerClient):
    name = "robinhood"

    def __init__(self, username: Optional[str], password: Optional[str], mfa_secret: Optional[str] = None):
        if not username or not password:
            raise BrokerError("ROBINHOOD_USERNAME and ROBINHOOD_PASSWORD are required")
        self.username = username
        self.password = password
        self.mfa_secret = mfa_secret
        self._rh = None

    def _client(self):
        if self._rh is None:
            import pyotp
            import robin_stocks.robinhood as rh

            mfa_code = pyotp.TOTP(self.mfa_secret).now() if self.mfa_secret else None
            rh.login(username=self.username, password=self.password, mfa_code=mfa_code)
            self._rh = rh
        return self._rh

    def get_quote(self, symbol: str) -> float:
        rh = self._client()
        quote = rh.stocks.get_latest_price(symbol)
        if not quote or quote[0] is None:
            raise BrokerError(f"No Robinhood quote available for {symbol}")
        return float(quote[0])

    def get_buying_power(self) -> float:
        rh = self._client()
        profile = rh.profiles.load_account_profile()
        return float(profile.get("buying_power", 0.0))

    def get_positions(self) -> list[Position]:
        rh = self._client()
        holdings = rh.account.build_holdings()
        return [
            Position(symbol=symbol, quantity=float(data["quantity"]), average_price=float(data["average_buy_price"]))
            for symbol, data in holdings.items()
        ]

    def place_order(self, signal: TradeSignal) -> Order:
        rh = self._client()
        price = signal.limit_price if signal.order_type == OrderType.LIMIT else self.get_quote(signal.symbol)
        quantity = resolve_quantity(signal, price)

        if signal.side == Side.BUY:
            if signal.order_type == OrderType.LIMIT:
                result = rh.orders.order_buy_limit(signal.symbol, quantity, signal.limit_price)
            else:
                result = rh.orders.order_buy_market(signal.symbol, quantity)
        else:
            if signal.order_type == OrderType.LIMIT:
                result = rh.orders.order_sell_limit(signal.symbol, quantity, signal.limit_price)
            else:
                result = rh.orders.order_sell_market(signal.symbol, quantity)

        if not result or "id" not in result:
            raise BrokerError(f"Robinhood order failed: {result}")

        return Order(
            signal_id=signal.signal_id,
            symbol=signal.symbol,
            side=signal.side,
            order_type=signal.order_type,
            quantity=quantity,
            broker=self.name,
            limit_price=signal.limit_price,
            status=result.get("state", "submitted"),
            broker_order_id=result.get("id"),
        )
