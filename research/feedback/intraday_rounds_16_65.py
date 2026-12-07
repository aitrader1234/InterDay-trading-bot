"""Run the frozen 50-round historical SPY grid."""
import json
from itertools import product
from statistics import mean, median

from compression_expansion_exploratory import net_return, read_development_bars, score


GRID = {
    'bodies': (.2, .35, .5, .65, .8),
    'volume_direction': (.1, .2, .3, .4, .5),
    'return_asymmetry': (1, 2, 3, 4, 5),
    'close_location': (.05, .10, .15, .20, .25),
    'center_shift': (8, 12, 16, 20, 25),
    'excursion': (10, 20, 30, 40, 50),
    'extreme_agreement': (5, 10, 15, 20, 25),
    'range_drift': (1, 2, 3, 4, 5),
    'persistence': (3, 5, 7, 9, 11),
    'efficiency': (.15, .25, .35, .45, .55),
}


def sign(x):
    return (x > 0) - (x < 0)


def envelope(bars):
    return max(b['high'] for b in bars), min(b['low'] for b in bars)


def efficiency(changes):
    denominator = sum(map(abs, changes))
    return sum(changes) / denominator if denominator else 0.0


def setup_scores(bars):
    close = [b['close'] for b in bars]
    returns = [0.] + [(c / p - 1) * 10_000 for p, c in zip(close, close[1:])]
    bodies = [b['close'] - b['open'] for b in bars]
    ranges = [b['high'] - b['low'] for b in bars]
    locations = [2 * (b['close'] - b['low']) / span - 1 if span else 0.
                 for b, span in zip(bars, ranges)]
    signed_vol = [sign(r) * b['volume'] for r, b in zip(returns, bars)]
    outputs = {name: [] for name in GRID}
    for i in range(64, min(225, len(bars)), 5):
        end = i + 1
        recent = returns[end-30:end]
        ordered = sorted(recent)
        high, low = envelope(bars[end-15:end])
        previous_high, previous_low = envelope(bars[end-30:end-15])
        open_ = bars[end-30]['open']
        hi30, lo30 = max(high, previous_high), min(low, previous_low)
        latest_high, latest_low = envelope(bars[end-10:end])
        past_high, past_low = envelope(bars[end-20:end-10])
        dh, dl = (latest_high / past_high - 1) * 10_000, (latest_low / past_low - 1) * 10_000
        window = ranges[end-30:end]
        med = median(window)
        larger = [r for r, span in zip(recent, window) if span > med]
        smaller = [r for r, span in zip(recent, window) if span < med]
        values = (
            efficiency(bodies[end-15:end]),
            sum(signed_vol[end-30:end]) / sum(b['volume'] for b in bars[end-30:end]),
            ordered[26] + ordered[3],
            mean(locations[end-20:end]),
            ((high + low) / (previous_high + previous_low) - 1) * 10_000,
            (hi30 + lo30 - 2 * open_) / open_ * 10_000,
            sign(dh) * min(abs(dh), abs(dl)) if sign(dh) == sign(dl) else 0.,
            mean(larger) - mean(smaller) if larger and smaller else 0.,
            sum(map(sign, recent[-10:])) - sum(map(sign, recent[:20])) / 2,
            efficiency(recent),
        )
        for name, value in zip(GRID, values, strict=True):
            if value:
                outputs[name].append((i, sign(value), abs(value)))
    return outputs


if __name__ == '__main__':
    data, digest, _ = read_development_bars()
    days = [data[d] for d in sorted(data)]
    prepared = [(bars, setup_scores(bars)) for bars in days]
    variants = {}
    round_id = 16
    for family, thresholds in GRID.items():
        sessions = [(bars, setups[family]) for bars, setups in prepared]
        for threshold in thresholds:
            for follow, hold in product((True, False), (60, 120)):
                label = f'R{round_id}-{family}-{"follow" if follow else "fade"}-{hold}'
                result = score(sessions, threshold, follow, hold)
                wins = round(result['costs'][10]['random_pct_beaten'] * 10)
                result['grid_adjusted_timing_p_10bps'] = min(1., 200 * (1001 - wins) / 1001)
                result['threshold'] = threshold
                variants[label] = result
            round_id += 1
    print(json.dumps({'sessions': len(days), 'data_sha256': digest,
                      'buy_and_hold_net_pct_5bps': 100 * net_return(
                          days[-1][-1]['close'] / days[0][0]['open'], 1, 5),
                      'variants': variants}, indent=2, allow_nan=False))
