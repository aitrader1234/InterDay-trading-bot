"""Run 75 preregistered exploratory SPY rounds on the pinned sample."""
import json
from itertools import product
from statistics import mean, median

from compression_expansion_exploratory import net_return, read_development_bars, score

THRESHOLDS = (2, 5, 10, 15, 25)
FEATURES = (
    'fast_residual', 'slow_residual', 'half_hour_cooling', 'mean_median_spread',
    'median_mean_spread', 'body_center', 'exponential_center', 'body_acceleration',
    'jump_acceleration', 'volume_median_spread', 'midpoint_shift', 'median_drift',
    'wick_imbalance', 'volume_extremes', 'gap_residual',
)


def bps(new, old):
    return (new / old - 1) * 10_000


def setups(bars):
    close = [bar['close'] for bar in bars]
    bodies = [bps(bar['close'], bar['open']) for bar in bars]
    mid = [(bar['high'] + bar['low']) / 2 for bar in bars]
    body_center = [(bar['open'] + bar['close']) / 2 for bar in bars]
    location = [bps(c, m) for c, m in zip(close, mid)]
    jumps = [0.] + [bps(bar['open'], p) for bar, p in zip(bars[1:], close)]
    returns = [0.] + [bps(c, p) for p, c in zip(close, close[1:])]
    wicks = [(bar['high'] - max(bar['close'], bar['open']) -
              (min(bar['close'], bar['open']) - bar['low'])) * 10_000 / bar['open'] for bar in bars]
    found = {name: [] for name in FEATURES}
    for i in range(64, min(225, len(bars)), 5):
        e = i + 1
        r5, r15, r20, r30, r45 = (bps(close[i], close[i-k]) for k in (5, 15, 20, 30, 45))
        vmed = median(bar['volume'] for bar in bars[e-30:e])
        higher = [bar['close'] for bar in bars[e-30:e] if bar['volume'] > vmed]
        lower = [bar['close'] for bar in bars[e-30:e] if bar['volume'] < vmed]
        ranked = sorted(bars[e-20:e], key=lambda bar: bar['volume'])
        weighted = close[e-30]
        for c in close[e-29:e]:
            weighted += .15 * (c - weighted)
        values = (
            r5 - r15 / 3,
            r15 - r45 / 3,
            r30 - 2 * r15,
            bps(mean(close[e-5:e]), median(close[e-25:e-5])),
            bps(median(close[e-5:e]), mean(close[e-35:e-5])),
            bps(close[i], mean(body_center[e-20:e])),
            bps(close[i], weighted),
            5 * (mean(bodies[e-5:e]) - mean(bodies[e-15:e-5])),
            5 * (mean(jumps[e-5:e]) - mean(jumps[e-15:e-5])),
            bps(median(higher), median(lower)) if higher and lower else 0.,
            mean(location[e-5:e]) - mean(location[e-15:e-5]),
            5 * (median(returns[e-15:e]) - median(returns[e-30:e-15])),
            5 * mean(wicks[e-10:e]),
            bps(mean(b['close'] for b in ranked[-5:]), mean(b['close'] for b in ranked[:5])),
            r20 - sum(bodies[e-20:e]),
        )
        for name, value in zip(FEATURES, values, strict=True):
            if value:
                found[name].append((i, 1 if value > 0 else -1, abs(value)))
    return found


if __name__ == '__main__':
    days, digest, _ = read_development_bars()
    ordered = [days[day] for day in sorted(days)]
    prepared = [(bars, setups(bars)) for bars in ordered]
    variants = {}
    for round_id, (name, threshold) in enumerate(product(FEATURES, THRESHOLDS), 66):
        sessions = [(bars, features[name]) for bars, features in prepared]
        for follow, hold in product((True, False), (90, 180)):
            result = score(sessions, threshold, follow, hold)
            wins = round(10 * result['costs'][10]['random_pct_beaten'])
            result['grid_adjusted_timing_p_10bps'] = min(1., 300 * (1001 - wins) / 1001)
            result['threshold'] = threshold
            variants[f'R{round_id}-{name}-{"follow" if follow else "fade"}-{hold}'] = result
    print(json.dumps({
        'data_sha256': digest, 'sessions': len(ordered),
        'buy_and_hold_net_pct_5bps': 100 * net_return(ordered[-1][-1]['close'] / ordered[0][0]['open'], 1, 5),
        'variants': variants,
    }, indent=2, allow_nan=False))
