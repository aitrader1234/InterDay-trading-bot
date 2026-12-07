"""Replay the frozen prior-hour boundary wick rules."""
import json
from itertools import product

from compression_expansion_exploratory import net_return, read_development_bars, score


def features(bars, threshold):
    setups = []
    margin = threshold / 10_000
    for signal in range(64, min(225, len(bars)), 5):
        block = bars[signal - 4:signal + 1]
        prior = bars[signal - 64:signal - 4]
        high = max(bar["high"] for bar in block)
        low = min(bar["low"] for bar in block)
        span = high - low
        if span <= 0:
            continue
        open_ = block[0]["open"]
        close = block[-1]["close"]
        prior_high = max(bar["high"] for bar in prior)
        prior_low = min(bar["low"] for bar in prior)
        upper = high >= prior_high * (1 + margin) and close < prior_high and high - max(open_, close) >= 0.6 * span
        lower = low <= prior_low * (1 - margin) and close > prior_low and min(open_, close) - low >= 0.6 * span
        if upper != lower:
            setups.append((signal, 1 if upper else -1, threshold))
    return setups


def main():
    days, digest, _ = read_development_bars()
    ordered = [days[day] for day in sorted(days)]
    ratio = ordered[-1][-1]["close"] / ordered[0][0]["open"]
    variants = {}
    for threshold in (0, 10):
        sessions = [(bars, features(bars, threshold)) for bars in ordered]
        for follow, hold in product((True, False), (60, 120)):
            name = f"BW-{threshold}-{'follow' if follow else 'fade'}-{hold}"
            variants[name] = score(sessions, threshold, follow, hold)
    print(json.dumps({
        "data_sha256": digest,
        "sessions": len(ordered),
        "buy_and_hold_net_pct_5bps": 100 * net_return(ratio, 1, 5),
        "variants": variants,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
