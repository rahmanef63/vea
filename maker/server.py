"""MCP tools that return finished files. Local use writes to one folder. HTTP keeps files in memory for a limited time."""
from collections import OrderedDict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sys
import threading
import time
from urllib.parse import urlsplit

from . import Rejected, guide, make, menu, rules
if '.' in __package__:
    from .. import vea_agents as agents, vea_mcp as protocol
else:
    import vea_agents as agents, vea_mcp as protocol

MAX_BODY = 256*1024
MAX_TTL = 7*24*3600
INSTRUCTIONS = (
    'VEA turns a request into a finished file. 1. Pick the skill that matches the deliverable. 2. Call vea_start for its rules and fields. '
    '3. Build the spec from facts the user gave and call vea_make. 4. Reply with the file link first. '
    'Ask at most one question, only when a required fact is missing. Never invent facts, prices, numbers or quotes. '
    'If vea_make lists problems, fix all of them in one new call. Use vea_revise for later changes. '
    'If no skill matches, or the user names an agent such as SEO, call vea_agent and follow the agent it returns. '
    'If no agent matches either, say so and do the task without VEA.')


def definitions():
    skills = menu()
    skill = dict(type='string', enum=list(skills), description='The deliverable to make.')
    def tool(name, title, text, props, required, **hints):
        return dict(name=name, title=title, description=text, annotations=dict(title=title, openWorldHint=False, destructiveHint=False, **hints),
                    inputSchema=dict(type='object', properties=props, required=required, additionalProperties=False))
    return [
        tool('vea_start', 'Read the rules for a deliverable',
             'Call first. Returns the exact rules, fields, limits and an example for one deliverable. Send no user data here.\n'
             +'\n'.join(f'- {k}: {v}' for k, v in skills.items()), dict(skill=skill), ['skill'], readOnlyHint=True),
        tool('vea_make', 'Make the finished file',
             'Checks the spec, makes the file and checks the result. Returns a file link, or every problem to fix. Call vea_start before the first use.',
             dict(skill=skill, spec=dict(type='object', description='Content as described by vea_start.')), ['skill', 'spec'], readOnlyHint=False, idempotentHint=True),
        tool('vea_revise', 'Change a finished file',
             'Makes a new file from an earlier one. The earlier file stays available. Changes apply in order, and null removes a value.',
             dict(id=dict(type='string', maxLength=64, description='The id returned by vea_make.'),
                  changes=dict(type='object', description='Paths and new values, such as {"items[0].quantity": 3, "notes": null}. The next free index appends.')),
             ['id', 'changes'], readOnlyHint=False, idempotentHint=True),
        tool('vea_agent', 'Work as a VEA agent',
             'Use for work that is not one of the files above. Returns the complete, current instructions of one agent. Send no user data here.\n'
             +'\n'.join(f"- {k}: {v['mission']}" for k, v in agents.team().items()),
             dict(agent=dict(type='string', enum=list(agents.team()), description='The agent that owns the result.')), ['agent'], readOnlyHint=True)]


class Folder:
    """Local delivery. Keeps specs for this process only."""
    def __init__(self, path):
        self.path, self.specs = Path(path).resolve(), OrderedDict()

    def put(self, skill, spec, raw, report):
        self.path.mkdir(parents=True, exist_ok=True)
        target = self.path/report['filename']
        target.write_bytes(raw)
        key = report['sha256'][:32]
        self.specs[key] = (skill, spec)
        while len(self.specs) > 200:
            self.specs.popitem(last=False)
        return dict(id=key, file=str(target))

    def spec(self, key):
        return self.specs.get(key)


class Memory:
    """Hosted delivery. Nothing reaches a disk or a log, and the oldest files leave first."""
    def __init__(self, url, ttl=24*3600, limit=256*1024*1024, clock=time.time):
        self.url, self.ttl, self.limit, self.clock = url.rstrip('/'), ttl, limit, clock
        self.rows, self.size, self.lock = OrderedDict(), 0, threading.Lock()

    def _drop(self, key):
        self.size -= self.rows.pop(key)['size']

    def _sweep(self):
        now = self.clock()
        while self.rows and (self.size > self.limit or next(iter(self.rows.values()))['until'] <= now):
            self._drop(next(iter(self.rows)))

    def put(self, skill, spec, raw, report):
        # The random id is the only access control, so never derive it from the content.
        key = secrets.token_urlsafe(24)
        until = self.clock()+self.ttl
        size = len(raw)+2*len(json.dumps(spec))
        with self.lock:
            self.rows[key] = dict(skill=skill, spec=spec, raw=raw, report=report, until=until, size=size)
            self.size += size
            self._sweep()
        return dict(id=key, file=f"{self.url}/f/{key}/{report['filename']}", expires=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(until)))

    def get(self, key):
        with self.lock:
            self._sweep()
            return self.rows.get(key)

    def spec(self, key):
        row = self.get(key)
        return row and (row['skill'], row['spec'])


