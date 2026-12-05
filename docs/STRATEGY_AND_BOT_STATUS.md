# Strategy and bot status

## What is in this repository

- `continuous_intraday_runner.py`: a continuous JSON-lines processor for completed SPY minute bars.
- `intraday_mcd01_strategy.py`: MCD-01 indicator calculations and signal preview.
- `research/`: frozen strategy specifications, hashes, result files, experiment code, trial log, literature notes, and audit documents.

## What it does not do

The runner does not fetch or subscribe to IEX market data, connect to Alpaca or another broker, handle credentials, create actual fills, or transmit orders. Input prices are treated as hypothetical preview prices. To keep that limit clear, the code reports `local_preview_only` and defaults to `NullStrategy`.

A future data adapter would need to preserve completed-minute timestamps, handle late bar corrections, detect gaps, and resolve the research/live timestamp and session-selection mismatch before any performance claim. No adapter or paper-account connection is included here.

## Current MCD-01 result

The selected exploratory baseline is MCD-01 with the 14:00 ET exit (MCE-03). On the reused 44-session development sample it generated 20 trades, +3.367% net at 5 bps per fill, and +1.369% at 10 bps. It ranked at the 55.3rd and 54.7th percentiles of matched random timing at 5 and 10 bps, respectively; same-window buy-and-hold returned +29.998% at 5 bps, and the five best positive days made up 63.2% of gross positive daily P&L.

It therefore fails the buy-and-hold, matched-random, and day-concentration requirements. Removing the 100-trade requirement after seeing results did not change those failures. No candidate passed all six fixed criteria; validation and holdout have not been run.

## Research limitations

The research archive contains 144 result IDs across 48 families and 143 distinct exact rule specifications. All reuse the same 44 complete IEX sessions, making repeated tuning and selection bias severe. The six early result IDs use a legacy metric schema; the common-metric scorecard covers 138 IDs. The trial-count audit supersedes older cumulative counts in the log but does not rewrite the historical log.

The archive excludes raw market bars and credentials. Read `research/audit/TRIAL_COUNT_AUDIT.md` and `research/audit/DEVELOPMENT_SCORECARD_144.md` before interpreting any individual positive result.
