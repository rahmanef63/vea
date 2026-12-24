"""Shared agents: one core for all projects, one untouched context for each."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import vea
import vea_agents as agents
import vea_mcp

READ = vea.read_verified
GRAPH = json.loads((ROOT/'graph.json').read_text())


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in Path(root).rglob('*') if p.is_file()}


class Team(unittest.TestCase):
    def test_every_public_skill_has_one_owner(self):
        rows = agents.team()
        agents.check(rows, GRAPH)
        owned = [k for r in rows.values() for k in r['skills']]
        self.assertEqual(sorted(owned), sorted(set(GRAPH)-{'memory'}))

    def test_broken_teams_are_refused(self):
        def case(change, message):
            rows = copy.deepcopy(agents.team())
            change(rows)
            with self.assertRaisesRegex(ValueError, message):
                agents.check(rows, GRAPH)
        case(lambda r: r['writer']['skills'].append('vea-growth-seo'), 'already belongs to seo')
        case(lambda r: r['seo']['skills'].pop(), 'no owner for vea-code-performance')
        case(lambda r: r['seo']['skills'].append('memory'), 'unknown skill memory')
        case(lambda r: r['lead'].update(reports_to='seo'), 'broken reporting line')
        case(lambda r: r['seo'].update(reports_to=None), 'exactly one agent leads')
        case(lambda r: r['video']['handoff'].clear(), 'needs a handoff to writer')
        case(lambda r: r['video']['skills'].reverse(), 'comes before')
        case(lambda r: r['seo']['aliases'].append('penulis'), 'already used')

    def test_a_link_holds_the_whole_agent(self):
        for key, row in agents.team().items():
            text = agents.published(key)
            self.assertEqual(text, agents.page(key, READ))
            self.assertIn(f"Core `{key}` version `{agents.version(agents.core(key, READ))}`", text)
            for skill in row['skills']:
                self.assertIn('\n## Method: '+agents.method_name(skill)+'\n', text)
            anchors = {'method-'+agents.method_name(k) for k in row['skills']}
            self.assertEqual(set(re.findall(r'\]\(#([^)]+)\)', text)), anchors)
            self.assertNotIn('](references/', text)
        self.assertEqual(agents.published('Agent SEO'), agents.published('seo'))
        with self.assertRaises(ValueError):
            agents.published('../README')

    def test_core_links_and_names_fit_agent_at_manef(self):
        for key in agents.team():
            files = agents.core(key, READ)
            ids = [i for i, _ in files.values()]
            self.assertEqual(len(ids), len(set(ids)))
            for path, (ident, data) in files.items():
                self.assertRegex(ident, r'^'+agents.SLUG+r'$')
                self.assertLessEqual(len(ident), 48)
                for part in path.split('/'):
                    self.assertRegex(part, r'^[a-z0-9][a-z0-9_-]{0,63}(?:\.md)?$')
                    self.assertNotRegex(part, r'private|runtime|session|credential|token|secret|password|cookie|auth|backup|history|transcript|oauth')
                for link in re.findall(r'\]\(([^)#:]+\.md)\)', data.decode()):
                    self.assertIn(os.path.normpath(os.path.join(os.path.dirname(path), link)), files, path)

    def test_mcp_servers_return_the_same_agent(self):
        def ask(call):
            return call('vea_agent', dict(agent='seo'))
        self.assertEqual(ask(lambda n, a: vea_mcp.call(n, a, GRAPH, None)), agents.published('seo'))
        from maker import server
        self.assertEqual(ask(lambda n, a: server.call(None, n, a)), agents.published('seo'))
        self.assertEqual(vea_mcp.call('vea_agent', {}, GRAPH, None), agents.published())


class Hub(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.hub = self.base/'hub'
        for name in ('toko', 'blog'):
            (self.base/name).mkdir()

    def add(self, name='seo', project='toko', apply=True, **kw):
        kw.setdefault('repo', self.base/project)
        return agents.add(name, project, READ, self.hub, apply=apply, **kw)

    def newer(self):
        """A later VEA release: a changed charter, one method gone and one new."""
        files = agents.core('seo', READ)
        files['charter.md'] = ('charter', files['charter.md'][1]+b'\nCheck titles first.\n')
        files['methods/titles.md'] = ('titles', b'# Titles\n')
        del files['methods/code-performance.md']
        return mock.patch.object(agents, 'core', lambda *a: dict(files))

    def test_preview_writes_nothing(self):
        result = self.add(apply=False)
        self.assertIn('hub/cores/seo/charter.md', result['writes'])
        self.assertIn('repo/.claude/agents/seo.md', result['writes'])
        self.assertFalse(self.hub.exists())
        self.assertEqual(tree(self.base/'toko'), {})

    def test_core_update_reaches_every_project_and_no_context(self):
        self.add()
        self.add(project='blog', app='opencode')
        for name in ('toko', 'blog'):
            (self.hub/f'instances/seo-{name}/context.md').write_text(f'# {name}\n\nOnly {name} knows this.\n')
        (self.hub/'cores/seo/rules.md').write_text('# Rules\n\nAlways write titles in Indonesian.\n')
        before, projects = tree(self.hub), {n: tree(self.base/n) for n in ('toko', 'blog')}
        rows = json.loads(before['instances.json'])['instances']
        with self.newer():
            preview = agents.update([], READ, self.hub)
            self.assertEqual(tree(self.hub), before)
            self.assertEqual(preview['agents'][0]['projects'], ['blog', 'toko'])
            result = agents.update(['seo'], READ, self.hub, apply=True)
            self.assertEqual(result['agents'][0]['unused_files'], ['cores/seo/methods/code-performance.md'])
            again = agents.update([], READ, self.hub, apply=True)
            self.assertEqual((again['applied'], again['writes']), (False, []))
        after = tree(self.hub)
        self.assertIn(b'Check titles first.', after['cores/seo/charter.md'])
        for name in before:
            if name.startswith('instances/') or name.endswith('rules.md'):
                self.assertEqual(after[name], before[name], name)
        self.assertEqual({n: tree(self.base/n) for n in projects}, projects)
        data = json.loads(after['instances.json'])
        self.assertEqual(data['instances'], rows)
        paths = [r['path'] for r in data['cores'][0]['resources']]
        self.assertIn('methods/titles.md', paths)
        self.assertNotIn('methods/code-performance.md', paths)
        self.assertIn('rules.md', paths)
        # Every pointer still leads to the new core.
        for file in ('toko/.claude/agents/seo.md', 'blog/.opencode/agents/seo.md'):
            links = re.findall(r'`(\.\./[^`]+)`', (self.base/file).read_text())
            self.assertEqual(len(links), 3)
            for link in links:
                self.assertTrue((self.base/file.split('/')[0]/link).resolve().is_file())

    def test_hand_edits_are_never_overwritten(self):
        self.add()
        (self.hub/'cores/seo/charter.md').write_text('mine')
        before = tree(self.hub)
        with self.newer(), self.assertRaisesRegex(ValueError, 'Changed by hand: cores/seo/charter.md'):
            agents.update([], READ, self.hub, apply=True)
        self.assertEqual(tree(self.hub), before)
        self.assertEqual(agents.inspect(READ, self.hub)['agents'][0]['state'], 'changed by hand')

    def test_interrupted_update_can_continue(self):
        self.add()
        with self.newer():
            (self.hub/'cores/seo/charter.md').write_bytes(agents.core('seo', READ)['charter.md'][1])
            agents.update([], READ, self.hub, apply=True)
            self.assertEqual(agents.inspect(READ, self.hub)['agents'][0]['state'], 'current')
        self.assertEqual(agents.inspect(READ, self.hub)['agents'][0]['state'], 'update available')

    def test_adding_twice_changes_nothing(self):
        self.add()
        before = tree(self.base)
        self.assertEqual(self.add()['writes'], [])
        self.assertEqual(tree(self.base), before)

    def test_copied_text_is_reported(self):
        self.add()
        self.add(project='blog')
        shared = 'Every page title names the city first, then the product, and stays below sixty characters in total.'
        for name in ('toko', 'blog'):
            (self.hub/f'instances/seo-{name}/context.md').write_text(f'# {name}\n\n{shared}\n')
        found = agents.inspect(READ, self.hub)['problems']
        self.assertEqual([p['problem'] for p in found], ['copied text'])
        self.assertIn('cores/seo/rules.md', found[0]['fix'])
        (self.hub/'instances/seo-blog/context.md').unlink()
        self.assertEqual(agents.inspect(READ, self.hub)['problems'][0]['problem'], 'missing')

    def test_new_context_is_reported_until_filled(self):
        self.add()
        self.assertEqual([p['problem'] for p in agents.inspect(READ, self.hub)['problems']], ['context not filled in'])

    def test_your_own_agent(self):
        charter = self.base/'cashier.md'
        charter.write_text('# Cashier\n\nRecord each sale.\n')
        self.add('cashier', own=charter)
        self.add('cashier', project='blog')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.add('cashier', project='third', own=charter, repo='')
        with self.assertRaisesRegex(ValueError, 'does not manage'):
            self.add()
            agents.update(['writer'], READ, self.hub)
        self.assertNotIn('vea.manef.dev', (self.base/'blog/.claude/agents/cashier.md').read_text())
        self.assertEqual((self.hub/'cores/cashier/charter.md').read_text(), charter.read_text())

    def test_without_a_hub_the_pointer_uses_the_link(self):
        agents.add('seo', 'toko', READ, repo=self.base/'toko', app='other', apply=True)
        files = tree(self.base/'toko')
        self.assertEqual(set(files), {'agents/seo.md', 'agents/context/seo.md'})
        self.assertIn(b'https://vea.manef.dev/agents/seo.md', files['agents/seo.md'])

    def test_unsafe_places_are_refused(self):
        for bad in ('../x', 'Toko', 'a/b', '', 'x'*41):
            with self.assertRaises(ValueError):
                self.add(project=bad, repo='')
        (self.base/'full').mkdir()
        (self.base/'full/notes.txt').write_text('x')
        with self.assertRaisesRegex(ValueError, 'not an agent hub'):
            agents.add('seo', 'toko', READ, self.base/'full', apply=True)
        self.add()
        target = self.base/'toko/.claude/agents/seo.md'
        target.write_text('mine')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.add()
        (self.hub/agents.LOCK).write_text('')
        with self.assertRaisesRegex(ValueError, 'Another program'):
            self.add('writer', repo='')
        (self.hub/agents.LOCK).unlink()
        data = json.loads((self.hub/'instances.json').read_text())
        data['instances'][0]['folder'] = '../../toko'
        (self.hub/'instances.json').write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'leaves the hub'):
            agents.inspect(READ, self.hub)

    @unittest.skipUnless(hasattr(os, 'symlink') and os.name != 'nt', 'needs links')
    def test_links_are_refused(self):
        self.add()
        out = self.base/'outside.md'
        out.write_text('safe')
        rules = self.hub/'cores/seo/rules.md'
        rules.unlink()
        rules.symlink_to(out)
        with self.assertRaises(ValueError):
            agents.update([], READ, self.hub, apply=True)
        self.assertEqual(out.read_text(), 'safe')

    def test_command_line(self):
        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = vea.main(['agents', *map(str, args)])
            return code, out.getvalue(), err.getvalue()
        self.assertIn('- seo: ', run()[1])
        self.assertEqual(run('show', 'seo')[1], agents.published('seo'))
        self.assertIn('Preview only', run('add', 'seo', '--project', 'toko', '--hub', self.hub)[2])
        self.assertEqual(run('add', 'seo', '--project', 'toko', '--hub', self.hub, '--apply')[0], 0)
        self.assertEqual(run('update', '--hub', self.hub)[0], 0)
        self.assertEqual(run('check', '--hub', self.hub)[0], 1)

    @unittest.skipUnless(os.environ.get('AGENT_AT_MANEF'), 'set AGENT_AT_MANEF to a checkout to test the real reader')
    def test_agent_at_manef_reads_every_core(self):
        for key in agents.team():
            self.add(key, repo='')
        for key in agents.team():
            run = subprocess.run([sys.executable, '-m', 'agent_at_manef', 'context', 'resolve', '--workspace', self.hub,
                                  '--project', 'toko', '--role', key], cwd=os.environ['AGENT_AT_MANEF'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(json.loads(run.stdout)['ok'])


if __name__ == '__main__':
    unittest.main()
