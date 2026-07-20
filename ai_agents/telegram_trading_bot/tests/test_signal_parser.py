from types import SimpleNamespace

from models import OrderType, Side
from signal_parser import SignalParser


class FakeMessagesAPI:
    def __init__(self, tool_input):
        self._tool_input = tool_input

    def create(self, **kwargs):
        block = SimpleNamespace(type="tool_use", input=self._tool_input)
        return SimpleNamespace(content=[block])


class FakeAnthropicClient:
    def __init__(self, tool_input):
        self.messages = FakeMessagesAPI(tool_input)


def make_parser(tool_input) -> SignalParser:
    return SignalParser(api_key="test-key", client=FakeAnthropicClient(tool_input))


def test_parses_explicit_signal():
    parser = make_parser(
        {
            "is_signal": True,
            "symbol": "aapl",
            "side": "buy",
            "order_type": "limit",
            "quantity": 10,
            "notional_usd": None,
            "limit_price": 150.0,
            "confidence": 0.95,
            "reasoning": "explicit instruction",
        }
    )
    signal = parser.parse("BUY 10 AAPL @ 150 limit")
    assert signal is not None
    assert signal.symbol == "AAPL"
    assert signal.side == Side.BUY
    assert signal.order_type == OrderType.LIMIT
    assert signal.quantity == 10
    assert signal.limit_price == 150.0


def test_non_signal_returns_none():
    parser = make_parser(
        {
            "is_signal": False,
            "confidence": 0.1,
            "reasoning": "just commentary",
        }
    )
    assert parser.parse("thoughts on the market today?") is None


def test_missing_size_returns_none():
    parser = make_parser(
        {
            "is_signal": True,
            "symbol": "TSLA",
            "side": "sell",
            "order_type": "market",
            "quantity": None,
            "notional_usd": None,
            "confidence": 0.4,
            "reasoning": "direction only, no size",
        }
    )
    assert parser.parse("bearish on TSLA") is None
