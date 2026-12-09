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

from intraday_mcd01_strategy import Bar, ET, MCD01PreviewStrategy, NullStrategy, validate_bar
if __package__:
    from .r59434_rule import ENTRY_DELAY, EXIT_DELAY, LOOKBACK, SIGNAL_MINUTES, THRESHOLD_BPS, residual_bps
else:
    from r59434_rule import ENTRY_DELAY, EXIT_DELAY, LOOKBACK, SIGNAL_MINUTES, THRESHOLD_BPS, residual_bps


class CadenceSimulation:
    """Fixed long-only benchmark for testing simulated entries and exits."""

    def __init__(self, minutes):
        self.minutes = minutes
        self.last = None
        self.pending = False
        self.position = None
        self.session_blocked = False
        self.completed = 0
        self.aborted = 0
        self.net = {5: 0.0, 10: 0.0}

    def abort(self, reason):
        if not self.pending and self.position is None:
            return []
        self.pending = False
        self.position = None
        self.aborted += 1
        return [{"event": "simulation_aborted", "reason": reason}]

    def on_bar(self, raw):
        bar = validate_bar(raw)
        stamp = bar.timestamp
        label = stamp.isoformat()
        minute = stamp.hour * 60 + stamp.minute - (9 * 60 + 30)
        if not 0 <= minute < 390:
            raise ValueError("Cadence simulation requires regular-session bars")
        if self.last is not None and stamp <= self.last:
            raise ValueError("Duplicate or out-of-order bar")
        events = []
        if self.last is None or stamp.date() != self.last.date():
            events.extend(self.abort("session_changed"))
            self.session_blocked = minute != 0
        elif stamp - self.last != timedelta(minutes=1):
            events.extend(self.abort("missing_minute"))
            events.append({"event": "data_gap", "timestamp": label})
            self.session_blocked = True
        self.last = stamp

        if self.pending:
            self.position = (label, bar.open, minute + self.minutes - 1)
            self.pending = False
            events.append({"event": "simulated_entry", "timestamp": label, "price": bar.open})
        if self.position is not None:
            entry_stamp, entry, exit_minute = self.position
            if minute == exit_minute or bar.session_close:
                gross = bar.close - entry
                result = {bps: gross - (entry + bar.close) * bps / 10_000 for bps in self.net}
                for bps, pnl in result.items():
                    self.net[bps] += pnl
                self.completed += 1
                self.position = None
                events.append({"event": "simulated_exit", "timestamp": label,
                               "entry_timestamp": entry_stamp, "price": bar.close,
                               "net_pnl_usd_one_share": result})
        if bar.session_close:
            self.session_blocked = True
        if (not self.session_blocked and minute % self.minutes == 0
                and minute + self.minutes < 390):
            self.pending = True
            events.append({"event": "entry_scheduled", "timestamp": label})
        decisions = [event["event"] for event in events
                     if event["event"] in ("simulated_entry", "simulated_exit", "entry_scheduled")]
        events.append({"event": "bar_analyzed", "timestamp": label,
                       "decision": decisions or ["hold"], "session_blocked": self.session_blocked})
        return events

    def summary(self):
        return {"event": "simulation_summary", "hold_minutes": self.minutes,
                "completed_trades": self.completed, "aborted_trades_or_signals": self.aborted,
                "total_net_pnl_usd_at_one_share_per_trade": self.net}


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
        if self.last_bar is not None and bar.timestamp <= self.last_bar.timestamp:
            return [{"event": "input_rejected", "timestamp": bar.timestamp.isoformat(),
                     "reason": "duplicate_or_out_of_order_bar",
                     "last_accepted_timestamp": self.last_bar.timestamp.isoformat()}]
        data_quality = "complete_sequence"
        if self.last_bar is not None:
            delta = bar.timestamp - self.last_bar.timestamp
            if delta.days == 0 and delta != timedelta(minutes=1):
                data_quality = "minute_gap"
                events.append({"event": "data_gap", "timestamp": bar.timestamp.isoformat(),
                               "previous_timestamp": self.last_bar.timestamp.isoformat(),
                               "action": "discard preview and mark session unusable"})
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
        actions = [event["event"] for event in events if event["event"] in
                   ("signal_preview", "entry_preview_only", "exit_preview_only")]
        events.append({"event": "bar_analyzed", "timestamp": bar.timestamp.isoformat(),
                       "strategy": self.strategy.strategy_id, "decision": actions or ["hold"],
                       "data_quality": data_quality, "bar_complete": True,
                       "environment": "local_preview_only", "order_transmission": False})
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


def r59434_replay(bars, *, paper_session=False):
    """Return the candidate's historical trade for one complete session."""
    if len(bars) not in (210, 390):
        raise ValueError("Expected 210 or 390 regular-session bars")
    first = bars[0].timestamp
    if first.time() != time(9, 30) or any(
        bar.timestamp != first + timedelta(minutes=i) for i, bar in enumerate(bars)
    ):
        raise ValueError("Missing, duplicate, or out-of-order session minute")
    if len(bars) == 210 and not bars[-1].session_close:
        raise ValueError("A 210-minute session requires an explicit early-close marker")
    if paper_session:
        return replay_paper_session(bars, first)
    for signal in SIGNAL_MINUTES:
        if signal + EXIT_DELAY >= len(bars):
            break
        closes = [bar.close for bar in bars[signal - LOOKBACK + 1:signal + 1]]
        residual = residual_bps(closes)
        if abs(residual) < THRESHOLD_BPS:
            continue
        entry, exit_ = bars[signal + ENTRY_DELAY], bars[signal + EXIT_DELAY]
        direction = 1 if residual > 0 else -1
        return historical_trade("R59434", bars[signal], entry, exit_, direction)
    return {"event": "historical_no_trade", "date": first.date().isoformat(), "strategy": "R59434"}


