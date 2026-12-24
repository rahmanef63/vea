"""Look up one optional Design UI pair offline. Never follow guide URLs."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'skills/vea-design-ui/references/open-ui.md'
OWNER = 'https://github.com/21ar/open-ui'
CASES = {
    'selection': 'vea-design-ui',
    'input': 'vea-code-frontend',
    'overlay': 'vea-quality-responsive',
    'status': 'ui-audit',
    'motion': 'vea-code-animation',
}


def source():
    sources = json.loads((ROOT / 'registry/sources.json').read_text(encoding='utf8'))
    return next(row for row in sources['sources'] if row['id'] == '21ar-open-ui')


def pairs(page, row, index=None):
    """Index one row by keyword and both canonical codes, rejecting stale links."""
    pin = row['revision']
    if (row['canonical_url'] != OWNER or not re.fullmatch('[0-9a-f]{40}', pin)
            or row['review_revision'] != pin or row['rights_status'] != 'permitted_reference_only'):
        raise ValueError('Review Open UI ownership, rights and revision')
    files = row['audited_files']
    entries = None
    if index is not None:
        if hashlib.sha256(index).hexdigest() != files['guides/index.json']:
            raise ValueError('Index digest mismatch')
        entries = json.loads(index)['entries']
    result = {}
    paths = set()
    for line in page.splitlines():
        if not line.startswith('| ') or line.startswith(('| Keyword ', '| --- ')):
            continue
        key, workflow, examples, check = (part.strip() for part in line.strip('|').split('|'))
        if key not in CASES or key in result or workflow != f"`{CASES[key]}`" or not check:
            raise ValueError('Invalid interaction pair')
        result[key] = line
        first, second = re.split(r'(?<=\)) and (?=\[)', examples)
        for item in (first, second):
            m = re.fullmatch(r'\[([\w -]+) ([0-9]{10})\]\(([^)]+)\)', item)
            if not m:
                raise ValueError('Expected a named guide with a ten-digit code')
            _, code, url = m.groups()
            path = f'guides/references/{code}/DESIGN.md'
            if (code in result or url != f'{OWNER}/blob/{pin}/{path}' or path not in files
                    or (entries is not None and entries.get(code) != path)):
                raise ValueError(f'Unexpected guide for {code}')
            paths.add(path)
            result[code] = line
    if set(CASES) - result.keys() or paths != {p for p in files if p.startswith('guides/references/')}:
        raise ValueError('Incomplete coverage of reviewed pairs')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', nargs='?', help='keyword or ten-digit guide code')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--index', type=Path, help='optional local pinned guides/index.json')
    args = parser.parse_args()
    if args.check == (args.key is not None):
        parser.error('supply a key or --check')
    try:
        rows = pairs(PAGE.read_text(encoding='utf8'), source(),
                     args.index.read_bytes() if args.index else None)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    if args.check:
        print(f'{len(CASES)} pairs, {len(rows) - len(CASES)} reviewed links')
    elif args.key in rows:
        print(rows[args.key])
    else:
        parser.error('unknown keyword or guide code')


if __name__ == '__main__':
    main()
