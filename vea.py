"""VEA v3. Offline, explicit selection and explicit access to local skill text."""
from __future__ import annotations

import argparse
from bisect import bisect_right
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
if ROOT.name == "scripts" and (ROOT.parent / "assets/catalog.json").is_file():
    ROOT = ROOT.parent / "assets"
if __package__:
    from . import vea_engine as engine, vea_session as session, vea_mcp as mcp
    from . import vea_prompt as prompts
else:
    import vea_engine as engine, vea_session as session, vea_mcp as mcp
    import vea_prompt as prompts
VERSION = engine.VERSION
# Match only the Lab's short, read-only guide request. Never fetch the URL.
SECURITY_SHORTCUT = r"^(?:terapkan (?:https://)?vea\.manef\.dev )?(?:audit (?:security|keamanan)|security audit)$"
RULES = {
    "memory": r"remember|recall|forget|prior (?:session|decision)|my (?:usual|preferences?)|last (?:session|conversation)|memor(?:y|i)|ingat(?:kan)?|lupakan|preferensi(?:ku)?|sesi sebelumnya|keputusan (?:sebelumnya|kemarin)",
    "code-review": SECURITY_SHORTCUT + r"|code review|review (?:my |this |the |a |kode |kodeku )?(?:pr|diff|pull request|patch|code|kode|perubahan)|pull request|audit (?:kode|code)|pr review|find (?:bugs|defects) in",
    "debugging": r"debug(?:ging)?|diagnos(?:e|is|ing)|root cause|crash(?:es|ed)?|traceback|stack trace|(?:test|build|ci|tes|uji) (?:is )?(?:fail\w*|gagal)|failing (?:test|build)|reproduce|penyebab|telusuri (?:bug|error)|(?:fix|perbaiki) (?:the |this )?(?:bug|error)",
    "requirements": r"requirements?|product spec|spec(?:ification|s)?|user stor(?:y|ies)|prd|acceptance criteria|kriteria penerimaan|spesifikasi|kebutuhan (?:produk|fitur)",
    "codebase-map": r"dependency (?:map|graph)|call graph|architecture|entry points?|codebase|map (?:the |this )?(?:repo|flow|dependencies|project)|peta(?:kan)? (?:alur|repo|dependensi|kode)|arsitektur|alur kode|struktur (?:repo|proyek)",
    "ui-audit": r"accessibility|a11y|wcag|ui audit|ux audit|(?:audit|review|evaluate|assess|periksa|cek) (?:my |this |the )?(?:ui|ux|interface|layout|page|landing page|screen|design|form|tampilan|desain)|aksesibilitas|kontras warna",
    "clear-writing": r"rewrite|reword|rephrase|proofread|polish|edit (?:this|the|my|copy)|improve (?:the )?(?:writing|clarity)|tulis ulang|rapi(?:kan|hin)|perjelas|sunting|perbaiki (?:tulisan|kalimat|teks)",
    "concise-output": r"concis\w*|brief(?:ly)?|shorten|summari[sz]e|summary|tl[; ]?dr|ringkas\w*|singkat\w*|padatkan|persingkat|(?:under|within|max|maksimal) \d+ (?:words|kata)",
}
MEMORY_NOUN = re.compile(r"\b(?:memor(?:y|ies)|memori|prior context|riwayat)\b")
MEMORY_ACTION = re.compile(r"\b(?:recall|remember|ingat\w*)\b")
MEMORY_TOKEN = re.compile(r"(?:memor(?:y|ies)|memori|riwayat|recall|remember|ingat\w*)")
MEMORY_SENTENCE = re.compile(r'[.!?;\n]|\b(?:but|tapi|namun)\b')
MEMORY_CLAUSE = re.compile(r'[.!?;\n]|\b(?:but|tapi|namun|with|dengan)\b|,')
MEMORY_TOKENS = re.compile(r"[a-z0-9']+|[^\w\s]|[\n]")
MEMORY_COORD = set((
    'a an the my our your his her their its this that these those it them all any some '
    'private personal persistent local stored saved prior context data file files information '
    'info content details record records '
    'to in into from on off for of with and or dan atau serta plus ke di dari untuk agar yang '
    'saya aku nya please tolong mohon do does did pernah '
    'use using used read reading access accessing save saving store storing write writing '
    'recall remember load loading query search keep log logging fetch retrieve modify update '
    'delete remove clear touch include consult check '
    'baca membaca pakai memakai gunakan menggunakan akses mengakses simpan menyimpan tulis '
    'menulis catat mencatat rekam merekam ingat ingatkan cari mencari ambil mengambil lihat '
    'melihat cek periksa ubah hapus sentuh masukkan'
).split())
MEMORY_NEG_TOKEN = re.compile(engine.ranker.NEG)


