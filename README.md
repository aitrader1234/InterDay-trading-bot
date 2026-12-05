# SPY Intraday Research and Paper-Bot Scaffold

This repository records exploratory SPY one-minute IEX strategy research and a safe signal-preview runner.

## Current state

- The continuous JSON-lines runner defaults to `NullStrategy`.
- The autonomous Alpaca monitor streams SPY minute bars from IEX and emits M2M-01 signal previews only.
- Credentials are entered at a hidden prompt and passed as environment variables for market-data authentication only.
- There is no trading client, order endpoint, order-submission code, or paper-account connection.
- M2M-01 has not passed the project's required checks or holdout gate.

See [Alpaca market-data setup](ALPACA_MARKET_DATA_SETUP.md), [strategy and bot status](docs/STRATEGY_AND_BOT_STATUS.md), [research archive](research/README.md), and [MCD-01 preview rules](INTRADAY_MCD01_PREVIEW.md).

## Start the live, read-only monitor

Install the pinned SDK dependency and run:

```powershell
python -m pip install -r requirements-market-data.txt
.\run_alpaca_iex.ps1
```

The launcher securely prompts for the Alpaca API key ID and secret. Do not store credentials in this repository or commit them. Press Ctrl+C to stop.

Alpaca emits each minute bar after that minute ends and can send updated bars for late trades. The monitor suppresses incomplete/gapped sessions and invalidates a session if a late update arrives. It reports a signal preview only; it does not assert the historical next-bar-open fill. See [setup and limitations](ALPACA_MARKET_DATA_SETUP.md).

## Research record

The archive contains all 48 frozen strategy specifications, their freeze hashes, all 48 result JSON files (144 result IDs, 143 distinct exact rules), and the full audit trail and scorecards. Every experiment reuses the same 44 complete IEX sessions from 2020-07-27 through 2021-12-31, so the findings are exploratory rather than independent evidence. No candidate passed all six fixed criteria.
