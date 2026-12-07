"""Replay six frozen intraday hypotheses on the pinned development sessions."""
import argparse
import json
from itertools import product
from statistics import StatisticsError, correlation, mean, median

from compression_expansion_exploratory import net_return, read_development_bars, score


def sign(value):
    return (value > 0) - (value < 0)


def signal(round_no, bars, returns, ranges, i):
    recent = returns[i - 29:i + 1]
    if round_no == 5:
        if abs(recent[-1]) < 3:
            return 0
        try:
            rho = correlation(recent[:-1], recent[1:])
        except StatisticsError:
            return 0
        return sign(rho * recent[-1]) if abs(rho) >= 0.30 else 0
    if round_no == 6:
        volumes = [bar["volume"] for bar in bars[i - 19:i + 1]]
        midpoint = median(volumes)
        high = [r for r, volume in zip(recent[-20:], volumes) if volume > midpoint]
        low = [r for r, volume in zip(recent[-20:], volumes) if volume < midpoint]
        if min(len(high), len(low)) < 5:
            return 0
        spread = mean(high) - mean(low)
        return sign(spread) if abs(spread) >= 4 else 0
    if round_no == 7:
        a, b, c = (sum(recent[start:start + 10]) for start in (0, 10, 20))
        acceleration = c - 2 * b + a
        return sign(acceleration) if abs(acceleration) >= 20 and sign(acceleration) == sign(c - b) else 0
    if round_no == 8:
        blocks = [10_000 * (bars[j]["close"] / bars[j - 5]["close"] - 1)
                  for j in range(i - 25, i + 1, 5)]
        total = sum(blocks)
        direction = sign(total)
        agrees = sum(direction * move > 0 for move in blocks)
        return direction if 15 <= abs(total) <= 40 and agrees >= 5 else 0
    if round_no == 9:
        offset = max(range(len(recent)), key=lambda index: abs(recent[index]))
        outlier = recent[offset]
        remainder = sum(recent[:offset] + recent[offset + 1:])
        return sign(outlier) if abs(outlier) >= 12 and abs(remainder) >= 12 and outlier * remainder < 0 else 0

    window = bars[i - 44:i + 1]
    high = max(bar["high"] for bar in window)
    low = min(bar["low"] for bar in window)
    prior = mean(ranges[i - 44:i - 4])
    if high <= low or prior <= 0 or mean(ranges[i - 4:i + 1]) > 0.7 * prior:
        return 0
    position = (bars[i]["close"] - low) / (high - low)
    return 1 if position >= 0.8 else -1 if position <= 0.2 else 0


def features(round_no, bars):
    returns = [0.0]
    ranges = [0.0]
    for last, bar in zip(bars, bars[1:]):
        returns.append(10_000 * (bar["close"] / last["close"] - 1))
        ranges.append(max(bar["high"] - bar["low"], abs(bar["high"] - last["close"]),
                          abs(bar["low"] - last["close"])))
    setups = []
    for i in range(64, min(225, len(bars)), 5):
        direction = signal(round_no, bars, returns, ranges, i)
        if direction:
            setups.append((i, direction, 1))
    return setups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", type=int, choices=range(5, 11))
    args = parser.parse_args()
    days, digest, _ = read_development_bars()
    sessions = [(bars, features(args.round, bars)) for _, bars in sorted(days.items())]
    ratio = sessions[-1][0][-1]["close"] / sessions[0][0][0]["open"]
    variants = {}
    for follow, hold in product((True, False), (60, 120)):
        name = f"R{args.round:02}-{'follow' if follow else 'fade'}-{hold}"
        variants[name] = score(sessions, 1, follow, hold)
    print(json.dumps({
        "data_sha256": digest,
        "sessions": len(sessions),
        "buy_and_hold_net_pct_5bps": 100 * net_return(ratio, 1, 5),
        "variants": variants,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
