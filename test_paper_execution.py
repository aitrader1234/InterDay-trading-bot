import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from paper_execution import PAPER_URL, PaperExecution, Plan


ENTRY = datetime(2026, 12, 8, 15, 36, tzinfo=timezone.utc)
EXIT = ENTRY + timedelta(minutes=178)


def order(qty="1", status="filled"):
    return SimpleNamespace(status=SimpleNamespace(value=status), filled_qty=qty,
                           filled_avg_price="600", id="order")


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.now = ENTRY
        self.broker = Mock()
        self.broker.get_clock.return_value.is_open = True
        self.broker.get_orders.return_value = []
        self.broker.submit_order.return_value = order()
        self.orders = {}
        self.worker = PaperExecution(self.broker, "account", Mock(), ":memory:", clock=lambda: self.now)
        self.worker._order = self.orders.get
        self.worker._position = Mock(return_value=None)

    @patch("paper_execution.TradingClient")
    def test_broker_is_pinned_to_paper(self, client):
        client.return_value.get_account.return_value = SimpleNamespace(
            id="account", trading_blocked=False, account_blocked=False,
        )
        PaperExecution.connect("key", "secret", Mock())
        client.assert_called_once_with("key", "secret", paper=True, url_override=PAPER_URL)

    def test_long_and_short_entry_then_exit(self):
        for action, entry_intent, exit_intent, side in [
            ("BUY", "buy_to_open", "sell_to_close", "long"),
            ("SHORT", "sell_to_open", "buy_to_close", "short"),
        ]:
            with self.subTest(action=action):
                plan = Plan(ENTRY, EXIT, action)
                self.broker.submit_order.reset_mock()
                self.orders.clear()
                self.worker._position.return_value = None
                self.now = ENTRY - timedelta(seconds=1)
                self.assertFalse(self.worker._advance(plan))
                self.broker.submit_order.assert_not_called()
                self.now = ENTRY
                self.worker._advance(plan)
                entry_order = self.broker.submit_order.call_args.args[0]
                self.assertEqual(entry_order.position_intent.value, entry_intent)
                self.assertEqual(entry_order.qty, 1)
                self.orders[entry_order.client_order_id] = order()
                self.worker._advance(plan)
                self.assertEqual(self.broker.submit_order.call_count, 1)
                self.now = EXIT
                self.worker._position.return_value = SimpleNamespace(qty="1", side=SimpleNamespace(value=side))
                self.worker._advance(plan)
                exit_order = self.broker.submit_order.call_args.args[0]
                self.assertEqual(exit_order.position_intent.value, exit_intent)
                self.orders[exit_order.client_order_id] = order()
                self.assertTrue(self.worker._advance(plan))
                self.assertEqual(self.broker.submit_order.call_count, 2)

    def test_handles_partial_entry_and_exit(self):
        plan = Plan(ENTRY, EXIT, "BUY")
        self.orders[f"{plan.prefix}-entry"] = order("0.75", "partially_filled")
        self.now = ENTRY + timedelta(seconds=20)
        self.worker._advance(plan)
        self.broker.cancel_order_by_id.assert_called_once_with("order")
        self.orders[f"{plan.prefix}-entry"] = order("0.75", "canceled")
        self.orders[f"{plan.prefix}-exit-1"] = order("0.25", "canceled")
        self.worker._position.return_value = SimpleNamespace(qty="0.5", side=SimpleNamespace(value="long"))
        self.now = EXIT
        self.worker._advance(plan)
        exit_order = self.broker.submit_order.call_args.args[0]
        self.assertEqual(exit_order.qty, 0.5)
        self.assertEqual(exit_order.client_order_id, f"{plan.prefix}-exit-2")

    def test_skips_late_entry_and_existing_spy_position(self):
        plan = Plan(ENTRY, EXIT, "BUY")
        self.assertTrue(self.worker._advance(plan, invalidated=True))
        self.now = ENTRY + timedelta(seconds=20)
        self.assertTrue(self.worker._advance(plan))
        self.now = ENTRY
        self.worker._position.return_value = object()
        self.assertTrue(self.worker._advance(plan))
        self.broker.submit_order.assert_not_called()

    def test_restart_recovers_existing_paper_order(self):
        with sqlite3.connect(":memory:") as db:
            self.worker._create_schema(db)
            self.worker.schedule({
                "side": "long", "reference_entry_bar_start_et": ENTRY.isoformat(),
                "reference_exit_bar_start_et": EXIT.isoformat(),
            })
            self.worker._step(db)
            entry = self.broker.submit_order.call_args.args[0]
            self.orders[entry.client_order_id] = order()
            restarted = PaperExecution(self.broker, "account", Mock(), ":memory:", clock=lambda: self.now)
            restarted._order = self.orders.get
            restarted._step(db)
            self.assertEqual(self.broker.submit_order.call_count, 1)
