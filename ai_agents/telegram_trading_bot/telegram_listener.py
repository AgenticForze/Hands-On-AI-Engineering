"""Telethon-based listener: reads the source channel, runs the pipeline, and
handles the human APPROVE/REJECT reply in the control chat."""

from __future__ import annotations

import logging
import re

from telethon import TelegramClient, events

from approval_manager import ApprovalManager
from brokers.base import BrokerClient, BrokerError
from models import ApprovalStatus, OrderType
from risk_manager import RiskManager
from signal_parser import SignalParser
from storage import Storage

logger = logging.getLogger(__name__)

APPROVAL_REPLY_RE = re.compile(r"^(APPROVE|REJECT)\s+([a-f0-9]{8})$", re.IGNORECASE)


class TradingBotListener:
    def __init__(
        self,
        client: TelegramClient,
        source_channel: str,
        control_chat: str,
        signal_parser: SignalParser,
        risk_manager: RiskManager,
        approval_manager: ApprovalManager,
        broker: BrokerClient,
        storage: Storage,
    ):
        self.client = client
        self.source_channel = source_channel
        self.control_chat = control_chat
        self.signal_parser = signal_parser
        self.risk_manager = risk_manager
        self.approval_manager = approval_manager
        self.broker = broker
        self.storage = storage

    def register_handlers(self) -> None:
        self.client.add_event_handler(
            self._on_signal_message,
            events.NewMessage(chats=self.source_channel),
        )
        self.client.add_event_handler(
            self._on_control_message,
            events.NewMessage(chats=self.control_chat, incoming=True, outgoing=True),
        )

    async def _on_signal_message(self, event) -> None:
        raw_text = event.raw_text or ""
        if not raw_text.strip():
            return

        try:
            signal = self.signal_parser.parse(raw_text, source_message_id=event.id)
        except Exception:
            logger.exception("signal_parser failed on message %s", event.id)
            return

        if signal is None:
            self.storage.log_audit("unparseable", raw_text[:500])
            return

        self.storage.save_signal(signal)
        self.storage.log_audit("parsed", f"{signal.side.value} {signal.symbol} conf={signal.confidence}", signal.signal_id)

        try:
            reference_price = (
                signal.limit_price if signal.order_type == OrderType.LIMIT else self.broker.get_quote(signal.symbol)
            )
        except Exception as exc:
            self.storage.log_audit("quote_failed", str(exc), signal.signal_id)
            return

        risk_result = self.risk_manager.evaluate(signal, reference_price)
        self.storage.log_audit(
            "risk_" + risk_result.decision.value, "; ".join(risk_result.reasons), signal.signal_id
        )
        if not risk_result.passed:
            return

        request = self.approval_manager.create(signal)
        self.storage.log_audit("approval_requested", request.approval_id, signal.signal_id)

        message = (
            f"🔔 Trade signal awaiting approval [{request.approval_id}]\n"
            f"{signal.side.value.upper()} {signal.symbol} "
            f"({signal.quantity or f'${signal.notional_usd:,.2f}'}) "
            f"{signal.order_type.value}"
            + (f" @ {signal.limit_price}" if signal.limit_price else "")
            + f"\nConfidence: {signal.confidence:.0%}\nReasoning: {signal.reasoning}\n\n"
            f"Reply: APPROVE {request.approval_id}  or  REJECT {request.approval_id}"
            f"  (expires in {request.timeout_seconds // 60} min)"
        )
        await self.client.send_message(self.control_chat, message)

    async def _on_control_message(self, event) -> None:
        match = APPROVAL_REPLY_RE.match((event.raw_text or "").strip())
        if not match:
            return

        action, approval_id = match.group(1).upper(), match.group(2).lower()
        request = self.approval_manager.get(approval_id)
        if request is None:
            await event.reply(f"No pending approval found for id {approval_id}")
            return

        resolved = self.approval_manager.resolve(approval_id, approved=(action == "APPROVE"))
        if resolved is None:
            return

        if resolved.status == ApprovalStatus.EXPIRED:
            await event.reply(f"Approval {approval_id} expired before it could be actioned.")
            return
        if resolved.status == ApprovalStatus.REJECTED:
            self.storage.log_audit("approval_rejected", approval_id, resolved.signal.signal_id)
            await event.reply(f"Rejected {resolved.signal.symbol} signal [{approval_id}].")
            return

        self.storage.log_audit("approval_approved", approval_id, resolved.signal.signal_id)
        try:
            order = self.broker.place_order(resolved.signal)
        except BrokerError as exc:
            self.storage.log_audit("order_failed", str(exc), resolved.signal.signal_id)
            await event.reply(f"Order failed for {resolved.signal.symbol}: {exc}")
            return

        self.storage.log_audit("order_placed", order.order_id, resolved.signal.signal_id)
        await event.reply(
            f"✅ {order.side.value.upper()} {order.quantity} {order.symbol} via {order.broker} "
            f"— status: {order.status}"
            + (f" @ {order.fill_price}" if order.fill_price else "")
        )
