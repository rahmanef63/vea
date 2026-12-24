"""Pure VEA planner. Importable by the CLI and the public read-only service."""
import hashlib
import itertools
import json
import re
if __package__:
    from . import vea_rank as ranker
else:
    import vea_rank as ranker

VERSION = '3.3.0'
BATCH_GUIDANCE = {"ollama-cloud/deepseek-v4.1-flash:1017":
                  "For a batch, check each answer against its item number before sending. Verify the required count and exact output format, including separators. Return only the requested output."}
LIMITS = dict(parallel=4, depth=5, retries=2, replans=3, min_gain=3, percent=20)
RECIPES = {
    'website': ('requirements write-copy code-frontend ui-audit code-review',
                {'write-humanize':9, 'growth-seo':8, 'write-storytelling':4,
                 'code-performance':7, 'research-facts':5}),
    'video': ('requirements video-product video-storyboard video-edit video-ffmpeg video-audit',
              {'research-facts':8, 'write-humanize':8, 'design-visual':7,
               'audio-sfx':6, 'video-voice':5, 'video-caption':8}),
    'shorts': ('video-clip video-caption video-ffmpeg video-audit', {'video-analyze':6}),
    'copy': ('write-copy', {'write-humanize':9, 'write-storytelling':5, 'research-facts':5}),
    'review': ('code-review', {}),
    'analytics': ('data-quality data-funnel data-chart', {'concise-output':8}),
    'lesson': ('education-lesson education-assessment', {'research-facts':6,'clear-writing':7}),
    'interviews': ('research-synthesis requirements', {'concise-output':7}),
    'support': ('support-triage support-reply', {'ops-handoff':6,'write-humanize':5}),
    'proposal': ('sales-discovery sales-proposal', {'research-facts':5,'write-humanize':8}),
    'operations': ('requirements ops-sop ops-handoff', {'research-facts':4}),
    'redesign': ('requirements design-tokens design-ui code-frontend quality-responsive ui-audit',
                 {'code-performance':6,'code-review':8}),
    'localize': ('localize-interface quality-responsive', {'ui-audit':6}),
    'custom': ('', {})
}
PATTERNS = {
    'analytics':r'conversion funnel|funnel analysis|analisis funnel',
    'lesson':r'lesson plan|rencana pembelajaran|modul ajar',
    'interviews':r'interview synthesis|sintesis wawancara',
    'support':r'support ticket|tiket pelanggan',
    'proposal':r'sales proposal|proposal sponsor|proposal penawaran',
    'operations':r'standard operating procedure|sop',
    'redesign':r'redesign|desain ulang',
    'localize':r'localize|lokalisasi|terjemahkan antarmuka',
    'shorts':r'shorts|reels|clips?|potong video',
    'website':r'website|landing page|situs web',
    'video':r'video|animasi|animation',
    'copy':r'copywriting|page copy',
    'review':r'review (?:my |a )?(?:pr|code|kode)|code review'
}


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',',':')).encode()).hexdigest()


MOTION_MODES = {"creative": "creative", "frontier": "creative", "kreatif": "creative",
                "guided": "guided", "terpandu": "guided"}


def motion_guide(skill, mode, loader):
    """Select a single section of a verified guide. Never route on brief text."""
    if skill not in ("vea-video-motion", "vea-video-product") or mode not in MOTION_MODES:
        raise ValueError("Choose one of video-motion or video-product and a supported mode")
    body = loader(skill)
    if body.count("**Creative.** ") != 1 or body.count("**Guided.** ") != 1:
        raise ValueError("Missing or ambiguous motion guidance")
    _, _, sections = body.partition("**Creative.** ")
    brief, _, card = sections.partition("**Guided.** ")
    if not brief.strip() or len(brief.strip().splitlines()) != 1 or not card.strip():
        raise ValueError("Incomplete motion guidance")
    return brief.strip() if MOTION_MODES[mode] == "creative" else card.strip()


def mode_aliases(row):
    """Exact, opt-in entry points. Their words never enter lexical rankings."""
    return {name: ref for ref, names in row.get('modes', {}).items() for name in names}


def index(graph):
    mapping = {}
    for k in sorted(graph):
        v = graph[k]
        short = k[4:] if k.startswith('vea-') else k
        for word in dict.fromkeys((k, short, v['id'], *v.get('aliases', []), *mode_aliases(v))):
            if word in mapping:
                if mapping[word] != k:
                    raise ValueError('Alias collision')
                continue
            mapping[word] = k
    return mapping