def replay_paper_session(bars, session_open):
    from intraday_r59434_strategy import R59434PaperSessionStrategy

    minute = timedelta(minutes=1)
    session_close = session_open + len(bars) * minute
    strategy = R59434PaperSessionStrategy()
    label = "R59434-paper-1min"
    for bar in bars:
        decision = strategy.on_bar(bar, session_open, session_close)
        if decision["decision"] == "signal":
            entry = datetime.fromisoformat(decision["reference_entry_bar_start_et"])
            exit_at = datetime.fromisoformat(decision["reference_exit_bar_start_et"])
            direction = 1 if decision["side"] == "long" else -1
            return historical_trade(
                label, bar, bars[(entry - session_open) // minute],
                bars[(exit_at - session_open) // minute], direction,
            )
    return {"event": "historical_no_trade", "date": session_open.date().isoformat(), "strategy": label}


def historical_trade(strategy, signal, entry, exit_at, direction):
    ratio = exit_at.open / entry.open
    return {
        "event": "historical_trade", "strategy": strategy,
        "direction": direction, "signal_bar": signal.timestamp.isoformat(),
        "entry_bar": entry.timestamp.isoformat(), "exit_bar": exit_at.timestamp.isoformat(),
        "entry_price": entry.open, "exit_price": exit_at.open,
        "net_pct_at_5bps": 100 * (direction * (ratio - 1) - (1 + ratio) * .0005),
        "net_pct_at_10bps": 100 * (direction * (ratio - 1) - (1 + ratio) * .001),
    }


def run_r59434_replay(lines, *, paper_session=False):
    from itertools import groupby

    def read_bars():
        for line in lines:
            if line.strip():
                obj = json.loads(line)
                if not isinstance(obj, dict) or obj.get("complete") is not True:
                    raise ValueError("Expected completed historical JSON bars")
                if "session_close" in obj and not isinstance(obj["session_close"], bool):
                    raise ValueError("session_close must be a JSON boolean")
                yield validate_bar(_parse_bar(obj))

    last_day = None
    try:
        for day, bars in groupby(read_bars(), key=lambda bar: bar.timestamp.date()):
            if last_day is not None and day <= last_day:
                raise ValueError("Sessions must be sorted in chronological order")
            last_day = day
            event = r59434_replay(list(bars), paper_session=paper_session)
            print(json.dumps(event, allow_nan=False), flush=True)
    except (TypeError, ValueError, KeyError) as exc:
        print(f"Historical replay stopped: {exc}", file=sys.stderr)
        return 2
    return 0


def demo_replay_lines(*, paper_session=False):
    """Generate one full synthetic session with a known long signal."""
    start = datetime(2026, 12, 7, 9, 30, tzinfo=ET)
    signal_minute, exit_minute = (384, 389) if paper_session else (SIGNAL_MINUTES[0], SIGNAL_MINUTES[0] + EXIT_DELAY)
    for minute in range(390):
        price = 100
        if minute == signal_minute:
            price = 101
        if minute == exit_minute:
            price = 102
        yield json.dumps({
            "symbol": "SPY",
            "timestamp": (start + timedelta(minutes=minute)).isoformat(),
            "open": price, "high": price, "low": price, "close": price,
            "volume": 1000, "complete": True,
        })


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", choices=("null", "mcd01-preview"), default="null",
                        help="null is the safe default; MCD-01 emits signal previews only")
    parser.add_argument("--simulate-cadence", type=int, choices=(1, 5),
                        help="run the fixed-cadence local simulation on completed bars")
    parser.add_argument("--demo", action="store_true", help="use synthetic bars instead of standard input")
    parser.add_argument("--historical-replay", choices=("r59434", "r59434-paper"),
                        help="replay the original or one-minute R59434 rule on completed SPY bars")
    args = parser.parse_args(argv)
    if args.historical_replay:
        if args.strategy != "null" or args.simulate_cadence is not None:
            parser.error("--historical-replay is a separate mode")
        paper_session = args.historical_replay == "r59434-paper"
        lines = demo_replay_lines(paper_session=paper_session) if args.demo else sys.stdin
        return run_r59434_replay(lines, paper_session=paper_session)
    if args.demo and args.simulate_cadence is None:
        parser.error("--demo requires --simulate-cadence")
    if args.simulate_cadence is not None:
        if args.strategy != "null":
            parser.error("--simulate-cadence has its own fixed entry rule")
        return run_simulation(args.simulate_cadence, args.demo)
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


def run_simulation(minutes, demo):
    simulation = CadenceSimulation(minutes)
    start = datetime(2026, 12, 7, 9, 30, tzinfo=ET)
    if demo:
        lines = (json.dumps({"timestamp": (start + timedelta(minutes=i)).isoformat(),
                             "open": 100 + i * 0.01, "high": 101, "low": 99,
                             "close": 100 + i * 0.01, "volume": 1000,
                             "complete": True, "session_close": i == 15}) for i in range(16))
    else:
        lines = sys.stdin
    for line in lines:
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict) or obj.get("complete") is not True:
                raise ValueError("Expected a JSON object with complete set to true")
            if "session_close" in obj and not isinstance(obj["session_close"], bool):
                raise ValueError("session_close must be a JSON boolean")
            events = simulation.on_bar(_parse_bar(obj))
        except (ValueError, KeyError, TypeError) as exc:
            events = [{"event": "input_rejected", "reason": str(exc)}]
        for event in events:
            print(json.dumps(event, allow_nan=False), flush=True)
    for event in simulation.abort("end_of_input") + [simulation.summary()]:
        print(json.dumps(event, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
