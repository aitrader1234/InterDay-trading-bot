# SPY Intraday Strategy Research and Paper-Trading Bot

A Python project that tests an intraday trading rule on SPY one-minute bars, then adapts it to process arriving market data and manage simulated orders. The research question was whether a short-term price deviation could survive transaction costs and beat a matched random-timing benchmark.

## Run the offline demo

From the repository root, use Python 3.13. These commands need no market-data account.

```text
python -m pip install -r requirements-market-data.txt
python -m historical_replay.continuous_intraday_runner --historical-replay r59434 --demo
python -m unittest discover -v
```

The demo emits one JSON trade for a synthetic session. The signal is at 10:34 ET, the simulated entry at 10:36 ET, and the exit at 13:34 ET. The test suite uses synthetic bars and a mocked broker.

## What the experiment found

The original R59434 rule followed a price deviation of at least 24 basis points from an exponential center built from the previous 30 closes, including the signal bar. It checked every five minutes within its historical scan window.

| Development replay metric | R59434 |
| --- | ---: |
| Complete SPY IEX sessions reused during development | 44 |
| Simulated trades | 8 |
| Net simulated P&L as a percentage of fixed per-trade notional, at 5 bps per fill | +7.52% |
| Net simulated P&L as a percentage of fixed per-trade notional, at 10 bps per fill | +6.72% |
| Matched random-timing runs beaten, at either cost | 91.7% |

The candidate missed the 95% random-timing threshold and the +7.5% target at 10 bps per fill. Repeated selection on the same 44 sessions makes these exploratory results. Independent holdout performance is unverified. See [the experiment record](research/R59434.md).

## Run the market-data monitor

```powershell
python .\alpaca_iex_signal_bot.py --prompt-credentials
```

The default monitor shows signals. Add `--paper` to enable one-share simulated orders through Alpaca’s paper endpoint. Paper mode checks each completed regular-session minute after warming up on 30 consecutive bars. It can start mid-session and shortens late holds to fit a scheduled exit before the close. This variation has no historical performance estimate in this repository. See [setup and operation](ALPACA_MARKET_DATA_SETUP.md).

## Code and research

| Area | Where to start |
| --- | --- |
| IEX stream, gap recovery, and late-bar handling | [alpaca_iex_signal_bot.py](alpaca_iex_signal_bot.py) |
| R59434 signal and paper-session rules | [intraday_r59434_strategy.py](intraday_r59434_strategy.py) |
| Simulated order management and restart recovery | [paper_execution.py](paper_execution.py) |
| Historical R59434 replay | [historical_replay/](historical_replay/) |
| Research methods, results, and limitations | [research/R59434.md](research/R59434.md) |
| Strategy variants and runtime behavior | [docs/STRATEGY_AND_BOT_STATUS.md](docs/STRATEGY_AND_BOT_STATUS.md) |
