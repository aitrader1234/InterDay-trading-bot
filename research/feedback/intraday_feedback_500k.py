"""Run and record 500,000 sequential configurations on pinned development bars."""
import heapq
import json
import random
from itertools import product
from pathlib import Path

from compression_expansion_exploratory import read_development_bars, score
from intraday_feedback_1316_7315 import WINDOWS
from intraday_rounds_66_140 import FEATURES, setups

COUNT = 500_000
FIRST = 7316
EXCLUDED = {20, 25, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100,
            105, 110, 115, 120, 125, 130, 135, 140, 150, 165, 180}
DOMAINS = (FEATURES, tuple(range(1, 41)), (True, False),
           tuple(h for h in range(16, 241) if h not in EXCLUDED), tuple(WINDOWS))


def prepare(days):
    candidates = {}
    for index, bars in enumerate(days):
        features = setups(bars)
        opens = [bar['open'] for bar in bars]
        for name, events in features.items():
            for window, (low, high) in WINDOWS.items():
                unfilled = 1
                for signal, side, magnitude in events:
                    if not low <= signal <= high:
                        continue
                    start = signal + 2
                    for threshold in range(unfilled, min(40, int(magnitude)) + 1):
                        candidates.setdefault((name, threshold, window), []).append(
                            (index < len(days) // 2, opens, start, side))
                    unfilled = max(unfilled, min(40, int(magnitude)) + 1)
                    if unfilled > 40:
                        break
    return candidates


def evaluate(candidates, candidate):
    name, threshold, follow, hold, window = candidate
    gross = costs = early = late = 0.0
    best = -float('inf')
    count = 0
    for first, opens, start, sign in candidates.get((name, threshold, window), ()):
        end = start + hold
        if end >= len(opens):
            continue
        ratio = opens[end] / opens[start]
        gain = (ratio - 1) * (sign if follow else -sign) * 100
        fee = (1 + ratio) * .1
        net = gain - fee
        gross += gain
        costs += fee
        if first:
            early += net
        else:
            late += net
        best = max(best, net)
        count += 1
    total = early + late
    without = total - best if count else None
    feedback = (total + min(0., early, late) + min(0., without) - .1 * max(0, 15 - count)
                if count else -100.)
    return count, gross - costs / 2, total, early, late, without, feedback


def keep(heap, limit, value):
    if len(heap) < limit:
        heapq.heappush(heap, value)
    elif value > heap[0]:
        heapq.heapreplace(heap, value)


def run(journal):
    data, digest, _ = read_development_bars()
    days = [data[day] for day in sorted(data)]
    prepared = prepare(days)
    assert len(days) == 44
    assert len(set(product(*DOMAINS))) >= COUNT
    rng = random.Random(724162)
    seen = set()
    parents = []
    leaders = []
    positive5 = positive10 = 0
    hits = []
    for iteration in range(1, COUNT + 1):
        number = FIRST + iteration - 1
        candidate = parent = None
        if parents and iteration % 5:
            _, parent, base = rng.choice(parents)
            for _ in range(16):
                index = rng.randrange(len(DOMAINS))
                replacement = rng.choice(DOMAINS[index])
                mutation = base[:index] + (replacement,) + base[index + 1:]
                if mutation not in seen:
                    candidate = mutation
                    break
        if candidate is None:
            parent = None
            while candidate is None or candidate in seen:
                candidate = tuple(rng.choice(domain) for domain in DOMAINS)
        seen.add(candidate)
        journal.write(json.dumps(['P', number, -parent if parent is not None else None, *candidate],
                                 separators=(',', ':')) + '\n')
        outcome = evaluate(prepared, candidate)
        journal.write(json.dumps(['E', number, *outcome], separators=(',', ':'), allow_nan=False) + '\n')
        count, net5, net10, early, late, without, feedback = outcome
        positive5 += net5 > 0
        positive10 += net10 > 0
        if net10 >= 7.5:
            hits.append(number)
        keep(parents, 8, (feedback, -number, candidate))
        keep(leaders, 20, (net10, -number, candidate))
        if iteration % 50_000 == 0:
            journal.flush()
            print(f'{iteration:,}/{COUNT:,}', flush=True)

    audits = []
    for net10, id_, candidate in sorted(leaders, reverse=True):
        name, threshold, follow, hold, window = candidate
        low, high = WINDOWS[window]
        sessions = [(bars, [event for event in setups(bars)[name] if low <= event[0] <= high])
                    for bars in days]
        result = score(sessions, threshold, follow, hold)
        assert abs(result['costs'][10]['net_pct'] - net10) < 1e-9
        audits.append({'round': -id_, 'configuration': candidate, **result})
    return {'sessions': len(days), 'data_sha256': digest, 'cycles': len(seen),
            'positive_5bps': positive5, 'positive_10bps': positive10, 'target_hits': hits, 'leaders': audits}


if __name__ == '__main__':
    prefix = 'INTRADAY_FEEDBACK_500K'
    with Path(prefix + '_JOURNAL.jsonl').open('x', encoding='utf-8') as journal:
        result = run(journal)
    with Path(prefix + '_RESULTS.json').open('x', encoding='utf-8') as report:
        json.dump(result, report, indent=2, allow_nan=False)
