"""Pure risk/compliance checks applied to a TradeSignal before it can go to approval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from models import RiskCheckResult, RiskDecision, TradeSignal
from storage import Storage

MARKET_TZ = ZoneInfo("America/New_York")
MARKET_OPEN = dtime(9, 30)
MARKET_CLOSE = dtime(16, 0)
DUPLICATE_WINDOW_SECONDS = 300


@dataclass
class RiskLimits:
    max_position_size_usd: float
    max_daily_trades: int
    daily_loss_limit_usd: float
    symbol_allowlist: list[str]


class RiskManager:
    def __init__(self, limits: RiskLimits, storage: Storage, enforce_market_hours: bool = True):
        self.limits = limits
        self.storage = storage
        self.enforce_market_hours = enforce_market_hours

    def evaluate(self, signal: TradeSignal, reference_price: float, now: datetime | None = None) -> RiskCheckResult:
        reasons: list[str] = []

        if self.limits.symbol_allowlist and signal.symbol not in self.limits.symbol_allowlist:
            reasons.append(f"{signal.symbol} is not in the symbol allowlist")

        notional = self._estimate_notional(signal, reference_price)
        if notional > self.limits.max_position_size_usd:
            reasons.append(
                f"estimated position size ${notional:,.2f} exceeds max ${self.limits.max_position_size_usd:,.2f}"
            )

        if self.storage.trades_today_count() >= self.limits.max_daily_trades:
            reasons.append(f"max daily trades ({self.limits.max_daily_trades}) already reached")

        realized_pnl = self.storage.realized_pnl_today()
        if realized_pnl <= -abs(self.limits.daily_loss_limit_usd):
            reasons.append(
                f"daily loss limit reached (realized PnL ${realized_pnl:,.2f})"
            )

        if self.storage.recent_signal_for_symbol(signal.symbol, signal.side.value, DUPLICATE_WINDOW_SECONDS):
            reasons.append(f"duplicate {signal.side.value} signal for {signal.symbol} within the last 5 minutes")

        if self.enforce_market_hours and not self._is_market_open(now):
            reasons.append("market is currently closed")

        decision = RiskDecision.REJECTED if reasons else RiskDecision.APPROVED
        return RiskCheckResult(decision=decision, reasons=reasons)

    @staticmethod
    def _estimate_notional(signal: TradeSignal, reference_price: float) -> float:
        if signal.notional_usd is not None:
            return signal.notional_usd
        return (signal.quantity or 0) * reference_price

    @staticmethod
    def _is_market_open(now: datetime | None = None) -> bool:
        now = (now or datetime.now(MARKET_TZ)).astimezone(MARKET_TZ)
        if now.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        return MARKET_OPEN <= now.time() <= MARKET_CLOSE
