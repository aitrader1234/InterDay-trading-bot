"""Read-only autonomous SPY signal monitor for Alpaca's IEX minute-bar stream.

The Alpaca connection is for market data. The monitor emits previews.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from getpass import GetPassWarning, getpass
import json
import os
import time as time_module
import warnings
from zoneinfo import ZoneInfo

from intraday_mcd01_strategy import Bar, M2M01PreviewStrategy, validate_bar
from intraday_r59434_strategy import R59434PreviewStrategy

ET = ZoneInfo("America/New_York")
SYMBOL = "SPY"
STRATEGIES = {"r59434": R59434PreviewStrategy, "m2m01": M2M01PreviewStrategy}


@lru_cache(maxsize=8)
def nyse_session(day: date) -> tuple[datetime, datetime] | None:
    from pandas_market_calendars import get_calendar

    schedule = get_calendar("NYSE").schedule(start_date=day, end_date=day)
    if schedule.empty:
        return None
    row = schedule.iloc[0]
    return (row["market_open"].to_pydatetime().astimezone(ET),
            row["market_close"].to_pydatetime().astimezone(ET))


def emit(event: dict) -> None:
    """Write machine-readable status without ever printing credential values."""
    print(json.dumps(event, separators=(",", ":"), allow_nan=False), flush=True)


class LiveSignalMonitor:
    """Consumes completed Alpaca bars and emits signal previews only."""

    def __init__(self, strategy_name="r59434", session_lookup=nyse_session) -> None:
        self.strategy_name = strategy_name
        self.strategy = STRATEGIES[strategy_name]()
        self.session_lookup = session_lookup
        self.active_day = None
        self.last_bar_timestamp: datetime | None = None
        self.invalid_days: set[str] = set()
        self.emitted_days: set[str] = set()

    def _regular_session_bar(self, bar):
        stamp = bar.timestamp
        if not isinstance(stamp, datetime) or stamp.tzinfo is None:
            raise ValueError("Alpaca bar timestamp must be timezone-aware")
        local = stamp.astimezone(ET)
        bounds = self.session_lookup(local.date())
        if bounds is None or not bounds[0] <= local < bounds[1]:
            return None
        return local, local.date().isoformat(), bounds

    async def on_bar(self, bar) -> None:
        day = None
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day, (session_open, session_close) = parsed

            if day in self.invalid_days:
                return

            if day != self.active_day:
                self.active_day = day
                self.last_bar_timestamp = None
                self.strategy = STRATEGIES[self.strategy_name]()
                if local != session_open:
                    self.invalid_days.add(day)
                    emit({
                        "event": "session_suppressed",
                        "date": day,
                        "reason": "stream_started_after_regular_open",
                        "orders_enabled": False,
                    })
                    return
            elif self.last_bar_timestamp is not None:
                elapsed = local - self.last_bar_timestamp
                if elapsed != timedelta(minutes=1):
                    self.invalid_days.add(day)
                    emit({
                        "event": "session_suppressed",
                        "date": day,
                        "reason": "missing_or_duplicate_regular_minute",
                        "previous_bar_start_et": self.last_bar_timestamp.isoformat(),
                        "received_bar_start_et": local.isoformat(),
                        "prior_signal_preview_invalidated": day in self.emitted_days,
                        "orders_enabled": False,
                    })
                    return

            normalized = validate_bar(Bar(
                timestamp=local,
                symbol=str(bar.symbol),
                open=float(bar.open),
                high=float(bar.high),
                low=float(bar.low),
                close=float(bar.close),
                volume=float(bar.volume),
                complete=True,
            ))
            self.last_bar_timestamp = local
            if self.strategy_name == "r59434":
                self._emit_r59434(normalized, day, session_open, session_close)
                return
            signal = self.strategy.on_bar(normalized)
            if signal is None:
                return

            self.emitted_days.add(day)
            emit({
                "event": "signal_preview_only",
                "strategy": self.strategy.strategy_id,
                "symbol": SYMBOL,
                "side": signal.direction,
                "signal_bar_start_et": signal.signal_timestamp,
                "bar_received_at_utc": datetime.now(timezone.utc).isoformat(),
                "indicators": {
                    "session_vwap": signal.session_vwap,
                    "ema20": signal.ema20,
                    "ema20_five_bars_ago": signal.ema20_five_bars_ago,
                    "macd_histogram": signal.macd_histogram,
                    "adx14": signal.adx14,
                },
                "execution": "disabled",
                "fill_or_order": None,
                "research_session_complete": False,
                "note": (
                    "Alpaca emits a minute bar after its minute ends. This event is a live "
                    "signal preview only; it does not claim the historical next-bar-open "
                    "price or the full-session completeness used by the research sample."
                ),
            })
        except Exception as exc:
            if day is not None:
                self.invalid_days.add(day)
            emit({
                "event": "bar_rejected",
                "date": day,
                "reason_type": type(exc).__name__,
                "orders_enabled": False,
            })

    def _emit_r59434(self, bar, day, session_open, session_close):
        decision = self.strategy.on_bar(bar, session_open, session_close)
        signal = decision["decision"] == "signal"
        if signal:
            self.emitted_days.add(day)
        emit({
            "event": "signal_preview_only" if signal else "bar_analyzed",
            "strategy": self.strategy.strategy_id,
            "symbol": SYMBOL,
            "bar_start_et": bar.timestamp.isoformat(),
            "bar_received_at_utc": datetime.now(timezone.utc).isoformat(),
            "orders_enabled": False,
            "research_session_complete": False,
            **decision,
        })

    async def on_updated_bar(self, bar) -> None:
        """Fail closed if Alpaca revises a bar after its initial emission."""
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day, _ = parsed
            self.invalid_days.add(day)
            emit({
                "event": "session_invalidated_by_late_bar",
                "date": day,
                "updated_bar_start_et": local.isoformat(),
                "prior_signal_preview_invalidated": day in self.emitted_days,
                "orders_enabled": False,
                "reason": "late_trade_updated_an_already_emitted_minute_bar",
            })
        except Exception as exc:
            emit({
                "event": "updated_bar_rejected",
                "reason_type": type(exc).__name__,
                "orders_enabled": False,
            })


def _load_credentials(prompt=False) -> tuple[str, str]:
    if prompt:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                key = getpass("Alpaca API key ID (market data only): ").strip()
                secret = getpass("Alpaca API secret (market data only): ").strip()
        except GetPassWarning:
            raise SystemExit("Run this command directly in an interactive terminal for hidden input.")
    else:
        key = os.environ.get("APCA_API_KEY_ID", "").strip()
        secret = os.environ.get("APCA_API_SECRET_KEY", "").strip()
    if not key or not secret or key.upper().startswith("YOUR_") or secret.upper().startswith("YOUR_"):
        raise SystemExit(
            "Set APCA_API_KEY_ID and APCA_API_SECRET_KEY in the process environment. "
            "The launcher prompts securely; values are never written to this repository."
        )
    return key, secret


def run_forever(strategy_name="r59434", *, prompt_credentials=False) -> int:
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.live import StockDataStream
        import pandas_market_calendars
    except ImportError as exc:
        raise SystemExit("Install dependencies with python -m pip install -r requirements-market-data.txt") from exc

    key, secret = _load_credentials(prompt_credentials)
    retry_seconds = 1
    monitor = LiveSignalMonitor(strategy_name)
    emit({
        "event": "monitor_starting",
        "symbol": SYMBOL,
        "feed": "iex",
        "strategy": STRATEGIES[strategy_name].strategy_id,
        "mode": "read_only_signal_preview",
        "orders_enabled": False,
    })

    while True:
        stream = StockDataStream(
            api_key=key,
            secret_key=secret,
            feed=DataFeed.IEX,
            data_timeout=180,
        )
        stream.subscribe_bars(monitor.on_bar, SYMBOL)
        stream.subscribe_updated_bars(monitor.on_updated_bar, SYMBOL)
        emit({"event": "stream_connecting", "feed": "iex", "symbol": SYMBOL})

        try:
            stream.run()
            emit({"event": "stream_ended", "retry_seconds": retry_seconds})
        except KeyboardInterrupt:
            stream.stop()
            emit({"event": "monitor_stopped", "orders_enabled": False})
            return 0
        except Exception as exc:
            # Do not print exception text: SDK errors can include request details.
            emit({
                "event": "stream_error",
                "reason_type": type(exc).__name__,
                "retry_seconds": retry_seconds,
                "orders_enabled": False,
            })
        finally:
            try:
                stream.stop()
            except Exception:
                pass

        time_module.sleep(retry_seconds)
        retry_seconds = min(retry_seconds * 2, 60)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", choices=STRATEGIES, default="r59434")
    parser.add_argument("--prompt-credentials", action="store_true",
                        help="enter Alpaca market-data credentials at hidden terminal prompts")
    args = parser.parse_args(argv)
    return run_forever(args.strategy, prompt_credentials=args.prompt_credentials)


if __name__ == "__main__":
    raise SystemExit(main())
