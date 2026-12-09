import json
import unittest
from datetime import datetime, timedelta

from historical_replay.continuous_intraday_runner import (
    _parse_bar, demo_replay_lines, r59434_replay,
)
from intraday_mcd01_strategy import Bar, ET


class R59434ReplayTests(unittest.TestCase):
    def test_one_minute_demo_takes_late_signal_and_caps_exit(self):
        bars = [_parse_bar(json.loads(line)) for line in demo_replay_lines(paper_session=True)]
        trade = r59434_replay(bars, paper_session=True)
        self.assertEqual(trade["strategy"], "R59434-paper-1min")
        self.assertEqual(trade["signal_bar"], bars[384].timestamp.isoformat())
        self.assertEqual(trade["entry_bar"], bars[386].timestamp.isoformat())
        self.assertEqual(trade["exit_bar"], bars[389].timestamp.isoformat())
        self.assertAlmostEqual(trade["net_pct_at_10bps"], 1.798)
        self.assertEqual(r59434_replay(bars)["event"], "historical_no_trade")

    def test_early_close_rejects_signal_without_room_before_exit(self):
        start = datetime(2021, 11, 26, 9, 30, tzinfo=ET)
        bars = []
        for minute in range(210):
            price = 101 if minute == 207 else 100
            bars.append(Bar(start + timedelta(minutes=minute), "SPY",
                            price, price, price, price, 1000, session_close=minute == 209))
        result = r59434_replay(bars, paper_session=True)
        self.assertEqual(result["event"], "historical_no_trade")
