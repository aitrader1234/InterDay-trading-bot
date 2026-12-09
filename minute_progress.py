"""Render the latest SPY minute decision in an interactive terminal."""
from datetime import datetime
from shutil import get_terminal_size


def progress_line(event, width=None):
    stamp = datetime.fromisoformat(event["bar_start_et"]).strftime("%H:%M")
    processed, total = event["reached_minute"], event["session_minutes"]
    action = event["action"]
    detail = event.get("reason", "").replace("_", " ")
    suffix = f" | {detail}" if detail else ""
    prefix = f"SPY {stamp} ET"
    decision = f"{processed:3}/{total} min | {action}"
    bare = f"{prefix} {decision}"
    bar_width = 20 if width is None else min(20, width - len(bare) - len(suffix) - 3)
    if bar_width >= 4:
        completed = bar_width * processed // total
        bar = "#" * completed + "-" * (bar_width - completed)
        return f"{prefix} [{bar}] {decision}{suffix}"
    if width < len(bare):
        return f"{action} | SPY {stamp} ET"[:width]
    return (bare + suffix)[:width]


class TerminalProgress:
    def __init__(self):
        self.width = 0

    def __call__(self, event):
        kind = event["event"]
        if "reached_minute" in event:
            available = max(1, get_terminal_size().columns - 1)
            if self.width > available:
                print()
                self.width = 0
            line = progress_line(event, available)
            persistent = event["action"] != "HOLD" or event["reached_minute"] == event["session_minutes"]
            print("\r" + line.ljust(self.width), end="\n" if persistent else "", flush=True)
            self.width = 0 if persistent else len(line)
            return

        if self.width:
            print()
            self.width = 0
        if kind == "monitor_starting":
            mode = (f'Alpaca paper execution | {event["entry_check_minutes"]}-minute checks' if event["orders_enabled"]
                    else "Signal previews")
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
        elif kind == "iex_bar_revision_applied":
            stamp = datetime.fromisoformat(event["updated_bar_start_et"])
            status = " | prior signal withdrawn" if event["prior_signal_preview_invalidated"] else ""
            print(f"IEX correction applied to {stamp:%H:%M} ET{status}", flush=True)
        elif kind in {"history_retry_on_next_bar", "history_unavailable_for_session", "history_rewarming"}:
            stamp = event["missing_bar_start_et"]
            detail = f'Missing IEX bar at {datetime.fromisoformat(stamp):%H:%M} ET' if stamp else "IEX history request failed"
            status = {
                "history_retry_on_next_bar": f'retrying ({event["attempt"]}/{event["max_attempts"]})',
                "history_unavailable_for_session": "entries paused for this session",
                "history_rewarming": "rebuilding the 30-bar window from live data",
            }[kind]
            print(f"{detail} | {status}", flush=True)
        else:
            detail = event.get("reason") or event.get("reason_type")
            message = kind.replace("_", " ").capitalize()
            print(f"{message} | {detail.replace('_', ' ')}" if detail else message, flush=True)
