"""Core data models shared across the trading bot pipeline."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class RiskDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass
class TradeSignal:
    """A structured trade instruction extracted from a raw Telegram message."""

    symbol: str
    side: Side
    order_type: OrderType
    confidence: float
    reasoning: str
    quantity: Optional[float] = None
    notional_usd: Optional[float] = None
    limit_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    source_message_id: Optional[int] = None
    raw_text: str = ""
    signal_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        if self.quantity is None and self.notional_usd is None:
            raise ValueError("TradeSignal requires either quantity or notional_usd")
        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            raise ValueError("limit orders require a limit_price")


@dataclass
class RiskCheckResult:
    decision: RiskDecision
    reasons: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.decision == RiskDecision.APPROVED


@dataclass
class ApprovalRequest:
    signal: TradeSignal
    approval_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: float = field(default_factory=time.time)
    timeout_seconds: int = 300

    def is_expired(self, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        return (now - self.created_at) > self.timeout_seconds


@dataclass
class Order:
    signal_id: str
    symbol: str
    side: Side
    order_type: OrderType
    quantity: float
    broker: str
    limit_price: Optional[float] = None
    fill_price: Optional[float] = None
    status: str = "submitted"
    broker_order_id: Optional[str] = None
    order_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: float = field(default_factory=time.time)


@dataclass
class Position:
    symbol: str
    quantity: float
    average_price: float
