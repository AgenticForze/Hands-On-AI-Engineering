"""Extracts structured TradeSignal objects from raw Telegram message text using Claude."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import anthropic

from models import OrderType, Side, TradeSignal

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "signal_extraction_prompt.txt"

EXTRACTION_TOOL = {
    "name": "extract_trade_signal",
    "description": "Record whether the message contains an actionable trade signal, and its fields.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_signal": {"type": "boolean"},
            "symbol": {"type": "string", "description": "Ticker symbol, e.g. AAPL"},
            "side": {"type": "string", "enum": ["buy", "sell"]},
            "order_type": {"type": "string", "enum": ["market", "limit"]},
            "quantity": {"type": ["number", "null"], "description": "Number of shares"},
            "notional_usd": {"type": ["number", "null"], "description": "Dollar amount to trade instead of shares"},
            "limit_price": {"type": ["number", "null"]},
            "stop_loss": {"type": ["number", "null"]},
            "take_profit": {"type": ["number", "null"]},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "reasoning": {"type": "string"},
        },
        "required": ["is_signal", "confidence", "reasoning"],
    },
}

MODEL = "claude-sonnet-5"


class SignalParser:
    def __init__(self, api_key: str, client: Optional[anthropic.Anthropic] = None):
        self.client = client or anthropic.Anthropic(api_key=api_key)
        self.system_prompt = PROMPT_PATH.read_text()

    def parse(self, raw_text: str, source_message_id: Optional[int] = None) -> Optional[TradeSignal]:
        response = self.client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system=self.system_prompt,
            tools=[EXTRACTION_TOOL],
            tool_choice={"type": "tool", "name": "extract_trade_signal"},
            messages=[{"role": "user", "content": raw_text}],
        )
        return self._to_signal(response, raw_text, source_message_id)

    @staticmethod
    def _to_signal(response, raw_text: str, source_message_id: Optional[int]) -> Optional[TradeSignal]:
        tool_use = next((b for b in response.content if b.type == "tool_use"), None)
        if tool_use is None:
            return None
        data = tool_use.input

        if not data.get("is_signal"):
            return None
        if not data.get("symbol") or not data.get("side"):
            return None
        if data.get("quantity") is None and data.get("notional_usd") is None:
            return None

        try:
            return TradeSignal(
                symbol=data["symbol"].upper(),
                side=Side(data["side"]),
                order_type=OrderType(data.get("order_type") or "market"),
                confidence=float(data.get("confidence", 0.0)),
                reasoning=data.get("reasoning", ""),
                quantity=data.get("quantity"),
                notional_usd=data.get("notional_usd"),
                limit_price=data.get("limit_price"),
                stop_loss=data.get("stop_loss"),
                take_profit=data.get("take_profit"),
                source_message_id=source_message_id,
                raw_text=raw_text,
            )
        except ValueError:
            return None