def resolve(graph, word):
    names = index(graph)
    for key in (word, 'vea-'+word):
        if key in names:
            return names[key]
    raise ValueError('Unknown skill: '+word)


def lookup(graph, query='', pack=''):
    exact=index(graph).get(query.strip().lower())
    if exact and (not pack or pack in graph[exact]['packs']):
        return [exact]
    if query.strip():
        return [row['skill'] for row in ranker.rank(graph,query,pack)]
    return [k for k,v in sorted(graph.items()) if not pack or pack in v['packs']]


def suggest(task):
    if len(task)>4096:
        raise ValueError('Task too long')
    text = ranker.clean(task)
    working, silent = ranker.strip_silent(text)
    hits = [k for k,p in PATTERNS.items() if re.search(r'\b(?:'+p+r')\b',working)]
    if len(hits)!=1 or re.search(ranker.NEG,working) or (silent and hits[0]!='video'):
        raise ValueError('Ambiguous task. Use --recipe or --skill explicitly.')
    return hits[0]


def closure(graph, requested):
    selected=set()
    def visit(key,path):
        if key in path or len(path)>=LIMITS['depth']:
            raise ValueError('Dependency cycle or depth exceeded')
        selected.add(key)
        for dep in graph[key].get('requires',[]):
            visit(dep,path+[key])
    for key in sorted(requested):
        visit(key,[])
    return selected


def schedule(graph, nodes):
    deps = {k:set() for k in nodes}
    for k in nodes:
        for rel in ('requires','validates'):
            deps[k].update(nodes.intersection(graph[k].get(rel,[])))
        for other in nodes.intersection(graph[k].get('precedes',[])):
            deps[other].add(k)
    done, stages = set(), []
    while done != nodes:
        ready = sorted(k for k in nodes-done if deps[k]<=done)[:LIMITS['parallel']]
        if not ready:
            raise ValueError('Ordering cycle')
        stages.append(ready)
        done.update(ready)
    return stages, {k:sorted(deps[k]) for k in sorted(nodes)}


def model_hash(model, provider_note=''):
    # Existing exact-model jobs keep their identity. A changed note invalidates reuse.
    return digest([model, provider_note] if provider_note else model)


