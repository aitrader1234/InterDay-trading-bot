"""Run 6000 sequential historical propose/test/evaluate cycles."""
import argparse
import json
import random
from itertools import product
from pathlib import Path

from compression_expansion_exploratory import read_development_bars, score
from intraday_rounds_66_140 import FEATURES, THRESHOLDS, setups

WINDOWS = {
    '1035-1115': (64, 104),
    '1120-1200': (109, 149),
    '1205-1245': (154, 194),
    '1250-1315': (199, 224),
    '1035-1315': (64, 224),
}
DIMENSIONS = (FEATURES, THRESHOLDS, (True, False), (25, 40, 50, 65, 70, 85, 95, 110, 115, 125, 130, 140), tuple(WINDOWS))


def mutations(candidate):
    for index, choices in enumerate(DIMENSIONS):
        for value in choices:
            if value != candidate[index]:
                yield candidate[:index] + (value,) + candidate[index + 1:]


def feedback(result):
    trades = result['trades']
    if not trades:
        return -100.
    costs = result['costs'][10]
    return (costs['net_pct'] + min(0., *costs['net_pct_by_half'])
            + min(0., result['net_pct_10bps_without_best_day']) - .10 * max(0, 15 - trades))


def record(file, event):
    file.write(json.dumps(event, allow_nan=False) + '\n')
    file.flush()


def run(journal, progress):
    days, digest, _ = read_development_bars()
    prepared = [(bars, setups(bars)) for _, bars in sorted(days.items())]
    sessions = {
        (name, window): [(bars, [event for event in features[name] if low <= event[0] <= high])
                         for bars, features in prepared]
        for name in FEATURES for window, (low, high) in WINDOWS.items()
    }
    universe = tuple(product(*DIMENSIONS))
    seen = set()
    ranked = []
    rng = random.Random(724161)
    results = {}
    for iteration in range(1, 6001):
        round_id = 1315 + iteration
        parents = []
        if iteration != 1 and iteration % 5:
            for _, parent_id, parent in sorted(ranked, key=lambda row: (-row[0], row[1])):
                options = [candidate for candidate in mutations(parent) if candidate not in seen]
                if options:
                    parents.append((parent_id, options))
                    if len(parents) == 8:
                        break
        if parents:
            parent_id, options = rng.choice(parents)
        else:
            parent_id = None
            options = [candidate for candidate in universe if candidate not in seen]
        candidate = rng.choice(options)
        seen.add(candidate)
        name, threshold, follow, hold, window = candidate
        proposal = {'round': round_id, 'parent_round': parent_id, 'signal': name,
                    'threshold_bps': threshold, 'side': 'follow' if follow else 'fade',
                    'hold_minutes': hold, 'window': window}
        record(journal, {'event': 'proposed', **proposal})
        result = score(sessions[name, window], threshold, follow, hold)
        result['feedback_score'] = feedback(result)
        record(journal, {'event': 'evaluated', 'round': round_id,
                         'net_pct_10bps': result['costs'][10]['net_pct'],
                         'feedback_score': result['feedback_score']})
        ranked.append((result['feedback_score'], round_id, candidate))
        results[f'R{round_id}'] = {**proposal, **result}
        if iteration % 500 == 0:
            print(f'Completed {iteration}/6000 feedback cycles', file=progress, flush=True)
    return {'sessions': len(days), 'data_sha256': digest, 'variants': results}


def main():
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    with args.journal.open('x', encoding='utf-8') as journal:
        result = run(journal, sys.stderr)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write('\n')


if __name__ == '__main__':
    main()
