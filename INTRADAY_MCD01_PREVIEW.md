# MCD-01 local preview implementation

## What is implemented

`intraday_mcd01_strategy.py` contains the MCD-01 signal rule with a 14:00 ET exit schedule. It calculates session VWAP, EMA20 slope, MACD(12,26,9) histogram, and ADX14 from completed SPY one-minute bars. It returns a signal description only.

`continuous_intraday_runner.py` consumes newline-delimited JSON bars continuously and prints local preview events. Its default is `NullStrategy`. Selecting `--strategy mcd01-preview` only enables local signal/fill previews; the code has no broker client, network call, credential handling, or order-transmission path.

## Input contract

Each line must be a JSON object with `timestamp`, `symbol`, `open`, `high`, `low`, `close`, `volume`, and `complete: true`. `timestamp` must be timezone-aware and label the completed one-minute bar, matching the research timestamps. An optional `session_close: true` marks the final bar of an early-close session.

Example shape (illustrative only):

```json
{"timestamp":"2026-12-07T09:30:00-05:00","symbol":"SPY","open":680.0,"high":680.2,"low":679.9,"close":680.1,"volume":12345,"complete":true}
```

Run from this directory with `python continuous_intraday_runner.py`. This starts the local stream processor and keeps reading standard input. To preview MCD-01 signals, use `python continuous_intraday_runner.py --strategy mcd01-preview`. End input with Ctrl+Z then Enter on Windows, or pipe a JSON-lines stream. The default NullStrategy emits no signal.

## Data-quality behavior

The signal strategy requires an unbroken sequence from 09:30 through the 10:00 signal bar. A missing or malformed minute suppresses the session signal. If a gap appears after an entry preview, the runner marks the preview aborted. It never fills, interpolates, or silently bridges a gap. This is a local preview behavior, not a substitute for an approved production data adapter.

The historical study selected sessions by completeness over the whole regular session. A live system cannot know at 10:00 whether the later session will be complete. The preview therefore cannot reproduce that future-based sample-selection rule in real time. This mismatch must be resolved and researched before any performance or paper-trading claim.

## Activation status

The MCD-01 14:00 variant did not pass the remaining checks: it trailed same-window buy-and-hold, ranked below the 95th percentile of matched random timing at both costs, and exceeded the 50% five-best-day concentration limit. The user-directed removal of the 100-trade minimum is recorded in the project-level `CRITERIA_CHANGE_LOG.md`; prior scorecards retain their original standard.

This implementation is not connected to a paper account. FactorLab has no paper-runner or broker adapter. The paper bot must remain unconnected and default to NullStrategy until the separate validation, holdout, and paper-authorization gates are satisfied. No data feed was connected and no order was sent.

