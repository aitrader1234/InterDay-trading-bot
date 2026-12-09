"""SPY signal monitor with optional Alpaca paper execution."""
from __future__ import annotations

import argparse
import asyncio
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from getpass import GetPassWarning, getpass
import json
import os
import sys
from threading import Lock
import time as time_module
import warnings
from zoneinfo import ZoneInfo

from intraday_mcd01_strategy import Bar, M2M01PreviewStrategy, validate_bar
from historical_replay.r59434_rule import LOOKBACK
from intraday_r59434_strategy import (
    R59434FiveMinutePaperStrategy, R59434PaperSessionStrategy, R59434PreviewStrategy,
)
from minute_progress import TerminalProgress

ET = ZoneInfo("America/New_York")
SYMBOL = "SPY"
MINUTE = timedelta(minutes=1)
HISTORY_ATTEMPTS = 3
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

    def __init__(self, strategy_name="r59434", session_lookup=nyse_session, *,
                 history=None, report=None, clock=None, on_signal=None, on_invalidate=None,
                 paper_session=False, paper_every_minute=False) -> None:
        self.strategy_name = strategy_name
        self.paper_session = paper_session
        self.strategy_factory = STRATEGIES[strategy_name]
        if paper_session:
            self.strategy_factory = (
                R59434PaperSessionStrategy if paper_every_minute else R59434FiveMinutePaperStrategy
            )
        self.strategy = self.strategy_factory()
        self.session_lookup = session_lookup
        self.history = history
        self.report = report or emit
        self.clock = clock
        self.on_signal = on_signal
        self.on_invalidate = on_invalidate
        self.active_day = None
        self.last_bar_timestamp: datetime | None = None
        self.invalid_days: set[str] = set()
        self.emitted_days: set[str] = set()
        self.planned_exit = None
        self.earlier_setup = False
        self.history_attempts = 0
        self.history_buffer = {}
        self.blocked_gap = None

    def _regular_session_bar(self, bar):
        stamp = bar.timestamp
        if not isinstance(stamp, datetime) or stamp.tzinfo is None:
            raise ValueError("Alpaca bar timestamp must be timezone-aware")
        local = stamp.astimezone(ET)
        bounds = self.session_lookup(local.date())
        if bounds is None or not bounds[0] <= local < bounds[1]:
            return None
        return local, local.date().isoformat(), bounds

    @staticmethod
    def _normalize(bar, stamp):
        return validate_bar(Bar(
            timestamp=stamp, symbol=str(bar.symbol), open=float(bar.open),
            high=float(bar.high), low=float(bar.low), close=float(bar.close),
            volume=float(bar.volume), complete=True,
        ))

    def _invalidate(self, day):
        self.invalid_days.add(day)
        if self.on_invalidate is not None and day in self.emitted_days:
            self.on_invalidate(day)

    async def _catch_up(self, first, current, session_open, session_close):
        expected = (current - first) // MINUTE
        if self.history_attempts == 0:
            self.report({"event": "history_loading", "expected_bars": expected})
        missing = None
        error_type = None
        try:
            history = await asyncio.to_thread(self.history, first, current - MINUTE)
            bars = {}
            for raw in history:
                bar = self._normalize(raw, raw.timestamp)
                if not first <= bar.timestamp < current or bar.timestamp in bars:
                    raise ValueError("Unexpected or duplicate historical minute")
                bars[bar.timestamp] = bar
            bars.update(self.history_buffer)
            timestamps = [first + i * MINUTE for i in range(expected)]
            missing = next((stamp for stamp in timestamps if stamp not in bars), None)
        except Exception as exc:
            error_type = type(exc).__name__

        if missing is not None or error_type is not None:
            self.history_attempts += 1
            event = "history_retry_on_next_bar"
            if self.history_attempts >= HISTORY_ATTEMPTS:
                event = "history_rewarming" if self.paper_session else "history_unavailable_for_session"
            self.report({
                "event": event,
                "reason": "missing_iex_minute" if missing else "history_request_unavailable",
                "reason_type": error_type,
                "missing_bar_start_et": missing.isoformat() if missing else None,
                "attempt": self.history_attempts,
                "max_attempts": HISTORY_ATTEMPTS,
                "orders_enabled": False,
            })
            return missing or first

        for stamp in timestamps:
            bar = bars[stamp]
            if self.strategy_name == "r59434":
                decision = self.strategy.on_bar(bar, session_open, session_close,
                                                context_only=self.paper_session)
                if decision["decision"] == "signal":
                    self.earlier_setup = True
            else:
                self.strategy.on_bar(bar)
            self.last_bar_timestamp = bar.timestamp
        self.report({"event": "history_loaded", "bars": expected, "orders_enabled": False})
        self.history_attempts = 0
        self.history_buffer.clear()
        return None

    def _report_blocked_gap(self, bar, session_open, session_close):
        status = "rebuilding 30-bar window" if self.paper_session else "entries paused"
        self._report_minute(bar, session_open, session_close, "bar_received", "HOLD", {
            "decision": "hold",
            "reason": f"IEX gap {self.blocked_gap:%H:%M} ET | {status}",
        })

    def _rewarm(self, bar, session_open, session_close):
        if self.last_bar_timestamp is None or bar.timestamp - self.last_bar_timestamp != MINUTE:
            self.strategy.closes.clear()
        self.last_bar_timestamp = bar.timestamp
        if len(self.strategy.closes) < LOOKBACK - 1:
            self.strategy.on_bar(bar, session_open, session_close, context_only=True)
            self._report_blocked_gap(bar, session_open, session_close)
            return True
        self.blocked_gap = None
        self.history_attempts = 0
        return False

    async def on_bar(self, bar) -> None:
        day = None
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day, (session_open, session_close) = parsed

            if day in self.invalid_days:
                if day == self.active_day and self.blocked_gap is not None:
                    normalized = self._normalize(bar, local)
                    self._report_blocked_gap(normalized, session_open, session_close)
                return

            if day != self.active_day:
                self.active_day = day
                self.last_bar_timestamp = None
                self.strategy = self.strategy_factory()
                self.planned_exit = None
                self.earlier_setup = False
                self.history_attempts = 0
                self.history_buffer.clear()
                self.blocked_gap = None
            first = session_open if self.last_bar_timestamp is None else self.last_bar_timestamp + MINUTE
            if local < first or (local > first and self.history is None):
                self._invalidate(day)
                self.report({
                    "event": "session_suppressed",
                    "date": day,
                    "reason": "missing_or_duplicate_regular_minute",
                    "received_bar_start_et": local.isoformat(),
                    "prior_signal_preview_invalidated": day in self.emitted_days,
                    "orders_enabled": False,
                })
                return
            normalized = self._normalize(bar, local)
            if self.paper_session and self.blocked_gap is not None:
                if not self._rewarm(normalized, session_open, session_close):
                    self._emit_r59434(normalized, day, session_open, session_close)
                return
            if local > first:
                if self.paper_session:
                    first = max(first, local - (LOOKBACK - 1) * MINUTE)
                    self.history_buffer = {
                        stamp: item for stamp, item in self.history_buffer.items() if stamp >= first
                    }
                    if self.last_bar_timestamp is not None and first > self.last_bar_timestamp + MINUTE:
                        self.strategy.closes.clear()
                missing = await self._catch_up(first, local, session_open, session_close)
                if missing is not None:
                    self.history_buffer[local] = normalized
                    if self.history_attempts >= HISTORY_ATTEMPTS:
                        self.blocked_gap = missing
                        self.history_buffer.clear()
                        if self.paper_session:
                            self.strategy.closes.clear()
                            self._rewarm(normalized, session_open, session_close)
                        else:
                            self._invalidate(day)
                            self._report_blocked_gap(normalized, session_open, session_close)
                    return

            self.last_bar_timestamp = local
            if self.strategy_name == "r59434":
                self._emit_r59434(normalized, day, session_open, session_close)
                return
            signal = self.strategy.on_bar(normalized)
            if signal is None:
                return

            self.emitted_days.add(day)
            self.report({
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
                self._invalidate(day)
            self.report({
                "event": "bar_rejected",
                "date": day,
                "reason_type": type(exc).__name__,
                "orders_enabled": False,
            })

    def _emit_r59434(self, bar, day, session_open, session_close):
        delayed = self.clock is not None and self.clock() >= bar.timestamp + 2 * MINUTE
        decision = self.strategy.on_bar(bar, session_open, session_close,
                                        context_only=self.paper_session and delayed)
        event = "bar_analyzed"
        action = "HOLD"
        if delayed:
            if decision["decision"] == "signal":
                self.earlier_setup = True
            decision = {"decision": "hold", "reason": "delayed_bar_analyzed_for_context"}
        elif decision["decision"] == "signal":
            event = "signal_preview_only"
            action = "BUY" if decision["side"] == "long" else "SHORT"
            exit_at = datetime.fromisoformat(decision["reference_exit_bar_start_et"])
            self.planned_exit = (exit_at, "SELL" if action == "BUY" else "COVER")
            self.emitted_days.add(day)
        elif self.planned_exit is not None and bar.timestamp >= self.planned_exit[0]:
            event = "exit_preview_only"
            exit_at, action = self.planned_exit
            decision = {"decision": "exit_preview", "reference_exit_bar_start_et": exit_at.isoformat()}
            self.planned_exit = None
        elif self.earlier_setup:
            decision["reason"] = "earlier_setup_already_passed"
        self._report_minute(bar, session_open, session_close, event, action, decision)
        if event == "signal_preview_only" and self.on_signal is not None:
            self.on_signal(decision)

    def _report_minute(self, bar, session_open, session_close, event, action, decision):
        self.report({
            "event": event,
            "action": action,
            "reached_minute": (bar.timestamp - session_open) // MINUTE + 1,
            "session_minutes": (session_close - session_open) // MINUTE,
            "strategy": self.strategy.strategy_id,
            "symbol": SYMBOL,
            "bar_start_et": bar.timestamp.isoformat(),
            "bar_received_at_utc": datetime.now(timezone.utc).isoformat(),
            "orders_enabled": False,
            "research_session_complete": False,
            **decision,
        })

    async def on_updated_bar(self, bar) -> None:
        """Apply paper-mode corrections without stopping later minute checks."""
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day, _ = parsed
            if day in self.invalid_days:
                return
            if self.paper_session:
                if day == self.active_day:
                    self._apply_paper_revision(self._normalize(bar, local), day)
                return
            self._invalidate(day)
            self.report({
                "event": "session_invalidated_by_late_bar",
                "date": day,
                "updated_bar_start_et": local.isoformat(),
                "prior_signal_preview_invalidated": day in self.emitted_days,
                "orders_enabled": False,
                "reason": "late_trade_updated_an_already_emitted_minute_bar",
            })
        except Exception as exc:
            self.report({
                "event": "updated_bar_rejected",
                "reason_type": type(exc).__name__,
                "orders_enabled": False,
            })

    def _apply_paper_revision(self, bar, day):
        if bar.timestamp in self.history_buffer:
            self.history_buffer[bar.timestamp] = bar
        changed, invalidated = self.strategy.revise_bar(bar, self.last_bar_timestamp)
        if invalidated and self.on_invalidate is not None:
            self.on_invalidate(day)
        if changed or invalidated:
            self.report({
                "event": "iex_bar_revision_applied",
                "updated_bar_start_et": bar.timestamp.isoformat(),
                "prior_signal_preview_invalidated": invalidated,
            })


def _load_credentials(prompt=False, paper=False) -> tuple[str, str]:
    if prompt:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                scope = "paper account" if paper else "market data only"
                key = getpass(f"Alpaca API key ID ({scope}): ").strip()
                secret = getpass(f"Alpaca API secret ({scope}): ").strip()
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


def run_forever(strategy_name="r59434", *, prompt_credentials=False, json_output=False,
                paper=False, paper_every_minute=False) -> int:
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.data.live import StockDataStream
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame
        import pandas_market_calendars
    except ImportError as exc:
        raise SystemExit("Install dependencies with python -m pip install -r requirements-market-data.txt") from exc

    key, secret = _load_credentials(prompt_credentials, paper)
    retry_seconds = 1
    output = TerminalProgress() if sys.stdout.isatty() and not json_output else emit
    output_lock = Lock()

    def report(event):
        with output_lock:
            output(event)

    execution = None
    if paper:
        from paper_execution import PaperExecution
        try:
            execution = PaperExecution.connect(key, secret, report)
        except Exception as exc:
            raise SystemExit(
                f"Could not verify the Alpaca paper account ({type(exc).__name__}). "
                "Use the API key and secret from your Alpaca paper account."
            ) from None

    historical_client = StockHistoricalDataClient(api_key=key, secret_key=secret)

    def history(first, last):
        response = historical_client.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=SYMBOL, timeframe=TimeFrame.Minute, feed=DataFeed.IEX,
            start=first, end=last,
        ))
        return response.data.get(SYMBOL, ())

    monitor = LiveSignalMonitor(strategy_name, history=history, report=report,
                                clock=lambda: datetime.now(timezone.utc),
                                on_signal=execution.schedule if execution else None,
                                on_invalidate=execution.invalidate if execution else None,
                                paper_session=paper, paper_every_minute=paper_every_minute)
    report({
        "event": "monitor_starting",
        "symbol": SYMBOL,
        "feed": "iex",
        "strategy": STRATEGIES[strategy_name].strategy_id,
        "mode": "paper_execution" if paper else "read_only_signal_preview",
        "orders_enabled": paper,
        "entry_check_minutes": (1 if paper_every_minute else 5) if paper else None,
    })
    if execution:
        execution.start()
    try:
        return _run_stream(StockDataStream, DataFeed.IEX, key, secret, monitor, report, retry_seconds)
    finally:
        if execution:
            execution.stop()


