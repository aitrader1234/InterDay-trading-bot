# Strategy and bot status

## Current strategy

The selected research candidate is M2M-01. It retains MCD-01's 10:00 ET signal and adds one 10:15 ET recheck only if the morning check produced no signal. Both use session VWAP, EMA20 slope over five bars, MACD(12,26,9) histogram direction, and ADX14 at least 20. Development results on the repeated 44-session sample were +7.185% at 5 bps and +4.188% at 10 bps across 30 trades.

M2M-01 remains exploratory. It trails the buy-and-hold benchmark, is below the 95th percentile of matched random timing at both costs, and exceeds the five-best-day concentration cap. It has not passed validation or holdout.

## Current runtime

- `alpaca_iex_signal_bot.py` receives SPY minute bars from Alpaca IEX and emits M2M-01 signal previews.
- The 10:15 signal is considered only when the 10:00 check produced no signal.
- `run_alpaca_iex.ps1` requests market-data credentials through hidden prompts and passes them through environment variables.
- The monitor suppresses sessions with missing/duplicate bars and invalidates sessions after late-bar updates.

## Execution status

The monitor has no trading client or order endpoint. It cannot place paper or live orders. Order integration remains gated on passing the project's validation and holdout requirements. No keys or order code are included.

## Live-data limits

Alpaca emits bars after the represented minute has ended and may later update bars. The monitor reports signals without claiming historical fills. Full-session completeness is unknown at the time of either signal, so live previews are not validation results or evidence of profitability.

## Setup

See `ALPACA_MARKET_DATA_SETUP.md` for installation and secure credential entry.
