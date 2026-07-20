from models import ApprovalRequest, Order, OrderType, Side, TradeSignal
from storage import Storage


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


def test_save_and_query_signal(tmp_path):
    storage = Storage(str(tmp_path / "test.db"))
    signal = make_signal()
    storage.save_signal(signal)

    assert storage.recent_signal_for_symbol("AAPL", "buy", window_seconds=60)
    assert not storage.recent_signal_for_symbol("TSLA", "buy", window_seconds=60)


def test_save_approval_roundtrip(tmp_path):
    storage = Storage(str(tmp_path / "test.db"))
    signal = make_signal()
    storage.save_signal(signal)
    request = ApprovalRequest(signal=signal)
    storage.save_approval(request)  # should not raise


def test_save_order_and_count_trades_today(tmp_path):
    storage = Storage(str(tmp_path / "test.db"))
    signal = make_signal()
    storage.save_signal(signal)

    assert storage.trades_today_count() == 0

    order = Order(
        signal_id=signal.signal_id, symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        quantity=10, broker="paper", fill_price=100.0, status="filled",
    )
    storage.save_order(order)

    assert storage.trades_today_count() == 1


def test_realized_pnl_today(tmp_path):
    storage = Storage(str(tmp_path / "test.db"))
    signal = make_signal()
    storage.save_signal(signal)

    buy = Order(
        signal_id=signal.signal_id, symbol="AAPL", side=Side.BUY, order_type=OrderType.MARKET,
        quantity=10, broker="paper", fill_price=100.0, status="filled",
    )
    sell = Order(
        signal_id=signal.signal_id, symbol="AAPL", side=Side.SELL, order_type=OrderType.MARKET,
        quantity=10, broker="paper", fill_price=110.0, status="filled",
    )
    storage.save_order(buy)
    storage.save_order(sell)

    assert storage.realized_pnl_today() == 100.0


def test_audit_log_does_not_raise(tmp_path):
    storage = Storage(str(tmp_path / "test.db"))
    storage.log_audit("unparseable", "some raw text")
