# Alpaca IEX signal monitor setup

## Scope

This runs the R59434 SPY signal monitor on Alpaca's IEX market-data stream. Credentials authenticate market-data access. Signal events contain the planned historical entry and exit timestamps as reference points.

Alpaca emits minute bars after the minute ends and may later emit an update for a late trade. At signal time, the rest of the session's data are still pending. The default monitor displays signals. The paper option also reports simulated orders and fills.

## Install and launch on Windows

Install the declared dependency once:

```powershell
python -m pip install -r requirements-market-data.txt
```

Start the monitor:

```powershell
python .\alpaca_iex_signal_bot.py --prompt-credentials
```

Start at any point in the regular session. When the next completed SPY minute arrives, the monitor fetches earlier IEX bars and catches up before displaying the live decision. To select the previous strategy, add `--strategy m2m01`.

The monitor prompts for the API key ID and secret in the terminal and keeps them in process memory.

The terminal progress bar shows the latest analyzed bar time, its position in the session, and the R59434 decision. BUY and SHORT mark signal previews. SELL and COVER mark the scheduled exits of previews shown during this run. HOLD means no new action on that minute. Add `--json` for machine-readable event logs. Stop with Ctrl+C.

## Data quality

- The feed is fixed to IEX and the symbol is fixed to SPY.
- The monitor uses completed regular-session one-minute bars. The NYSE calendar supplies the session bounds and accounts for early closes.
- A late start or stream gap triggers a request for the missing IEX minutes. The default preview pauses new entries for the session after three failed attempts. In paper mode, the bot can resume the same day once it rebuilds a window of 30 consecutive bars. Earlier bars establish strategy state without replaying their signals as current decisions.
- In paper mode, a late correction updates the rolling window. If the revised prices invalidate a signal, the order worker cancels any unfilled entry and continues to manage any filled quantity. Duplicate stream bars can still invalidate a session.
- In preview mode, a missing bar can invalidate a signal already printed.
- R59434 logs `bar_analyzed` on accepted minutes without signals and `signal_preview_only` when it triggers. From the 10:34 ET bar it checks five-minute boundaries against a 24 bps threshold and emits at most one signal per session. It skips signals whose scheduled exit bar falls outside the regular session.

## Gate status

The default is signal-preview mode. To enable automatic R59434 paper orders, run:

```powershell
python .\alpaca_iex_signal_bot.py --prompt-credentials --paper
```

Use keys for the Alpaca paper account. Paper mode reads one-minute bars and checks for entries at five-minute intervals once 30 consecutive bars are available. It schedules a fixed 178-minute hold and skips signals whose planned exit would fall outside the session. On a 16:00 ET close, the last eligible signal bar starts at 12:59 ET and the last scheduled entry is 13:01 ET. It sizes the entry at one share and exits the quantity that filled. The terminal and Alpaca dashboard show submitted and filled orders separately.

Add `--paper-every-minute` to test the variant that scans every minute and moves late exits to one minute before the close. The [development replay](research/R59434.md) compares both variants using complete historical bars and simulated fills.

Keep the bot running through the exit. If the app stops while a position is open, the scheduled exit resumes when you relaunch the same paper account from this folder. Check the paper dashboard for open orders or positions after a shutdown or an execution error.
