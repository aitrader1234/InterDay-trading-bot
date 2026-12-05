# SPY Intraday Research and Paper-Bot Scaffold

This repository records exploratory SPY one-minute IEX strategy research and a safe local signal-preview runner.

## Current state

- The continuous runner reads normalized completed bars from standard input and defaults to `NullStrategy`.
- `MCD-01` is available only as a local signal and hypothetical-fill preview.
- There is no direct IEX adapter, broker client, credential handling, or order-submission code.
- No candidate has passed the project's full success criteria. MCD-01 with a 14:00 ET exit remains below the buy-and-hold and matched-random thresholds, and above the five-best-day concentration limit.
- The strategy is not connected to a paper account. No validation or holdout pass exists.

See [strategy and bot status](docs/STRATEGY_AND_BOT_STATUS.md), [the full research archive](research/README.md), and [the preview notes](INTRADAY_MCD01_PREVIEW.md).

## Run the local stream processor

```sh
python continuous_intraday_runner.py --strategy null
```

To opt into local MCD-01 previews:

```sh
python continuous_intraday_runner.py --strategy mcd01-preview
```

It reads newline-delimited JSON bars from standard input and does not fetch market data or send orders. See the preview notes for the input format and gap behavior.

## Research record

The downloadable archive contains all 48 frozen strategy specifications, their freeze hashes, all 48 result JSON files (144 result IDs, 143 distinct exact rules), and the full audit trail and scorecards. Every experiment reuses the same 44 complete IEX sessions from 2020-07-27 through 2021-12-31, so the findings are heavily searched exploratory results, not independent evidence. The archive contains no raw minute bars, credentials, or older A–V/W–Z strategy code.

These records do not establish a profitable strategy. Keep the runner on `NullStrategy` unless all required evidence and authorization gates are met.
