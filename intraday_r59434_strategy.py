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

    def on_bar(self, bar, session_open, session_close):
        self.closes.append(bar.close)
        minute = (bar.timestamp - session_open) // timedelta(minutes=1)
        exit_time = bar.timestamp + timedelta(minutes=EXIT_DELAY)
        if self.signal_emitted:
            return {"decision": "hold", "reason": "signal_already_emitted"}
        if minute not in SIGNAL_MINUTES or len(self.closes) < LOOKBACK:
            return {"decision": "hold", "reason": "outside_signal_check"}
        if exit_time >= session_close:
            return {"decision": "hold", "reason": "planned_exit_outside_session"}

        residual = residual_bps(list(self.closes))
        if abs(residual) < THRESHOLD_BPS:
            return {"decision": "hold", "reason": "below_threshold", "residual_bps": residual}

        self.signal_emitted = True
        return {
            "decision": "signal",
            "side": "long" if residual > 0 else "short",
            "residual_bps": residual,
            "reference_entry_bar_start_et": (
                bar.timestamp + timedelta(minutes=ENTRY_DELAY)
            ).isoformat(),
            "reference_exit_bar_start_et": exit_time.isoformat(),
        }