def memory_denied(text):
    text = engine.ranker.clean(text)
    # Commas and unknown intermediate list items cannot clear a denial
    # before a literal Memory noun. A new sentence can state a new task.
    if any(MEMORY_NOUN.search(text[neg:end]) for _, end, neg in engine.ranker.clause_spans(text)
           if neg is not None):
        return True
    for sentence in MEMORY_SENTENCE.split(text):
        marker = re.search(engine.ranker.NEG, sentence)
        if marker and MEMORY_NOUN.search(sentence) and (
                MEMORY_NOUN.search(sentence, marker.start()) or re.search(engine.ranker.POST_NEG, sentence)):
            return True
    for clause in MEMORY_CLAUSE.split(text):
        if (MEMORY_NOUN.search(clause) or MEMORY_ACTION.search(clause)) and re.search(
                engine.ranker.NEG, clause):
            return True
    active = False
    for token in MEMORY_TOKENS.findall(text):
        if token in '.!?;\n':
            active = False
        elif token in {'but', 'tapi', 'namun'}:
            active = False
        elif MEMORY_NEG_TOKEN.fullmatch(token):
            active = True
        elif MEMORY_TOKEN.fullmatch(token):
            if active:
                return True
        elif active and token != ',' and token not in MEMORY_COORD:
            active = False
    return False


def catalog():
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))


def select(task, ids, allow, deny, debug=False):
    if len(task) > 32000:
        raise ValueError("Use a short task description (up to 32000 characters).")
    text = engine.ranker.clean(task)
    g = graph()
    selected = list(dict.fromkeys(ids))
    if not selected:
        exact = engine.index(g).get(text)
        if exact:
            selected.append(exact)
        else:
            spans = engine.ranker.clause_spans(text)
            starts = [row[0] for row in spans]
            for name, pattern in RULES.items():
                for match in re.finditer(r"\b(?:" + pattern + r")\b", text):
                    _, _, negated_at = spans[bisect_right(starts, match.start()) - 1]
                    if negated_at is None or negated_at > match.start():
                        selected.append(name)
                        break
            candidates = engine.ranker.intents(g, text)
            # Only a positive request to edit the cut can displace a writing cue.
            if (candidates == ['vea-video-edit'] and 'clear-writing' in selected and
                    engine.ranker.media_match(text)[0] == 'vea-video-edit'):
                selected.remove('clear-writing')
            for candidate in candidates:
                # A named review can accompany a bounded redesign mockup.
                # Neither its qualifier nor a Memory cue should hide the mockup.
                mockup = (candidate == 'reincarnation'
                          and engine.ranker.PROTOTYPE_ONLY.search(engine.ranker.positive(text)))
                if candidate not in selected and (not selected or candidate.startswith('vea-') or mockup):
                    selected.append(candidate)
            # A recipe with a forbidden stage is not a valid plan. Do not
            # silently delete a prerequisite or substitute a different recipe.
            negatives = engine.ranker.exclusions(text)
            denied = engine.ranker.blocked(g, negatives)
            # Preserve a single named public target after removing exclusions.
            # A generic word inside a hyphenated ID must not expand to a recipe.
            if negatives:
                name = engine.ranker.positive(text)
                direct = engine.index(g).get(name)
                if direct and direct != 'memory':
                    selected = [] if name in engine.mode_aliases(g[direct]) else [direct]
            if selected and negatives:
                selected = [key for key in selected if key not in denied]
            elif (not selected and not engine.ranker.prototype_limited(requested := engine.ranker.positive(text))
                  and engine.ranker.media_match(requested)[0] != ''):
                try:
                    recipe=engine.suggest(requested)
                except ValueError:
                    pass
                else:
                    public=engine.plan(g,recipe,profile='core')
                    stages=[k for group in public['stages'] for k in group]
                    # Do not fill an unfamiliar constraint with a whole
                    # inferred recipe. Explicitly named public skills remain
                    # available through the normal selection path.
                    if (denied.isdisjoint(stages) and len(negatives) <= 16 and
                            all(engine.ranker.blocked(g, [clause]) for clause in negatives)):
                        selected=stages
    private = "memory" in selected
    blocked = bool(deny) or memory_denied(text)
    state = "denied" if blocked else "unused"
    if private:
        if blocked or not allow:
            selected.remove("memory")
            if not blocked:
                state = "ask"
        else:
            state = "allowed"
    result = {"selected_ids": selected, "memory": state}
    if debug:
        result["method"] = "explicit" if ids else "en-id-phrase-match"
        result["version"] = VERSION
    return result


def read_verified(entry):
    path = (ROOT / entry["path"]).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Invalid asset path")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError("Asset checksum mismatch. Restore the pinned version.")
    return raw.decode("utf8")


def materialize(names, model, refs, provider='', modes=None):
    index = catalog()
    rows = []
    if refs and len(names) != 1:
        raise ValueError("Use --ref with exactly one permitted skill.")
    for name in names:
        item = index[name]
        extra = list(refs) + (modes or {}).get(name, [])
        # A standalone mockup brief must work offline, including the two study
        # sheets. The ordinary redesign guide keeps its references on demand.
        if name == "reincarnation" and "prototype-only.md" in extra:
            extra.extend(("award-studies.md", "concept-exploration.md"))
        if model:
            extra.extend(item.get("fallback", []))
            extra.extend(item.get("profiles", {}).get(model, []))
        loaded = []
        for key in dict.fromkeys(extra):
            if key not in item["references"]:
                raise ValueError("Unknown reference for " + name)
            loaded.append({"name": key, "content": read_verified(item["references"][key])})
        rows.append({"skill_id": name, "content": read_verified(item), "loaded_references": loaded})
    # One host reminder per load. Do not attach it to withheld or empty results.
    if rows and provider:
        rows[-1]['loaded_references'].append(dict(name='provider-guidance',content=prompts.GUIDANCE[provider]))
    if rows and model in engine.BATCH_GUIDANCE:
        rows[-1]['loaded_references'].append(dict(name='batch-check',content=engine.BATCH_GUIDANCE[model]))
    return rows