def plan(graph, recipe='custom', skills=None, exclude=None, context=128000, budget=None,
         model='', renderer='auto', allow_memory=False, deny_memory=False, inputs='', profile='balanced',
         provider_note=''):
    if recipe not in RECIPES or renderer not in ('auto','code','generate'):
        raise ValueError('Unknown recipe or renderer')
    if type(context)!=int or context<1 or (budget is not None and (type(budget)!=int or budget<0)):
        raise ValueError('Invalid budget')
    if profile not in ('core','balanced','full'):
        raise ValueError('Unknown plan profile')
    cap = context*LIMITS['percent']//100
    cap = min(cap,budget) if budget is not None else cap
    canon=lambda words:{resolve(graph,k) for k in words}
    core, weights = RECIPES[recipe]
    required=canon(core.split())|canon(skills or [])
    blocked=canon(exclude or [])
    if not allow_memory or deny_memory:
        blocked.add('memory')
    if 'memory' in required & blocked:
        raise ValueError('Memory withheld. Requires explicit local human permission.')
    if not required:
        raise ValueError('Provide a skill or recipe')
    choices=[set()]
    if recipe=='video':
        choices=[canon(['code-animation']),canon(['video-generate'])]
        if renderer!='auto':
            choices=[choices[int(renderer=='generate')]]
    weights={resolve(graph,k):v for k,v in weights.items()}
    options=sorted(weights.keys()-blocked-required)
    if profile=='core':
        options=[]
    best=None
    minimum=None
    costs={k:r['cost']+r.get('guidance',{}).get(model,r.get('fallback_cost',0) if model else 0)
           for k,r in graph.items()}
    batch_cost=(len(BATCH_GUIDANCE.get(model,"").encode())+2)//3
    provider_cost=(len(provider_note.encode())+2)//3
    for alt, mask in itertools.product(choices,range(1<<len(options))):
        chosen=required|alt|{k for i,k in enumerate(options) if (mask>>i)&1}
        nodes=closure(graph,chosen)
        if nodes & blocked or any(nodes.intersection(graph[k].get('conflicts',[])) for k in nodes):
            continue
        stages,deps=schedule(graph,nodes)
        # Each next --load returns one stage, regardless of how many guides it contains.
        cost=batch_cost+provider_cost*len(stages)+sum(costs[k] for k in nodes)
        minimum=cost if minimum is None else min(minimum,cost)
        if cost>cap:
            continue
        fit=sum(weights.get(k,0) for k in nodes)
        bonus=sum(len(nodes.intersection(graph[k].get('enhances',[]))) for k in nodes)
        risk=6*int('vea-video-generate' in nodes)
        # Charge once per unordered pair of optional additions.
        n=len(nodes.intersection(options))
        overhead=n*(n-1)//2 if profile=='balanced' else 0
        units=sum((costs[k]+199)//200 for k in nodes)
        score=fit+bonus-len(stages)-risk-units-overhead
        rank=(-score,cost,len(nodes),sorted(nodes))
        if best is None or rank<best[0]:
            best=(rank,stages,deps,dict(fit=fit,bonus=bonus,risk=risk,units=units,pairs=overhead,score=score))
    if not best:
        if minimum is not None:
            raise ValueError(f'No feasible plan. Need at least {minimum} estimated tokens, cap is {cap}.')
        raise ValueError('No feasible plan. Check exclusions, permissions and conflicts.')
    (_,cost,_,nodes),stages,deps,terms=best
    graph_id=digest(graph)
    result=dict(version=VERSION,profile=profile,minimum_tokens=minimum,graph=graph_id,recipe=recipe,stages=stages,dependencies=deps,
                estimated_tokens=cost,cap=cap,utility=terms,limits=LIMITS,model_hash=model_hash(model,provider_note),
                inputs_hash=digest(inputs),excluded=sorted(blocked),
                reasons={k:('required' if k in required else 'enhancement' if k in weights else
                            'renderer' if k in {'vea-code-animation','vea-video-generate'} else 'dependency')
                         for k in nodes})
    return dict(result,plan_id=digest(result))


def packet(stages,costs,stage,window=None):
    """Choose the first contiguous packet from the best suffix partition."""
    if type(stage)!=int or not 1<=stage<=len(stages):
        raise ValueError('Stage outside plan')
    if window is None:
        return stage
    if type(window)!=int or window<1:
        raise ValueError('Invalid packet window')
    n=len(stages)
    sizes=[sum(costs[k] for k in group) for group in stages]
    # Minimize trips, then peak estimated load. Prefer earlier work on ties.
    dp={n:(0,0,0)}
    for i in range(n-1,stage-2,-1):
        used=0
        choices=[]
        for j in range(i+1,n+1):
            used+=sizes[j-1]
            if used>window:
                break
            calls,peak,_=dp[j]
            choices.append((1+calls,max(used,peak),-j))
        if not choices:
            raise ValueError(f'Window too small. Need {max(sizes[stage-1:])} for the largest remaining stage.')
        dp[i]=min(choices)
    return -dp[stage-1][2]


def check(graph,key,body):
    marker='**Check the result.** '
    if marker not in body:
        raise ValueError('Missing result check')
    return dict(output=graph[key]['output'],check=body.split(marker,1)[1].splitlines()[0].strip())


def deliver(graph,p,stage,loader,window=None,known=(),prior=None,checks_only=False):
    if prior is not None and prior!=p['plan_id']:
        raise ValueError('Plan changed. Start over with the new schedule.')
    stages=p['stages']
    result=dict(plan_id=p['plan_id'],estimated_tokens=p['estimated_tokens'],stage=stage)
    if not prior or not stage:
        result['stages']=stages
    if type(stage)!=int or not 0<=stage<=len(stages):
        raise ValueError('Stage outside plan')
    if not stage:
        if checks_only or known or window is not None:
            raise ValueError('Stage zero is for previews only')
        return result
    if checks_only:
        if window is not None or known:
            raise ValueError('Read one stage of checks without a cache or window')
        result['checks']={k:check(graph,k,loader(k)) for k in stages[stage-1]}
        result['next_stage']=stage+1 if stage<len(stages) else None
        return result
    hashes=set(known)
    if any(not re.fullmatch('[0-9a-f]{64}',h) for h in hashes):
        raise ValueError('Expected SHA-256 digests for cached guides')
    costs={k:0 if graph[k]['sha256'] in hashes else graph[k]['cost'] for k in p['dependencies']}
    end=packet(stages,costs,stage,window)
    groups=stages[stage-1:end]
    ids=[k for group in groups for k in group]
    result['instructions']={k:loader(k) for k in ids if costs[k]}
    if window is not None or hashes:
        result['order']=groups
        result['packet_tokens']=sum(costs[k] for k in ids)
        result['cached']={k:graph[k]['sha256'] for k in ids if not costs[k]}
    result['next_stage']=end+1 if end<len(stages) else None
    return result
