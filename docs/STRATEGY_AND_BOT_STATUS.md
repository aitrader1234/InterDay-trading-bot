# Strategy and bot status

## Current runtime

- `continuous_intraday_runner.py` accepts normalized JSON-lines bars, defaults to `NullStrategy`, and can show local previews.
- `alpaca_iex_signal_bot.py` connects to Alpaca's IEX **market-data stream only**, subscribes to SPY minute bars and late-bar updates, and emits MCD-01 signal previews.
- `run_alpaca_iex.ps1` requests market-data credentials with hidden prompts and passes them to the process through environment variables.
- Alpaca's Python SDK is listed in `requirements-market-data.txt`; it has not been installed in this change.

## Execution status

No trading client, trading endpoint, order request, position manager, or paper-account connection is present. The live monitor cannot create or transmit an order. Credentials are used only to authenticate to Alpaca's market-data stream.

MCD-01 has not passed the required validation or holdout gates, so it remains preview-only. No strategy is enabled to make orders.

## Live-data limits

Alpaca emits minute bars after the represented minute has ended and may send updated bars for late trades. The monitor reports the signal only after the completed 10:00 ET bar arrives; it does not claim the historical next-minute opening price as an available fill. A late updated bar invalidates that session. Missing, duplicate, or out-of-order regular-session minutes suppress the session.

The historic backtest filtered on full-session completeness, which cannot be known when a live 10:00 signal is first produced. A live signal preview therefore is not a backtest replication, validation result, or evidence of profitability. Do not use it to activate order execution.

## Setup

See `ALPACA_MARKET_DATA_SETUP.md` for the data-only launcher, secure credential prompts, and run instructions. No real keys should be placed in GitHub, source files, or chat.