def graph():
    g=json.loads((ROOT/'graph.json').read_text(encoding='utf8'))
    for k,item in catalog().items():
        row=g[k]
        row.update(description=item['description'],sha256=item['sha256'],cost=item['cost'],
                   references={n:r['sha256'] for n,r in item['references'].items()},quality=None)
        def extra(keys):
            return sum(item['references'][n]['cost'] for n in keys)
        base=extra(item.get('fallback',[]))
        if base:
            row['fallback_cost']=base
        if 'profiles' in item:
            row['guidance']={m:base+extra(keys) for m,keys in item['profiles'].items()}
    return g


def install(g,args):
    import tempfile
    import shutil
    pack=args.pack
    names=engine.lookup(g,pack=pack) if pack else [engine.resolve(g,x) for x in args.names]
    names=sorted(set(names))
    if not names or (pack and args.names):
        raise ValueError('Choose skill IDs or a valid --pack')
    if 'memory' in names and not args.allow_memory:
        raise ValueError('Memory withheld')
    target=Path(args.to)
    source=ROOT.parent if ROOT.name=='assets' else ROOT
    index=catalog()
    for k in names:
        dest=target/k
        if dest.exists() or dest.is_symlink():
            if args.cmd!='update' or not (dest/'.vea.json').is_file() or dest.is_symlink():
                raise ValueError('Destination already exists. Choose a clean directory.')
            previous=json.loads((dest/'.vea.json').read_text())
            if previous!=fingerprint(dest):
                raise ValueError('Local edits detected. Choose a clean directory.')
    target.mkdir(parents=True,exist_ok=True)
    for k in names:
        with tempfile.TemporaryDirectory(dir=target) as tmp:
            stage=Path(tmp)/k
            stage.mkdir()
            item=index[k]
            for name,row in [('SKILL.md',item),*[(f'references/{n}',r) for n,r in item['references'].items()]]:
                p=stage/name
                p.parent.mkdir(exist_ok=True)
                p.write_bytes(read_verified(row).encode())
            for filename in ['LICENSE','NOTICE','LICENSE-APACHE-2.0']:
                shutil.copyfile(source/filename,stage/filename)
            for filename in ['NOTICE','LICENSE']:
                src=source/('legal' if ROOT.name=='assets' else 'skills')/k/filename
                if src.is_file():
                    shutil.copyfile(src,stage/('UPSTREAM-'+filename))
            (stage/'.vea.json').write_text(json.dumps(fingerprint(stage),sort_keys=True))
            dest=target/k
            old=Path(tmp)/'old'
            if dest.exists():
                dest.rename(old)
            try:
                stage.rename(dest)
            except OSError:
                if old.exists():
                    old.rename(dest)
                raise
    return {'installed':names,'version':VERSION}


def fingerprint(folder):
    result={}
    for item in sorted(folder.rglob('*')):
        if item.is_symlink():
            raise ValueError('Unexpected link')
        if item.is_file() and item!=folder/'.vea.json':
            result[item.relative_to(folder).as_posix()]=hashlib.sha256(item.read_bytes()).hexdigest()
    return result