def _run_stream(stream_type, feed, key, secret, monitor, report, retry_seconds):
    while True:
        stream = stream_type(
            api_key=key,
            secret_key=secret,
            feed=feed,
            data_timeout=180,
        )
        stream.subscribe_bars(monitor.on_bar, SYMBOL)
        stream.subscribe_updated_bars(monitor.on_updated_bar, SYMBOL)
        report({"event": "stream_connecting", "feed": "iex", "symbol": SYMBOL})

        try:
            stream.run()
            report({"event": "stream_ended", "retry_seconds": retry_seconds})
        except KeyboardInterrupt:
            stream.stop()
            report({"event": "monitor_stopped", "orders_enabled": False})
            return 0
        except Exception as exc:
            # Do not print exception text: SDK errors can include request details.
            report({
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
    parser.add_argument("--json", action="store_true", help="print JSON event logs in the terminal")
    parser.add_argument("--paper", action="store_true", help="submit one-share Alpaca paper trades using the five-minute rule")
    parser.add_argument("--paper-every-minute", action="store_true",
                        help="use the experimental one-minute rule in paper mode")
    args = parser.parse_args(argv)
    if args.paper and args.strategy != "r59434":
        parser.error("--paper requires the R59434 strategy")
    if args.paper_every_minute and not args.paper:
        parser.error("--paper-every-minute requires --paper")
    return run_forever(args.strategy, prompt_credentials=args.prompt_credentials,
                       json_output=args.json, paper=args.paper, paper_every_minute=args.paper_every_minute)


if __name__ == "__main__":
    raise SystemExit(main())
