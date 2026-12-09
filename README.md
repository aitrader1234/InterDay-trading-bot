# SPY One-Minute Paper-Trading Bot

A Python project that checks SPY every completed market minute and can submit simulated orders to Alpaca. SPY tracks the S&P 500. The project tests whether unusually large moves away from a recent price average tend to continue, and whether enough of that movement remains after trading costs.

The one-minute bot waits for 30 consecutive bars, then goes long or short when the latest close is at least 0.24% above or below its recent exponential average. It plans at most one trade per session. Entry is scheduled two minutes after the signal bar starts. The bot targets a 178-minute hold and moves the scheduled exit earlier when needed to fit before market close. A mid-session start uses earlier bars to rebuild context before checking for a fresh signal.

## Run locally without an Alpaca account

Install Python 3.13. Download and extract the repository with **Code → Download ZIP**, or clone it with Git:

```text
git clone https://github.com/aitrader1234/InterDay-trading-bot.git
cd InterDay-trading-bot
```

Open a terminal in the extracted or cloned folder that contains `README.md`, then run:

```text
python -m pip install -r requirements-market-data.txt
python -m historical_replay.continuous_intraday_runner --historical-replay r59434-paper --demo
```

The demo prints a JSON event with `"strategy": "R59434-paper-1min"`. On the synthetic session, it emits a signal at 15:54 ET, simulates entry at 15:56 ET, and caps the exit at 15:59 ET. To run the tests with synthetic bars and a mocked broker, use `python -m unittest discover -v`.

## What the experiment found

Both rules were replayed on the same 44 complete SPY IEX sessions from September 2020 to December 2021. The original R59434 research rule used a five-minute scan window and a fixed hold. The paper bot checks every minute and caps the exit time.

| Development replay metric | **One-minute paper rule** | Original five-minute rule |
| --- | ---: | ---: |
| Simulated trades | **19** | 8 |
| Net simulated profit / fixed trade size, at 5 basis points per fill | **+2.69%** | +7.52% |
| Net simulated profit / fixed trade size, at 10 basis points per fill | **+0.79%** | +6.72% |
| Unannualized per-session Sharpe ratio, at 10 basis points per fill | **0.030** | 0.359 |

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
