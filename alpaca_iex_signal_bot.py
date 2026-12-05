"""Read-only autonomous SPY signal monitor for Alpaca's IEX minute-bar stream.

This module imports only the Alpaca market-data SDK. It has no trading client,
order request, position management, or order-transmission path.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone
import json
import os
import sys
import time as time_module
from zoneinfo import ZoneInfo

try:
    from alpaca.data.enums import DataFeed
    from alpaca.data.live import StockDataStream
except ImportError as exc:  # helpful message without importing or installing anything
    raise SystemExit(
        "Missing dependency. Install the declared market-data dependency first: "
        "python -m pip install -r requirements-market-data.txt"
    ) from exc

from intraday_mcd01_strategy import Bar, MCD01PreviewStrategy

ET = ZoneInfo("America/New_York")
SYMBOL = "SPY"
REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE_LAST_BAR = time(15, 59)
SIGNAL_ID = "MCD-01-14:00-preview"


def emit(event: dict) -> None:
    """Write machine-readable status without ever printing credential values."""
    print(json.dumps(event, separators=(",", ":"), allow_nan=False), flush=True)


class LiveSignalMonitor:
    """Consumes completed Alpaca bars and emits signal previews only."""

    def __init__(self) -> None:
        self.strategy = MCD01PreviewStrategy()
        self.active_day = None
        self.last_bar_timestamp: datetime | None = None
        self.invalid_days: set[str] = set()
        self.emitted_days: set[str] = set()

    @staticmethod
    def _regular_session_bar(bar) -> tuple[datetime, str] | None:
        stamp = bar.timestamp
        if not isinstance(stamp, datetime) or stamp.tzinfo is None:
            raise ValueError("Alpaca bar timestamp must be timezone-aware")
        local = stamp.astimezone(ET)
        if not REGULAR_OPEN <= local.time() <= REGULAR_CLOSE_LAST_BAR:
            return None
        return local, local.date().isoformat()

    async def on_bar(self, bar) -> None:
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day = parsed

            if day in self.invalid_days:
                return

            if day != self.active_day:
                self.active_day = day
                self.last_bar_timestamp = None
                if local.time() != REGULAR_OPEN:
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
                        "orders_enabled": False,
                    })
                    return

            self.last_bar_timestamp = local
            normalized = Bar(
                timestamp=local,
                symbol=str(bar.symbol),
                open=float(bar.open),
                high=float(bar.high),
                low=float(bar.low),
                close=float(bar.close),
                volume=float(bar.volume),
                complete=True,
            )
            signal = self.strategy.on_bar(normalized)
            if signal is None:
                return

            self.emitted_days.add(day)
            emit({
                "event": "signal_preview_only",
                "strategy": SIGNAL_ID,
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
            emit({
                "event": "bar_rejected",
                "reason_type": type(exc).__name__,
                "orders_enabled": False,
            })

    async def on_updated_bar(self, bar) -> None:
        """Fail closed if Alpaca revises a bar after its initial emission."""
        try:
            parsed = self._regular_session_bar(bar)
            if parsed is None:
                return
            local, day = parsed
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


def _load_credentials() -> tuple[str, str]:
    key = os.environ.get("APCA_API_KEY_ID", "").strip()
    secret = os.environ.get("APCA_API_SECRET_KEY", "").strip()
    if not key or not secret or key.upper().startswith("YOUR_") or secret.upper().startswith("YOUR_"):
        raise SystemExit(
            "Set APCA_API_KEY_ID and APCA_API_SECRET_KEY in the process environment. "
            "The launcher prompts securely; values are never written to this repository."
        )
    return key, secret


def run_forever() -> int:
    key, secret = _load_credentials()
    retry_seconds = 1
    emit({
        "event": "monitor_starting",
        "symbol": SYMBOL,
        "feed": "iex",
        "mode": "read_only_signal_preview",
        "orders_enabled": False,
    })

    while True:
        monitor = LiveSignalMonitor()
        stream = StockDataStream(
            api_key=key,
            secret_key=secret,
            feed=DataFeed.IEX,
            data_timeout=60,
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


if __name__ == "__main__":
    raise SystemExit(run_forever())
