"""Replay the frozen intraday gap agreement rules."""
import json
from itertools import product

from compression_expansion_exploratory import net_return, read_development_bars, score


def features(bars):
    setups = []
    for signal in range(34, min(225, len(bars)), 5):
        gaps = [
            10_000 * (bars[start]["open"] / bars[start - 1]["close"] - 1)
            for start in range(signal - 29, signal, 5)
        ]
        total = sum(gaps)
        if total == 0:
            continue
        sign = 1 if total > 0 else -1
        if sum(sign * gap > 0 for gap in gaps) >= 4:
            setups.append((signal, sign, abs(total)))
    return setups


def main():
    days, digest, _ = read_development_bars()
    sessions = [(bars, features(bars)) for _, bars in sorted(days.items())]
    ratio = sessions[-1][0][-1]["close"] / sessions[0][0][0]["open"]
    variants = {}
    for threshold, follow, hold in product((5, 10), (True, False), (60, 120)):
        name = f"GA-{threshold}-{'follow' if follow else 'fade'}-{hold}"
        variants[name] = score(sessions, threshold, follow, hold)
    print(json.dumps({
        "data_sha256": digest,
        "sessions": len(sessions),
        "buy_and_hold_net_pct_5bps": 100 * net_return(ratio, 1, 5),
        "variants": variants,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
