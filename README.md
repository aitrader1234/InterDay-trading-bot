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

From the repository root, run:

```sh
python continuous_intraday_runner.py --strategy null
```

To opt into local MCD-01 previews:

```sh
python continuous_intraday_runner.py --strategy mcd01-preview
```

The process reads newline-delimited JSON bars from standard input. It does not fetch market data or send orders. Each input row must contain a timezone-aware timestamp, SPY OHLCV, and `complete: true`; see the preview notes for the exact shape and data-gap behavior.

## Research record

The archive contains all 48 frozen exploratory strategy specifications and their freeze records, detailed results for the MCD-related experiments, and the full audit trail and scorecards for 144 result IDs (143 distinct exact rule specifications). All results reuse the same 44 complete IEX sessions from 2020-07-27 through 2021-12-31; this is a heavily searched exploratory sample, not independent evidence. The trial-count audit explains the stale count at the top of the trial log. The archive includes no raw minute bars, credentials, or older A–V/W–Z strategy code.

These records do not establish a profitable strategy. Keep the runner on `NullStrategy` unless all required evidence and authorization gates are met.