def configure(sub):
    q=sub.add_parser('agents',allow_abbrev=False,help='Share one agent, such as SEO, between projects')
    act=q.add_subparsers(dest='action')
    act.add_parser('list',help='Show the agents')
    act.add_parser('show',help='Print one complete agent to paste anywhere').add_argument('name')
    w=act.add_parser('add',allow_abbrev=False,help='Give a project an agent. Preview unless --apply')
    w.add_argument('name')
    w.add_argument('--project',required=True,help='Short project ID, such as toko-kopi')
    w.add_argument('--hub',default='',help='Folder that holds the shared cores and project contexts')
    w.add_argument('--repo',default='',help='Project folder that receives the pointer')
    w.add_argument('--app',choices=['claude','opencode','other'],default='claude')
    w.add_argument('--charter',default='',help='Markdown file for an agent of your own')
    w.add_argument('--apply',action='store_true')
    w=act.add_parser('update',allow_abbrev=False,help='Refresh the shared cores. Preview unless --apply')
    w.add_argument('names',nargs='*')
    w.add_argument('--hub',required=True)
    w.add_argument('--apply',action='store_true')
    act.add_parser('check',help='Find old cores, missing files and copied text').add_argument('--hub',required=True)
    q=sub.add_parser('prompt',allow_abbrev=False,help='Print a reusable prompt for one public skill')
    q.add_argument('name')
    prompts.provider_options(q)
    q.add_argument('--model',default='',help='Exact local profile key')
    q.add_argument('--format',choices=['html','json','srt'])
    q.add_argument('--json',action='store_true',help='Separate stable instructions and editable input')
    q=sub.add_parser('examples',help='Show worked examples in English and Indonesian')
    q.add_argument('recipe',nargs='?',choices=[k for k in engine.RECIPES if k!='custom'])
    q.add_argument('--json',action='store_true')
    q=sub.add_parser('mcp',help='Stdio MCP server. Read-only unless --make is given')
    q.add_argument('--compact',action='store_true')
    q.add_argument('--make',action='store_true',help='Serve the tools that write finished files to --out')
    q.add_argument('--out',default='vea-output')
    q=sub.add_parser('make',allow_abbrev=False,help='Make a finished invoice, landing page or pitch deck')
    q.add_argument('name',nargs='?',help='Omit to list the deliverables')
    q.add_argument('--guide',action='store_true',help='Print the rules, fields and an example')
    q.add_argument('--spec',help='JSON file with the content, or - for stdin')
    q.add_argument('--out',default='vea-output',help='Folder for the finished file')
    q=sub.add_parser('serve',allow_abbrev=False,help='Host the file-making MCP server over HTTP. Receives user content')
    q.add_argument('--host',default='127.0.0.1')
    q.add_argument('--port',type=int,default=8787)
    q.add_argument('--public-url',help='Address that users open, such as https://make.example')
    q.add_argument('--ttl-hours',type=float,default=24)
    q.add_argument('--per-minute',type=int,default=300,help='MCP requests per minute for all callers together')
    q.add_argument('--allow-origin',action='append',default=[],help='Browser origin that may call /mcp')
    q=sub.add_parser('validate',help='Check local HTML, JSON, SRT or a video plan without executing it')
    q.add_argument('file')
    q.add_argument('--format',choices=['html','json','srt','video-plan'])
    q=sub.add_parser('adapt',allow_abbrev=False,help='Choose minimal guides for one raw output')
    q.add_argument('task',nargs='?',default='')
    q.add_argument('--format',choices=['html','json','srt'],required=True)
    q.add_argument('--skill',action='append',default=[])
    q.add_argument('--exclude',action='append',default=[])
    q.add_argument('--budget',type=int)
    q.add_argument('--context',type=int,default=128000)
    q.add_argument('--model',default='')
    prompts.provider_options(q)
    q.add_argument('--state')
    sub.add_parser('ptc',help='Emit programmatic tool definitions for a compatible host')
    sub.add_parser('dispatch',help='Run one public tool call from a JSON object on stdin')
    q=sub.add_parser('check',help='Show the output and acceptance check of one public guide')
    q.add_argument('name')
    q=sub.add_parser('search',help='Find public skills in English or Indonesian')
    q.add_argument('--explain',action='store_true')
    q.add_argument('--omit', action='append', metavar='ID', default=[],
                   help='Never show this ID or alias in search results. Repeat for more IDs.')
    q.add_argument('query')
    sub.add_parser('info').add_argument('name')
    for name in ['install','update']:
        q=sub.add_parser(name,allow_abbrev=False)
        q.add_argument('names',nargs='*')
        q.add_argument('--pack')
        q.add_argument('--to',required=True)
        q.add_argument('--allow-memory',action='store_true')
    for cmd in ('plan','start'):
        q=sub.add_parser(cmd,allow_abbrev=False,help='Show a short workflow' if cmd=='start' else 'Return the complete plan')
        plan_flags(q)
        if cmd=='start':
            q.add_argument('--json',action='store_true')
            q.add_argument('--stage',type=int,default=0)
            q.add_argument('--window',type=int)
            q.add_argument('--plan-id')
            q.add_argument('--silent',action='store_true')
    progress_flags(sub)


def plan_flags(q):
    prompts.provider_options(q)
    q.add_argument('--profile',choices=['core','balanced','full'],default='balanced')
    q.add_argument('task',nargs='?',default='')
    q.add_argument('--recipe',choices=engine.RECIPES)
    q.add_argument('--skill',action='append',default=[])
    q.add_argument('--exclude',action='append',default=[])
    q.add_argument('--renderer',choices=['code','generate','auto'],default='auto')
    q.add_argument('--budget',type=int)
    q.add_argument('--context',type=int,default=128000)
    q.add_argument('--model',default='')
    q.add_argument('--allow-memory',action='store_true')
    q.add_argument('--no-memory',action='store_true')
    q.add_argument('--state')
    q.add_argument('--reuse')
    q.add_argument('--input-id',default='')


def progress_flags(sub):
    for name in ('next','resume','verify','repair','finish'):
        q=sub.add_parser(name,allow_abbrev=False)
        q.add_argument('--state',required=True)
        if name=='next':
            q.add_argument('--load',action='store_true')
            q.add_argument('--model',default='')
            prompts.provider_options(q)
            q.add_argument('--allow-memory',action='store_true')
        if name=='verify':
            q.add_argument('step')
            q.add_argument('--artifact')
            q.add_argument('--fail',action='store_true')
            q.add_argument('--score',type=int)
        if name=='repair':
            q.add_argument('--target')


