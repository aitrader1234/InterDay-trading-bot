# SPY Intraday Research and Paper-Bot Scaffold

This repository records exploratory SPY one-minute IEX strategy research and a safe signal-preview runner.

## Current state

- The continuous JSON-lines runner defaults to `NullStrategy`.
- The autonomous Alpaca monitor streams SPY minute bars from IEX and defaults to R59434 signal previews. M2M-01 is selectable with `-Strategy m2m01`.
- The monitor supports hidden credential prompts for market-data authentication.
- The monitor starts in preview mode. R59434 can submit simulated SPY orders with the explicit `--paper` option.
- R59434 and M2M-01 are exploratory candidates.

See [Alpaca market-data setup](ALPACA_MARKET_DATA_SETUP.md), [strategy and bot status](docs/STRATEGY_AND_BOT_STATUS.md), [research archive](research/README.md), and [MCD-01 preview rules](INTRADAY_MCD01_PREVIEW.md).

## Start the live, read-only monitor

Install the pinned SDK dependency and run:

```powershell
python -m pip install -r requirements-market-data.txt
python .\alpaca_iex_signal_bot.py --prompt-credentials
```

The launcher securely prompts for the Alpaca API key ID and secret. Do not store credentials in this repository or commit them. Press Ctrl+C to stop.

You can start mid-session. The monitor catches up from earlier Alpaca IEX bars and shows the latest minute and decision in a terminal progress bar. R59434 checks for a signal at five-minute boundaries. See [setup and limitations](ALPACA_MARKET_DATA_SETUP.md).

## Research record

The archive contains all 48 frozen strategy specifications, their freeze hashes, all 48 result JSON files (144 result IDs, 143 distinct exact rules), and the full audit trail and scorecards. Every experiment reuses the same 44 complete IEX sessions from 2020-07-27 through 2021-12-31, so the findings are exploratory rather than independent evidence. No candidate passed all six fixed criteria.
