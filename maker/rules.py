"""One rules.json per skill drives the instructions, the input schema and the validator."""
import copy
import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import unicodedata

HOME = Path(__file__).resolve().parent/'skills'
PLACEHOLDER = re.compile(
    r'lorem ipsum|\bTODO\b|\bTBD\b|\bTBC\b|\{\{|\bx{3,}\b|example\.(?:com|org|net)\b|your ?company'
    r'|\[[^\]]*\b(?:nama|name|isi|anda|your|insert|tanggal|date|link|url)\b[^\]]*\]', re.I)
URL = re.compile(r"https?://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::\d{1,5})?(?:[/?#][^\s<>\"'\\]*)?")
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+')
STEP = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)|\[(\d{1,3})\]')


class Rejected(ValueError):
    """Every problem in one reply, so that one correction can fix them all."""
    def __init__(self, problems):
        super().__init__('; '.join(f"{p['path']}: {p['problem']}" for p in problems))
        self.problems = problems


def names():
    return sorted(p.parent.name for p in HOME.glob('*/rules.json'))


def load(name):
    if name not in names():
        raise ValueError('Unknown skill. Choose one of: '+', '.join(names()))
    rules = json.loads((HOME/name/'rules.json').read_text(encoding='utf8'))
    rules['palette'] = json.loads((HOME/'palette.json').read_text(encoding='utf8'))
    return rules


def example(name):
    return json.loads((HOME/name/'example.json').read_text(encoding='utf8'))


def _text(value, rule, path, problems):
    value = unicodedata.normalize('NFC', value).replace('\r\n', '\n').replace('\r', '\n')
    lines = [' '.join(line.split()) for line in value.split('\n')]
    value = '\n'.join(lines).strip() if rule.get('multiline') else ' '.join(' '.join(lines).split())
    def bad(problem, fix):
        problems.append(dict(path=path, problem=problem, fix=fix))
    if any(unicodedata.category(ch) in ('Cc', 'Cs', 'Co', 'Cn') and ch != '\n' or
           ch in '\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069' for ch in value):
        bad('contains control or direction-override characters', 'Send plain text.')
    if not value:
        if rule.get('required'):
            bad('is empty', 'Give a value or ask the user for it.')
        return None
    if len(value) > rule['max']:
        bad(f"has {len(value)} characters, limit {rule['max']}", f"Cut at least {len(value)-rule['max']} characters.")
    if len(value) < rule.get('min', 1):
        bad(f"has {len(value)} characters, minimum {rule['min']}", 'Use supplied facts to complete it.')
    found = PLACEHOLDER.search(value)
    if found:
        bad(f'contains the placeholder "{found.group()}"', 'Use a real value, omit the field or ask the user.')
    kind = rule.get('format')
    if kind == 'date':
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ValueError
            datetime.date.fromisoformat(value)
        except ValueError:
            bad('is not a calendar date', 'Use YYYY-MM-DD.')
    elif kind == 'url' and not URL.fullmatch(value):
        bad('is not an http or https link', 'Use a full link such as https://kopi.example/menu.')
    elif kind == 'email' and not EMAIL.fullmatch(value):
        bad('is not an email address', 'Use name@domain.')
    elif kind == 'phone' and not (re.fullmatch(r'\+?[\d ().-]+', value) and 8 <= sum(c.isdigit() for c in value) <= 15):
        bad('is not a phone number', 'Use 8 to 15 digits with an optional leading +.')
    return value


def _number(value, rule, path, problems):
    if type(value) not in (int, float) or value != value or value in (float('inf'), float('-inf')):
        problems.append(dict(path=path, problem='is not a number', fix='Send a JSON number without separators or currency.'))
        return None
    number = Decimal(str(value))
    if rule['type'] == 'integer' and number != number.to_integral_value():
        problems.append(dict(path=path, problem='is not a whole number', fix='Send an integer.'))
    if not Decimal(str(rule['min'])) <= number <= Decimal(str(rule['max'])):
        problems.append(dict(path=path, problem=f"is outside {rule['min']}–{rule['max']}", fix='Check the value with the user.'))
    if -number.as_tuple().exponent > rule.get('decimals', 0) and rule['type'] == 'number':
        problems.append(dict(path=path, problem=f"has more than {rule.get('decimals', 0)} decimals", fix='Round it explicitly.'))
    return value


