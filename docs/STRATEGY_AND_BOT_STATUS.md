# Strategy and bot status

## Default strategy

R59434 checks the distance from a 30-close exponential center at five-minute boundaries and follows moves of at least 24 bps. The historical model enters at the second subsequent minute's open and exits 178 minutes after entry. The live-data monitor emits the signal and the corresponding reference timestamps. R59434 is exploratory. The development replay produced +7.52% at 5 bps and +6.72% at 10 bps per fill across eight trades on 44 reused sessions.

## Previous strategy

M2M-01 retains MCD-01's 10:00 ET signal and defines a 10:15 ET recheck after a morning abstention. The research rule uses session VWAP, EMA20 slope over five bars, MACD(12,26,9) histogram direction, and ADX14 at least 20. Development results on the repeated 44-session sample were +7.185% at 5 bps and +4.188% at 10 bps across 30 trades.

M2M-01 remains exploratory. It trails the buy-and-hold benchmark, is below the 95th percentile of matched random timing at both costs, and exceeds the five-best-day concentration cap. It has not passed validation or holdout.

## Current runtime

- `alpaca_iex_signal_bot.py` receives SPY minute bars from Alpaca IEX and emits R59434 decisions by default.
- The launcher accepts `-Strategy m2m01` to select the former monitor strategy.
- `run_alpaca_iex.ps1` requests market-data credentials through hidden prompts and passes them through environment variables.
- The monitor fills late-start and stream gaps from same-session IEX history. After three failed attempts, preview mode pauses entries for the session. Paper mode rebuilds a 30-bar window and resumes on consecutive bars.
- Paper mode updates its rolling window when IEX revises a bar. If the correction invalidates a prior signal, the paper worker can cancel the remaining entry quantity and continues managing any filled shares. Preview mode can invalidate its session on a late correction. Duplicate regular bars can invalidate either mode.
- Interactive terminals display a progress bar with the analyzed minute and the latest R59434 decision.

## Execution status

The default mode shows previews. The `--paper` option uses Alpaca's paper endpoint and checks each completed minute once 30 consecutive bars are available. Late signals can use a shorter hold to fit an exit one minute before the scheduled close. A [development replay](../research/R59434.md) uses the same one-minute decision code and simulated fills. The local journal lets the same workstation recover pending plans after a restart.

## Live-data limits

Alpaca emits bars after the represented minute has ended and may later update bars. The monitor reports signals without claiming historical fills. Full-session completeness is unknown at the time of either signal, so live previews are not validation results or evidence of profitability.

## Setup

See `ALPACA_MARKET_DATA_SETUP.md` for installation and secure credential entry.
