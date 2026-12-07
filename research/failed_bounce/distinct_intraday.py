"""Compare three families of simulated signals on pinned research sessions."""
import json
import random
from itertools import product
from statistics import median

from five_minute_exploratory import read_development_bars


FAMILIES = {'range': (0, 15), 'vwap': (40, 70), 'volume': (2, 3)}


def features(bars):
    upper = max(b['high'] for b in bars[:30])
    lower = min(b['low'] for b in bars[:30])
    turnover = volume = 0.0
    signals = []
    for i, bar in enumerate(bars):
        close = bar['close']
        volume += bar['volume']
        turnover += bar['volume'] * (bar['high'] + bar['low'] + close) / 3
        if i < 29 or i > 239 or (i + 1) % 5:
            continue
        signals.append((i, (close / upper - 1) * 10000, (1 - close / lower) * 10000,
                        (close / (turnover / volume) - 1) * 10000, close - bars[i-1]['close'],
                        bar['volume'] / median(b['volume'] for b in bars[i-20:i]),
                        (close / bar['open'] - 1) * 10000))
    return signals


def qualifies(signal, family, threshold, direction):
    _, above, below, vwap, change, volume, body = signal
    if family == 'range':
        return (above if direction == 1 else below) > threshold
    if family == 'vwap':
        return -direction * vwap >= threshold and direction * change > 0
    return volume >= threshold and direction * body >= 10


def score(sessions, family, threshold, hold, direction):
    trade_days = []
    for day_no, (opens, signals) in enumerate(sessions):
        for signal in signals:
            start = signal[0] + 2
            if start + hold < len(opens) and qualifies(signal, family, threshold, direction):
                ratios = [exit_ / entry for entry, exit_ in zip(opens, opens[hold:])]
                trade_days.append((day_no, start, ratios))
                break
    rng = random.Random(77155)
    trials = [[rng.choice(ratios) for _, _, ratios in trade_days] for _ in range(1000)]

    def pnl(ratio, cost):
        return direction * (ratio - 1) - (1 + ratio) * cost / 10000

    result = {'trades': len(trade_days), 'net_pct': {}, 'random_pct_beaten': {}}
    for cost in (5, 10):
        observed = [pnl(ratios[start], cost) for _, start, ratios in trade_days]
        total = sum(observed)
        result['net_pct'][cost] = 100 * total
        result['random_pct_beaten'][cost] = sum(total > sum(pnl(r, cost) for r in draw) for draw in trials) / 10
        if cost == 10:
            result['halves_10bps_pct'] = [
                100 * sum(p for (i, _, _), p in zip(trade_days, observed) if (i < len(sessions) // 2) == first)
                for first in (True, False)]
            result['without_best_day_10bps_pct'] = 100 * (total - max(observed, default=0))
    return result


if __name__ == '__main__':
    days, digest, _ = read_development_bars()
    sessions = [([b['open'] for b in days[day]], features(days[day])) for day in sorted(days)]
    variants = {}
    for family, thresholds in FAMILIES.items():
        for threshold, hold, side in product(thresholds, (60, 120), (1, -1)):
            label = f'{family}-{threshold}-{hold}-{"long" if side == 1 else "short"}'
            variants[label] = score(sessions, family, threshold, hold, side)
    print(json.dumps({'sessions': len(sessions), 'data_sha256': digest, 'variants': variants}, indent=2))

