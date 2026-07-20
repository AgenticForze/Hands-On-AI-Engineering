# Telegram Trading Bot

> Listens to a Telegram trading-signal channel, extracts structured trade instructions with Claude, and places approved orders through Robinhood or Schwab.

## Overview

This project turns a Telegram channel that posts free-form trade calls ("BUY 10 AAPL @
150", "long TSLA here, small size") into an auditable, risk-checked, human-approved
order pipeline:

1. A Telethon client listens to a Telegram channel you're a member of.
2. Claude extracts a structured trade signal from each message (or discards the message
   if it isn't an actionable, unambiguous signal).
3. A risk manager checks the signal against configurable limits (position size, daily
   trade count, daily loss limit, symbol allowlist, market hours, duplicate signals).
4. If it passes, you get an approval prompt in Telegram and must explicitly reply
   `APPROVE <id>` before anything is sent to a broker — nothing executes automatically.
5. The order is placed through a pluggable broker adapter (paper/simulated, Robinhood,
   or Schwab) and every stage is logged to a local SQLite audit trail.

Who this is for: developers who follow a signal channel and want a disciplined,
inspectable pipeline between "someone posted a call" and "an order exists" — with a
human still in the loop and a paper-trading mode to validate everything risk-free first.

## Features

- **LLM-based signal extraction** — Claude reads free-form channel text and returns a
  structured trade signal (symbol, side, size, order type, price), or nothing at all if
  the message isn't an unambiguous, actionable instruction.
- **Configurable risk manager** — max position size, max trades/day, daily loss limit,
  symbol allowlist, market-hours check, and a duplicate-signal guard, all enforced before
  a human is even asked to approve anything.
- **Human-in-the-loop approval** — every order requires an explicit `APPROVE <id>` reply
  in Telegram before it's placed; requests auto-expire if not actioned in time.
- **Broker-agnostic execution** — a single `BrokerClient` interface with paper (simulated),
  Robinhood, and Schwab adapters; switching brokers is a one-line config change.
- **Full audit trail** — every raw message, parsed signal, risk decision, approval
  decision, and order result is persisted to SQLite for later review.

## Tech Stack

**Frameworks & Libraries:**
- [Telethon](https://docs.telethon.dev/) — Telegram user-client for listening/replying
- [Anthropic Claude](https://docs.anthropic.com/) — structured trade-signal extraction
- `robin_stocks` — unofficial Robinhood trading API
- `schwab-py` — official Schwab Developer API client
- `yfinance` — live quotes for paper-mode fills and market-hours reference

**Additional Tools:**
- SQLite (stdlib `sqlite3`) — signal/order/approval/audit persistence, no external DB
- `python-dotenv` — `.env` configuration loading
- `pytest` — unit tests

## Prerequisites

Before you begin, ensure you have:

- Python 3.9 or higher (uses `zoneinfo` from the standard library)
- API keys / credentials for:
  - [ ] Anthropic (`ANTHROPIC_API_KEY`)
  - [ ] Telegram API (`TELEGRAM_API_ID` / `TELEGRAM_API_HASH` from https://my.telegram.org/apps)
  - [ ] Robinhood account credentials (only if `BROKER=robinhood`)
  - [ ] Schwab Developer app (`SCHWAB_APP_KEY` / `SCHWAB_APP_SECRET`, only if `BROKER=schwab`)
- Basic understanding of brokerage order types (market vs. limit) and that this executes
  real trades if misconfigured — read [Risk & Compliance](#risk--compliance) below first.

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/Sumanth077/Hands-On-AI-Engineering.git
cd Hands-On-AI-Engineering/ai_agents/telegram_trading_bot
```

### 2. Create Virtual Environment (Recommended)

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and fill in, at minimum, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`,
`TELEGRAM_PHONE_NUMBER`, `TELEGRAM_SOURCE_CHANNEL`, and `ANTHROPIC_API_KEY`. Leave
`TRADING_MODE=paper` and `BROKER=paper` while you get everything working.

### 5. First Run: Telegram Login

The first time you run the bot, Telethon will prompt you in the terminal for the login
code Telegram texts/sends to your account (and your 2FA password if enabled). This
creates a local session file (`<TELEGRAM_SESSION_NAME>.session`) so future runs don't
need to log in again — treat this file like a credential, it grants full account access.

### 6. Schwab OAuth setup (only if `BROKER=schwab`)

1. Register an app at https://developer.schwab.com and get it approved for trading APIs.
2. Set `SCHWAB_APP_KEY`, `SCHWAB_APP_SECRET`, `SCHWAB_CALLBACK_URL` in `.env`.
3. On first use, `schwab-py` opens a browser for an interactive OAuth login and then
   caches a refresh token at `SCHWAB_TOKEN_PATH` — subsequent runs are non-interactive
   until the refresh token expires.

### 7. Robinhood MFA setup (only if `BROKER=robinhood`)

Enable authenticator-app-based two-factor auth on your Robinhood account, and set
`ROBINHOOD_MFA_SECRET` to the base32 secret shown when you scan the QR code (not the
rotating 6-digit code) — `pyotp` uses it to generate fresh codes on each login.

## Usage

### Running the Application

```bash
python app.py
```

The bot logs to stdout as it parses messages, evaluates risk, requests approvals, and
places orders.

### Example Usage

**Input** (message posted in the source Telegram channel):
```
BUY 10 AAPL @ 190 limit, stop 185
```

**Output** (approval prompt sent to your control chat):
```
🔔 Trade signal awaiting approval [a1b2c3d4]
BUY AAPL (10) limit @ 190
Confidence: 95%
Reasoning: Explicit buy instruction with size, symbol, and limit price.

Reply: APPROVE a1b2c3d4  or  REJECT a1b2c3d4  (expires in 5 min)
```

Replying `APPROVE a1b2c3d4` triggers the order and a confirmation reply once it's filled.

## Project Structure

```
telegram_trading_bot/
├── app.py                       # Entry point: wires everything, starts the Telegram event loop
├── config.py                    # Loads/validates .env into a Config object
├── models.py                    # TradeSignal, Order, ApprovalRequest, Position dataclasses
├── telegram_listener.py         # Telethon client: listens + sends approval prompts/replies
├── signal_parser.py             # Claude-based extraction: raw text -> TradeSignal
├── risk_manager.py              # Position/limit/allowlist/market-hours checks
├── approval_manager.py          # Pending-approval tracking + timeout handling
├── storage.py                   # SQLite persistence + audit log
├── brokers/
│   ├── base.py                  # BrokerClient interface
│   ├── paper.py                 # Simulated broker
│   ├── robinhood.py             # Robinhood adapter (unofficial API)
│   └── schwab.py                 # Schwab adapter (official API)
├── prompts/
│   └── signal_extraction_prompt.txt
├── tests/                       # pytest unit tests (parser, risk, paper broker, storage)
├── docs/
│   └── ARCHITECTURE.md          # Flow diagram + module responsibilities
├── requirements.txt
├── .env.example
└── README.md                    # This file
```

## How It Works

**Technical Details:**
- Telegram listening uses a **user client**, not the Bot API, since bots generally can't
  read channel content unless made admin — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
  for why, and the safety implications of that.
- Signal extraction is a single Claude tool-call with a strict JSON schema
  (`prompts/signal_extraction_prompt.txt`); the parser refuses to invent a quantity or
  price that wasn't stated, and returns `None` for anything that isn't an unambiguous,
  actionable instruction.
- Risk checks run entirely offline against the local SQLite ledger (no broker/network
  calls), so they're fast, deterministic, and unit-tested without live credentials.
- No order is ever placed without both a passed risk check **and** an explicit human
  `APPROVE <id>` reply — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#safety-model).
- Paper mode simulates fills against live `yfinance` quotes with a local cash/position
  ledger, so the entire pipeline (parse → risk → approve → fill → audit) is testable
  end-to-end without any brokerage account at all.

## Risk & Compliance

**Read this before enabling `TRADING_MODE=live`.**

- **Robinhood has no official public trading API.** The `robinhood.py` adapter uses
  `robin_stocks`, which reverse-engineers Robinhood's private mobile API. It can break
  without notice when Robinhood changes their backend, and using it may violate
  Robinhood's Terms of Service — including possible account restriction. Use at your own
  risk and discretion.
- **Schwab's API is official** (`schwab-py`, OAuth-based via the Schwab Developer
  Portal), but still requires your own approved developer app and a one-time interactive
  login.
- **Listening to a channel via a personal Telegram account** means the bot acts with
  your account's full privileges. Only point this at channels you legitimately have
  access to and intend to consume for personal automation — not for scraping or
  redistributing someone else's content.
- **This is not financial advice**, and neither Claude's extraction nor the risk manager
  guarantees a signal is a good trade — they only make execution disciplined and
  auditable. Trading involves real risk of loss.
- **Always validate in `TRADING_MODE=paper` / `BROKER=paper` first.** Only switch to a
  live broker once you've watched the full pipeline behave correctly across many signals,
  and start with small `MAX_POSITION_SIZE_USD` / `DAILY_LOSS_LIMIT_USD` values.
- **Never commit `.env`, `data/*.session`, or `data/schwab_token.json`** — they are
  equivalent to account credentials.

[⬆ Back to Top](#telegram-trading-bot)
