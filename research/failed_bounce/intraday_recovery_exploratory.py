"""Reproduce the local SPY recovery experiment on the pinned development archive."""
import argparse
import json

from five_minute_exploratory import net, read_development_bars


def evaluate(days, drawdown, hold, direction=1):
    trades = []
    for index, (_, bars) in enumerate(sorted(days.items())):
        session_open = bars[0]['open']
        for signal in range(59, min(240, len(bars) - hold - 2), 5):
            close = bars[signal]['close']
            trough = min(bar['close'] for bar in bars[signal - 29:signal + 1])
            if close / session_open > 1 - drawdown / 10000 or close / trough < 1.0015:
                continue
            start = signal + 2
            trades.append((index, bars[start]['open'], bars[start + hold]['open']))
            break
    midpoint = len(days) // 2
    halves = [[(entry, end) for index, entry, end in trades if (index < midpoint) == first]
              for first in (True, False)]
    by_half = {cost: [100 * sum(net(entry, end, cost) + (direction - 1) * net(entry, end, 0)
                               for entry, end in half) for half in halves]
               for cost in (0, 5, 10)}
    return {'trades': len(trades), 'half_counts': list(map(len, halves)),
            'net_pct': {cost: sum(values) for cost, values in by_half.items()},
            'net_pct_by_half': by_half,
            'positive_both_halves_at_both_costs': all(value > 0 for cost in (5, 10) for value in by_half[cost])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mirror', action='store_true', help='replay the post hoc short diagnostic')
    args = parser.parse_args()
    days, digest, _ = read_development_bars()
    prefix, direction = ('FBD', -1) if args.mirror else ('REC', 1)
    variants = {f'{prefix}-{drawdown}-{hold}': evaluate(days, drawdown, hold, direction)
                for drawdown in (40, 75) for hold in (30, 60, 120)}
    print(json.dumps({'sessions': len(days), 'data_sha256': digest, 'variants': variants}, indent=2))


if __name__ == '__main__':
    main()