class Pace:
    """One limit for all callers. Nothing about a caller is read or kept."""
    def __init__(self, per_minute, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self.times, self.lock = deque(), threading.Lock()

    def allow(self):
        with self.lock:
            now = self.clock()
            while self.times and self.times[0] <= now-60:
                self.times.popleft()
            if len(self.times) >= self.per_minute:
                return False
            self.times.append(now)
            return True


def call(store, name, args):
    tools = {t['name']: t['inputSchema'] for t in definitions()}
    if name not in tools:
        raise ValueError('Unknown tool')
    if not isinstance(args, dict) or set(args)-set(tools[name]['properties']) or set(tools[name]['required'])-set(args):
        raise ValueError('Expected these arguments: '+', '.join(tools[name]['properties']))
    if name == 'vea_agent':
        return agents.published(args['agent'])
    if name == 'vea_revise':
        if not isinstance(args['id'], str) or not isinstance(args['changes'], dict) or not 0 < len(args['changes']) <= 100:
            raise ValueError('Expected an id and 1–100 changes')
        found = store.spec(args['id'])
        if not found:
            raise ValueError('This file has expired or never existed. Call vea_make with the complete spec.')
        skill, spec = found[0], rules.patch(found[1], args['changes'])
    else:
        skill, spec = args['skill'], args.get('spec')
        if not isinstance(skill, str):
            raise ValueError('skill must be text')
        if name == 'vea_start':
            return guide(skill)
    try:
        raw, report = make(skill, spec)
    except Rejected as error:
        raise ValueError(json.dumps(dict(made=False, problems=error.problems, next='Fix every problem in one new call. Never change a fact to pass a check.'), ensure_ascii=False)) from None
    return dict(made=True, **store.put(skill, spec, raw, report), **report)


def handle(raw, store):
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}
    return protocol.respond(message, definitions(), lambda name, args: call(store, name, args), 'vea-make', INSTRUCTIONS)


def stdio(store):
    for line in sys.stdin.buffer:
        answer = handle(line, store)
        if answer is not None:
            print(json.dumps(answer), flush=True)


def http(store, host, port, origins=(), per_minute=300):
    pace = Pace(per_minute)

    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = 'HTTP/1.1', 20
        server_version, sys_version = 'VEA', ''

        def log_message(self, *args):
            """Links are secrets here, so requests are never logged."""

        def reply(self, status, body=b'', mime='application/json', **headers):
            self.send_response(status)
            for key, value in {'Content-Type': mime, 'Content-Length': str(len(body)), 'Cache-Control': 'private, no-store',
                               'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Robots-Tag': 'noindex',
                               **{k.replace('_', '-'): v for k, v in headers.items()}}.items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def allowed(self):
            origin = self.headers.get('Origin')
            return origin is None or origin in origins

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == '/health':
                return self.reply(200, b'{"ok":true}')
            if url.path == '/mcp':
                return self.reply(405, Allow='POST')
            m = re.fullmatch(r'/f/([\w-]{32})/([a-z0-9-]+\.[a-z]+)', url.path, re.A)
            row = store.get(m.group(1)) if m else None
            if not row or row['report']['filename'] != m.group(2):
                return self.reply(404, 'File tidak ada atau sudah kedaluwarsa. / This file has expired or does not exist.'.encode(), 'text/plain; charset=utf-8')
            kind = 'attachment' if url.query == 'download' or m.group(2).endswith('.pptx') else 'inline'
            headers = dict(Content_Disposition=f'{kind}; filename="{m.group(2)}"')
            if m.group(2).endswith('.html'):
                # Generated pages run in an opaque origin without scripts, forms or remote content.
                headers['Content_Security_Policy'] = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; sandbox allow-popups allow-popups-to-escape-sandbox allow-top-navigation-by-user-activation allow-downloads"
            self.reply(200, row['raw'], row['report']['mime'], **headers)

        do_HEAD = do_GET

        def do_POST(self):
            length = self.headers.get('Content-Length', '')
            if not re.fullmatch(r'\d{1,9}', length, re.A) or int(length) > MAX_BODY:
                self.close_connection = True
                return self.reply(413 if length else 411, Connection='close')
            body = self.rfile.read(int(length))
            if urlsplit(self.path).path != '/mcp':
                return self.reply(404)
            if not self.allowed():
                return self.reply(403)
            if self.headers.get_content_type() != 'application/json':
                return self.reply(415)
            if not pace.allow():
                return self.reply(429, Retry_After='60')
            answer = handle(body, store)
            if answer is None:
                return self.reply(202)
            self.reply(200, json.dumps(answer).encode())

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            """A dropped connection must not print addresses or request data."""

    return Server((host, port), Handler)
