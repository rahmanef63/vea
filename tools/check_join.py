"""Offline, read-only preflight for the data-quality guide's many-to-one join."""
from collections import Counter
import json
import sys

MAX_BYTES = 1_048_576


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def key(value):
    if value is None:
        return None
    if not isinstance(value, str) or not value or value.strip() != value or not value.isprintable():
        raise ValueError
    return value


def check(data):
    if not isinstance(data, dict) or set(data) != {'payments', 'lookup'}:
        raise ValueError
    if any(not isinstance(items, list) or not items for items in data.values()):
        raise ValueError
    lookup = [key(k) for k in data['lookup']]
    counts = Counter(k for k in lookup if k is not None)
    invalid = [i for i, k in enumerate(lookup, 1) if k is None or counts[k] != 1]
    missing, repeated = [], []
    rows = initial = joined = 0
    for i, record in enumerate(data['payments'], 1):
        if not isinstance(record, dict) or set(record) != {'key', 'minor'}:
            raise ValueError
        amount = record['minor']
        if type(amount) is not int or abs(amount) >= 2**63:
            raise ValueError
        n = counts[key(record['key'])]
        if not n:
            missing.append(i)
        elif n > 1:
            repeated.append(i)
        rows += n
        initial += amount
        joined += n * amount
    # Decimal strings keep aggregate minor units exact even for JS consumers.
    return dict(passed=not (invalid or missing or repeated), invalid_lookup_rows=invalid,
                unmatched_payments=missing, multiplied_payments=repeated,
                before_rows=len(data['payments']), inner_rows=rows,
                before_minor=str(initial), inner_minor=str(joined))


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(sys.argv) != 1 or len(raw) > MAX_BYTES:
            raise ValueError
        report = check(json.loads(raw.decode('utf-8'), object_pairs_hook=unique))
    except (ValueError, RecursionError, OSError):
        print('Invalid input. See docs/check-join.md for the data contract.', file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
