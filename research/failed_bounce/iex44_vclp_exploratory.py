"""Frozen VCLP exploration on the 44 complete IEX SPY sessions only.

Standard-library only. Reads only SPY_development.csv from the stage-one ZIP;
does not extract or open other archive members.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
import zipfile
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


ARCHIVE = Path(r"D:\EOD trader\FactorLab-main\SPY_stage1_data.zip")
MEMBER = "SPY_development.csv"
EXPECTED_MEMBER_SHA256 = "2f9db21ebf0114b0183e9541edb8d0ea86f13b3bb03e6912243a000d18d0dbf3"
EXPECTED_ROWS = 141_999
NY = ZoneInfo("America/New_York")
SEED = 44_012_026
EARLY_CLOSES = {"2020-11-27", "2020-12-24", "2021-11-26"}

ELIGIBLE_DATES = {
    "2020-09-03", "2020-10-28", "2020-11-02", "2021-02-01", "2021-02-23",
    "2021-02-24", "2021-03-04", "2021-05-11", "2021-05-12", "2021-07-09",
    "2021-07-15", "2021-07-16", "2021-07-19", "2021-07-20", "2021-09-14",
    "2021-09-17", "2021-09-20", "2021-09-21", "2021-09-30", "2021-10-01",
    "2021-10-04", "2021-10-06", "2021-10-12", "2021-10-14", "2021-10-15",
    "2021-10-26", "2021-11-15", "2021-11-16", "2021-11-23", "2021-11-24",
    "2021-11-26", "2021-11-30", "2021-12-01", "2021-12-02", "2021-12-03",
    "2021-12-06", "2021-12-07", "2021-12-08", "2021-12-09", "2021-12-14",
    "2021-12-15", "2021-12-16", "2021-12-17", "2021-12-21",
}

VARIANTS = [
    {"id": "VCLP-01", "n": 5, "m": 15, "pressure": 0.30, "momentum": 0.0005, "er": 0.30, "hold": 10},
    {"id": "VCLP-02", "n": 5, "m": 15, "pressure": 0.40, "momentum": 0.0010, "er": 0.45, "hold": 10},
    {"id": "VCLP-03", "n": 10, "m": 30, "pressure": 0.30, "momentum": 0.0010, "er": 0.35, "hold": 15},
]


def parse_timestamp(raw: str) -> datetime:
    value = raw.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Timestamp lacks a timezone/UTC offset")
    return dt.astimezone(NY)


def read_development_bars() -> tuple[dict[str, list[dict]], str, int]:
    with zipfile.ZipFile(ARCHIVE, "r") as archive:
        names = archive.namelist()
        if names.count(MEMBER) != 1:
            raise ValueError(f"Expected exactly one {MEMBER!r} member")
        # Read only the already-approved development member.
        raw = archive.read(MEMBER)
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_MEMBER_SHA256:
        raise ValueError("Development CSV hash differs from the audited source")

    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV has no header")
    lower = {name.lower().strip(): name for name in reader.fieldnames}
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    if not required.issubset(lower):
        raise ValueError(f"CSV missing required columns: {sorted(required - set(lower))}")

    sessions: dict[str, list[dict]] = defaultdict(list)
    rows = 0
    for row in reader:
        rows += 1
        dt = parse_timestamp(row[lower["timestamp"]])
        day = dt.date().isoformat()
        if day not in ELIGIBLE_DATES:
            continue
        regular_close = time(13, 0) if day in EARLY_CLOSES else time(16, 0)
        if not (time(9, 30) <= dt.time() < regular_close):
            continue
        bar = {"dt": dt}
        for key in ("open", "high", "low", "close", "volume"):
            value = float(row[lower[key]])
            if not math.isfinite(value):
                raise ValueError(f"Non-finite {key} on {day}")
            bar[key] = value
        if bar["volume"] <= 0:
            raise ValueError(f"Non-positive volume on eligible date {day}")
        if not (bar["low"] <= min(bar["open"], bar["close"]) <= max(bar["open"], bar["close"]) <= bar["high"]):
            raise ValueError(f"Invalid OHLC ordering on {day}")
        sessions[day].append(bar)

    if rows != EXPECTED_ROWS:
        raise ValueError(f"Expected {EXPECTED_ROWS} source rows, found {rows}")
    if set(sessions) != ELIGIBLE_DATES:
        raise ValueError("Eligible-date set differs from the frozen coverage audit")

    for day, bars in sessions.items():
        bars.sort(key=lambda b: b["dt"])
        expected_count = 210 if day in EARLY_CLOSES else 390
        if len(bars) != expected_count:
            raise ValueError(f"{day}: expected {expected_count} unique bars, found {len(bars)}")
        session_start = datetime.combine(date.fromisoformat(day), time(9, 30), tzinfo=NY)
        expected = [session_start + timedelta(minutes=i) for i in range(expected_count)]
        actual = [b["dt"] for b in bars]
        if actual != expected:
            raise ValueError(f"{day}: timestamps are missing, duplicated, or out of session")
    return dict(sessions), digest, rows


def pressure(bars: list[dict], end_idx: int, n: int) -> float:
    chosen = bars[end_idx - n + 1:end_idx + 1]
    weighted = 0.0
    volume = 0.0
    for bar in chosen:
        spread = bar["high"] - bar["low"]
        clv = 0.0 if spread == 0 else (2.0 * bar["close"] - bar["high"] - bar["low"]) / spread
        weighted += bar["volume"] * clv
        volume += bar["volume"]
    return weighted / volume


def momentum_and_efficiency(bars: list[dict], end_idx: int, m: int) -> tuple[float, float]:
    start_close = bars[end_idx - m]["close"]
    end_close = bars[end_idx]["close"]
    net = math.log(end_close / start_close)
    path = sum(abs(math.log(bars[i]["close"] / bars[i - 1]["close"]))
               for i in range(end_idx - m + 1, end_idx + 1))
    return net, (abs(net) / path if path else 0.0)


def evaluate_variant(bars_by_day: dict[str, list[dict]], variant: dict) -> list[dict]:
    trades: list[dict] = []
    n, m, horizon = variant["n"], variant["m"], variant["hold"]
    for day in sorted(bars_by_day):
        bars = bars_by_day[day]
        next_free_idx = 0
        daily_count = 0
        for entry_idx, entry_bar in enumerate(bars):
            entry_time = entry_bar["dt"].time()
            if not (time(10, 0) <= entry_time <= time(15, 30)):
                continue
            if entry_time.minute % 5 != 0:
                continue
            signal_idx = entry_idx - 1
            if signal_idx < max(n - 1, m):
                continue
            if entry_idx < next_free_idx or daily_count >= 4:
                continue
            exit_idx = entry_idx + horizon
            if exit_idx >= len(bars):
                continue
            p = pressure(bars, signal_idx, n)
            mom, er = momentum_and_efficiency(bars, signal_idx, m)
            direction = 0
            if p >= variant["pressure"] and mom >= variant["momentum"] and er >= variant["er"]:
                direction = 1
            elif p <= -variant["pressure"] and mom <= -variant["momentum"] and er >= variant["er"]:
                direction = -1
            if direction == 0:
                continue
            entry_price = bars[entry_idx]["open"]
            exit_price = bars[exit_idx]["open"]
            gross_bps = direction * (exit_price / entry_price - 1.0) * 10_000.0
            trades.append({
                "date": day,
                "direction": direction,
                "entry_idx": entry_idx,
                "exit_idx": exit_idx,
                "entry_time": bars[entry_idx]["dt"].isoformat(),
                "exit_time": bars[exit_idx]["dt"].isoformat(),
                "duration": horizon,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "pressure": p,
                "momentum": mom,
                "efficiency": er,
                "gross_bps": gross_bps,
            })
            daily_count += 1
            next_free_idx = exit_idx
    return trades


def summarize(variant: dict, trades: list[dict], bars_by_day: dict[str, list[dict]]) -> dict:
    out = {"variant": variant["id"], "trade_count": len(trades)}
    costs = {}
    for fill_bps in (5, 10):
        daily: dict[str, float] = {day: 0.0 for day in bars_by_day}
        net_values = []
        for trade in trades:
            net = trade["gross_bps"] - 2.0 * fill_bps
            net_values.append(net)
            daily[trade["date"]] += net
        positive_gross_daily = []
        gross_by_day: dict[str, float] = defaultdict(float)
        for trade in trades:
            gross_by_day[trade["date"]] += trade["gross_bps"]
        positive_gross_daily = sorted((v for v in gross_by_day.values() if v > 0), reverse=True)
        concentration = (sum(positive_gross_daily[:5]) / sum(positive_gross_daily)
                         if positive_gross_daily else 0.0)
        avg = sum(daily.values()) / len(daily) if daily else 0.0
        variance = sum((x - avg) ** 2 for x in daily.values()) / (len(daily) - 1) if len(daily) > 1 else 0.0
        sd = math.sqrt(variance)
        costs[str(fill_bps)] = {
            "net_total_bps": sum(net_values),
            "positive_trade_fraction": (sum(x > 0 for x in net_values) / len(net_values) if net_values else 0.0),
            "daily_mean_bps": avg,
            "daily_sharpe_annualized": (avg / sd * math.sqrt(252) if sd else 0.0),
            "top5_positive_gross_day_share": concentration,
            "positive_gross_days": len(positive_gross_daily),
            "daily_net_bps": daily,
        }
        rng = random.Random(SEED + fill_bps)
        random_totals = []
        for _ in range(1000):
            total = 0.0
            for trade in trades:
                day_bars = bars_by_day[trade["date"]]
                latest_start = len(day_bars) - trade["duration"] - 1
                if latest_start < 0:
                    raise ValueError("No valid random start for trade duration")
                start_idx = rng.randint(0, latest_start)
                end_idx = start_idx + trade["duration"]
                ret = trade["direction"] * (day_bars[end_idx]["open"] / day_bars[start_idx]["open"] - 1.0) * 10_000.0
                total += ret - 2.0 * fill_bps
            random_totals.append(total)
        random_totals.sort()
        strategy_total = costs[str(fill_bps)]["net_total_bps"]
        rank = sum(x <= strategy_total for x in random_totals) / len(random_totals)
        costs[str(fill_bps)]["matched_random_percentile"] = rank
        costs[str(fill_bps)]["random_5th_percentile_bps"] = random_totals[49]
        costs[str(fill_bps)]["random_median_bps"] = random_totals[499]
    out["costs"] = costs
    out["trades"] = trades
    return out


def buy_and_hold(bars_by_day: dict[str, list[dict]], fill_bps: int = 5) -> float:
    days = sorted(bars_by_day)
    first_open = bars_by_day[days[0]][0]["open"]
    last_close = bars_by_day[days[-1]][-1]["close"]
    return (last_close / first_open - 1.0) * 10_000.0 - 2.0 * fill_bps


def main() -> None:
    bars_by_day, member_hash, rows = read_development_bars()
    results = [summarize(v, evaluate_variant(bars_by_day, v), bars_by_day) for v in VARIANTS]
    report = {
        "source_archive": str(ARCHIVE),
        "source_member": MEMBER,
        "member_sha256": member_hash,
        "source_rows": rows,
        "eligible_sessions": len(bars_by_day),
        "eligible_dates": sorted(bars_by_day),
        "split": "2020-07-27 through 2021-12-31; research only",
        "feed": "IEX",
        "symbol": "SPY",
        "timeframe": "1Min",
        "random_seed": SEED,
        "buy_and_hold_net_bps_5_per_fill": buy_and_hold(bars_by_day, 5),
        "variants": results,
    }
    out_path = Path("DEVELOPMENT_RESULTS_44.json")
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for result in results:
        print(result["variant"], "trades=", result["trade_count"])
        for cost in (5, 10):
            metric = result["costs"][str(cost)]
            print(f"  {cost}bps/fill total_bps={metric['net_total_bps']:.2f} "
                  f"random_pct={metric['matched_random_percentile']:.3f} "
                  f"top5_share={metric['top5_positive_gross_day_share']:.3f} "
                  f"daily_sharpe={metric['daily_sharpe_annualized']:.3f}")
    print("buy_hold_5bps_per_fill_bps=", f"{report['buy_and_hold_net_bps_5_per_fill']:.2f}")
    print("results_file=", str(out_path.resolve()))


if __name__ == "__main__":
    main()

