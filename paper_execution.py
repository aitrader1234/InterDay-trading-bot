"""Submit and reconcile R59434 orders on Alpaca's paper endpoint."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from queue import Empty, SimpleQueue
import sqlite3
from threading import Event, Thread

from alpaca.common.exceptions import APIError
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, PositionIntent, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import GetOrdersRequest, MarketOrderRequest


PAPER_URL = "https://paper-api.alpaca.markets"
TERMINAL = {"filled", "canceled", "expired", "rejected", "replaced"}
ENTRY_WINDOW = timedelta(seconds=20)
EXIT_ATTEMPTS = 3


@dataclass(frozen=True)
class Plan:
    entry: datetime
    exit: datetime
    action: str

    @property
    def prefix(self):
        return f"r59434-{self.entry:%Y%m%d}"


class PaperExecution:
    """Maintain one SPY paper order plan per session, with restart recovery."""

    def __init__(self, broker, account_id, report, journal, *, clock=None):
        self.broker = broker
        self.account_id = str(account_id)
        self.report = report
        self.journal = journal
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.queue = SimpleQueue()
        self.stop_requested = Event()
        self.thread = Thread(target=self._run, name="alpaca-paper-execution", daemon=True)
        self.last_event = None

    @classmethod
    def connect(cls, key, secret, report):
        broker = TradingClient(key, secret, paper=True, url_override=PAPER_URL)
        account = broker.get_account()
        if account.trading_blocked or account.account_blocked:
            raise ValueError("Alpaca paper account is blocked")
        journal = Path(__file__).resolve().parent / "paper_execution.sqlite3"
        return cls(broker, account.id, report, journal)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_requested.set()
        self.thread.join(timeout=3)
        self._report("paper_execution_stopped", reason="check_dashboard_for_open_orders_or_positions")

    def schedule(self, decision):
        self.queue.put(Plan(
            datetime.fromisoformat(decision["reference_entry_bar_start_et"]),
            datetime.fromisoformat(decision["reference_exit_bar_start_et"]),
            "BUY" if decision["side"] == "long" else "SHORT",
        ))

    def invalidate(self, day):
        self.queue.put(f"r59434-{day.replace('-', '')}")

    def _report(self, event, **fields):
        payload = {"event": event, "symbol": "SPY", "environment": "paper", **fields}
        if payload != self.last_event:
            self.report(payload)
            self.last_event = payload

    def _run(self):
        try:
            with sqlite3.connect(self.journal) as db:
                self._create_schema(db)
                while not self.stop_requested.is_set():
                    self._step(db)
                    self.stop_requested.wait(2)
        except Exception as exc:
            self._report("paper_execution_stopped", reason_type=type(exc).__name__)

    @staticmethod
    def _create_schema(db):
        db.execute("""
            CREATE TABLE IF NOT EXISTS plans (
                account TEXT, id TEXT, entry TEXT, exit TEXT, action TEXT,
                done INTEGER DEFAULT 0, invalidated INTEGER DEFAULT 0,
                PRIMARY KEY (account, id)
            )
        """)

    def _step(self, db):
        pending = db.execute(
            "SELECT id, entry, exit, action, invalidated FROM plans WHERE account=? AND done=0",
            (self.account_id,),
        ).fetchone()
        try:
            new = self.queue.get_nowait()
        except Empty:
            new = None
        if isinstance(new, str):
            with db:
                db.execute("UPDATE plans SET invalidated=1 WHERE account=? AND id=?", (self.account_id, new))
            if pending is not None and pending[0] == new:
                pending = (*pending[:-1], 1)
        elif new is not None:
            if pending is not None:
                self._report("paper_signal_skipped", reason="another_paper_plan_is_pending")
            else:
                with db:
                    db.execute(
                        "INSERT OR IGNORE INTO plans(account,id,entry,exit,action) VALUES (?,?,?,?,?)",
                        (self.account_id, new.prefix, new.entry.isoformat(), new.exit.isoformat(), new.action),
                    )
                pending = db.execute(
                    "SELECT id, entry, exit, action, invalidated FROM plans WHERE account=? AND id=? AND done=0",
                    (self.account_id, new.prefix),
                ).fetchone()
        if pending is None:
            return
        order_id, entry, exit_at, action, invalidated = pending
        plan = Plan(datetime.fromisoformat(entry), datetime.fromisoformat(exit_at), action)
        try:
            if self._advance(plan, invalidated=invalidated):
                with db:
                    db.execute("UPDATE plans SET done=1 WHERE account=? AND id=?", (self.account_id, order_id))
        except Exception as exc:
            self._report("paper_broker_check_retrying", reason_type=type(exc).__name__)

    @staticmethod
    def _get(fetch, identifier):
        try:
            return fetch(identifier)
        except APIError as exc:
            if exc.status_code == 404:
                return None
            raise

    def _order(self, identifier):
        return self._get(self.broker.get_order_by_client_id, identifier)

    def _position(self):
        return self._get(self.broker.get_open_position, "SPY")

    def _open_orders(self):
        return self.broker.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, symbols=["SPY"]))

    def _submit(self, identifier, action, quantity):
        if self.stop_requested.is_set():
            return
        side, intent = {
            "BUY": (OrderSide.BUY, PositionIntent.BUY_TO_OPEN),
            "SHORT": (OrderSide.SELL, PositionIntent.SELL_TO_OPEN),
            "SELL": (OrderSide.SELL, PositionIntent.SELL_TO_CLOSE),
            "COVER": (OrderSide.BUY, PositionIntent.BUY_TO_CLOSE),
        }[action]
        order = self.broker.submit_order(MarketOrderRequest(
            symbol="SPY", qty=float(quantity), side=side, position_intent=intent,
            time_in_force=TimeInForce.DAY, extended_hours=False, client_order_id=identifier,
        ))
        self._report("paper_order_submitted", action=action, quantity=str(quantity),
                     status=order.status.value, client_order_id=identifier)

    def _advance(self, plan, *, invalidated=False):
        now = self.clock()
        if now < plan.entry:
            return False
        identifier = f"{plan.prefix}-entry"
        entry = self._order(identifier)
        if entry is None:
            if invalidated:
                self._report("paper_entry_skipped", reason="signal_invalidated_by_market_data")
                return True
            if now >= plan.entry + ENTRY_WINDOW:
                self._report("paper_entry_skipped", reason="entry_window_passed")
                return True
            if self._position() or self._open_orders():
                self._report("paper_entry_skipped", reason="existing_spy_order_or_position")
                return True
            if self.broker.get_clock().is_open and self.clock() < plan.entry + ENTRY_WINDOW:
                self._submit(identifier, plan.action, 1)
            return False

        if entry.status.value not in TERMINAL:
            if (invalidated or now >= plan.entry + ENTRY_WINDOW) and entry.status.value != "pending_cancel":
                self.broker.cancel_order_by_id(entry.id)
            return False

        filled = Decimal(entry.filled_qty or "0")
        if filled == 0:
            self._report("paper_entry_unfilled", status=entry.status.value, client_order_id=identifier)
            return True
        if now < plan.exit:
            self._report("paper_entry_filled", action=plan.action, quantity=str(filled),
                         price=entry.filled_avg_price, client_order_id=identifier)
            return False
        return self._exit(plan, filled)

    def _exit(self, plan, remaining):
        for attempt in range(1, EXIT_ATTEMPTS + 1):
            identifier = f"{plan.prefix}-exit-{attempt}"
            order = self._order(identifier)
            if order is None:
                break
            if order.status.value not in TERMINAL:
                return False
            remaining -= Decimal(order.filled_qty or "0")
            if remaining == 0:
                self._report("paper_exit_filled", price=order.filled_avg_price, client_order_id=identifier)
                return True
        else:
            self._report("paper_exit_needs_attention", reason="exit_attempts_exhausted")
            return False

        position = self._position()
        expected_side = "long" if plan.action == "BUY" else "short"
        if position is None or position.side.value != expected_side or abs(Decimal(position.qty)) != remaining:
            self._report("paper_exit_needs_attention", reason="paper_position_differs_from_bot_fills")
            return False
        if self._open_orders():
            self._report("paper_exit_needs_attention", reason="another_spy_order_is_open")
            return False
        if self.broker.get_clock().is_open:
            self._submit(identifier, "SELL" if plan.action == "BUY" else "COVER", remaining)
        else:
            self._report("paper_exit_waiting_for_market_open")
        return False
