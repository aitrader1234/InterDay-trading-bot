"""Replay frozen lunch-regime scenarios using the hash-pinned development data."""
import json
import random
from itertools import product

from five_minute_exploratory import read_development_bars


def net_return(ratio, direction, bps):
    return direction * (ratio - 1) - (1 + ratio) * bps / 10_000


def score(sessions, morning_bps, follow, hold):
    trades = []
    audit = []
    for day_index, bars in enumerate(sessions):
        morning = bars[89]["close"] / bars[0]["open"] - 1
        if abs(morning) * 10_000 < morning_bps:
            continue
        direction = (1 if morning > 0 else -1) * (1 if follow else -1)
        opens = [bar["open"] for bar in bars]
        for signal in range(119, 225, 5):
            entry = signal + 2
            if entry + hold >= len(bars):
                break
            quiet = bars[signal]["close"] / bars[signal - 30]["close"] - 1
            if abs(quiet) * 10_000 <= 20:
                ratios = [b / a for a, b in zip(opens, opens[hold:])]
                trades.append((day_index, direction, ratios[entry], ratios))
                exit_index = entry + hold
                audit.append({
                    "date": bars[signal]["dt"].date().isoformat(),
                    "direction": direction,
                    "signal_bar": bars[signal]["dt"].isoformat(),
                    "entry_bar": bars[entry]["dt"].isoformat(),
                    "exit_bar": bars[exit_index]["dt"].isoformat(),
                    "entry_price": opens[entry],
                    "exit_price": opens[exit_index],
                })
                break

    rng = random.Random(91075)
    draws = [[rng.choice(ratios) for _, _, _, ratios in trades] for _ in range(1000)]
    gross_positive = sorted(
        (gross for _, side, ratio, _ in trades if (gross := side * (ratio - 1)) > 0),
        reverse=True,
    )
    result = {
        "trades": len(trades),
        "trade_records": audit,
        "top5_gross_positive_share": (
            sum(gross_positive[:5]) / sum(gross_positive) if gross_positive else None
        ),
        "costs": {},
    }
    for cost in (5, 10):
        observed = [net_return(ratio, side, cost) for _, side, ratio, _ in trades]
        total = sum(observed)
        wins = sum(
            total > sum(net_return(ratio, trade[1], cost) for trade, ratio in zip(trades, draw))
            for draw in draws
        )
        halves = [
            100 * sum(pnl for trade, pnl in zip(trades, observed)
                      if (trade[0] < len(sessions) // 2) == first)
            for first in (True, False)
        ]
        result["costs"][cost] = {
            "net_pct": 100 * total,
            "net_pct_by_half": halves,
            "random_pct_beaten": wins / 10,
        }
        if cost == 10:
            result["net_pct_10bps_without_best_day"] = (
                100 * (total - max(observed)) if observed else None
            )
    return result


def main():
    days, digest, _ = read_development_bars()
    sessions = [days[day] for day in sorted(days)]
    buy_hold_ratio = sessions[-1][-1]["close"] / sessions[0][0]["open"]
    variants = {}
    for threshold, follow, hold in product((35, 60), (True, False), (45, 90, 120)):
        name = f"LR-{threshold}-{'follow' if follow else 'fade'}-{hold}"
        variants[name] = score(sessions, threshold, follow, hold)
    print(json.dumps({
        "data_sha256": digest,
        "sessions": len(sessions),
        "buy_and_hold_net_pct_5bps": 100 * net_return(buy_hold_ratio, 1, 5),
        "variants": variants,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