def resolve_start(g,a):
    if len(a.task)>4096:
        raise ValueError('Use a short task description (up to 4096 characters).')
    text=engine.ranker.clean(a.task)
    if len(text)>4096:
        raise ValueError('Use a short task description (up to 4096 characters).')
    if text in engine.RECIPES and (not a.recipe or a.recipe==text):
        a.recipe=text
        if getattr(a,'cmd','start')=='start':
            a.task=''
    elif not a.skill and not a.recipe and re.fullmatch(SECURITY_SHORTCUT, text):
        a.skill.append("code-review")
    elif text and text in engine.index(g):
        a.skill.append(text)
    elif text:
        working,had_silent=engine.ranker.strip_silent(text)
        if re.search(engine.ranker.NEG,working):
            raise ValueError('Unsupported negation. Use --exclude/--skill or structured flags.')
        matches=[k for k,v in engine.PATTERNS.items() if re.search(r'\b(?:'+v+r')\b',working)]
        # Distinguish "copy for a website" from "a website with copy".
        if 'website' in matches and 'copy' in matches:
            matches.remove('website' if re.search(r'\b(?:copywriting|page copy) (?:untuk|for)\b',working) else 'copy')
        if 'redesign' in matches and 'website' in matches:
            matches.remove('website')
        hits=engine.ranker.intents(g,working)
        # Website is the subject of this bounded mockup, not a build request.
        if not a.recipe and (engine.ranker.prototype_limited(working) or
                ('reincarnation' in hits and engine.ranker.PROTOTYPE_ONLY.search(working))):
            matches=[m for m in matches if m not in ('website', 'redesign')]
        # A qualifier such as "with captions" should not turn an explainer
        # into a product demo. Inspect the initial deliverable independently.
        first_clause = engine.ranker.CLAUSE.split(working, maxsplit=1)[0]
        focus, _ = engine.ranker.media_match(first_clause)
        if not a.recipe and focus is not None and focus != 'vea-video-product':
            matches=[key for key in matches if key not in ('video','localize')]
            if focus == 'ui-audit' and matches == ['website']:
                matches=[]
        # Specific edit requests take precedence over generic media nouns.
        new_video=re.search(r'\b(?:buat|buatkan|bikin|create|make|build) (?:a )?video\b',working)
        if matches==['video'] and not new_video and any(k.startswith('vea-video-') and k!='vea-video-product' for k in hits):
            matches=[]
        if 'shorts' in matches and 'video' in matches:
            matches.remove('video')
        if not a.recipe and len(matches)>1:
            raise ValueError('Several recipes match. Use --recipe plus --skill for additional work.')
        if a.recipe and a.recipe!='custom' and matches and a.recipe not in matches:
            raise ValueError('Task conflicts with the selected recipe. Use --skill or --exclude.')
        a.recipe=a.recipe or (matches[0] if matches else 'custom')
        code_request=bool(re.search(r'\b(?:pakai|dengan|using|in|with) (?:kode|code)\b',working))
        gen_request=bool(re.search(r'\b(?:text to video|video generation|generate video)\b',working))
        if code_request and gen_request:
            raise ValueError('Renderer conflicts with requested video style. Use --renderer with --skill.')
        if code_request:
            if a.renderer=='generate':
                raise ValueError('Renderer conflicts with requested code animation')
            a.renderer='code'
        elif gen_request:
            if a.renderer=='code':
                raise ValueError('Renderer conflicts with requested generated video')
            a.renderer='generate'
        if a.recipe == 'custom' and 'vea-video-storyboard' in hits and a.renderer != 'auto':
            hits.append('vea-code-animation' if a.renderer == 'code' else 'vea-video-generate')
        if focus in ('vea-code-animation','vea-video-ffmpeg') and a.recipe == 'custom':
            hits.append('vea-video-storyboard')
        if had_silent:
            video_context=a.recipe=='video' or any(
                engine.resolve(g,x).startswith('vea-video-') for x in [*a.skill,*hits])
            if not video_context:
                raise ValueError('Silent video options need a video recipe or video skill. Use --exclude/--skill or structured flags.')
            a.silent=True
        if getattr(a,'silent',False) and any(
                engine.resolve(g,x) in {'vea-video-voice','vea-audio-sfx'} for x in [*a.skill,*hits]):
            raise ValueError('Silent video conflicts with voice or sound effects. Use --exclude/--skill or structured flags.')
        a.skill.extend(hits)
    a.recipe=a.recipe or 'custom'
    if getattr(a,'silent',False):
        if a.recipe not in ('video','custom') and not any(
                engine.resolve(g,x).startswith('vea-video-') for x in a.skill):
            raise ValueError('Silent video options need a video recipe or video skill. Use --exclude/--skill or structured flags.')
        a.exclude.extend(['video-voice','audio-sfx'])
    if a.recipe=='custom' and not a.skill:
        raise ValueError('No clear workflow. Try vea search or specify --skill.')
    stage=getattr(a,'stage',0)
    window=getattr(a,'window',None)
    if stage<0 or (window is not None and (window<1 or not stage)):
        raise ValueError('Choose --stage 1 or higher with a positive --window.')
    if (a.model or a.provider) and stage:
        raise ValueError('Use --state and next --load for model or provider guidance.')