def _walk(rule, value, path, problems, assumed):
    kind = rule['type']
    expected = dict(string=str, enum=str, boolean=bool, array=list, object=dict, variants=dict).get(kind)
    if expected and type(value) is not expected:
        problems.append(dict(path=path, problem=f'should be {"text" if expected is str else kind}', fix='Follow the field table.'))
        return None
    if kind == 'string':
        return _text(value, rule, path, problems)
    if kind in ('number', 'integer'):
        return _number(value, rule, path, problems)
    if kind == 'enum':
        if value not in rule['values']:
            problems.append(dict(path=path, problem='is not an available choice', fix='Use one of: '+', '.join(rule['values'])+'.'))
        return value
    if kind == 'boolean':
        return value
    if kind == 'array':
        if not rule['min'] <= len(value) <= rule['max']:
            problems.append(dict(path=path, problem=f"has {len(value)} entries, allowed {rule['min']}–{rule['max']}",
                                 fix='Merge, split or remove entries.'))
        return [_walk(rule['items'], v, f'{path}[{i}]', problems, assumed) for i, v in enumerate(value[:rule['max']])]
    fields = rule.get('fields', {})
    if kind == 'variants':
        choice = value.get(rule['key'])
        if not isinstance(choice, str) or choice not in rule['variants']:
            problems.append(dict(path=f"{path}.{rule['key']}", problem='is not an available choice',
                                 fix='Use one of: '+', '.join(rule['variants'])+'.'))
            return None
        fields = {rule['key']: dict(type='enum', values=[choice], required=True), **fields, **rule['variants'][choice]['fields']}
    result = {}
    prefix = path+'.' if path else ''
    for key in value:
        if key not in fields:
            problems.append(dict(path=prefix+str(key)[:60], problem='is not a known field', fix='Allowed here: '+', '.join(fields)+'.'))
    for key, sub in fields.items():
        if value.get(key) is None:
            if 'default' in sub:
                result[key] = copy.deepcopy(sub['default'])
                if sub.get('announce'):
                    assumed.append(dict(path=prefix+key, value=sub['default']))
            elif sub.get('required'):
                problems.append(dict(path=prefix+key, problem='is missing', fix=sub['about']))
            continue
        item = _walk(sub, value[key], prefix+key, problems, assumed)
        if item is not None:
            result[key] = item
    return result


def normalize(rules, spec):
    """Return a clean copy and the defaults worth telling the user about."""
    problems, assumed = [], []
    clean = _walk(dict(type='object', fields=rules['fields']), spec, '', problems, assumed)
    if problems:
        raise Rejected(problems[:40])
    return clean, assumed


def strings(value, path=''):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, path+'.'+key if path else key)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from strings(item, f'{path}[{i}]')


def parse_path(path):
    if not isinstance(path, str) or len(path) > 200:
        raise ValueError('Invalid path')
    steps = []
    for part in path.split('.'):
        end = 0
        for m in STEP.finditer(part):
            if m.start() != end or (m.group(1) and m.start()):
                break
            steps.append(m.group(1) or int(m.group(2)))
            end = m.end()
        if not part or end != len(part):
            raise ValueError('Invalid path: use names and indexes such as items[0].quantity')
    return steps


def patch(spec, changes):
    """Set or remove values by path, in the order given. The input is not modified."""
    spec = copy.deepcopy(spec)
    for path, value in changes.items():
        steps = parse_path(path)
        node = spec
        for step, following in zip(steps, steps[1:]):
            if isinstance(node, dict) and isinstance(step, str):
                node = node.setdefault(step, [] if isinstance(following, int) else {})
            elif isinstance(node, list) and isinstance(step, int) and step < len(node):
                node = node[step]
            else:
                raise ValueError('No such entry: '+path)
        last = steps[-1]
        if isinstance(node, dict) and isinstance(last, str):
            if value is None:
                node.pop(last, None)
            else:
                node[last] = value
        elif isinstance(node, list) and isinstance(last, int) and last < len(node):
            if value is None:
                node.pop(last)
            else:
                node[last] = value
        elif isinstance(node, list) and last == len(node) and value is not None:
            node.append(value)
        else:
            raise ValueError('No such entry: '+path)
    return spec


def schema(rules):
    """JSON Schema 2020-12 for hosts that validate before calling."""
    def build(rule):
        kind = rule['type']
        out = {}
        if 'about' in rule:
            out['description'] = rule['about']
        if 'default' in rule:
            out['default'] = rule['default']
        if kind == 'enum':
            return dict(out, type='string', enum=rule['values'])
        if kind == 'string':
            out.update(type='string', maxLength=rule['max'])
            if 'min' in rule:
                out['minLength'] = rule['min']
            if rule.get('format') in ('date', 'email'):
                out['format'] = rule['format']
            elif rule.get('format') == 'url':
                out['format'] = 'uri'
            return out
        if kind in ('number', 'integer'):
            return dict(out, type=kind, minimum=rule['min'], maximum=rule['max'])
        if kind == 'boolean':
            return dict(out, type=kind)
        if kind == 'array':
            return dict(out, type='array', minItems=rule['min'], maxItems=rule['max'], items=build(rule['items']))
        def obj(fields):
            return dict(type='object', additionalProperties=False, properties={k: build(v) for k, v in fields.items()},
                        required=[k for k, v in fields.items() if v.get('required')])
        if kind == 'variants':
            return dict(out, oneOf=[obj({rule['key']: dict(type='enum', values=[name], required=True),
                                         **rule.get('fields', {}), **v['fields']})
                                    for name, v in rule['variants'].items()])
        return dict(out, **obj(rule['fields']))
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema', 'title': rules['title'],
            **build(dict(type='object', fields=rules['fields']))}


