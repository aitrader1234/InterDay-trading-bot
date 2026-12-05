"""Pure SPY MCD-01 signal logic for local, non-broker previews only.

This module deliberately has no market-data client, broker import, order API,
or credential handling. Bars must be normalized to completed one-minute bars
whose timestamps label the completed minute, matching the research convention.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SIGNAL_TIME = time(10, 0)
ENTRY_TIME = time(10, 1)
EXIT_TIME = time(14, 0)


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    complete: bool = True
    session_close: bool = False


@dataclass(frozen=True)
class Signal:
    strategy_id: str
    session_date: str
    direction: str
    signal_timestamp: str
    expected_entry_timestamp: str
    planned_exit_timestamp: str
    signal_close: float
    session_vwap: float
    ema20: float
    ema20_five_bars_ago: float
    macd_histogram: float
    adx14: float


def validate_bar(bar: Bar) -> Bar:
    if not isinstance(bar.timestamp, datetime) or bar.timestamp.tzinfo is None:
        raise ValueError("Bar timestamp must be timezone-aware")
    if bar.symbol.upper() != "SPY":
        raise ValueError("MCD-01 accepts SPY bars only")
    stamp = bar.timestamp.astimezone(ET)
    if stamp.second or stamp.microsecond:
        raise ValueError("Bar timestamp must be aligned to a minute")
    if not bar.complete:
        raise ValueError("Incomplete bars cannot be used for a signal")
    vals = (bar.open, bar.high, bar.low, bar.close, bar.volume)
    if any(not isfinite(float(x)) for x in vals):
        raise ValueError("Bar OHLCV must be finite")
    if min(bar.open, bar.high, bar.low, bar.close) <= 0 or bar.volume <= 0:
        raise ValueError("Bar prices and volume must be positive")
    if bar.low > min(bar.open, bar.close) or bar.high < max(bar.open, bar.close) or bar.low > bar.high:
        raise ValueError("Bar OHLC values are inconsistent")
    return Bar(stamp, "SPY", float(bar.open), float(bar.high), float(bar.low),
               float(bar.close), float(bar.volume), True, bool(bar.session_close))


class NullStrategy:
    """Default strategy: it never produces a signal."""
    strategy_id = "NullStrategy"

    def on_bar(self, bar: Bar) -> Signal | None:
        return None


class MCD01PreviewStrategy:
    """MCD-01 with a 14:00 exit, returning signal descriptions only."""
    strategy_id = "MCD-01-14:00-preview"

    def __init__(self, signal_times: tuple[time, ...] = (SIGNAL_TIME,),
                 entry_delays: dict[time, int] | None = None) -> None:
        self.signal_times = signal_times
        self.entry_delays = entry_delays or {signal_time: 1 for signal_time in signal_times}
        self._day = None
        self._bars: list[Bar] = []
        self._last: datetime | None = None
        self._session_usable = True
        self._signal_emitted = False

    def _reset(self, day) -> None:
        self._day = day
        self._bars = []
        self._last = None
        self._session_usable = True
        self._signal_emitted = False

    def on_bar(self, raw_bar: Bar) -> Signal | None:
        bar = validate_bar(raw_bar)
        stamp = bar.timestamp.astimezone(ET)
        day = stamp.date()
        if day != self._day:
            self._reset(day)
        if not time(9, 30) <= stamp.time() <= time(15, 59):
            self._session_usable = False
            return None
        if self._last is None:
            if stamp.time() != time(9, 30):
                self._session_usable = False
        elif stamp - self._last != timedelta(minutes=1):
            self._session_usable = False
        self._last = stamp
        self._bars.append(bar)
        if stamp.time() not in self.signal_times or self._signal_emitted:
            return None
        if not self._session_usable or len(self._bars) != 31:
            return None
        if self._bars[0].timestamp.time() != time(9, 30):
            return None

        closes = [b.close for b in self._bars]
        pv = total_volume = 0.0
        vwap: list[float] = []
        ema: list[float] = []
        ema_value = None
        for b in self._bars:
            typical = (b.high + b.low + b.close) / 3.0
            pv += typical * b.volume
            total_volume += b.volume
            vwap.append(pv / total_volume)
            ema_value = b.close if ema_value is None else (2 / 21) * b.close + (19 / 21) * ema_value
            ema.append(ema_value)

        fast = slow = signal_line = None
        macd_hist: list[float] = []
        for close in closes:
            fast = close if fast is None else (2 / 13) * close + (11 / 13) * fast
            slow = close if slow is None else (2 / 27) * close + (25 / 27) * slow
            macd = fast - slow
            signal_line = macd if signal_line is None else (2 / 10) * macd + (8 / 10) * signal_line
            macd_hist.append(macd - signal_line)

        tr = [None] * len(self._bars)
        plus_dm = [None] * len(self._bars)
        minus_dm = [None] * len(self._bars)
        for i in range(1, len(self._bars)):
            current, previous = self._bars[i], self._bars[i - 1]
            up = current.high - previous.high
            down = previous.low - current.low
            tr[i] = max(current.high - current.low,
                        abs(current.high - previous.close), abs(current.low - previous.close))
            plus_dm[i] = up if up > down and up > 0 else 0.0
            minus_dm[i] = down if down > up and down > 0 else 0.0
        dx: list[float | None] = [None] * len(self._bars)
        for i in range(14, len(self._bars)):
            tr_sum = sum(tr[i - 13:i + 1])
            plus_sum = sum(plus_dm[i - 13:i + 1])
            minus_sum = sum(minus_dm[i - 13:i + 1])
            plus_di = 100 * plus_sum / tr_sum if tr_sum else 0.0
            minus_di = 100 * minus_sum / tr_sum if tr_sum else 0.0
            denom = plus_di + minus_di
            dx[i] = 100 * abs(plus_di - minus_di) / denom if denom else 0.0
        if len(self._bars) - 1 < 27 or any(x is None for x in dx[-14:]):
            return None
        adx14 = sum(dx[-14:]) / 14
        idx = len(self._bars) - 1
        close = closes[idx]
        direction = None
        if close > vwap[idx] and ema[idx] > ema[idx - 5] and macd_hist[idx] > 0 and adx14 >= 20:
            direction = "long"
        elif close < vwap[idx] and ema[idx] < ema[idx - 5] and macd_hist[idx] < 0 and adx14 >= 20:
            direction = "short"
        if direction is None:
            return None
        self._signal_emitted = True
        signal_time = stamp
        entry_stamp = signal_time + timedelta(minutes=self.entry_delays[signal_time.time()])
        exit_stamp = signal_time.replace(hour=EXIT_TIME.hour, minute=EXIT_TIME.minute)
        return Signal(self.strategy_id, day.isoformat(), direction, signal_time.isoformat(),
                      entry_stamp.isoformat(), exit_stamp.isoformat(), close, vwap[idx],
                      ema[idx], ema[idx - 5], macd_hist[idx], adx14)



class M2M01PreviewStrategy(MCD01PreviewStrategy):
    """MCD-01 with a second 10:15 check after a 10:00 abstention."""
    strategy_id = "M2M-01-preview"

    def __init__(self) -> None:
        super().__init__(
            signal_times=(SIGNAL_TIME, time(10, 15)),
            entry_delays={SIGNAL_TIME: 1, time(10, 15): 2},
        )
