import unittest
import os
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from alpaca_iex_signal_bot import ET, LiveSignalMonitor, _load_credentials, main
from intraday_mcd01_strategy import Bar
from minute_progress import TerminalProgress, progress_line


OPEN = datetime(2026, 11, 27, 9, 30, tzinfo=ET)


def bar(minute, close=100.0):
    return Bar(OPEN + timedelta(minutes=minute), "SPY", 100, 102, 98, close, 1000)


class MonitorTests(unittest.IsolatedAsyncioTestCase):
    def make_monitor(self, minutes=390, **kwargs):
        return LiveSignalMonitor(session_lookup=lambda _: (OPEN, OPEN + timedelta(minutes=minutes)),
                                 **kwargs)

    @patch("alpaca_iex_signal_bot.emit")
    async def test_checks_on_five_minute_boundary_and_emits_once(self, emit):
        monitor = self.make_monitor()
        for minute in range(70):
            await monitor.on_bar(bar(minute, 101 if minute >= 63 else 100))
        events = [call.args[0] for call in emit.call_args_list]
        self.assertEqual(len(events), 70)
        self.assertEqual(events[63]["decision"], "hold")
        signals = [event for event in events if event["decision"] == "signal"]
        self.assertEqual(len(signals), 1)
        signal = signals[0]
        self.assertEqual(signal["bar_start_et"], bar(64).timestamp.isoformat())
        self.assertEqual(signal["reference_entry_bar_start_et"], bar(66).timestamp.isoformat())
        self.assertEqual(signal["reference_exit_bar_start_et"], bar(244).timestamp.isoformat())
        self.assertEqual(signal["side"], "long")
        self.assertEqual(signal["action"], "BUY")
        self.assertFalse(signal["orders_enabled"])
        for minute in range(70, 245):
            await monitor.on_bar(bar(minute))
        self.assertEqual(emit.call_args.args[0]["action"], "SELL")

    @patch("alpaca_iex_signal_bot.emit")
    async def test_early_close_blocks_signal_and_ignores_after_hours(self, emit):
        monitor = self.make_monitor(210)
        for minute in range(211):
            await monitor.on_bar(bar(minute, 99 if minute >= 64 else 100))
        events = [call.args[0] for call in emit.call_args_list]
        self.assertEqual(len(events), 210)
        self.assertEqual(events[64]["reason"], "planned_exit_outside_session")
        self.assertTrue(all(event["decision"] == "hold" for event in events))

    @patch("alpaca_iex_signal_bot.emit")
    async def test_gap_or_duplicate_suppresses_future_signals(self, emit):
        for second_minute in (0, 2):
            with self.subTest(second_minute=second_minute):
                emit.reset_mock()
                monitor = self.make_monitor()
                await monitor.on_bar(bar(0))
                await monitor.on_bar(bar(second_minute))
                await monitor.on_bar(bar(64, 99))
                self.assertEqual(emit.call_count, 2)
                self.assertEqual(emit.call_args.args[0]["event"], "session_suppressed")

    @patch("alpaca_iex_signal_bot.emit")
    async def test_late_update_invalidates_prior_signal(self, emit):
        monitor = self.make_monitor()
        for minute in range(65):
            await monitor.on_bar(bar(minute, 99 if minute == 64 else 100))
        self.assertEqual(emit.call_args.args[0]["side"], "short")
        self.assertEqual(emit.call_args.args[0]["action"], "SHORT")
        await monitor.on_updated_bar(bar(64))
        self.assertTrue(emit.call_args.args[0]["prior_signal_preview_invalidated"])
        before = emit.call_count
        await monitor.on_bar(bar(65))
        self.assertEqual(emit.call_count, before)

    def test_progress_reports_bar_time_count_and_decision(self):
        line = progress_line({
            "bar_start_et": bar(64).timestamp.isoformat(), "reached_minute": 65,
            "session_minutes": 390, "action": "BUY",
        })
        self.assertEqual(line, "SPY 10:34 ET [###-----------------]  65/390 min | BUY")

    @patch("builtins.print")
    @patch("minute_progress.get_terminal_size", return_value=os.terminal_size((64, 24)))
    def test_progress_updates_stay_on_one_row(self, size, output):
        terminal = TerminalProgress()
        event = {
            "event": "bar_received", "bar_start_et": bar(230).timestamp.isoformat(),
            "reached_minute": 231, "session_minutes": 390, "action": "HOLD",
            "reason": "IEX gap 12:12 ET | entries paused",
        }
        terminal(event)
        terminal({**event, "bar_start_et": bar(231).timestamp.isoformat(), "reached_minute": 232})
        self.assertEqual(output.call_count, 2)
        for call in output.call_args_list:
            row = call.args[0]
            self.assertTrue(row.startswith("\r"))
            self.assertLessEqual(len(row[1:]), 63)
            self.assertIn("HOLD", row)
        self.assertIn("13:21 ET", output.call_args.args[0])

    async def test_mid_session_start_analyzes_first_live_minute(self):
        report = Mock()
        schedule = Mock()
        history = Mock(return_value=[bar(i) for i in range(64)])
        monitor = self.make_monitor(report=report, history=history, on_signal=schedule)
        await monitor.on_bar(bar(64, 101))
        history.assert_called_once_with(OPEN, bar(63).timestamp)
        events = [call.args[0] for call in report.call_args_list]
        self.assertEqual([event["event"] for event in events],
                         ["history_loading", "history_loaded", "signal_preview_only"])
        self.assertEqual(events[-1]["action"], "BUY")
        self.assertEqual(events[-1]["reached_minute"], 65)
        schedule.assert_called_once()
        self.assertEqual(schedule.call_args.args[0]["reference_entry_bar_start_et"], bar(66).timestamp.isoformat())

    async def test_historical_signal_is_not_reissued_on_start(self):
        report = Mock()
        history = Mock(return_value=[bar(i, 101 if i == 64 else 100) for i in range(69)])
        monitor = self.make_monitor(report=report, history=history)
        await monitor.on_bar(bar(69, 101))
        self.assertEqual(report.call_args.args[0]["action"], "HOLD")
        self.assertEqual(report.call_args.args[0]["reason"], "earlier_setup_already_passed")
        self.assertIsNone(monitor.planned_exit)

    async def test_retries_incomplete_backfill_then_recovers_later_gap(self):
        report = Mock()
        history = Mock(side_effect=[[], [bar(i) for i in range(4)], [bar(5)]])
        monitor = self.make_monitor(report=report, history=history)
        await monitor.on_bar(bar(3))
        self.assertEqual(report.call_args.args[0]["event"], "history_retry_on_next_bar")
        self.assertIsNone(monitor.last_bar_timestamp)
        await monitor.on_bar(bar(4))
        self.assertEqual(report.call_args.args[0]["reached_minute"], 5)
        await monitor.on_bar(bar(6))
        history.assert_called_with(bar(5).timestamp, bar(5).timestamp)
        self.assertEqual(report.call_args.args[0]["reached_minute"], 7)

    async def test_permanent_gap_stops_retrying_but_keeps_displaying_new_bars(self):
        report, schedule = Mock(), Mock()
        history = Mock(return_value=[])
        monitor = self.make_monitor(report=report, history=history, on_signal=schedule)
        for minute in range(162):
            await monitor.on_bar(bar(minute))
        for minute in range(163, 224):
            await monitor.on_bar(bar(minute, 101))
        self.assertEqual(history.call_count, 3)
        self.assertEqual(monitor.blocked_gap, bar(162).timestamp)
        last = report.call_args.args[0]
        self.assertEqual(last["event"], "bar_received")
        self.assertEqual(last["reached_minute"], 224)
        self.assertEqual(last["action"], "HOLD")
        self.assertIn("12:12 ET", last["reason"])
        schedule.assert_not_called()

        next_open = OPEN + timedelta(days=3)
        monitor.session_lookup = lambda _: (next_open, next_open + timedelta(minutes=390))
        await monitor.on_bar(Bar(next_open, "SPY", 100, 102, 98, 100, 1000))
        self.assertEqual(report.call_args.args[0]["event"], "bar_analyzed")
        self.assertIsNone(monitor.blocked_gap)

    async def test_recovery_uses_live_bars_seen_while_waiting_for_history(self):
        report = Mock()
        history = Mock(side_effect=[[], [bar(1)]])
        monitor = self.make_monitor(report=report, history=history)
        await monitor.on_bar(bar(0))
        await monitor.on_bar(bar(2))
        await monitor.on_bar(bar(3))
        self.assertEqual(report.call_args.args[0]["event"], "bar_analyzed")
        self.assertEqual(monitor.last_bar_timestamp, bar(3).timestamp)

    async def test_delayed_stream_bar_does_not_emit_fresh_signal(self):
        report = Mock()
        history = Mock(return_value=[bar(i) for i in range(64)])
        monitor = self.make_monitor(report=report, history=history, clock=lambda: bar(66).timestamp)
        await monitor.on_bar(bar(64, 101))
        self.assertEqual(report.call_args.args[0]["action"], "HOLD")
        self.assertIsNone(monitor.planned_exit)

    async def test_paper_checks_late_non_five_minute_bar_after_midday_start(self):
        report, schedule = Mock(), Mock()
        live = 242  # 13:32 ET
        history = Mock(return_value=[bar(i, 101 if i == 220 else 100)
                                     for i in range(live - 29, live)])
        monitor = self.make_monitor(history=history, report=report, on_signal=schedule,
                                    paper_session=True, paper_every_minute=True)
        await monitor.on_bar(bar(live, 101))
        history.assert_called_once_with(bar(213).timestamp, bar(241).timestamp)
        schedule.assert_called_once()
        decision = schedule.call_args.args[0]
        self.assertEqual(decision["reference_entry_bar_start_et"], bar(244).timestamp.isoformat())
        self.assertEqual(decision["reference_exit_bar_start_et"], bar(389).timestamp.isoformat())

    async def test_paper_checks_every_minute_until_last_entry_with_exit_time(self):
        report = Mock()
        history = Mock(side_effect=lambda first, last: [
            bar(i) for i in range((first - OPEN) // timedelta(minutes=1),
                                  (last - OPEN) // timedelta(minutes=1) + 1)
        ])
        for session_length in (390, 210):
            monitor = self.make_monitor(session_length, history=history, report=report,
                                        paper_session=True, paper_every_minute=True)
            await monitor.on_bar(bar(session_length - 4, 101))
            self.assertEqual(report.call_args.args[0]["action"], "BUY")
            self.assertEqual(report.call_args.args[0]["reference_exit_bar_start_et"],
                             bar(session_length - 1).timestamp.isoformat())
            monitor = self.make_monitor(session_length, history=history, report=report,
                                        paper_session=True, paper_every_minute=True)
            await monitor.on_bar(bar(session_length - 3, 101))
            self.assertEqual(report.call_args.args[0]["reason"], "too_close_to_market_close")

    async def test_paper_rewarms_after_missing_bar_and_can_signal_same_day(self):
        report, schedule = Mock(), Mock()
        history = Mock(return_value=[])
        monitor = self.make_monitor(history=history, report=report, on_signal=schedule,
                                    paper_session=True, paper_every_minute=True)
        for minute in range(140, 171):
            await monitor.on_bar(bar(minute, 101 if minute == 170 else 100))
        self.assertEqual(history.call_count, 3)
        schedule.assert_not_called()
        await monitor.on_bar(bar(171, 101))
        schedule.assert_called_once()
        self.assertIsNone(monitor.blocked_gap)

    async def test_paper_applies_late_correction_and_keeps_checking(self):
        report, schedule = Mock(), Mock()
        monitor = self.make_monitor(report=report, on_signal=schedule, paper_session=True)
        for minute in range(64):
            await monitor.on_bar(bar(minute))
        await monitor.on_updated_bar(bar(63, 101))
        self.assertEqual(report.call_args.args[0]["event"], "iex_bar_revision_applied")
        self.assertEqual(monitor.strategy.closes[-1], 101)
        await monitor.on_bar(bar(64, 101))
        self.assertEqual(report.call_args.args[0]["action"], "BUY")
        schedule.assert_called_once()

    async def test_default_paper_uses_original_signal_window_and_fixed_hold(self):
        for minute, expected_action in ((208, "HOLD"), (209, "BUY"), (214, "HOLD")):
            with self.subTest(minute=minute):
                history = Mock(return_value=[bar(i) for i in range(minute - 29, minute)])
                report, schedule = Mock(), Mock()
                monitor = self.make_monitor(history=history, report=report, on_signal=schedule,
                                            paper_session=True)
                await monitor.on_bar(bar(minute, 101))
                self.assertEqual(report.call_args.args[0]["action"], expected_action)
                if expected_action == "BUY":
                    decision = schedule.call_args.args[0]
                    self.assertEqual(decision["reference_entry_bar_start_et"], bar(211).timestamp.isoformat())
                    self.assertEqual(decision["reference_exit_bar_start_et"], bar(389).timestamp.isoformat())
                else:
                    schedule.assert_not_called()

    async def test_paper_revision_withdraws_signal_only_if_it_changes_the_decision(self):
        report, schedule, invalidate = Mock(), Mock(), Mock()
        monitor = self.make_monitor(report=report, on_signal=schedule, on_invalidate=invalidate,
                                    paper_session=True, paper_every_minute=True)
        for minute in range(30):
            await monitor.on_bar(bar(minute, 101 if minute == 29 else 100))
        schedule.assert_called_once()
        await monitor.on_updated_bar(bar(29, 100.9))
        invalidate.assert_not_called()
        await monitor.on_updated_bar(bar(29))
        invalidate.assert_called_once_with(OPEN.date().isoformat())
        await monitor.on_bar(bar(30))
        self.assertEqual(report.call_args.args[0]["event"], "bar_analyzed")
        self.assertNotIn(OPEN.date().isoformat(), monitor.invalid_days)

    @patch("alpaca_iex_signal_bot.run_forever", return_value=0)
    def test_cli_defaults_to_r59434_and_can_select_m2m01(self, run):
        self.assertEqual(main([]), 0)
        run.assert_called_once_with("r59434", prompt_credentials=False, json_output=False,
                                    paper=False, paper_every_minute=False)
        self.assertEqual(main(["--strategy", "m2m01"]), 0)
        run.assert_called_with("m2m01", prompt_credentials=False, json_output=False,
                               paper=False, paper_every_minute=False)
        self.assertEqual(main(["--prompt-credentials", "--json", "--paper"]), 0)
        run.assert_called_with("r59434", prompt_credentials=True, json_output=True,
                               paper=True, paper_every_minute=False)
        self.assertEqual(main(["--paper", "--paper-every-minute"]), 0)
        run.assert_called_with("r59434", prompt_credentials=False, json_output=False,
                               paper=True, paper_every_minute=True)

    @patch("alpaca_iex_signal_bot.getpass", side_effect=[" example-key ", " example-secret "])
    def test_credentials_can_be_entered_at_hidden_prompts(self, getpass):
        self.assertEqual(_load_credentials(prompt=True), ("example-key", "example-secret"))
        self.assertEqual(getpass.call_count, 2)
