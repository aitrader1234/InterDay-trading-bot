# Alpaca IEX signal monitor setup

## Scope

This runs a continuous, read-only SPY signal monitor on Alpaca's IEX market-data stream. Credentials authenticate market-data access only. The program has no Alpaca trading client, order endpoint, order request, or position manager. MCD-01 can emit a signal preview only.

The monitor is not an execution test. Alpaca emits minute bars after the minute ends and may later emit an updated bar for a late trade. The code invalidates the session on an update and never claims a fill at the historical next bar's open. The research sample also required a complete regular session; live completeness cannot be known at the 10:00 signal time. A preview is therefore not validation or evidence of live profitability.

## Install and launch on Windows

Install the declared dependency once:

```powershell
python -m pip install -r requirements-market-data.txt
```

Start the monitor:

```powershell
.\run_alpaca_iex.ps1
```

The launcher requests the API key ID and secret using hidden prompts, passes them to the Python process as environment variables, and removes the variables when it exits. The credentials are not saved in this repository. Do not paste real keys into source files, chat, or GitHub.

The monitor keeps running and retries a dropped stream with backoff. Stop it with Ctrl+C. It writes one JSON object per event to the terminal.

## Data quality

- The feed is fixed to IEX and the symbol is fixed to SPY.
- The monitor uses completed regular-session one-minute bars only.
- If the stream starts after 09:30 ET, misses a minute, receives a duplicate minute, or receives a late updated bar, it suppresses or invalidates that session.
- A later missing bar can invalidate a signal preview already printed. No orders are sent.
- A live signal can appear only after the completed 10:00 ET bar arrives, which is after the 10:01 minute has started. The output intentionally reports no entry price or fill.

## Gate status

The user's requested order activation is blocked by the project gate: MCD-01 has not passed the required validation/holdout criteria. This monitor is data-only. Keep any future order integration out until the required evidence and separate authorization are satisfied.
