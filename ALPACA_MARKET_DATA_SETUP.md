# Alpaca IEX signal monitor setup

## Scope

This runs the R59434 SPY signal monitor on Alpaca's IEX market-data stream. Credentials authenticate market-data access. Signal events contain the planned historical entry and exit timestamps as reference points.

Alpaca emits minute bars after the minute ends and may later emit an update for a late trade. At signal time, the rest of the session's data are still pending. The monitor has no execution or fill reporting.

## Install and launch on Windows

Install the declared dependency once:

```powershell
python -m pip install -r requirements-market-data.txt
```

Start the monitor:

```powershell
.\run_alpaca_iex.ps1
```

Start before 09:30 New York time to capture the opening bar. To select the previous strategy, run `.\run_alpaca_iex.ps1 -Strategy m2m01`.

The launcher requests the API key ID and secret using hidden prompts, passes them to the Python process as environment variables, and removes the variables when it exits. The credentials are not saved in this repository. Do not paste real keys into source files, chat, or GitHub.

The monitor keeps running and retries a dropped stream with backoff. Stop it with Ctrl+C. It writes one JSON object per event to the terminal.

## Data quality

- The feed is fixed to IEX and the symbol is fixed to SPY.
- The monitor uses completed regular-session one-minute bars. The NYSE calendar supplies the session bounds and accounts for early closes.
- If the stream starts after 09:30 ET, misses a minute, receives a duplicate minute, or receives a late updated bar, it suppresses or invalidates that session.
- A later missing bar can invalidate a signal preview already printed. No orders are sent.
- R59434 logs `bar_analyzed` on accepted minutes without signals and `signal_preview_only` when it triggers. From the 10:34 ET bar it checks five-minute boundaries against a 24 bps threshold and emits at most one signal per session. It skips signals whose scheduled exit bar falls outside the regular session.

## Gate status

The current monitor runs in read-only signal-preview mode.
