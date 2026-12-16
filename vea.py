"""VEA v3. Offline, explicit selection and explicit access to local skill text."""
from __future__ import annotations

import argparse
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
else:
    import vea_engine as engine, vea_session as session, vea_mcp as mcp
VERSION = engine.VERSION
RULES = {
    "memory": r"remember|recall|forget|prior (?:session|decision)|my (?:usual|preferences?)|last (?:session|conversation)|memor(?:y|i)|ingat(?:kan)?|lupakan|preferensi(?:ku)?|sesi sebelumnya|keputusan (?:sebelumnya|kemarin)",
    "code-review": r"code review|review (?:my |this |the |a |kode |kodeku )?(?:pr|diff|pull request|patch|code|kode|perubahan)|pull request|audit (?:kode|code)|pr review|find (?:bugs|defects) in",
    "debugging": r"debug(?:ging)?|diagnos(?:e|is|ing)|root cause|crash(?:es|ed)?|traceback|stack trace|(?:test|build|ci|tes|uji) (?:is )?(?:fail\w*|gagal)|failing (?:test|build)|reproduce|penyebab|telusuri (?:bug|error)|(?:fix|perbaiki) (?:the |this )?(?:bug|error)",
    "requirements": r"requirements?|product spec|spec(?:ification|s)?|user stor(?:y|ies)|prd|acceptance criteria|kriteria penerimaan|spesifikasi|kebutuhan (?:produk|fitur)",
    "codebase-map": r"dependency (?:map|graph)|call graph|architecture|entry points?|codebase|map (?:the |this )?(?:repo|flow|dependencies|project)|peta(?:kan)? (?:alur|repo|dependensi|kode)|arsitektur|alur kode|struktur (?:repo|proyek)",
    "ui-audit": r"accessibility|a11y|wcag|ui audit|ux audit|(?:audit|review|evaluate|assess|periksa|cek) (?:my |this |the )?(?:ui|ux|interface|layout|page|landing page|screen|design|form|tampilan|desain)|aksesibilitas|kontras warna",
    "clear-writing": r"rewrite|reword|rephrase|proofread|polish|edit (?:this|the|my|copy)|improve (?:the )?(?:writing|clarity)|tulis ulang|rapi(?:kan|hin)|perjelas|sunting|perbaiki (?:tulisan|kalimat|teks)",
    "concise-output": r"concis\w*|brief(?:ly)?|shorten|summari[sz]e|summary|tl[; ]?dr|ringkas\w*|singkat\w*|padatkan|persingkat|(?:under|within|max|maksimal) \d+ (?:words|kata)",
}
DENY = r"(?:no|without|never use|avoid|do not (?:use|read|access)|don't (?:use|read|access)|tanpa|jangan (?:pakai|baca|akses|gunakan|ingat)|do not recall|never recall) (?:(?:my|private|personal|persistent|the|any|stored|saved|prior) ){0,5}(?:memory|memori|prior context|riwayat)"
NEGATIVE = r"(?:do not|don't|skip|without|no|jangan|tanpa|tidak perlu)(?: a| any| the| perlu| lakukan)? $"


def catalog():
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))


def select(task, ids, allow, deny, debug=False):
    text = " ".join(task.lower().replace("’", "\x27").split())
    if len(text) > 32000:
        raise ValueError("Use a short task description (up to 32000 characters).")
    selected = list(dict.fromkeys(ids))
    if not selected:
        for name, pattern in RULES.items():
            for match in re.finditer(r"\b(?:" + pattern + r")\b", text):
                if not re.search(NEGATIVE, text[max(0, match.start()-32):match.start()]):
                    selected.append(name)
                    break
    private = "memory" in selected
    blocked = deny or bool(re.search(r"\b(?:" + DENY + r")\b", text))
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