def short_plan(g,p,model='',provider=''):
    lines=[f"{p['recipe']} · {len(p['dependencies'])} skills · ~{p['estimated_tokens']} tokens"]
    for i,group in enumerate(p['stages'],1):
        lines.append(f"{i:2}. "+' + '.join(k.removeprefix('vea-') for k in group))
    lines.append("First output: "+', '.join(g[k]['output'] for k in p['stages'][0]))
    if 'memory' not in p['stages'][0]:
        import shlex
        cmd=['vea'] if __package__ else ['python3',sys.argv[0]]
        if model:
            cmd+=['load','--model',model]
        else:
            cmd.append('load')
        if provider:
            cmd+=['--provider',provider]
        lines.append("Load first: "+shlex.join(cmd+[x for k in p['stages'][0] for x in ('--skill',k)]))
    return '\n'.join(lines)


def workflow(g,a):
    note=prompts.GUIDANCE.get(getattr(a,'provider',''),'')
    if a.cmd=='prompt':
        key=engine.resolve(g,a.name)
        if key=='memory':
            raise ValueError('Memory is local only. Use an explicitly authorized local Memory load.')
        refs, fmt, output = [], a.format, g[key]['output']
        ref = engine.mode_aliases(g[key]).get(a.name)
        if ref and key == 'vea-write-storytelling':
            refs = [ref]
            output = 'Story, script, rewrite or beat sheet as requested. Keep clean copy free of planning notes.'
        elif ref and key == 'reincarnation':
            if fmt and fmt != 'html':
                raise ValueError('The prototype requires HTML. Use --format html or omit --format.')
            refs = [ref]
            fmt = 'html'
        row=materialize([key],a.model,refs,a.provider)[0]
        return prompts.template(row,output,a.provider,fmt,a.model)
    if a.cmd=='adapt':
        if __package__:
            from .vea_adapt import prepare
        else:
            from vea_adapt import prepare
        result=prepare(g,a,note)
        if a.state:
            session.save(a.state,session.init(result['plan']),True)
        return result
    if a.cmd=='validate':
        if __package__:
            from .vea_validate import inspect
        else:
            from vea_validate import inspect
        return inspect(a.file,a.format)
    if a.cmd=='info':
        return g[engine.resolve(g,a.name)]
    if a.cmd=='check':
        key=engine.resolve(g,a.name)
        if key=='memory':
            raise ValueError('Use an explicitly authorized local Memory load')
        return engine.check(g,key,read_verified(catalog()[key]))
    if a.cmd=='search':
        index = engine.index(g)
        if any(name not in index for name in a.omit):
            raise ValueError('Unknown --omit ID. Use vea list --ids.')
        denied = {index[name] for name in a.omit}
        if a.explain:
            k=index.get(a.query.strip().lower())
            if k:
                return [dict(skill=k,exact=True)] if k!='memory' and k not in denied else []
            return [row for row in engine.ranker.rank(g,a.query) if row['skill'] not in denied]
        return {k:g[k]['description'] for k in engine.lookup(g,a.query) if k not in denied}
    if a.cmd in ('install','update'):
        return install(g,a)
    if a.cmd in ('plan','start'):
        resolve_start(g,a)
        recipe=a.recipe or (engine.suggest(a.task) if a.task else 'custom')
        if a.task and any(engine.resolve(g,x)=='memory' for x in a.skill):
            raise ValueError('Use a structured local request for Memory without free text')
        if a.reuse and not (a.input_id and a.state):
            raise ValueError('Reuse needs --input-id and --state')
        p=engine.plan(g,recipe,a.skill,a.exclude,a.context,a.budget,a.model,a.renderer,
                      a.allow_memory,a.no_memory,[a.input_id,a.task] if a.input_id or a.task else '',
                      profile=a.profile,provider_note=note)
        if a.cmd=='start':
            if a.stage and a.state:
                raise ValueError('Use next --load with saved state or --stage for a one-off read.')
            if a.stage or a.plan_id is not None:
                assets=catalog()
                return engine.deliver(g,p,a.stage,lambda k:read_verified(assets[k]),a.window,prior=a.plan_id)
        if a.state:
            s=session.init(p)
            if a.reuse:
                session.reuse(s,session.read(a.reuse,g))
            session.save(a.state,s,True)
            return dict(p,reused=sorted(s['done']))
        return p
    s=session.read(a.state,g)
    if a.cmd in ('next','resume'):
        status=session.status(s)
        if getattr(a,'load',False) and status['next']:
            if engine.model_hash(a.model,note)!=s['plan']['model_hash']:
                raise ValueError('Supply the model key and provider used when planning')
            if 'memory' in status['next'] and not a.allow_memory:
                raise ValueError('Memory needs explicit local permission')
            status['skills']=materialize(status['next'],a.model,[],a.provider)
            contract=s['plan'].get('delivery',{})
            if contract.get('step') in status['next']:
                if __package__:
                    from .vea_adapt import instruction
                else:
                    from vea_adapt import instruction
                refs=status['skills'][-1]['loaded_references']
                refs.append(dict(name='raw-delivery',content=instruction(contract['format'],a.model)))
        return status
    extra={}
    if a.cmd=='verify':
        step=engine.resolve(g,a.step)
        session.verify(s,step,a.artifact,a.fail,a.score)
        if not a.fail and 'validation' in s['done'][step]:
            extra['validation']=s['done'][step]['validation']
    if a.cmd=='repair':
        target=engine.resolve(g,a.target) if a.target else None
        extra['invalidated']=session.repair(s,target,g)
    if a.cmd=='finish':
        if session.status(s)['status']!='verified':
            raise ValueError('Verify all steps first')
        s['finished']=True
    session.save(a.state,s)
    return dict(session.status(s),**extra)


