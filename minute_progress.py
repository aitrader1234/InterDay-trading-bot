"""Render the latest SPY minute decision in an interactive terminal."""
from datetime import datetime


def progress_line(event):
    stamp = datetime.fromisoformat(event["bar_start_et"]).strftime("%H:%M")
    processed, total = event["reached_minute"], event["session_minutes"]
    completed = 20 * processed // total
    bar = "#" * completed + "-" * (20 - completed)
    action = event["action"]
    detail = event.get("reason", "").replace("_", " ")
    suffix = f" | {detail}" if detail else ""
    return f"SPY {stamp} ET [{bar}] {processed:3}/{total} min | {action}{suffix}"


class TerminalProgress:
    def __init__(self):
        self.width = 0

    def __call__(self, event):
        kind = event["event"]
        if "reached_minute" in event:
            line = progress_line(event)
            persistent = event["action"] != "HOLD" or event["reached_minute"] == event["session_minutes"]
            print("\r" + line.ljust(self.width), end="\n" if persistent else "", flush=True)
            self.width = 0 if persistent else len(line)
            return

        if self.width:
            print()
            self.width = 0
        if kind == "monitor_starting":
            mode = "Alpaca paper execution" if event["orders_enabled"] else "Signal previews"
            print(f'{event["strategy"]} | SPY IEX | {mode}', flush=True)
        elif kind in {"paper_order_submitted", "paper_entry_filled", "paper_exit_filled"}:
            status = kind.replace("_", " ").capitalize()
            detail = " ".join(str(event[key]) for key in ("action", "quantity", "status", "price") if key in event)
            print(f"{status} | {detail}", flush=True)
        elif kind == "stream_connecting":
            print("Connecting to Alpaca IEX. Waiting for the next completed SPY minute...", flush=True)
        elif kind == "history_loading":
            print(f'Catching up on {event["expected_bars"]} SPY minutes...', flush=True)
        elif kind == "history_loaded":
            print(f'Analyzed {event["bars"]} earlier SPY minutes. Waiting for live decisions.', flush=True)
        elif kind in {"history_retry_on_next_bar", "history_unavailable_for_session"}:
            stamp = event["missing_bar_start_et"]
            detail = f'Missing IEX bar at {datetime.fromisoformat(stamp):%H:%M} ET' if stamp else "IEX history request failed"
            status = ("entries paused for this session" if kind == "history_unavailable_for_session"
                      else f'retrying ({event["attempt"]}/{event["max_attempts"]})')
            print(f"{detail} | {status}", flush=True)
        else:
            detail = event.get("reason") or event.get("reason_type")
            message = kind.replace("_", " ").capitalize()
            print(f"{message} | {detail.replace('_', ' ')}" if detail else message, flush=True)
