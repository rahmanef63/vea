"""Turn a validated description into a finished file. Same description and version, same bytes."""
import hashlib
import json
import re
import unicodedata

from . import deck, invoice, page, rules

ENGINES = {'invoice': invoice, 'landing-page': page, 'pitch-deck': deck}
MAX_SPEC = 64*1024
Rejected = rules.Rejected


def guide(name):
    return rules.guide(rules.load(name), rules.example(name))


def menu():
    return {name: rules.load(name)['description'] for name in rules.names()}


def make(name, spec):
    """Return the file bytes and a report. Raise Rejected with every problem instead of a partial file."""
    book = rules.load(name)
    engine = ENGINES[name]
    if not isinstance(spec, dict) or len(json.dumps(spec, ensure_ascii=False).encode('utf8', 'surrogatepass')) > MAX_SPEC:
        raise ValueError(f'spec must be an object of at most {MAX_SPEC//1024} KiB')
    clean, assumed = rules.normalize(book, spec)
    supplied = list(rules.strings(clean))
    problems, prepared = engine.prepare(book, clean, assumed)
    ctx = dict(rules=book, spec=clean, prepared=prepared, strings=supplied)
    for check in engine.BEFORE:
        problems += _named(check, engine.CHECKS[check](ctx))
    if problems:
        raise Rejected(problems)
    ctx['raw'], ctx['canvas'] = engine.render(book, clean, prepared)
    for check, run in engine.CHECKS.items():
        problems += _named(check, run(ctx))
    if problems:
        raise Rejected(problems)
    digest = hashlib.sha256(ctx['raw']).hexdigest()
    plain = unicodedata.normalize('NFKD', engine.filename(clean)).encode('ascii', 'ignore').decode().lower()
    stem = re.sub(r'[^a-z0-9]+', '-', plain).strip('-')[:60]
    return ctx['raw'], dict(skill=name, filename=f"{stem}-{digest[:8]}.{book['output']['extension']}", mime=book['output']['mime'],
                            bytes=len(ctx['raw']), sha256=digest, checks_passed=list(engine.CHECKS), assumed=assumed,
                            summary=engine.summary(clean, prepared))


def _named(check, found):
    return [p if isinstance(p, dict) else dict(path=check, problem=p, fix='See the message.') for p in found]
