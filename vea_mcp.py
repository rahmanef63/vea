"""Read-only VEA MCP adapter. No memory, files, user tasks or mutable state."""
import json
import sys
if __package__:
    from . import vea_engine as engine
else:
    import vea_engine as engine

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
                     budget=dict(type='integer',minimum=0),context=dict(type='integer',minimum=1)),[]),
    'vea_load':('Read one public workflow. Never executes it.',dict(skill=STRING),['skill'])
}


def valid(value,schema):
    kind=schema['type']
    if kind=='string':
        return isinstance(value,str) and len(value)<=128 and value in schema.get('enum',[value])
    if kind=='integer':
        return type(value)==int and value>=schema['minimum']
    return isinstance(value,list) and len(value)<=32 and all(valid(i,STRING) for i in value)


def call(name,args,graph,loader):
    _,props,required=TOOLS[name]
    if (not isinstance(args,dict) or args.keys()-props.keys() or set(required)-args.keys()
            or any(not valid(v,props[k]) for k,v in args.items())):
        raise ValueError('Invalid tool arguments')
    if name=='vea_examples':
        return CASES[args['recipe']] if args else {k:v['title'] for k,v in CASES.items()}
    if name=='vea_list':
        return {k:graph[k]['description'] for k in engine.lookup(graph,**args) if k!='memory'}
    if name=='vea_plan':
        return engine.plan(graph,**args)
    k=engine.resolve(graph,args['skill'])
    if k=='memory':
        raise ValueError('Memory is local only')
    return loader(k) if name=='vea_load' else graph[k]


def rpc(msg,graph,loader):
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
                    serverInfo=dict(name='vea',version=engine.VERSION))
    elif method=='ping':
        result={}
    elif method=='tools/list':
        result=dict(tools=[dict(name=k,description=d,annotations=dict(readOnlyHint=True,openWorldHint=False),
                                inputSchema=dict(type='object',properties=a,required=b,additionalProperties=False))
                           for k,(d,a,b) in TOOLS.items()])
    elif method=='tools/call':
        name=p.get('name')
        if not isinstance(name,str) or name not in TOOLS:
            return error(-32602,'Unknown tool')
        try:
            value=call(name,p.get('arguments',{}),graph,loader)
            output=value if isinstance(value,str) else json.dumps(value,sort_keys=True)
            failed=False
        except (ValueError,OSError,KeyError) as e:
            output=str(e)
            failed=True
        result=dict(content=[dict(type='text',text=output)],isError=failed)
    else:
        return error(-32601,'Method not found')
    return dict(jsonrpc='2.0',id=ident,result=result)


def handle(raw,graph,loader):
    try:
        msg=json.loads(raw)
    except (ValueError,RecursionError):
        return {'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Parse error'}}
    return rpc(msg,graph,loader)


def stdio(graph,loader):
    for line in sys.stdin.buffer:
        res=handle(line,graph,loader)
        if res is not None:
            print(json.dumps(res),flush=True)
