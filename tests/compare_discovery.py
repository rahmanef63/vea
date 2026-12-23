"""Compare two trusted local VEA checkouts on the same public discovery fixtures."""
from collections import Counter
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
MEDIA = json.loads((ROOT / 'tests/media_queries.json').read_bytes())
BASE = json.loads((ROOT / 'tests/search_queries.json').read_bytes())


def run(root, args, rust):
    exe = root / ('native/target/release/vea-rs' if rust else 'bin/vea')
    start = time.perf_counter_ns()
    p = subprocess.run([exe, *args], cwd=root, timeout=15, capture_output=True,
                       env={'PATH': '/absent' if rust else os.environ['PATH'],
                            'PYTHONDONTWRITEBYTECODE': '1', 'LC_ALL': 'C.UTF-8', 'COLUMNS': '80'})
    return (p.returncode, p.stdout, p.stderr), (time.perf_counter_ns() - start) / 1e6


def cases():
    for row in BASE.values():
        for lang in ('id', 'en'):
            yield 'existing', ['search', row[lang], '--explain'], row['skill']
    for q, target in MEDIA:
        yield 'search', ['search', q, '--explain'], target
        yield 'route', ['route', q], target
        yield 'plan', ['plan', q], target


def compare(roots):
    stats = [Counter(), Counter()]
    times = [[], []]
    for index, (kind, args, target) in enumerate(cases()):
        # Alternate launch order to reduce warm-up bias.
        for n in (index % 2, 1 - index % 2):
            result, elapsed = run(roots[n], args, False)
            code, out, err = result
            if kind != 'plan':
                native, rs_time = run(roots[n], args, True)
                if native != result:
                    raise AssertionError((n, args, 'CLI parity'))
                times[n].append((elapsed, rs_time))
            obj = json.loads(out) if code == 0 else None
            want = [target] if target else []
            if kind in ('existing', 'search'):
                if code or err or obj != sorted(obj, key=lambda r: (-r['score'], r['skill'])):
                    raise AssertionError(args)
                hits = [r['skill'] for r in obj]
                if kind == 'existing':
                    stats[n]['existing_top2'] += target in hits[:2]
                good = hits[:1] == want
            elif kind == 'route':
                good = code == 0 and obj['selected_ids'] == want and obj['memory'] == 'unused'
            elif target:
                good = (code == 0 and target in obj['dependencies'] and
                        ('vea-video-product' in obj['dependencies']) == (target == 'vea-video-product'))
            else:
                good = code == 2 and not out and b'No clear workflow' in err
            stats[n][kind] += bool(good)
            stats[n][kind + '_total'] += 1
    for label, counts, timings in zip(('before', 'after'), stats, times):
        print(label, json.dumps(dict(counts), sort_keys=True))
        for engine, samples in zip(('python', 'rust'), zip(*timings)):
            print(engine, len(samples), 'median ms', round(median(samples), 2))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('Usage: python3 tests/compare_discovery.py BASE CANDIDATE')
    compare([Path(path).resolve(strict=True) for path in sys.argv[1:]])
