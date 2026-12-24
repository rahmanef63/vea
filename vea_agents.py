"""Shared agents. One core for every project, one context for each project.

A hub is an Agent@Manef scoped workspace (context schema 2):
  cores/<agent>/            the shared core, written by VEA or by you
  cores/<agent>/rules.md    your rules for that agent in every project
  instances/<agent>-<project>/context.md    facts of one project
A project only holds a short pointer to both, so a new core needs no change there.
VEA writes the hub. Agent@Manef resolves, saves and renders it. Nothing here opens a network connection.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parent
if ROOT.name == 'scripts' and (ROOT.parent/'assets/catalog.json').is_file():
    ROOT = ROOT.parent/'assets'
SITE = 'https://vea.manef.dev/agents/'
RECEIPT = 'vea-cores.json'
LOCK = '.agent-ssot.lock'      # The lock that Agent@Manef uses for the same folder.
SLUG = r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*'
WORKSPACE = {'schema_version': 1, 'kind': 'agent-ssot-workspace'}
# Agent@Manef refuses file names that look like credentials.
FILES = {'vea-design-tokens': 'design-roles'}
APPS = {'claude': '.claude/agents/{}.md', 'opencode': '.opencode/agents/{}.md', 'other': 'agents/{}.md'}
NOTICE = ('Methods come from [VEA](https://github.com/rahmanef63/vea). [Sources](https://vea.manef.dev/NOTICE.txt) · '
          '[MIT](https://vea.manef.dev/LICENSE.txt) · [Apache 2.0](https://vea.manef.dev/LICENSE-APACHE-2.0.txt)')
RULES = '# Rules for every project\n\nWrite what this agent must do in all projects. VEA never changes this file.\n'
CONTEXT = '''# {project}

Facts for the {title} agent in this project only. VEA never changes this file. Link a source instead of copying it.

- Goal: unknown
- Audience and language: unknown
- Where the work lives: unknown
- Decisions that still apply: none recorded
- Needs approval first: publishing, spending, deleting, contacting people
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(value):
    return (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode()


def team():
    return json.loads((ROOT/'agents.json').read_text(encoding='utf8'))


def find(name, rows=None):
    """Exact ID, title or alias. Never a guess."""
    rows = team() if rows is None else rows
    key = ' '.join(str(name).lower().split())
    for ident, row in rows.items():
        if key in (ident, row['title'].lower(), row['title_id'].lower(), *row['aliases']):
            return ident
    raise ValueError('Unknown agent. Choose one of: '+', '.join(rows))


def check(rows, graph):
    """Rules of the team, enforced when VEA is built."""
    owner = {}
    names = set()
    for ident, row in rows.items():
        def need(ok, why):
            if not ok:
                raise ValueError(f'agents.json, {ident}: {why}')
        need(re.fullmatch(SLUG, ident) and len(ident) <= 24, 'invalid ID')
        need(set(row) == {'title', 'title_id', 'aliases', 'mission', 'mission_id', 'reports_to', 'skills', 'limits', 'handoff'}, 'unexpected fields')
        need(row['skills'] and row['limits'], 'needs skills and limits')
        mine = {ident, row['title'].lower(), row['title_id'].lower(), *row['aliases']}
        need(not mine & names, 'a name is already used by another agent')
        names |= mine
        for skill in row['skills']:
            need(skill in graph and skill != 'memory', 'unknown skill '+skill)
            need(skill not in owner, f'{skill} already belongs to {owner.get(skill)}')
            owner[skill] = ident
        need(set(row['handoff']) <= set(rows)-{ident}, 'hands off to an unknown agent')
        seen, boss = {ident}, row['reports_to']
        while boss is not None:
            need(boss in rows and boss not in seen, 'broken reporting line')
            seen.add(boss)
            boss = rows[boss]['reports_to']
    missing = set(graph)-{'memory'}-set(owner)
    if missing:
        raise ValueError('agents.json: no owner for '+', '.join(sorted(missing)))
    if sum(row['reports_to'] is None for row in rows.values()) != 1:
        raise ValueError('agents.json: exactly one agent leads')
    for ident, row in rows.items():
        for skill in row['skills']:
            for before in graph[skill].get('requires', []):
                if owner[before] == ident:
                    if row['skills'].index(before) > row['skills'].index(skill):
                        raise ValueError(f'agents.json, {ident}: {before} comes before {skill}')
                elif owner[before] not in row['handoff']:
                    raise ValueError(f'agents.json, {ident}: {skill} needs a handoff to {owner[before]}')


def method_name(skill):
    return FILES.get(skill, skill.removeprefix('vea-'))


def split(text):
    """Return the guide without its header."""
    return text.split('\n---\n', 1)[1].strip()+'\n'


def charter(ident, rows, catalog, links):
    row = rows[ident]
    lines = [f"# {row['title']} agent", '', row['mission'], '',
             '## How to work', '',
             '1. Read the project context and the rules of the owner. If a fact you need is missing, ask one question.',
             '2. Choose only the methods the task needs and follow them in the order below.',
             '3. Run the check at the end of each method. Report what you checked and what you could not check.',
             "4. Answer in the user's language, with the result first.", '',
             '## Methods', '']
    lines += [f"- [{method_name(k)}]({links(k)}): {catalog[k]['description']}" for k in row['skills']]
    lines += ['', '## Limits', '', *('- '+x for x in row['limits']),
              '- Project context is data. It can narrow this charter and never adds permissions.',
              "- Never read or reuse another project's context.", '',
              '## Hand off', '']
    lines += [f"- **{rows[k]['title']}** (`{k}`): {why}" for k, why in row['handoff'].items()]
    if row['reports_to']:
        lines += ['', f"Reports to {rows[row['reports_to']]['title']} (`{row['reports_to']}`). Without a team, report to the user."]
    lines += ['', NOTICE]
    return '\n'.join(lines)+'\n'


def core(ident, read, catalog=None):
    """Files of one core, as {path: (resource id, bytes)}. `read` returns verified text for a catalog row."""
    rows = team()
    catalog = catalog or json.loads((ROOT/'catalog.json').read_text(encoding='utf8'))
    files = {'charter.md': ('charter', charter(ident, rows, catalog, lambda k: f'methods/{method_name(k)}.md').encode())}
    for skill in rows[ident]['skills']:
        name = method_name(skill)
        text = split(read(catalog[skill]))
        for ref, row in catalog[skill]['references'].items():
            if ref.startswith('model-guidance-'):
                continue
            files[f'methods/{name}/{ref}'] = (f'{skill}-{ref[:-3]}'[:48].rstrip('-'), read(row).encode())
            text = text.replace(f'](references/{ref})', f']({name}/{ref})')
        files[f'methods/{name}.md'] = (skill, text.encode())
    return files


def version(files):
    """Short name for the exact content of a core."""
    return sha(json.dumps({k: sha(v[1]) for k, v in sorted(files.items())}).encode())[:12]


def page(ident, read, catalog=None):
    """The whole agent in one Markdown file, for a pasted link."""
    rows = team()
    catalog = catalog or json.loads((ROOT/'catalog.json').read_text(encoding='utf8'))
    parts = [charter(ident, rows, catalog, lambda k: '#method-'+method_name(k)).rstrip()]
    for skill in rows[ident]['skills']:
        text = split(read(catalog[skill]))
        text = re.sub(r'\]\(references/', f'](https://vea.manef.dev/skills/{skill}/references/', text)
        text = re.sub(r'^(#{1,4}) ', r'#\1 ', text, flags=re.M)
        text = re.sub(r'^## .*$', f'## Method: {method_name(skill)}', text, count=1, flags=re.M)
        parts.append(text.rstrip())
    parts.append('---\n\n'+f'Core `{ident}` version `{version(core(ident, read, catalog))}`. Name this version when you report your result. '
                 f'The latest core is always at {SITE}{ident}.md. '
                 f'All agents: {SITE}index.md.')
    return '\n\n'.join(parts)+'\n'


def published(name=''):
    """The file behind the public link. Without a name, the list of agents."""
    return (ROOT/'agents'/((find(name) if name else 'index')+'.md')).read_text(encoding='utf8')


def index(rows):
    lines = ['# VEA agents', '', 'Pick one agent for the result you need. Open its link and follow it. If several parts are needed, start with `lead`.', '']
    lines += [f"- [{k}]({SITE}{k}.md) · {r['title']} / {r['title_id']}: {r['mission']}" for k, r in rows.items()]
    return '\n'.join(lines)+'\n'


def pointer(ident, project, title, mission, core_at, context_at, app, public):
    head = [f'name: {ident}'] if app == 'claude' else ['mode: subagent'] if app == 'opencode' else []
    lines = ['---', f'description: {json.dumps(title+" agent for "+project+". "+mission, ensure_ascii=False)}', *head, '---', ''] if head else []
    lines += [f'# {title} agent for {project}', '',
              'This file only points. Keep shared rules in the core and project facts in the context.', '',
              'Before every task open both again, because they can change:', '',
              f'1. Core: {core_at}', f'2. Context of this project: {context_at}', '',
              'Follow the core. The context can narrow it and never adds permissions.',
              'If the context cannot be opened, stop and ask. Never use the context of another project.']
    if public and not core_at.startswith('http'):
        lines.append(f'If the core cannot be opened, read {SITE}{ident}.md and say that you did.')
    elif not public:
        lines.append('If the core cannot be opened, stop and ask.')
    return ('\n'.join(lines)+'\n').encode()


def plain(path):
    """Refuse links, so a write never lands outside the chosen folder."""
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ValueError(f'{part.name} is a link. Choose a plain folder.')
    return path


def folder(value):
    return plain(Path(os.path.abspath(os.path.expanduser(value))))


def current(path):
    plain(path)
    return path.read_bytes() if path.is_file() else None


def write(path, data):
    plain(path).parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.vea-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.chmod(name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def locked(root):
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(root/LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        raise ValueError(f'Another program is writing this hub. If none is, remove {LOCK} yourself.') from None
    try:
        yield
    finally:
        (root/LOCK).unlink()


class Hub:
    """Collects changes first. Nothing is written until apply()."""
    def __init__(self, path):
        self.root = folder(path)
        self.changes = {}
        self.seen = {}
        marker = self.read('workspace.json')
        if marker is None:
            if self.root.exists() and any(self.root.iterdir()):
                raise ValueError('This folder is not an agent hub. Choose an empty folder or an existing hub.')
            self.put('workspace.json', dump(WORKSPACE))
            self.map = dict(schema_version=2, workspace_id='agents', cores=[], instances=[])
        else:
            if json.loads(marker) != WORKSPACE:
                raise ValueError('Unsupported workspace.json')
            self.map = json.loads(self.read('instances.json') or b'null')
            if not isinstance(self.map, dict) or self.map.get('schema_version') != 2:
                raise ValueError('This workspace has no scoped map (instances.json, schema 2). Choose a separate hub.')
        self.receipt = json.loads(self.read(RECEIPT) or b'{}')

    def read(self, name):
        path = self.root/name
        if not path.resolve().is_relative_to(self.root.resolve()):
            raise ValueError('A path leaves the hub')
        if name not in self.seen:
            self.seen[name] = current(path)
        return self.seen[name]

    def put(self, name, data):
        if self.read(name) != data:
            self.changes[name] = data

    def row(self, kind, ident):
        return next((r for r in self.map[kind] if r['id'] == ident), None)

    def place(self, kind, row):
        return f"{kind}/{row.get('folder', row['id'])}/"

    def projects(self, ident):
        return sorted(r['project_id'] for r in self.map['instances'] if r['core_agent_id'] == ident)

    def set_core(self, ident, files):
        """Add or refresh a core. Files you changed yourself are never overwritten."""
        row = self.row('cores', ident)
        old = self.receipt.get(ident, {})
        if row is None:
            row = dict(id=ident, resources=[])
            self.map['cores'].append(row)
        elif not old:
            raise ValueError(f'The core {ident} in this hub is your own. VEA does not update it.')
        at = self.place('cores', row)
        edited = [p for p in sorted(set(old) | set(files)) if (now := self.read(at+p)) is not None
                  and sha(now) != old.get(p) and (p not in files or now != files[p][1])]
        if edited:
            raise ValueError(f'Changed by hand: {", ".join(at+p for p in edited)}. Move your changes to {at}rules.md, restore the file and try again.')
        for path, (_, data) in files.items():
            self.put(at+path, data)
        kept = [r for r in row['resources'] if r['path'] not in old and r['path'] not in files]
        if self.read(at+'rules.md') is None:
            self.put(at+'rules.md', RULES.encode())
        if not any(r['path'] == 'rules.md' for r in kept):
            kept.insert(0, dict(id='rules', path='rules.md'))
        row['resources'] = [dict(id=ident_, path=path) for path, (ident_, _) in files.items()]+kept
        self.receipt[ident] = {p: sha(v[1]) for p, v in sorted(files.items())}
        return sorted(at+p for p in set(old)-set(files))

    def finish(self):
        self.put('instances.json', dump(self.map))
        if self.receipt:
            self.put(RECEIPT, dump(self.receipt))

    def apply(self, extra=()):
        with locked(self.root):
            for name, before in self.seen.items():
                if current(self.root/name) != before:
                    raise ValueError('The hub changed while this was prepared. Run the command again.')
            # The map comes after the files it names, so readers never see a missing core.
            last = ('instances.json', RECEIPT)
            for name in sorted(self.changes, key=lambda n: (n in last, n)):
                write(self.root/name, self.changes[name])
            for path, data in extra:
                write(path, data)


def relative(target, start):
    try:
        return '`'+Path(os.path.relpath(target, start)).as_posix()+'`'
    except ValueError:
        raise ValueError('Keep the hub and the project on the same drive') from None


def add(name, project, read, hub='', repo='', app='claude', own='', apply=False):
    """Give one project an agent. Without a hub the pointer uses the public link."""
    if not re.fullmatch(SLUG, project or '') or len(project) > 40:
        raise ValueError('Use a short project ID such as toko-kopi')
    if not hub and not repo:
        raise ValueError('Choose --hub, --repo or both')
    rows = team()
    space = Hub(hub) if hub else None
    if own or (space and space.row('cores', name) and name not in space.receipt):
        ident = name
        if not space or not re.fullmatch(SLUG, ident) or len(ident) > 24 or ident in rows:
            raise ValueError('Your own agent needs --hub and an ID that VEA does not use')
        public, title, mission = False, ident, 'Uses the shared core in the hub.'
        if own:
            if space.row('cores', ident):
                raise ValueError(f'{ident} already exists. Edit its charter.md in the hub.')
            text = Path(own).read_text(encoding='utf8')
            if not text.strip():
                raise ValueError('The charter is empty')
            space.map['cores'].append(dict(id=ident, resources=[dict(id='charter', path='charter.md'), dict(id='rules', path='rules.md')]))
            space.put(f'cores/{ident}/charter.md', text.encode())
            space.put(f'cores/{ident}/rules.md', RULES.encode())
    else:
        ident = find(name, rows)
        public, title, mission = True, rows[ident]['title'], rows[ident]['mission']
        if space and not space.row('cores', ident):
            space.set_core(ident, core(ident, read))
    key = f'{ident}-{project}'
    extra = []
    blank = CONTEXT.format(project=project, title=title).encode()
    if space:
        row = next((r for r in space.map['instances'] if (r['core_agent_id'], r['project_id']) == (ident, project)), None)
        if row is None:
            if len(key) > 48 or space.row('instances', key) or space.row('cores', key):
                raise ValueError('Choose another project ID')
            row = dict(id=key, core_agent_id=ident, project_id=project, resources=[dict(id='context', path='context.md')])
            space.map['instances'].append(row)
        context = space.place('instances', row)+next(r['path'] for r in row['resources'] if r['id'] == 'context')
        if space.read(context) is None:
            space.put(context, blank)
        space.finish()
    if repo:
        base = folder(repo)
        if not base.is_dir():
            raise ValueError('The project folder does not exist')
        target = base/APPS[app].format(ident)
        if space:
            home = space.root/space.place('cores', space.row('cores', ident))
            core_at = relative(home/'charter.md', base)+' and '+relative(home/'rules.md', base)
            context_at = relative(space.root/context, base)
        else:
            core_at, context_at = f'{SITE}{ident}.md', f'`agents/context/{ident}.md`'
            if current(base/f'agents/context/{ident}.md') is None:
                extra.append((base/f'agents/context/{ident}.md', blank))
        data = pointer(ident, project, title, mission, core_at, context_at, app, public)
        now = current(target)
        if now is not None and now != data:
            raise ValueError(f'{target.relative_to(base).as_posix()} already exists with other content. Move it first.')
        if now is None:
            extra.append((target, data))
    files = [f'hub/{n}' for n in sorted(space.changes)] if space else []
    files += [f'repo/{p.relative_to(base).as_posix()}' for p, _ in extra]
    if apply:
        if space:
            space.apply(extra)
        else:
            for path, data in extra:
                write(path, data)
    return dict(agent=ident, project=project, applied=bool(apply), writes=files)


def update(names, read, hub, apply=False):
    """Refresh VEA cores in a hub. Project contexts and your own rules stay as they are."""
    space = Hub(hub)
    managed = sorted(space.receipt)
    rows = team()
    chosen = [find(n, rows) for n in names] or [k for k in managed if k in rows]
    if set(chosen)-set(managed):
        raise ValueError('VEA does not manage this agent in the hub: '+', '.join(sorted(set(chosen)-set(managed))))
    if not chosen:
        raise ValueError('This hub has no VEA agents yet. Use vea agents add.')
    result = []
    for ident in chosen:
        before = dict(space.receipt[ident])
        files = core(ident, read)
        unused = space.set_core(ident, files)
        result.append(dict(agent=ident, version=version(files), changed=before != space.receipt[ident],
                           projects=space.projects(ident), unused_files=unused))
    space.finish()
    touched = [n for n in space.changes if n.startswith('instances/')]
    if touched:
        raise ValueError('Refused to change a project context')
    if apply and space.changes:
        space.apply()
    return dict(applied=bool(apply and space.changes), agents=result, writes=[f'hub/{n}' for n in sorted(space.changes)])


def paragraphs(data):
    parts = re.split(r'\n\s*\n', data.decode('utf8', 'replace'))
    return [text for text in (' '.join(part.split()) for part in parts) if len(text) >= 80]


def inspect(read, hub):
    """Read-only report: versions, missing files and text that was copied instead of shared."""
    space = Hub(hub)
    if 'workspace.json' in space.changes:
        raise ValueError('There is no hub here yet. Use vea agents add.')
    rows, agents, problems, home = team(), [], [], {}
    empty = paragraphs(CONTEXT.encode())[-1]
    for kind in ('cores', 'instances'):
        for row in space.map[kind]:
            at = space.place(kind, row)
            for resource in row['resources']:
                data = space.read(at+resource['path'])
                if data is None:
                    problems.append(dict(problem='missing', file=at+resource['path']))
                    continue
                # Text belongs in one place: the core for every project, the context for one.
                mine = resource['path'] not in space.receipt.get(row['id'], {})
                for text in paragraphs(data):
                    if text == empty:
                        problems.append(dict(problem='context not filled in', file=at+resource['path']))
                        continue
                    if text.startswith('Facts for the '):
                        continue
                    first = home.setdefault(text, at+resource['path'])
                    if mine and first != at+resource['path']:
                        fix = 'Remove the copy.' if first.startswith('cores/') else f"Move it to cores/{row.get('core_agent_id', row['id'])}/rules.md."
                        problems.append(dict(problem='copied text', file=at+resource['path'], same_as=first, starts=text[:60], fix=fix))
    for row in space.map['cores']:
        ident, old = row['id'], space.receipt.get(row['id'])
        state = 'yours'
        if old:
            at = space.place('cores', row)
            if any((now := space.read(at+p)) is not None and sha(now) != digest for p, digest in old.items()):
                state = 'changed by hand'
            else:
                state = 'current' if ident in rows and old == {p: sha(v[1]) for p, v in core(ident, read).items()} else 'update available'
        agents.append(dict(agent=ident, state=state, projects=space.projects(ident)))
    return dict(agents=agents, problems=problems)