def _limits(rule):
    kind = rule['type']
    if kind == 'enum':
        return ' · '.join(f'`{v}`' for v in rule['values'])
    if kind == 'string':
        low = f"{rule['min']}–" if 'min' in rule else '≤ '
        return ', '.join(([rule['format']] if 'format' in rule else [])+[f"{low}{rule['max']} characters"])
    if kind in ('number', 'integer'):
        return f"{kind}, {rule['min']}–{rule['max']}"+(f", ≤ {rule['decimals']} decimals" if rule.get('decimals') else '')
    if kind == 'array':
        return f"{rule['min']}–{rule['max']} entries"
    return kind


def _rows(fields, prefix=''):
    for key, rule in fields.items():
        need = 'required' if rule.get('required') else f"`{json.dumps(rule['default'], ensure_ascii=False)}`" if 'default' in rule else 'optional'
        yield f"| `{prefix}{key}` | {need} | {_limits(rule)} | {rule['about']} |"
        inner, mark = (rule['items'], '[]') if rule['type'] == 'array' else (rule, '')
        if inner['type'] == 'object':
            yield from _rows(inner['fields'], prefix+key+mark+'.')
        elif inner['type'] == 'variants':
            for k, v in inner.get('fields', {}).items():
                yield from _rows({k: v}, prefix+key+mark+'.')
            yield f"| `{prefix}{key}{mark}.{inner['key']}` | required | "+' · '.join(f'`{n}`' for n in inner['variants'])+' | Fields per choice are listed below. |'
        elif rule['type'] == 'array' and inner['type'] == 'string':
            yield f"| `{prefix}{key}[]` | text | {_limits(inner)} | One entry. |"


def _variants(fields, prefix=''):
    head = '| Field | Need | Limit | Meaning |\n|---|---|---|---|'
    for key, rule in fields.items():
        inner = rule['items'] if rule['type'] == 'array' else rule
        if inner['type'] == 'variants':
            for name, v in inner['variants'].items():
                yield f"### `{inner['key']}: {name}`\n\n{v['about']}\n\n{head}\n"+'\n'.join(_rows(v['fields']))


def guide(rules, sample):
    """The complete instructions. Numbers come from the same values the code enforces."""
    fill = lambda text: re.sub(r'\{(\w+)\}', lambda m: str(rules['design'][m.group(1)]), text)
    numbered = lambda rows: '\n'.join(f'{i}. {fill(r)}' for i, r in enumerate(rows, 1))
    bullets = lambda rows: '\n'.join('- '+fill(r) for r in rows)
    head = '| Field | Need | Limit | Meaning |\n|---|---|---|---|'
    parts = [
        f"---\nname: {rules['name']}\ndescription: {json.dumps(rules['description'], ensure_ascii=False)}\nlicense: MIT\n---",
        '<!-- Generated by build.py from rules.json. Edit the rules, not this file. -->',
        f"# {rules['title']}",
        f"**Result.** {rules['result']}",
        '## Use it for\n\n'+bullets(rules['use']), '## Do not use it for\n\n'+bullets(rules['avoid']),
        '## Steps\n\n'+numbered(rules['steps']),
        '## Questions\n\nAsk at most **one** question, only if one of these is missing. Put everything missing into that single question.\n\n'
        +bullets(rules['ask'])+'\n\nFor anything else use the default, then report what `assumed` lists.',
        '## Fields\n\nUnknown fields are rejected. A value in the Need column is the default.\n\n'+head+'\n'+'\n'.join(_rows(rules['fields'])),
        *_variants(rules['fields']),
        '## Writing\n\n'+bullets(rules['writing']), '## Never\n\n'+bullets(rules['never']),
        '## Fixed design\n\nThe renderer applies these values. Do not describe or override them in the content.\n\n| Setting | Value |\n|---|---|\n'
        +'\n'.join(f"| {k.replace('_', ' ')} | {v} |" for k, v in rules['design'].items()),
        '## Checks\n\nCode runs every check on the finished file. A failed check returns no file.\n\n| Check | Passes when |\n|---|---|\n'
        +'\n'.join(f'| `{k}` | {fill(v)} |' for k, v in rules['checks'].items()),
        '## If it fails\n\nCorrect every listed problem in one new call. Stop after three failed calls and tell the user what blocks the file. Never change a fact to pass a check.',
        '## Delivery\n\n'+bullets(rules['delivery']),
        '## Example\n\nA fictional brief: '+rules['brief']+'\n\n```json\n'+json.dumps(sample, ensure_ascii=False, indent=2)+'\n```']
    return '\n\n'.join(parts)+'\n'