def materialize(names, model, refs):
    index = catalog()
    rows = []
    if refs and len(names) != 1:
        raise ValueError("Use --ref with exactly one permitted skill.")
    for name in names:
        item = index[name]
        extra = list(refs)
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
    q=sub.add_parser('examples',help='Show worked examples in English and Indonesian')
    q.add_argument('recipe',nargs='?',choices=[k for k in engine.RECIPES if k!='custom'])
    q.add_argument('--json',action='store_true')
    sub.add_parser('mcp',help='Read-only stdio MCP server').add_argument('--compact',action='store_true')
    sub.add_parser('ptc',help='Emit programmatic tool definitions for a compatible host')
    sub.add_parser('dispatch',help='Run one public tool call from a JSON object on stdin')
    q=sub.add_parser('search')
    q.add_argument('query')
    sub.add_parser('info').add_argument('name')
    for name in ['install','update']:
        q=sub.add_parser(name,allow_abbrev=False)
        q.add_argument('names',nargs='*')
        q.add_argument('--pack')
        q.add_argument('--to',required=True)
        q.add_argument('--allow-memory',action='store_true')
    q=sub.add_parser('plan',allow_abbrev=False)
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
    for name in ('next','resume','verify','repair','finish'):
        q=sub.add_parser(name,allow_abbrev=False)
        q.add_argument('--state',required=True)
        if name=='verify':
            q.add_argument('step')
            q.add_argument('--artifact')
            q.add_argument('--fail',action='store_true')
            q.add_argument('--score',type=int)
        if name=='repair':
            q.add_argument('--target')


def workflow(g,a):
    if a.cmd=='info':
        return g[engine.resolve(g,a.name)]
    if a.cmd=='search':
        return {k:g[k]['description'] for k in engine.lookup(g,a.query)}
    if a.cmd in ('install','update'):
        return install(g,a)
    if a.cmd=='plan':
        recipe=a.recipe or (engine.suggest(a.task) if a.task else 'custom')
        if a.task and any(engine.resolve(g,x)=='memory' for x in a.skill):
            raise ValueError('Use a structured local request for Memory without free text')
        if a.reuse and not (a.input_id and a.state):
            raise ValueError('Reuse needs --input-id and --state')
        p=engine.plan(g,recipe,a.skill,a.exclude,a.context,a.budget,a.model,a.renderer,
                      a.allow_memory,a.no_memory,[a.input_id,a.task] if a.input_id or a.task else '')
        if a.state:
            s=session.init(p)
            if a.reuse:
                session.reuse(s,session.read(a.reuse,g))
            session.save(a.state,s,True)
            return dict(p,reused=sorted(s['done']))
        return p
    s=session.read(a.state,g)
    if a.cmd in ('next','resume'):
        return session.status(s)
    extra={}
    if a.cmd=='verify':
        session.verify(s,engine.resolve(g,a.step),a.artifact,a.fail,a.score)
    if a.cmd=='repair':
        target=engine.resolve(g,a.target) if a.target else None
        extra['invalidated']=session.repair(s,target,g)
    if a.cmd=='finish':
        if session.status(s)['status']!='verified':
            raise ValueError('Verify all steps first')
        s['finished']=True
    session.save(a.state,s)
    return dict(session.status(s),**extra)


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    g=graph()
    names=engine.index(g)
    if len(argv)>=2 and 'vea-'+'-'.join(argv[:2]) in names:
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
        if name != "load":
            q.add_argument("task", nargs="?", default="")
            q.add_argument("--task", dest="query")
        q.add_argument("--skill", action="append", choices=names, required=name!="route", default=[])
        q.add_argument("--allow-memory", action="store_true", help="Only after explicit human permission")
        q.add_argument("--no-memory", action="store_true")
        q.add_argument("--json", action="store_true")
        q.add_argument("--debug", action="store_true")
        if name != "route":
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
        print(json.dumps(workflow(g,args),sort_keys=True,ensure_ascii=False))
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
    args.skill=[names[x] for x in args.skill]
    result = select(task, args.skill, args.allow_memory, args.no_memory, args.debug)
    if args.cmd != "route":
        result["skills"] = materialize(result["selected_ids"], args.model, args.ref)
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
        print("VEA:", exc, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
