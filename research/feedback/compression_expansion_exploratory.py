"""Replay five-minute volatility compression and expansion rules."""
import json
import random
from itertools import product
from statistics import median

from lunch_regime_exploratory import net_return, read_development_bars


def features(bars):
    blocks = []
    for start in range(0, len(bars), 5):
        block = bars[start:start + 5]
        high = max(bar["high"] for bar in block)
        low = min(bar["low"] for bar in block)
        close = block[-1]["close"]
        open_ = block[0]["open"]
        span = high - low
        sign = 0
        if span > 0:
            location = (close - low) / span
            if location >= 0.8 and close > open_:
                sign = 1
            if location <= 0.2 and close < open_:
                sign = -1
        blocks.append((span, sign))
    qualified = []
    for index in range(8, min(45, len(blocks))):
        span, sign = blocks[index]
        if not sign:
            continue
        prior = [value for value, _ in blocks[index - 8:index]]
        recent, older, baseline = median(prior[-3:]), median(prior[:5]), median(prior)
        if min(recent, older, baseline) > 0 and recent <= 0.75 * older:
            qualified.append((5 * index + 4, sign, span / baseline))
    return qualified


def score(sessions, threshold, follow, hold):
    trades = []
    audit = []
    for day_index, (bars, setups) in enumerate(sessions):
        for signal, block_sign, expansion in setups:
            entry = signal + 2
            exit_index = entry + hold
            if exit_index >= len(bars):
                break
            if expansion < threshold:
                continue
            direction = block_sign if follow else -block_sign
            opens = [bar["open"] for bar in bars]
            ratios = [b / a for a, b in zip(opens, opens[hold:])]
            trades.append((day_index, direction, ratios[entry], ratios))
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
    positive = sorted((p for _, side, ratio, _ in trades if (p := side * (ratio - 1)) > 0), reverse=True)
    result = {
        "trades": len(trades),
        "trade_records": audit,
        "top5_gross_positive_share": sum(positive[:5]) / sum(positive) if positive else None,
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
            result["net_pct_10bps_without_best_day"] = 100 * (total - max(observed)) if observed else None
    return result


def main():
    days, digest, _ = read_development_bars()
    sessions = [(bars, features(bars)) for _, bars in sorted(days.items())]
    buy_hold_ratio = sessions[-1][0][-1]["close"] / sessions[0][0][0]["open"]
    variants = {}
    for threshold, follow, hold in product((1.5, 2.0), (True, False), (45, 90, 120)):
        name = f"CE-{threshold}-{'follow' if follow else 'fade'}-{hold}"
        variants[name] = score(sessions, threshold, follow, hold)
    print(json.dumps({
        "data_sha256": digest,
        "sessions": len(sessions),
        "buy_and_hold_net_pct_5bps": 100 * net_return(buy_hold_ratio, 1, 5),
        "variants": variants,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
