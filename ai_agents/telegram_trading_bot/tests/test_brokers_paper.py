import pytest

from brokers.base import BrokerError
from brokers.paper import PaperBroker
from models import OrderType, Side, TradeSignal
from storage import Storage


def make_broker(tmp_path, starting_cash=10_000.0) -> PaperBroker:
    storage = Storage(str(tmp_path / "test.db"))
    return PaperBroker(storage, starting_cash=starting_cash, quote_fn=lambda symbol: 100.0)


def test_buy_market_order_fills_and_updates_cash_and_position(tmp_path):
    broker = make_broker(tmp_path)
    signal = TradeSignal(
        symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", quantity=10,
    )
    order = broker.place_order(signal)

    assert order.status == "filled"
    assert order.fill_price == 100.0
    assert broker.cash == 10_000.0 - 1_000.0
    assert broker.positions["AAPL"].quantity == 10


def test_sell_without_position_raises(tmp_path):
    broker = make_broker(tmp_path)
    signal = TradeSignal(
        symbol="AAPL", side=Side.SELL, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", quantity=5,
    )
    with pytest.raises(BrokerError):
        broker.place_order(signal)


def test_buy_exceeding_cash_raises(tmp_path):
    broker = make_broker(tmp_path, starting_cash=50.0)
    signal = TradeSignal(
        symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", quantity=10,
    )
    with pytest.raises(BrokerError):
        broker.place_order(signal)


def test_buy_then_sell_round_trip(tmp_path):
    broker = make_broker(tmp_path)
    buy_signal = TradeSignal(
        symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", quantity=10,
    )
    broker.place_order(buy_signal)

    sell_signal = TradeSignal(
        symbol="AAPL", side=Side.SELL, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", quantity=10,
    )
    broker.place_order(sell_signal)

    assert "AAPL" not in broker.positions
    assert broker.cash == 10_000.0


def test_notional_order_resolves_quantity_from_price(tmp_path):
    broker = make_broker(tmp_path)
    signal = TradeSignal(
        symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        confidence=0.9, reasoning="test", notional_usd=500.0,
    )
    order = broker.place_order(signal)
    assert order.quantity == 5.0
