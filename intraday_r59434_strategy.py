"""State for completed-bar R59434 signal previews."""
from collections import deque
from datetime import timedelta

from historical_replay.r59434_rule import (
    ENTRY_DELAY, EXIT_DELAY, LOOKBACK, SIGNAL_MINUTES, THRESHOLD_BPS, residual_bps,
)


class R59434PreviewStrategy:
    strategy_id = "R59434"

    def __init__(self):
        self.closes = deque(maxlen=LOOKBACK)
        self.signal_emitted = False

    def on_bar(self, bar, session_open, session_close, *, context_only=False):
        self.closes.append(bar.close)
        if context_only:
            return {"decision": "hold", "reason": "bar_used_for_context"}
        minute = (bar.timestamp - session_open) // timedelta(minutes=1)
        if self.signal_emitted:
            return {"decision": "hold", "reason": "signal_already_emitted"}
        if not self.is_signal_minute(minute) or len(self.closes) < LOOKBACK:
            return {"decision": "hold", "reason": "outside_signal_check"}
        entry_time = bar.timestamp + timedelta(minutes=ENTRY_DELAY)
        exit_time = self.exit_time(bar.timestamp, session_close)
        if exit_time >= session_close:
            return {"decision": "hold", "reason": "planned_exit_outside_session"}
        if entry_time >= exit_time:
            return {"decision": "hold", "reason": "too_close_to_market_close"}

        residual = residual_bps(list(self.closes))
        if abs(residual) < THRESHOLD_BPS:
            return {"decision": "hold", "reason": "below_threshold", "residual_bps": residual}

        self.signal_emitted = True
        return {
            "decision": "signal",
            "side": "long" if residual > 0 else "short",
            "residual_bps": residual,
            "reference_entry_bar_start_et": entry_time.isoformat(),
            "reference_exit_bar_start_et": exit_time.isoformat(),
        }

    def is_signal_minute(self, minute):
        return minute in SIGNAL_MINUTES

    def exit_time(self, stamp, session_close):
        return stamp + timedelta(minutes=EXIT_DELAY)


class R59434PaperSessionStrategy(R59434PreviewStrategy):
    """Check every minute and shorten late paper holds to end before the close."""

    def is_signal_minute(self, minute):
        return minute >= LOOKBACK - 1

    def exit_time(self, stamp, session_close):
        return min(super().exit_time(stamp, session_close), session_close - timedelta(minutes=1))
