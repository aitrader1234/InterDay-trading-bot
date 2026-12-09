# SPY One-Minute Paper-Trading Bot

A Python project that checks SPY every completed market minute and can submit simulated orders to Alpaca. SPY tracks the S&P 500. The project tests whether unusually large moves away from a recent price average tend to continue, and whether enough of that movement remains after trading costs.

The one-minute bot waits for 30 consecutive bars, then goes long or short when the latest close is at least 0.24% above or below its recent exponential average. It plans at most one trade per session. Entry is scheduled two minutes after the signal bar starts. The bot targets a 178-minute hold and moves the scheduled exit earlier when needed to fit before market close. A mid-session start uses earlier bars to rebuild context before checking for a fresh signal.

## Run the offline demo

From the repository root, use Python 3.13. These commands need no market-data account.

```text
python -m pip install -r requirements-market-data.txt
python -m historical_replay.continuous_intraday_runner --historical-replay r59434-paper --demo
python -m unittest discover -v
```

The demo runs the one-minute signal code on a synthetic session. It emits a signal at 15:54 ET, simulates entry at 15:56 ET, and caps the exit at 15:59 ET. The test suite uses synthetic bars and a mocked broker.

## What the experiment found

Both rules were replayed on the same 44 complete SPY IEX sessions from September 2020 to December 2021. The original R59434 research rule used a five-minute scan window and a fixed hold. The paper bot checks every minute and caps the exit time.

| Development replay metric | **One-minute paper rule** | Original five-minute rule |
| --- | ---: | ---: |
| Simulated trades | **19** | 8 |
| Net simulated profit / fixed trade size, at 5 basis points per fill | **+2.69%** | +7.52% |
| Net simulated profit / fixed trade size, at 10 basis points per fill | **+0.79%** | +6.72% |

A basis point is 0.01 percentage points. The replay uses scheduled bar-open prices as fill estimates, with costs charged on both legs. The one-minute rule traded more often and retained less after costs. Both figures come from reused development data. Independent holdout performance and broker fills remain unverified. See [the experiment record](research/R59434.md).

## Run the market-data monitor

```powershell
python .\alpaca_iex_signal_bot.py --prompt-credentials --paper
```

Use Alpaca paper credentials for the command above. It enables one-share simulated orders through Alpaca’s paper endpoint. Without `--paper`, the monitor runs the older, five-minute signal preview. See [setup and operation](ALPACA_MARKET_DATA_SETUP.md).

## Code and research

| Area | Where to start |
| --- | --- |
| IEX stream, gap recovery, and late-bar handling | [alpaca_iex_signal_bot.py](alpaca_iex_signal_bot.py) |
| R59434 signal and paper-session rules | [intraday_r59434_strategy.py](intraday_r59434_strategy.py) |
| Simulated order management and restart recovery | [paper_execution.py](paper_execution.py) |
| Replay code for both R59434 variants | [historical_replay/](historical_replay/) |
| Research methods, results, and limitations | [research/R59434.md](research/R59434.md) |
| Strategy variants and runtime behavior | [docs/STRATEGY_AND_BOT_STATUS.md](docs/STRATEGY_AND_BOT_STATUS.md) |
