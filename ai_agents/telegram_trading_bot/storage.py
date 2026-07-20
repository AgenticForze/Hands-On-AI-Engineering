"""SQLite persistence for signals, orders, approvals, and the audit trail."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from models import ApprovalRequest, ApprovalStatus, Order, TradeSignal

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    signal_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    order_type TEXT NOT NULL,
    quantity REAL,
    notional_usd REAL,
    limit_price REAL,
    confidence REAL NOT NULL,
    reasoning TEXT,
    raw_text TEXT,
    source_message_id INTEGER,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    signal_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    resolved_at REAL,
    FOREIGN KEY (signal_id) REFERENCES signals(signal_id)
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    signal_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    order_type TEXT NOT NULL,
    quantity REAL NOT NULL,
    broker TEXT NOT NULL,
    limit_price REAL,
    fill_price REAL,
    status TEXT NOT NULL,
    broker_order_id TEXT,
    created_at REAL NOT NULL,
    FOREIGN KEY (signal_id) REFERENCES signals(signal_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stage TEXT NOT NULL,
    signal_id TEXT,
    detail TEXT,
    created_at REAL NOT NULL
);
"""


class Storage:
    def __init__(self, db_path: str):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def log_audit(self, stage: str, detail: str, signal_id: Optional[str] = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_log (stage, signal_id, detail, created_at) VALUES (?, ?, ?, ?)",
                (stage, signal_id, detail, time.time()),
            )

    def save_signal(self, signal: TradeSignal) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO signals
                (signal_id, symbol, side, order_type, quantity, notional_usd,
                 limit_price, confidence, reasoning, raw_text, source_message_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.signal_id,
                    signal.symbol,
                    signal.side.value,
                    signal.order_type.value,
                    signal.quantity,
                    signal.notional_usd,
                    signal.limit_price,
                    signal.confidence,
                    signal.reasoning,
                    signal.raw_text,
                    signal.source_message_id,
                    signal.created_at,
                ),
            )

    def save_approval(self, request: ApprovalRequest) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (approval_id, signal_id, status, created_at, resolved_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET status=excluded.status, resolved_at=excluded.resolved_at
                """,
                (
                    request.approval_id,
                    request.signal.signal_id,
                    request.status.value,
                    request.created_at,
                    time.time() if request.status != ApprovalStatus.PENDING else None,
                ),
            )

    def save_order(self, order: Order) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO orders
                (order_id, signal_id, symbol, side, order_type, quantity, broker,
                 limit_price, fill_price, status, broker_order_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order.order_id,
                    order.signal_id,
                    order.symbol,
                    order.side.value,
                    order.order_type.value,
                    order.quantity,
                    order.broker,
                    order.limit_price,
                    order.fill_price,
                    order.status,
                    order.broker_order_id,
                    order.created_at,
                ),
            )

    def trades_today_count(self) -> int:
        start_of_day = _start_of_day_epoch()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE created_at >= ? AND status != 'rejected'",
                (start_of_day,),
            ).fetchone()
            return int(row["c"])

    def realized_pnl_today(self) -> float:
        """Sum of (fill_price - limit_price) * quantity for sell orders filled today.

        Simplified PnL tracking suitable for the paper-trading ledger; live brokers
        should be queried directly for authoritative account PnL.
        """
        start_of_day = _start_of_day_epoch()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT side, fill_price, quantity FROM orders "
                "WHERE created_at >= ? AND status = 'filled'",
                (start_of_day,),
            ).fetchall()
        pnl = 0.0
        for row in rows:
            if row["side"] == "sell" and row["fill_price"] is not None:
                pnl += row["fill_price"] * row["quantity"]
            elif row["side"] == "buy" and row["fill_price"] is not None:
                pnl -= row["fill_price"] * row["quantity"]
        return pnl

    def recent_signal_for_symbol(self, symbol: str, side: str, window_seconds: int) -> bool:
        cutoff = time.time() - window_seconds
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM signals WHERE symbol = ? AND side = ? AND created_at >= ?",
                (symbol, side, cutoff),
            ).fetchone()
            return int(row["c"]) > 0


def _start_of_day_epoch() -> float:
    now = time.localtime()
    start = time.struct_time((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))
    return time.mktime(start)
