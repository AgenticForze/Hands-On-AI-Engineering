# Architecture

## Flow

```mermaid
flowchart TD
    A[Telegram source channel] -->|Telethon user client| B[telegram_listener.py]
    B --> C[signal_parser.py<br/>Claude structured extraction]
    C -->|no signal / low confidence| Z[Discard + audit log]
    C -->|TradeSignal| D[risk_manager.py<br/>limits, allowlist, market hours,<br/>duplicate guard, daily loss/trade caps]
    D -->|rejected| Z
    D -->|approved| E[approval_manager.py<br/>creates ApprovalRequest]
    E --> F[Telegram control chat:<br/>APPROVE / REJECT prompt]
    F -->|REJECT or timeout| Z
    F -->|APPROVE| G[brokers/*.py<br/>place_order]
    G --> H[(SQLite: signals, orders,<br/>approvals, audit_log)]
    G --> I[Confirmation reply in Telegram]
```

## Module responsibilities

- **`telegram_listener.py`** — the only module that talks to Telegram. Listens to the
  configured source channel for new messages and to the control chat for `APPROVE <id>`
  / `REJECT <id>` replies. Orchestrates the pipeline below on each new signal message.
- **`signal_parser.py`** — turns raw message text into a `TradeSignal` (or `None`) using
  a single Claude tool-call with a strict JSON schema (`prompts/signal_extraction_prompt.txt`).
  Refuses to guess a size or price that wasn't stated in the message.
- **`risk_manager.py`** — pure, network-free validation of a signal against configured
  limits (max position size, max trades/day, daily loss limit, symbol allowlist, market
  hours, duplicate-signal guard). Never talks to a broker or Telegram.
- **`approval_manager.py`** — tracks pending `ApprovalRequest`s in memory (persisted to
  SQLite for audit), with a timeout after which a request auto-expires.
- **`brokers/`** — a `BrokerClient` ABC (`base.py`) plus three interchangeable adapters:
  `paper.py` (simulated fills, no real account), `robinhood.py` (unofficial API via
  `robin_stocks`), `schwab.py` (official API via `schwab-py`). Selecting the broker is a
  one-line config change (`BROKER=paper|robinhood|schwab`); nothing else in the pipeline
  needs to know which one is active.
- **`storage.py`** — SQLite persistence for `signals`, `approvals`, `orders`, and an
  append-only `audit_log` so every placed order is traceable back to the raw Telegram
  message that triggered it.
- **`config.py`** — loads and validates all `.env` settings into a single `Config` object;
  fails fast on invalid combinations (e.g. `TRADING_MODE=live` with `BROKER=paper`).
- **`app.py`** — composition root: builds all the above and starts the Telethon event loop.

## Why a Telegram *user* client instead of a bot

Telegram bots generally cannot read messages in a channel unless they're added as an
admin, and most signal-provider channels won't allow that. Telethon instead logs in as
your own Telegram account (via `API_ID`/`API_HASH` + a one-time phone/code login that's
then cached in a local session file), so it can passively read any channel you're already
a member of — the same way the Telegram desktop/mobile app does. This is the standard
approach for this kind of bot, but it does mean the bot is using your real account, so
treat the session file (`data/*.session`) like a credential.

## Safety model

Every signal that reaches a human is one that already passed the risk checks; every order
that reaches a broker is one a human explicitly approved by name (`APPROVE <id>`). There
is no code path that places an order without both steps succeeding. `TRADING_MODE=live`
is a second, explicit switch on top of `BROKER=robinhood|schwab` — you cannot end up live
trading by only setting one of the two.
