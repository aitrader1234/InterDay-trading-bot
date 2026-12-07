"""Synthetic stream checks; no market data or broker access."""
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from continuous_intraday_runner import CadenceSimulation, ContinuousPreviewRunner
from intraday_mcd01_strategy import Bar


ET = ZoneInfo("America/New_York")


def bar(minute):
    stamp = datetime(2026, 12, 7, 9, 30, tzinfo=ET) + timedelta(minutes=minute)
    return Bar(stamp, "SPY", 100, 101, 99, 100, 1000)


class StreamDecisions(unittest.TestCase):
    def test_one_hold_record_for_every_accepted_minute(self):
        runner = ContinuousPreviewRunner()
        for minute in range(4):
            self.assertEqual(runner.on_bar(bar(minute)), [{
                "event": "bar_analyzed", "timestamp": bar(minute).timestamp.isoformat(),
                "strategy": "NullStrategy", "decision": ["hold"],
                "data_quality": "complete_sequence", "bar_complete": True,
                "environment": "local_preview_only", "order_transmission": False}])

    def test_repeated_or_older_bar_does_not_mutate_clock(self):
        runner = ContinuousPreviewRunner()
        runner.on_bar(bar(0))
        for minute in (0, -1):
            self.assertEqual(runner.on_bar(bar(minute))[0]["reason"],
                             "duplicate_or_out_of_order_bar")
            self.assertEqual(runner.last_bar.timestamp, bar(0).timestamp)
        self.assertEqual(runner.on_bar(bar(1))[0]["data_quality"], "complete_sequence")

    def test_missing_minute_is_visible(self):
        runner = ContinuousPreviewRunner()
        runner.on_bar(bar(0))
        events = runner.on_bar(bar(2))
        self.assertEqual([event["event"] for event in events], ["data_gap", "bar_analyzed"])
        self.assertEqual(events[-1]["data_quality"], "minute_gap")


class CadenceSimulationTests(unittest.TestCase):
    def test_five_minute_trade_uses_future_open_and_charges_both_fills(self):
        simulation = CadenceSimulation(5)
        self.assertEqual(simulation.on_bar(bar(0))[0]["event"], "entry_scheduled")
        later = bar(1)
        entry = simulation.on_bar(Bar(later.timestamp, "SPY", 102, 103, 99, 100, 1000))[0]
        self.assertEqual(entry["price"], 102)
        for minute in (2, 3, 4):
            self.assertEqual(simulation.on_bar(bar(minute))[-1]["decision"], ["hold"])
        exit = simulation.on_bar(bar(5))[0]
        self.assertEqual(exit["event"], "simulated_exit")
        self.assertAlmostEqual(exit["net_pnl_usd_one_share"][5], -2.101)
        self.assertAlmostEqual(exit["net_pnl_usd_one_share"][10], -2.202)

    def test_one_minute_trade_and_gap_abort(self):
        simulation = CadenceSimulation(1)
        simulation.on_bar(bar(0))
        self.assertEqual([e["event"] for e in simulation.on_bar(bar(1))],
                         ["simulated_entry", "simulated_exit", "entry_scheduled", "bar_analyzed"])
        self.assertEqual(simulation.on_bar(bar(3))[0]["reason"], "missing_minute")
        self.assertEqual(simulation.on_bar(bar(4))[-1]["decision"], ["hold"])
        self.assertEqual(simulation.summary()["completed_trades"], 1)
        self.assertEqual(simulation.summary()["aborted_trades_or_signals"], 1)


if __name__ == "__main__":
    unittest.main()
