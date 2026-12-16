"""Pure VEA planner. Importable by the CLI and the public read-only service."""
import hashlib
import itertools
import json
import re

VERSION = '3.2.0'
BATCH_GUIDANCE = {"ollama-cloud/deepseek-v4.1-flash:1017":
                  "For a batch, check each answer against its item number before sending. Verify the required count and exact output format, including separators. Return only the requested output."}
LIMITS = dict(parallel=4, depth=5, retries=2, replans=3, min_gain=3, percent=20)
RECIPES = {
    'website': ('requirements write-copy code-frontend ui-audit code-review',
                {'write-humanize':9, 'growth-seo':8, 'write-storytelling':4,
                 'code-performance':7, 'research-facts':5}),
    'video': ('requirements video-product video-storyboard video-edit video-ffmpeg video-audit',
              {'research-facts':8, 'write-humanize':8, 'design-visual':7,
               'audio-sfx':6, 'video-voice':5, 'video-caption':6}),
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


def index(graph):
    mapping = {}
    for k,v in graph.items():
        for word in {k,v['id'],*v['aliases']}:
            if word in mapping:
                raise ValueError('Alias collision')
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
    terms = query.lower().split()
    return [k for k,v in sorted(graph.items()) if (not pack or pack in v['packs']) and
            all(t in ' '.join([k,v['id'],*v['aliases'],*v['tags'],*v['packs'],v['description']]).lower()
                for t in terms)]


def suggest(task):
    if len(task)>4096:
        raise ValueError('Task too long')
    hits = [k for k,p in PATTERNS.items() if re.search(r'\b(?:'+p+r')\b',task.lower())]
    if len(hits)!=1 or re.search(r"\b(no|without|not|don.t|jangan|tanpa|bukan)\b",task.lower()):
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


def plan(graph, recipe='custom', skills=None, exclude=None, context=128000, budget=None,
         model='', renderer='auto', allow_memory=False, deny_memory=False, inputs=''):
    if recipe not in RECIPES or renderer not in ('auto','code','generate'):
        raise ValueError('Unknown recipe or renderer')
    if type(context)!=int or context<1 or (budget is not None and (type(budget)!=int or budget<0)):
        raise ValueError('Invalid budget')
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
    best=None
    costs={k:r['cost']+r.get('guidance',{}).get(model,r.get('fallback_cost',0) if model else 0)
           for k,r in graph.items()}
    batch_cost=(len(BATCH_GUIDANCE.get(model,"").encode())+2)//3
    for alt, mask in itertools.product(choices,range(1<<len(options))):
        chosen=required|alt|{k for i,k in enumerate(options) if (mask>>i)&1}
        nodes=closure(graph,chosen)
        if nodes & blocked or any(nodes.intersection(graph[k].get('conflicts',[])) for k in nodes):
            continue
        cost=batch_cost+sum(costs[k] for k in nodes)
        if cost>cap:
            continue
        stages,deps=schedule(graph,nodes)
        fit=sum(weights.get(k,0) for k in nodes)
        bonus=sum(len(nodes.intersection(graph[k].get('enhances',[]))) for k in nodes)
        risk=6*int('vea-video-generate' in nodes)
        score=fit+bonus-len(stages)-risk-sum((costs[k]+199)//200 for k in nodes)
        rank=(-score,cost,len(nodes),sorted(nodes))
        if best is None or rank<best[0]:
            best=(rank,stages,deps,dict(fit=fit,bonus=bonus,risk=risk,score=score))
    if not best:
        raise ValueError('No feasible plan. Check exclusions, permissions, conflicts and budget.')
    (_,cost,_,nodes),stages,deps,terms=best
    graph_id=digest(graph)
    result=dict(version=VERSION,graph=graph_id,recipe=recipe,stages=stages,dependencies=deps,
                estimated_tokens=cost,cap=cap,utility=terms,limits=LIMITS,model_hash=digest(model),
                inputs_hash=digest(inputs),excluded=sorted(blocked),
                reasons={k:('required' if k in required else 'enhancement' if k in weights else
                            'renderer' if k in {'vea-code-animation','vea-video-generate'} else 'dependency')
                         for k in nodes})
    return dict(result,plan_id=digest(result))
