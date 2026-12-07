"""Sensitivity checks for the existing failed-bounce historical simulation."""
import json
import random

from five_minute_exploratory import read_development_bars


def short_net(bars, entry, exit_, cost):
    ratio = bars[exit_]['open'] / bars[entry]['open']
    return 1 - ratio - (1 + ratio) * cost / 10000


def run(days, drawdown, bounce, hold):
    trades = []
    for index, bars in enumerate(days):
        for signal in range(59, min(240, len(bars) - hold - 2), 5):
            close = bars[signal]['close']
            trough = min(bar['close'] for bar in bars[signal - 29:signal + 1])
            if close / bars[0]['open'] > 1 - drawdown / 10000 or close / trough < 1 + bounce / 10000:
                continue
            trades.append((index, bars, signal + 2))
            break
    totals = {}
    for cost in (5, 10, 15):
        totals[cost] = [sum(short_net(bars, entry, entry + hold, cost)
                            for index, bars, entry in trades if (index < len(days) // 2) == first)
                        for first in (True, False)]
    observed = [short_net(bars, entry, entry + hold, 10) for _, bars, entry in trades]
    rng = random.Random(56072)
    wins = 0
    for _ in range(1000):
        simulated = 0.0
        for _, bars, _ in trades:
            start = rng.randrange(len(bars) - hold)
            simulated += short_net(bars, start, start + hold, 10)
        wins += sum(observed) > simulated
    return {'trades': len(trades), 'net_pct': {c: 100 * sum(v) for c, v in totals.items()},
            'net_pct_by_half': {c: [100 * x for x in v] for c, v in totals.items()},
            'net_pct_10bps_without_best_day': 100 * (sum(observed) - max(observed, default=0)),
            'matched_random_pct_beaten_at_10bps': wins / 10}


if __name__ == '__main__':
    data, digest, _ = read_development_bars()
    days = [data[day] for day in sorted(data)]
    variants = [(75, 15, 120), (60, 15, 120), (90, 15, 120), (75, 10, 120),
                (75, 25, 120), (75, 15, 90), (75, 15, 150)]
    print(json.dumps({'sessions': len(days), 'data_sha256': digest,
                      'results': {'-'.join(map(str, v)): run(days, *v) for v in variants}}, indent=2))

