"""Schwab adapter, built on the official Schwab Developer API via `schwab-py`.

Requires a Schwab Developer app (app key/secret) approved at
https://developer.schwab.com, plus a one-time interactive OAuth login to produce
a refresh token cached at `SCHWAB_TOKEN_PATH`. See the project README's
"Installation > Schwab OAuth setup" section for the one-time browser login step.
"""

from __future__ import annotations

from typing import Optional

from models import Order, OrderType, Position, Side, TradeSignal

from .base import BrokerClient, BrokerError, resolve_quantity


class SchwabBroker(BrokerClient):
    name = "schwab"

    def __init__(self, app_key: Optional[str], app_secret: Optional[str], callback_url: Optional[str], token_path: str):
        if not app_key or not app_secret:
            raise BrokerError("SCHWAB_APP_KEY and SCHWAB_APP_SECRET are required")
        self.app_key = app_key
        self.app_secret = app_secret
        self.callback_url = callback_url or "https://127.0.0.1:8182"
        self.token_path = token_path
        self._client = None
        self._account_hash = None

    def _get_client(self):
        if self._client is None:
            import schwab

            self._client = schwab.auth.easy_client(
                api_key=self.app_key,
                app_secret=self.app_secret,
                callback_url=self.callback_url,
                token_path=self.token_path,
            )
        return self._client

    def _get_account_hash(self) -> str:
        if self._account_hash is None:
            client = self._get_client()
            resp = client.get_account_numbers()
            resp.raise_for_status()
            accounts = resp.json()
            if not accounts:
                raise BrokerError("No Schwab accounts found for this token")
            self._account_hash = accounts[0]["hashValue"]
        return self._account_hash

    def get_quote(self, symbol: str) -> float:
        client = self._get_client()
        resp = client.get_quote(symbol)
        resp.raise_for_status()
        data = resp.json()
        quote = data.get(symbol, {}).get("quote", {})
        price = quote.get("lastPrice") or quote.get("mark")
        if not price:
            raise BrokerError(f"No Schwab quote available for {symbol}")
        return float(price)

    def get_buying_power(self) -> float:
        client = self._get_client()
        resp = client.get_account(self._get_account_hash())
        resp.raise_for_status()
        data = resp.json()
        return float(data["securitiesAccount"]["currentBalances"]["buyingPower"])

    def get_positions(self) -> list[Position]:
        client = self._get_client()
        resp = client.get_account(self._get_account_hash(), fields=["positions"])
        resp.raise_for_status()
        data = resp.json()
        positions = data["securitiesAccount"].get("positions", [])
        return [
            Position(
                symbol=p["instrument"]["symbol"],
                quantity=float(p["longQuantity"] - p["shortQuantity"]),
                average_price=float(p["averagePrice"]),
            )
            for p in positions
        ]

    def place_order(self, signal: TradeSignal) -> Order:
        import schwab.orders.equities as equity_orders

        price = signal.limit_price if signal.order_type == OrderType.LIMIT else self.get_quote(signal.symbol)
        quantity = resolve_quantity(signal, price)

        if signal.side == Side.BUY:
            builder = (
                equity_orders.equity_buy_limit(signal.symbol, quantity, signal.limit_price)
                if signal.order_type == OrderType.LIMIT
                else equity_orders.equity_buy_market(signal.symbol, quantity)
            )
        else:
            builder = (
                equity_orders.equity_sell_limit(signal.symbol, quantity, signal.limit_price)
                if signal.order_type == OrderType.LIMIT
                else equity_orders.equity_sell_market(signal.symbol, quantity)
            )

        client = self._get_client()
        resp = client.place_order(self._get_account_hash(), builder)
        if resp.status_code >= 400:
            raise BrokerError(f"Schwab order failed: {resp.status_code} {resp.text}")

        order_id = resp.headers.get("Location", "").rstrip("/").split("/")[-1] or None

        return Order(
            signal_id=signal.signal_id,
            symbol=signal.symbol,
            side=signal.side,
            order_type=signal.order_type,
            quantity=quantity,
            broker=self.name,
            limit_price=signal.limit_price,
            status="submitted",
            broker_order_id=order_id,
        )
