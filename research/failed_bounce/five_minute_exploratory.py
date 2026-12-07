"""Reproduce the frozen five-minute SPY research experiment locally."""
import argparse
import json
import math
import random
from pathlib import Path
from statistics import mean, stdev

from iex44_vclp_exploratory import read_development_bars


HOLD = 5
COSTS = (5, 10)


def net(entry, exit_price, bps):
    ratio = exit_price / entry
    return ratio - 1 - (1 + ratio) * bps / 10_000


def entries(bars, sign):
    changes = [right['close'] / left['close'] - 1 for left, right in zip(bars, bars[1:])]
    for signal in range(29, len(bars) - 7, 5):
        recent = changes[signal - 20:signal]
        energy = sum(x * x for x in recent)
        if energy and sign * sum(x * abs(x) for x in recent) >= 0.60 * energy:
            yield signal + 2


def evaluate(days, sign):
    setups = [(bars, list(entries(bars, sign))) for bars in days.values()]
    daily = {bps: [] for bps in (0, *COSTS)}
    for bars, starts in setups:
        for bps, values in daily.items():
            values.append(sum(net(bars[s]['open'], bars[s + HOLD]['open'], bps) for s in starts))
    totals = {bps: sum(daily[bps]) for bps in COSTS}
    wins = dict.fromkeys(COSTS, 0)
    rng = random.Random(59382)
    for _ in range(1000):
        random_totals = dict.fromkeys(COSTS, 0.0)
        for bars, starts in setups:
            count = len(starts)
            if not count:
                continue
            support = len(bars) - HOLD - (HOLD - 1) * (count - 1)
            for rank, compressed in enumerate(sorted(rng.sample(range(support), count))):
                start = compressed + rank * (HOLD - 1)
                for bps in COSTS:
                    random_totals[bps] += net(bars[start]['open'], bars[start + HOLD]['open'], bps)
        for bps in COSTS:
            wins[bps] += totals[bps] > random_totals[bps]
    positive = sorted((pnl for pnl in daily[0] if pnl > 0), reverse=True)
    return {
        'trades': sum(len(starts) for _, starts in setups),
        'top5_gross_positive_share': sum(positive[:5]) / sum(positive) if positive else None,
        'net_pct': {bps: 100 * totals[bps] for bps in COSTS},
        'annualized_daily_sharpe': {bps: mean(daily[bps]) / stdev(daily[bps]) * math.sqrt(252)
                                     if stdev(daily[bps]) else None for bps in COSTS},
        'random_win_pct': {bps: wins[bps] / 10 for bps in COSTS},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='optional new JSON report path')
    args = parser.parse_args()
    days, digest, rows = read_development_bars()
    days = dict(sorted(days.items()))
    sessions = list(days.values())
    report = {'scope': 'exploratory development only', 'sessions': len(days),
              'first_date': min(days), 'last_date': max(days), 'source_rows': rows,
              'member_sha256': digest,
              'buy_and_hold_5bps_pct': 100 * net(sessions[0][0]['open'], sessions[-1][-1]['close'], 5),
              'variants': {'FMS-01': evaluate(days, 1), 'FMS-02': evaluate(days, -1)}}
    output = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        with args.output.open('x', encoding='utf-8') as file:
            file.write(output + '\n')
    print(output)


if __name__ == '__main__':
    main()

