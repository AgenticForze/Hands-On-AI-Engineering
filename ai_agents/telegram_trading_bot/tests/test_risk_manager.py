from datetime import datetime
from zoneinfo import ZoneInfo

from models import OrderType, Side, TradeSignal
from risk_manager import RiskLimits, RiskManager
from storage import Storage

OPEN_MARKET_TIME = datetime(2024, 6, 3, 11, 0, tzinfo=ZoneInfo("America/New_York"))  # a Monday


def make_signal(**overrides) -> TradeSignal:
    defaults = dict(
        symbol="AAPL",
        side=Side.BUY,
        order_type=OrderType.MARKET,
        confidence=0.9,
        reasoning="test",
        quantity=10,
    )
    defaults.update(overrides)
    return TradeSignal(**defaults)


def make_manager(tmp_path, **limit_overrides) -> RiskManager:
    storage = Storage(str(tmp_path / "test.db"))
    limits = RiskLimits(
        max_position_size_usd=10_000,
        max_daily_trades=5,
        daily_loss_limit_usd=500,
        symbol_allowlist=[],
    )
    for key, value in limit_overrides.items():
        setattr(limits, key, value)
    return RiskManager(limits, storage)


def test_approves_valid_signal(tmp_path):
    manager = make_manager(tmp_path)
    result = manager.evaluate(make_signal(), reference_price=100.0, now=OPEN_MARKET_TIME)
    assert result.passed


def test_rejects_when_over_position_size(tmp_path):
    manager = make_manager(tmp_path)
    result = manager.evaluate(make_signal(quantity=1000), reference_price=100.0, now=OPEN_MARKET_TIME)
    assert not result.passed
    assert any("exceeds max" in r for r in result.reasons)


def test_rejects_symbol_not_in_allowlist(tmp_path):
    manager = make_manager(tmp_path, symbol_allowlist=["TSLA"])
    result = manager.evaluate(make_signal(symbol="AAPL"), reference_price=100.0, now=OPEN_MARKET_TIME)
    assert not result.passed
    assert any("allowlist" in r for r in result.reasons)


def test_rejects_duplicate_signal_within_window(tmp_path):
    manager = make_manager(tmp_path)
    signal = make_signal()
    manager.storage.save_signal(signal)
    result = manager.evaluate(make_signal(), reference_price=100.0, now=OPEN_MARKET_TIME)
    assert not result.passed
    assert any("duplicate" in r for r in result.reasons)


def test_rejects_when_market_closed(tmp_path):
    manager = make_manager(tmp_path)
    closed_time = datetime(2024, 6, 3, 3, 0, tzinfo=ZoneInfo("America/New_York"))
    result = manager.evaluate(make_signal(), reference_price=100.0, now=closed_time)
    assert not result.passed
    assert any("market is currently closed" in r for r in result.reasons)


def test_rejects_when_daily_trade_limit_reached(tmp_path):
    manager = make_manager(tmp_path, max_daily_trades=0)
    result = manager.evaluate(make_signal(), reference_price=100.0, now=OPEN_MARKET_TIME)
    assert not result.passed
    assert any("max daily trades" in r for r in result.reasons)
