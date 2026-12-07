"""Historical tests on the pinned SPY development sample."""
import json
from itertools import product
from math import ceil, floor
from statistics import median

from compression_expansion_exploratory import net_return, read_development_bars, score


def direction(value):
    return (value > 0) - (value < 0)


def signals(bars):
    close = [b['close'] for b in bars]
    volume = [b['volume'] for b in bars]
    mid = [(b['high'] + b['low']) / 2 for b in bars]
    ret = [0.0] + [10_000 * (b / a - 1) for a, b in zip(close, close[1:])]
    setups = {round_id: [] for round_id in range(11, 16)}

    def move(start, end):
        return (close[end] / close[start] - 1) * 10_000

    def pattern(end):
        return [move(end - k - 5, end - k) for k in (15, 10, 5, 0)]

    for i in range(64, min(225, len(bars)), 5):
        a, b = close[i - 5], close[i]
        side = direction(b - a)
        first, last = (floor(a) + 1, floor(b)) if side > 0 else (ceil(b), ceil(a) - 1)
        if side and first == last and abs(b / first - 1) * 10_000 <= 3 and abs(move(i - 5, i)) >= 5:
            setups[11].append((i, side, 1))

        recent = ret[i - 19:i + 1]
        total = sum(recent)
        if abs(total) >= 10 and sum(direction(r) == -direction(total) for r in recent) >= 14:
            setups[12].append((i, direction(total), 1))

        up = [j for j in range(i - 29, i + 1) if ret[j] > 0]
        down = [j for j in range(i - 29, i + 1) if ret[j] < 0]
        if len(up) >= 4 and len(down) >= 4:
            up_center = sum(j * volume[j] for j in up) / sum(volume[j] for j in up)
            down_center = sum(j * volume[j] for j in down) / sum(volume[j] for j in down)
            if abs(up_center - down_center) >= 7:
                setups[13].append((i, direction(up_center - down_center), 1))

        move15 = move(i - 15, i)
        opposite = (median(mid[i - 14:i + 1]) - median(mid[i - 29:i - 14])) / close[i - 15] * 10_000
        if abs(move15) >= 12 and -direction(move15) * opposite >= 8:
            setups[14].append((i, direction(move15), 1))

        current = pattern(i)
        distance, past = min((sum((x - y) ** 2 for x, y in zip(current, pattern(j))), j)
                             for j in (i - 25, i - 30, i - 35, i - 40))
        subsequent = move(past, past + 5)
        if distance <= 4 * 5 ** 2 and abs(subsequent) >= 8:
            setups[15].append((i, direction(subsequent), 1))
    return setups


if __name__ == '__main__':
    days, digest, _ = read_development_bars()
    ordered = [days[d] for d in sorted(days)]
    prepared = [(bars, signals(bars)) for bars in ordered]
    variants = {}
    for round_id in range(11, 16):
        sessions = [(bars, setups[round_id]) for bars, setups in prepared]
        for follow, hold in product((True, False), (60, 120)):
            key = f'R{round_id}-{"follow" if follow else "fade"}-{hold}'
            variants[key] = score(sessions, 1, follow, hold)
    print(json.dumps({'sessions': len(ordered), 'data_sha256': digest,
                      'buy_and_hold_net_pct_5bps': 100 * net_return(
                          ordered[-1][-1]['close'] / ordered[0][0]['open'], 1, 5),
                      'variants': variants}, indent=2, allow_nan=False))
