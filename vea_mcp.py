"""Read-only VEA MCP adapter. No memory, files, user tasks or mutable state."""
import json
import sys
import re
if __package__:
    from . import vea_engine as engine, vea_agents as agents
else:
    import vea_engine as engine, vea_agents as agents

if __package__:
    from .vea_cases import CASES
else:
    from vea_cases import CASES

VERSIONS=['2025-11-25','2025-06-18','2025-03-26','2024-11-05']
STRING=dict(type='string',maxLength=128)
IDS=dict(type='array',items=STRING,maxItems=32)
TOOLS={
    'vea_examples':('List recipes or read one synthetic brief, sample and check in English with an Indonesian prompt.',
                    dict(recipe=dict(type='string',enum=list(CASES))),[]),
    'vea_list':('Find public workflow IDs and descriptions.',dict(pack=STRING,query=STRING),[]),
    'vea_info':('Inspect a named public workflow and its relationships.',dict(skill=STRING),['skill']),
    'vea_plan':('Compose a deterministic public workflow. Use short public IDs only.',
                dict(recipe=dict(type='string',enum=list(engine.RECIPES)),skills=IDS,exclude=IDS,
                     renderer=dict(type='string',enum=['auto','code','generate']),
                     profile=dict(type='string',enum=['core','balanced','full']),
                     budget=dict(type='integer',minimum=0),context=dict(type='integer',minimum=1)),[]),
    'vea_agent':('Read one complete shared agent, such as seo, writer or developer. Omit agent for the list.',dict(agent=STRING),[]),
    'vea_load':('Read one public workflow. For video-motion or video-product, optionally request a short creative cue or one guided card. Keep the brief local.',
                dict(skill=STRING, mode=dict(type='string', enum=list(engine.MOTION_MODES))), ['skill'])
}


COMPACT={
    'search':('Find public skill IDs, outputs and recipes. Search also accepts aliases.',
              dict(query=STRING,pack=STRING,offset=dict(type='integer',minimum=0)),[]),
    'execute':('Plan public IDs or a recipe and read stage 1 by default. Optional window batches ordered stages within a guide token estimate. known accepts SHA-256 hashes of available bodies. '
               'Use checks_only for one acceptance review or stage 0 for the schedule alone. No code, side effects or Memory.',
               dict(TOOLS['vea_plan'][1],stage=dict(type='integer',minimum=0),
                    plan_id=STRING,checks_only=dict(type='boolean'),window=dict(type='integer',minimum=1),
                    known=dict(type='array',maxItems=48,items=dict(type='string',pattern='^[a-f0-9]{64}$')),example=dict(type='boolean')),[])
}


def compact_call(name,args,graph,loader):
    if name=='search':
        query=args.get('query','').strip().lower()
        pack=args.get('pack','')
        offset=args.get('offset',0)
        ids=[k for k in engine.lookup(graph,query,pack) if k!='memory']
        recipes={k:v['title'] for k,v in CASES.items()
                 if not pack and (query in k or query in v['title'].lower())}
        return dict(skills={k:graph[k]['output'] for k in ids[offset:offset+8]},
                    next_offset=offset+8 if offset+8<len(ids) else None,
                    recipes=recipes if not offset else {})
    opts=args.copy()
    stage=opts.pop('stage',1)
    prior=opts.pop('plan_id',None)
    checks_only=opts.pop('checks_only',False)
    known=opts.pop('known',[])
    window=opts.pop('window',None)
    if opts.pop('example',False):
        case=CASES.get(opts.get('recipe'))
        if case is None:
            raise ValueError('Select an example recipe')
        preset=case.get('options',{})
        opts['exclude']=sorted(set(opts.get('exclude',[])+preset.get('exclude',[])))
        if preset.get('renderer'):
            if opts.get('renderer',preset['renderer'])!=preset['renderer']:
                raise ValueError('Renderer conflicts with the example')
            opts['renderer']=preset['renderer']
    plan=engine.plan(graph,**opts)
    return engine.deliver(graph,plan,stage,loader,window,known,prior,checks_only)


def definitions(compact=False):
    tools=COMPACT if compact else TOOLS
    return [dict(name=k,description=d,annotations=dict(readOnlyHint=True,openWorldHint=False),
                 inputSchema=dict(type='object',properties=a,required=b,additionalProperties=False))
            for k,(d,a,b) in tools.items()]


