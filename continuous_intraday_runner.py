"""Continuous local bar-stream preview; no broker, network, or order support.

Input is newline-delimited JSON for normalized completed bars. NullStrategy is
the default. Selecting MCD-01 produces local preview events only; this runner
cannot transmit orders or connect to a paper account.
"""
from __future__ import annotations

import argparse
from datetime import datetime, time, timedelta
import json
import sys

from intraday_mcd01_strategy import Bar, MCD01PreviewStrategy, NullStrategy, validate_bar


class ContinuousPreviewRunner:
    def __init__(self, strategy=None):
        self.strategy = strategy or NullStrategy()
        self.last_bar: Bar | None = None
        self.pending = None
        self.open_preview = None
        self.last_price = None

    def on_bar(self, raw: Bar) -> list[dict]:
        bar = validate_bar(raw)
        events: list[dict] = []
        if self.last_bar is not None:
            delta = bar.timestamp - self.last_bar.timestamp
            if delta.days == 0 and delta != timedelta(minutes=1):
                events.append({"event": "data_gap", "timestamp": bar.timestamp.isoformat(),
                               "previous_timestamp": self.last_bar.timestamp.isoformat(),
                               "action": "discard pending preview and stop session processing"})
                self.pending = None
                if self.open_preview is not None:
                    events.append({"event": "preview_aborted", "reason": "minute_gap", **self.open_preview})
                    self.open_preview = None
            elif bar.timestamp.date() != self.last_bar.timestamp.date():
                if self.pending is not None or self.open_preview is not None:
                    events.append({"event": "preview_aborted", "reason": "session_changed"})
                self.pending = self.open_preview = None
        self.last_bar = bar
        self.last_price = bar.close

        signal = self.strategy.on_bar(bar)
        if signal is not None:
            self.pending = signal
            events.append({"event": "signal_preview", "environment": "local_preview_only",
                           "strategy": signal.strategy_id, "direction": signal.direction,
                           "timestamp": signal.signal_timestamp,
                           "expected_entry_timestamp": signal.expected_entry_timestamp,
                           "planned_exit_timestamp": signal.planned_exit_timestamp,
                           "adx14": signal.adx14, "macd_histogram": signal.macd_histogram})

        if self.pending is not None and bar.timestamp.isoformat() == self.pending.expected_entry_timestamp:
            self.open_preview = {"strategy": self.pending.strategy_id,
                                 "session_date": self.pending.session_date,
                                 "direction": self.pending.direction,
                                 "entry_timestamp": bar.timestamp.isoformat(),
                                 "entry_price": bar.open,
                                 "planned_exit_timestamp": self.pending.planned_exit_timestamp}
            events.append({"event": "entry_preview_only", "environment": "local_preview_only",
                           **self.open_preview})
            self.pending = None

        if self.open_preview is not None and bar.timestamp.isoformat() == self.open_preview["planned_exit_timestamp"]:
            events.append(self._exit_event(bar.close, bar.timestamp.isoformat(), "scheduled_exit"))
        if bar.session_close and self.open_preview is not None:
            events.append(self._exit_event(bar.close, bar.timestamp.isoformat(), "session_close"))
        return events

    def _exit_event(self, exit_price: float, timestamp: str, reason: str) -> dict:
        pos = self.open_preview
        direction = 1 if pos["direction"] == "long" else -1
        gross_return = direction * (exit_price / pos["entry_price"] - 1.0)
        price_ratio = exit_price / pos["entry_price"]
        event = {"event": "exit_preview_only", "environment": "local_preview_only",
                 **pos, "exit_timestamp": timestamp, "exit_price": exit_price,
                 "reason": reason, "gross_return_pct": 100 * gross_return,
                 "net_return_pct_at_5bps_per_fill": 100 * (gross_return - 0.0005 * (1 + price_ratio)),
                 "net_return_pct_at_10bps_per_fill": 100 * (gross_return - 0.0010 * (1 + price_ratio))}
        self.open_preview = None
        return event


def _parse_bar(obj: dict) -> Bar:
    timestamp = datetime.fromisoformat(obj["timestamp"])
    return Bar(timestamp=timestamp, symbol=obj.get("symbol", "SPY"),
               open=float(obj["open"]), high=float(obj["high"]), low=float(obj["low"]),
               close=float(obj["close"]), volume=float(obj["volume"]),
               complete=bool(obj.get("complete", False)),
               session_close=bool(obj.get("session_close", False)))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", choices=("null", "mcd01-preview"), default="null",
                        help="null is the safe default; MCD-01 emits signal previews only")
    args = parser.parse_args(argv)
    strategy = NullStrategy() if args.strategy == "null" else MCD01PreviewStrategy()
    runner = ContinuousPreviewRunner(strategy)
    print(json.dumps({"event": "runner_started", "strategy": strategy.strategy_id,
                      "mode": "local_preview_only", "broker_connected": False,
                      "order_transmission": False}), flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            events = runner.on_bar(_parse_bar(json.loads(line)))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            events = [{"event": "input_rejected", "reason": str(exc)}]
        for event in events:
            print(json.dumps(event, allow_nan=False), flush=True)
    if runner.pending is not None or runner.open_preview is not None:
        print(json.dumps({"event": "preview_aborted", "reason": "input_stream_ended_before_exit",
                          "order_transmission": False}), flush=True)
    print(json.dumps({"event": "runner_stopped", "broker_connected": False,
                      "order_transmission": False}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