def maker_command(a):
    if __package__:
        from . import maker
        from .maker import server
    else:
        import maker
        from maker import server
    if a.cmd=='mcp':
        if a.compact:
            raise ValueError('Choose --compact or --make')
        server.stdio(server.Folder(a.out))
        return 0
    if a.cmd=='serve':
        if not 0<a.ttl_hours*3600<=server.MAX_TTL:
            raise ValueError('Keep files for more than 0 and at most 168 hours')
        if not 1<=a.per_minute<=100000:
            raise ValueError('Allow 1–100000 requests per minute')
        base=a.public_url or f'http://{a.host}:{a.port}'
        if not re.fullmatch(r'https?://[^\s/?#]+(?:/[^\s?#]*)?',base):
            raise ValueError('Use a public URL without a query, such as https://make.example')
        with server.http(server.Memory(base,a.ttl_hours*3600),a.host,a.port,a.allow_origin,a.per_minute) as web:
            print(f'VEA MCP: {base.rstrip("/")}/mcp',flush=True)
            try:
                web.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    if not a.name:
        for name,text in maker.menu().items():
            print(f'- {name}: {text}')
        return 0
    if a.guide:
        print(maker.guide(a.name),end='')
        return 0
    if not a.spec:
        raise ValueError('Add --spec FILE, or --guide to see the fields')
    text=sys.stdin.read(maker.MAX_SPEC+1) if a.spec=='-' else Path(a.spec).read_text(encoding='utf8')
    try:
        raw,report=maker.make(a.name,json.loads(text))
    except maker.Rejected as error:
        print(json.dumps(dict(made=False,problems=error.problems),ensure_ascii=False,indent=2),file=sys.stderr)
        return 2
    print(json.dumps(dict(made=True,**server.Folder(a.out).put(a.name,None,raw,report),**report),ensure_ascii=False,indent=2))
    return 0


