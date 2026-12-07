"""Run the fixed failed-bounce return-target historical experiment."""
import json
import random
from itertools import product

from failed_bounce_stress import read_development_bars, short_net


def simulate(days, drawdown, hold, confirm):
    trades = []
    for day_index, bars in enumerate(days):
        for signal in range(59, min(240, len(bars) - hold - 2), 5):
            close = bars[signal]['close']
            trough = min(bar['close'] for bar in bars[signal - 29:signal + 1])
            if close / bars[0]['open'] > 1 - drawdown / 10_000 or close / trough < 1.0015:
                continue
            if confirm and not (close < bars[signal - 1]['close'] and
                                close < max(bar['close'] for bar in bars[signal - 4:signal])):
                continue
            trades.append((day_index, bars, signal + 2))
            break

    rng = random.Random(615507)
    timings = [[rng.randrange(len(bars) - hold) for _, bars, _ in trades] for _ in range(1000)]
    result = {'trades': len(trades), 'net_pct': {}, 'random_pct_beaten': {}}
    for cost in (5, 10):
        outcomes = [short_net(bars, start, start + hold, cost) for _, bars, start in trades]
        observed = sum(outcomes)
        wins = sum(observed > sum(short_net(bars, start, start + hold, cost)
                                  for (_, bars, _), start in zip(trades, starts))
                   for starts in timings)
        result['net_pct'][cost] = 100 * observed
        result['random_pct_beaten'][cost] = wins / 10
        if cost == 10:
            result['halves_10bps_pct'] = [
                100 * sum(value for (index, _, _), value in zip(trades, outcomes)
                          if (index < len(days) // 2) == first) for first in (True, False)
            ]
            result['without_best_day_10bps_pct'] = 100 * (observed - max(outcomes, default=0))
    return result


if __name__ == '__main__':
    data, digest, _ = read_development_bars()
    days = [data[day] for day in sorted(data)]
    variants = {}
    for drawdown, hold, confirm in product((50, 65, 75), (120, 180), (False, True)):
        name = f'FBT-{drawdown}-{hold}-{"confirm" if confirm else "plain"}'
        variants[name] = simulate(days, drawdown, hold, confirm)
    print(json.dumps({'sessions': len(days), 'data_sha256': digest, 'variants': variants}, indent=2))