def ptc_definitions():
    return [dict(name=r['name'],description=r['description'],input_schema=r['inputSchema'],
                 allowed_callers=['code_execution_20260120']) for r in definitions(True)]


def valid(value,schema):
    kind=schema['type']
    if kind=='string':
        return isinstance(value,str) and len(value)<=128 and value in schema.get('enum',[value]) and (
            'pattern' not in schema or re.fullmatch(schema['pattern'],value) is not None)
    if kind=='boolean':
        return type(value)==bool
    if kind=='integer':
        return type(value)==int and value>=schema['minimum']
    return isinstance(value,list) and len(value)<=schema['maxItems'] and all(valid(i,schema['items']) for i in value)


def call(name,args,graph,loader,compact=False):
    tools=COMPACT if compact else TOOLS
    if not isinstance(name,str) or name not in tools:
        raise ValueError('Unknown tool')
    _,props,required=tools[name]
    if (not isinstance(args,dict) or args.keys()-props.keys() or set(required)-args.keys()
            or any(not valid(v,props[k]) for k,v in args.items())):
        raise ValueError('Invalid tool arguments')
    if compact:
        return compact_call(name,args,graph,loader)
    if name=='vea_examples':
        return CASES[args['recipe']] if args else {k:v['title'] for k,v in CASES.items()}
    if name=='vea_agent':
        return agents.published(args.get('agent',''))
    if name=='vea_list':
        return {k:graph[k]['description'] for k in engine.lookup(graph,**args) if k!='memory'}
    if name=='vea_plan':
        return engine.plan(graph,**args)
    k=engine.resolve(graph,args['skill'])
    if k=='memory':
        raise ValueError('Memory is local only')
    if name=='vea_load' and 'mode' in args:
        return engine.motion_guide(k, args['mode'], loader)
    return loader(k) if name=='vea_load' else graph[k]


def respond(msg,tools,call,name='vea',instructions=''):
    """Answer one JSON-RPC message. Shared by the read-only and the file-making servers."""
    def error(code,message):
        return dict(jsonrpc='2.0',id=ident,error=dict(code=code,message=message))
    ident=None
    if not isinstance(msg,dict) or msg.get('jsonrpc')!='2.0' or not isinstance(msg.get('method'),str):
        return error(-32600,'Invalid request')
    if 'id' not in msg:
        return None
    ident=msg['id']
    method=msg['method']
    p=msg.get('params',{})
    if type(ident) not in (str,int) or not isinstance(p,dict):
        ident=None if type(ident) not in (str,int) else ident
        return error(-32602,'Invalid params')
    if method=='initialize':
        v=p.get('protocolVersion')
        result=dict(protocolVersion=v if v in VERSIONS else VERSIONS[0],capabilities={'tools':{}},
                    serverInfo=dict(name=name,version=engine.VERSION))
        if instructions:
            result['instructions']=instructions
    elif method=='ping':
        result={}
    elif method=='tools/list':
        result=dict(tools=tools)
    elif method=='tools/call':
        tool=p.get('name')
        if not isinstance(tool,str) or tool not in [t['name'] for t in tools]:
            return error(-32602,'Unknown tool')
        try:
            value=call(tool,p.get('arguments',{}))
            output=value if isinstance(value,str) else json.dumps(value,sort_keys=True)
            failed=False
        except (ValueError,OSError,KeyError) as e:
            output=str(e)
            failed=True
        result=dict(content=[dict(type='text',text=output)],isError=failed)
    else:
        return error(-32601,'Method not found')
    return dict(jsonrpc='2.0',id=ident,result=result)


def rpc(msg,graph,loader,compact=False):
    return respond(msg,definitions(compact),lambda name,args:call(name,args,graph,loader,compact))


def handle(raw,graph,loader,compact=False):
    try:
        msg=json.loads(raw)
    except (ValueError,RecursionError):
        return {'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
    return rpc(msg,graph,loader,compact)


def stdio(graph,loader,compact=False):
    for line in sys.stdin.buffer:
        res=handle(line,graph,loader,compact)
        if res is not None:
            print(json.dumps(res),flush=True)