def agents_command(a):
    if __package__:
        from . import vea_agents as agents
    else:
        import vea_agents as agents
    if a.action in (None,'list'):
        for key,row in agents.team().items():
            print(f"- {key}: {row['mission']}")
        return 0
    if a.action=='show':
        print(agents.published(a.name),end='')
        return 0
    if a.action=='add':
        result=agents.add(a.name,a.project,read_verified,a.hub,a.repo,a.app,a.charter,a.apply)
    elif a.action=='update':
        result=agents.update(a.names,read_verified,a.hub,a.apply)
    else:
        result=agents.inspect(read_verified,a.hub)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result.get('writes') and not result['applied']:
        print('Preview only. Nothing was written. Add --apply to write these files.',file=sys.stderr)
    return 1 if result.get('problems') else 0


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    g=graph()
    names=engine.index(g)
    if len(argv)>=2 and argv[0] not in ("start","plan","search","check","info","route") and 'vea-'+'-'.join(argv[:2]) in names:
        argv=['load','--skill','vea-'+'-'.join(argv[:2]),*argv[2:]]
    p = argparse.ArgumentParser(description="VEA • Local agent skills")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    configure(sub)
    menu=sub.add_parser("list")
    menu.add_argument('pack',nargs='?',default='')
    menu.add_argument("--ids", action="store_true")
    feedback = sub.add_parser("feedback", help="Opt-in local outcome logging")
    feedback.add_argument("--skill", choices=names, required=True)
    feedback.add_argument("--result", choices=["helpful", "missed", "unhelpful"], required=True)
    feedback.add_argument("--source", choices=["human", "agent"], required=True)
    for name in ("route", "load", "run"):
        q = sub.add_parser(name, allow_abbrev=False, help={"run":"Print explicitly selected instructions for a task", "route":"Experimental suggestions only", "load":"Print named skills"}[name])
        if name == "load":
            q.add_argument("--mode", choices=engine.MOTION_MODES,
                           help="For video-motion or video-product only. Get a short cue or one guided card.")
            q.add_argument("--brief", help="Optional local brief for --mode, kept verbatim")
        else:
            q.add_argument("task", nargs="?", default="")
            q.add_argument("--task", dest="query")
        q.add_argument("--skill", action="append", choices=names, required=name!="route", default=[])
        q.add_argument("--allow-memory", action="store_true", help="Only after explicit human permission")
        q.add_argument("--no-memory", action="store_true")
        q.add_argument("--json", action="store_true")
        q.add_argument("--debug", action="store_true")
        if name != "route":
            prompts.provider_options(q)
            q.add_argument("--model", help="Exact local profile key")
            q.add_argument("--ref", "--include-reference", action="append", default=[])
    args = p.parse_args(argv)
    if args.cmd=='examples':
        if __package__:
            from .vea_cases import CASES
        else:
            from vea_cases import CASES
        if args.json:
            print(json.dumps(CASES[args.recipe] if args.recipe else CASES,ensure_ascii=False))
        elif args.recipe:
            row=CASES[args.recipe]
            print('\n\n'.join(row[k] for k in ('title','brief','prompt_id','sample','check','command')))
        else:
            for key,row in CASES.items():
                print(f"{key:12} {row['title']}")
        return 0
    if args.cmd=='agents':
        return agents_command(args)
    if args.cmd in ('make','serve') or (args.cmd=='mcp' and args.make):
        return maker_command(args)
    if args.cmd=='ptc':
        print(json.dumps(mcp.ptc_definitions()))
        return 0
    if args.cmd in ('mcp','dispatch'):
        assets=catalog()
        def loader(k):
            if k=='memory':
                raise ValueError('Memory is local only')
            return read_verified(assets[k])
        if args.cmd=='dispatch':
            data=sys.stdin.buffer.read(16385)
            if len(data)>16384:
                raise ValueError('Input exceeds 16 KiB')
            value=json.loads(data)
            if not isinstance(value,dict) or set(value)!={'name','input'}:
                raise ValueError('Expected name and input')
            print(json.dumps(mcp.call(value['name'],value['input'],g,loader,True),sort_keys=True))
            return 0
        mcp.stdio(g,loader,args.compact)
        return 0
    if args.cmd not in ('list','feedback','route','run','load'):
        result=workflow(g,args)
        if args.cmd=='prompt' and not args.json:
            print(result['instructions']+'\n\n'+result['input'])
        elif args.cmd=='start' and not args.json and 'dependencies' in result:
            print(short_plan(g,result,args.model,args.provider))
        else:
            print(json.dumps(result,sort_keys=args.cmd not in ('adapt','next'),ensure_ascii=False))
        return 0
    if args.cmd == "load" and (args.mode or args.brief is not None):
        if not args.mode or len(args.skill) != 1 or args.ref or args.provider or args.model:
            p.error("Use --mode with one video skill and no extra reference or profile.")
        if args.brief is not None and not args.brief.strip():
            p.error("Supply a non-empty brief.")
        key = names[args.skill[0]]
        guide = engine.motion_guide(key, args.mode, lambda k: read_verified(catalog()[k]))
        if args.json:
            result = dict(selected_ids=[key], memory="unused", mode=engine.MOTION_MODES[args.mode],
                          evidence="plan_only", skills=[dict(skill_id=key, content=guide, loaded_references=[])])
            if args.brief is not None:
                result["brief"] = args.brief
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(guide)
            if args.brief is not None:
                print(args.brief)
        return 0
    if args.cmd == "list":
        keys=engine.lookup(g,pack=args.pack)
        if not keys:
            p.error('Unknown pack')
        if args.ids:
            print("\n".join(keys))
        else:
            for name in keys:
                row=g[name]
                print(f"- {name}: {row['description']}")
        return 0
    if args.cmd == "feedback":
        args.skill=names[args.skill]
        path = Path.home() / ".vea" / "feedback.jsonl"
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with path.open("a", encoding="utf8") as f:
            print(json.dumps({"skill":args.skill,"result":args.result,"source":args.source}), file=f)
        return 0
    if getattr(args,"query",None) is not None and args.task:
        p.error("Supply only one task.")
    task = getattr(args, "query", None) or getattr(args, "task", "")
    if task == "-":
        task = sys.stdin.read(32001)
    if not args.skill and not task.strip():
        p.error("Supply a task, '-' for stdin or --skill ID.")
    # Match a trusted, explicit --skill argument, never text inside the brief.
    modes = {}
    if args.cmd in ('load', 'run'):
        for alias in args.skill:
            key = names[alias]
            ref = engine.mode_aliases(g[key]).get(alias)
            if ref:
                modes.setdefault(key, []).append(ref)
    args.skill=[names[x] for x in args.skill]
    result = select(task, args.skill, args.allow_memory, args.no_memory, args.debug)
    if args.cmd != "route":
        result["skills"] = materialize(result["selected_ids"], args.model, args.ref, args.provider, modes)
    if args.json or args.cmd == "route" or args.debug:
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    else:
        if result["memory"] == "ask":
            print("Memory withheld. Ask the user for permission.", file=sys.stderr)
        for row in result["skills"]:
            print(row["content"])
            for ref in row["loaded_references"]:
                print(ref["content"])
    return 3 if args.cmd=="load" and "memory" in args.skill and result["memory"]!="allowed" else 0


def cli():
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RecursionError) as exc:
        if sys.argv[1:2] in (['validate'],['verify']):
            reason='File unavailable' if isinstance(exc,OSError) else 'Invalid encoding' if isinstance(exc,UnicodeError) else str(exc)
            print(json.dumps(dict(passed=False,error=reason)), file=sys.stderr)
        else:
            print("VEA:", exc, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
