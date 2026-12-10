# SPY Intraday Research and Paper-Trading Bot

A Python project that compares two intraday rules on SPY and runs the selected rule through Alpaca's paper-trading API. SPY tracks the S&P 500. The project tests whether unusually large moves away from a recent price average tend to continue after trading costs.

The selected rule reads every completed one-minute bar and checks for entries at five-minute intervals. It uses 30 consecutive closes and follows a move at least 0.24% above or below their exponential average. It plans at most one trade per session. Entry is scheduled two minutes after the signal bar starts, followed by a fixed 178-minute hold. On a regular trading day, eligible signal bars run from 10:34 to 12:59 ET so the full hold can fit. A mid-session start uses earlier bars to rebuild context and only acts on a fresh signal.

## Project contributions

I began researching and developing intraday trading strategies in 2024. I finalized this version of the SPY paper-trading bot and published it on GitHub in December 2026.

I designed the code structure, wrote the core code, and led the research. I defined the research question, chose which strategy variants to compare, and interpreted the backtest results. I used Codex to write repetitive portions of the implementation.

## Run locally without an Alpaca account

Install Python 3.13. Download and extract the repository with **Code → Download ZIP**, or clone it with Git:

```text
git clone https://github.com/aitrader1234/InterDay-trading-bot.git
cd InterDay-trading-bot
```

Open a terminal in the extracted or cloned folder that contains `README.md`, then run:

```text
python -m pip install -r requirements-market-data.txt
python -m historical_replay.continuous_intraday_runner --historical-replay r59434 --demo
```

The demo prints a JSON event with `"strategy": "R59434"`, a signal bar at 10:34 ET, a simulated entry at 10:36 ET, and an exit at 13:34 ET. To try the one-minute variant, use `--historical-replay r59434-paper --demo`. To run the tests with synthetic bars and a mocked broker, use `python -m unittest discover -v`.

## What the experiment found

Both rules were replayed on the same 44 complete SPY IEX sessions from September 2020 to December 2021. The original R59434 rule checked every five minutes and used a fixed hold. The second variant checked every minute and shortened late holds so the trade could exit before the close.

| Development replay metric | **Selected five-minute rule** | One-minute variant |
| --- | ---: | ---: |
| Simulated trades | 8 | 19 |
| Net simulated profit / fixed trade size, at 5 basis points per fill | **+7.52%** | +2.69% |
| Net simulated profit / fixed trade size, at 10 basis points per fill | **+6.72%** | +0.79% |
| Unannualized per-session Sharpe ratio, at 10 basis points per fill | **0.359** | 0.030 |

The five-minute rule became the paper bot's default because it returned more after costs and had a higher Sharpe ratio at both cost assumptions on this sample. It generated only eight trades, and the same development data were reused during strategy selection. Independent holdout performance and broker fills remain unverified. A basis point is 0.01 percentage points. The replay estimates fills from scheduled minute-open prices and charges costs on both legs. See [the experiment record](research/R59434.md).

## Run the market-data monitor

```powershell
python .\alpaca_iex_signal_bot.py --prompt-credentials --paper
```

Enter your own Alpaca paper API key ID and secret when the hidden prompts appear. The command enables one-share simulated orders using the five-minute rule. Add `--paper-every-minute` to run the one-minute variant. Omit `--paper` to preview signals without submitting orders. See [setup and operation](ALPACA_MARKET_DATA_SETUP.md).

## Code and research

| Area | Where to start |
| --- | --- |
| IEX stream, gap recovery, and late-bar handling | [alpaca_iex_signal_bot.py](alpaca_iex_signal_bot.py) |
| R59434 signal and paper-session rules | [intraday_r59434_strategy.py](intraday_r59434_strategy.py) |
| Simulated order management and restart recovery | [paper_execution.py](paper_execution.py) |
| Replay code for both R59434 variants | [historical_replay/](historical_replay/) |
| Research methods, results, and limitations | [research/R59434.md](research/R59434.md) |
| Strategy variants and runtime behavior | [docs/STRATEGY_AND_BOT_STATUS.md](docs/STRATEGY_AND_BOT_STATUS.md) |
