"""Render the reviewed JSON without changing ratings, evidence or upstream pins."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def report(audit, registry):
    sources = audit['sources']
    skills = audit['skills']
    labels = {r['id']: r.get('review_name', r['id']) for r in registry['sources']}
    counts = Counter(row['score'] for row in skills.values())
    uses = Counter(row['use'] for row in sources.values())
    links = sum(len(row['upstream']) for row in skills.values())
    digests = sum(row['matched_digests'] for row in sources.values())
    lines = [
        '# How each workflow uses its sources', '',
        f"Workflow baseline reviewed {audit['reviewed_utc']} against [main {audit['baseline'][:8]}]"
        f"(https://github.com/rahmanef63/vea/tree/{audit['baseline']}). "
        '[JSON](../registry/skill-audit.json) · [Failure checks](audit.md) · '
        '[Candidate review](#candidate-review) · [Initial measurements](audit-results.md) · [Video QA](explainer-video.md)', '',
        f"{len(skills)} workflows have {links} declared links to {uses['mapped']} distinct sources. "
        f"Of these workflows, {counts[2]} have a procedure and {counts[3]} also have a tested subset. "
        "Coverage measures evidence for the named mechanism. It does not rate the quality of a finished artifact.", '',
        ' | '.join(f"**{key}** {value}" for key, value in audit['scale'].items()), '',
        'Procedural skills can be complete at 2. Discovery tests, packaging checks and the number '
        'of sources earn no outcome credit. Each proposed check is a remaining acceptance case. '
        'A skill combines observations from multiple sources with original VEA decisions. '
        'These are practice-level mappings. Attribution does not mean every technique came from every source.', '',
        '## Workflows', '',
        '| Skill and evidence | Depth | Pinned inputs | Practice and mechanism | Next acceptance check |',
        '|---|---:|---|---|---|',
    ]
    for skill, row in skills.items():
        pins = []
        for sid, sha in row['upstream'].items():
            source = sources[sid]
            url = source['url'].split('/tree/')[0] + '/tree/' + sha
            pins.append(f"[{labels[sid]} {sha[:7]}]({url})")
        evidence = f"[{skill}](../{row['guide']})"
        if 'test' in row:
            evidence += f" · [code](../{row['implementation']}) · [test](../{row['test']})"
        mechanism = f"**{row['claim']}**. {row['mechanism']}"
        if 'tested_scope' in row:
            mechanism += f" Tested subset — {row['tested_scope']}."
        lines.append(f"| {evidence} | {row['score']} | {', '.join(pins)} | {mechanism} | {row['gap']} |")
    lines += [
        '', '## Source register', '',
        f"All {len(sources)} registered sources are below. {digests} registered file digests matched the pinned "
        "bytes across the initial and follow-up reviews, including skill overrides. Zero means no registered digest. "
        "Live documents use dated observations. Later reference-only additions have individual access dates in the register. The table links one representative method per mapped source. "
        "See [file digests and license evidence](../registry/sources.json) for exact scope. "
        "Video Motion and Requirements use [per-workflow revision pins](../registry/adaptations.json).", '',
        f"{uses['unmapped']} permitted candidates have no current mapping. Historical credits remain. "
        f"{uses['reference']} pointers stay reference-only, including [14 animation projects](animation-references.md). "
        f"{uses['blocked']} blocked sources are excluded from reuse. Keep unclear or restricted content out of "
        "the guides and use independently documented, authorized methods.", '',
        '| Source | License | Rights status | Files checked | Current use and evidence |',
        '|---|---|---|---:|---|',
    ]
    for key, source in sources.items():
        link = f"[{labels[key]}]({source['url']})"
        if source['use'] == 'mapped':
            path = source['example_file']
            url = source['url'].replace('/tree/', '/blob/') + '/' + path
            detail = f"[Method]({url}) · {source['method']}"
        else:
            detail = f"{source['score']} · {source['use']}"
        lines.append(f"| {link} | {source['license']} | {source['rights']} | {source['matched_digests']} | {detail} |")
    decisions = audit['candidate_review']
    adopted = {sid: d['applied_in'] for sid, d in decisions.items() if 'applied_in' in d}
    touched = {skill for targets in adopted.values() for skill in targets}
    lines += [
        '', '## Candidate review', '',
        f"Of the {len(decisions)} sources without a workflow in [PR #22](https://github.com/rahmanef63/vea/pull/22), "
        f"{len(adopted)} contributed specific procedures to {len(touched)} guides. "
        f"The remaining {len(decisions) - len(adopted)} have a reason for deferral below. "
        "Historical attribution alone does not establish a current adaptation.", '',
        "The [follow-up tests](../tests/test_candidate_review.py) check the packaged guide, the public CLI checks "
        "and every combination in the optional Memory operation table. The table guides a human or agent. "
        "No storage backend runs and the workflow scores are unchanged.", '',
        '| Source evidence | Local evidence | Decision |',
        '|---|---|---|',
    ]
    for sid, decision in decisions.items():
        row = sources[sid]
        path = row.get('example_file') or decision.get('file')
        url = row['url']
        if path:
            url = url.replace('/tree/', '/blob/') + '/' + path
        local = ', '.join(f'[{key}](../{target})' for key, target in decision.get('applied_in', {}).items())
        reason = row['method'] if local else decision['defer']
        lines.append(f"| [{labels[sid]}]({url}) | {local or 'Deferred'} | {reason} |")
    lines += ['', '## Separate vendor register', '',
              'The optional [prompt profiles](../registry/prompt-sources.json) have their own historical samples. '
              'Changed response bytes may reflect dynamic markup. None count toward workflow depth.', '',
              '| Source | Byte comparison |', '|---|---|']
    for key, status in audit['prompt_samples'].items():
        lines.append(f'| {key} | {status} |')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    def read(name):
        return json.loads((ROOT / 'registry' / name).read_bytes())

    result = report(read('skill-audit.json'), read('sources.json')).encode()
    output = ROOT / 'docs/skill-audit.md'
    if sys.argv[1:] == ['--check']:
        if result != output.read_bytes():
            sys.exit('Regenerate docs/skill-audit.md with python3 tools/audit_matrix.py')
    elif not sys.argv[1:]:
        output.write_bytes(result)
    else:
        sys.exit('Usage: python3 tools/audit_matrix.py [--check]')
