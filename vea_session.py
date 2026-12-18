"""Local, opt-in checkpoints. No model calls or automatic task execution."""
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
if __package__:
    from . import vea_engine as eng
else:
    import vea_engine as eng

HEX64 = re.compile(r'[0-9a-f]{64}')
EMPTY_SHA = hashlib.sha256(b'').hexdigest()
STATE_KEYS = {'plan', 'done', 'attempts', 'repairs', 'failure', 'finished', 'scores'}
PLAN_KEYS = ('version', 'graph', 'model_hash', 'inputs_hash', 'recipe', 'excluded',
             'profile', 'stages', 'dependencies', 'plan_id')
FORMATS = ('html', 'json', 'srt')


def init(plan):
    return dict(plan=plan,done={},attempts={},repairs=0,failure=None,finished=False)


def save(path,state,create=False):
    path=Path(path)
    body=json.dumps(state,sort_keys=True,indent=2)+'\n'
    if create:
        with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
            f.write(body)
        return
    with NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as tmp:
        tmp.write(body)
    os.replace(tmp.name,path)


def _invalid():
    raise ValueError('Invalid checkpoint')


def _hex64(value):
    return isinstance(value,str) and HEX64.fullmatch(value) is not None


def _validate_plan(p):
    if not isinstance(p,dict) or any(k not in p for k in PLAN_KEYS):
        _invalid()
    if p['version']!=eng.VERSION:
        raise ValueError('Stale plan. Make a fresh plan.')
    if not (_hex64(p['graph']) and _hex64(p['model_hash']) and _hex64(p['inputs_hash'])
            and _hex64(p['plan_id'])):
        _invalid()
    if not isinstance(p['recipe'],str) or p['recipe'] not in eng.RECIPES:
        _invalid()
    if p['profile'] not in ('core','balanced','full'):
        _invalid()
    if not isinstance(p['excluded'],list) or any(not isinstance(x,str) for x in p['excluded']):
        _invalid()
    stages=p['stages']
    deps=p['dependencies']
    if not isinstance(stages,list) or not stages or not isinstance(deps,dict):
        _invalid()
    stage_of={}
    for index,group in enumerate(stages):
        if not isinstance(group,list) or not group or len(group)>eng.LIMITS['parallel']:
            _invalid()
        for k in group:
            if not isinstance(k,str) or k in stage_of or k not in deps:
                _invalid()
            stage_of[k]=index
    if set(deps)!=set(stage_of):
        _invalid()
    for k,required in deps.items():
        if not isinstance(required,list) or any(not isinstance(x,str) or x not in stage_of for x in required):
            _invalid()
        if k in required or any(stage_of[x]>=stage_of[k] for x in required):
            _invalid()
    if 'delivery' in p:
        contract=p['delivery']
        if not isinstance(contract,dict):
            _invalid()
        step=contract.get('step')
        if contract.get('format') not in FORMATS or not isinstance(step,str) or step not in stage_of:
            _invalid()
        if 'guide_tokens' in contract and (type(contract['guide_tokens'])!=int or contract['guide_tokens']<0):
            _invalid()
    if p['plan_id']!=eng.digest({k:v for k,v in p.items() if k!='plan_id'}):
        raise ValueError('Stale plan. Make a fresh plan.')


def _validate_shape(s):
    if not isinstance(s,dict) or not set(s)<=STATE_KEYS:
        _invalid()
    if any(k not in s for k in ('plan','done','attempts','repairs','failure','finished')):
        _invalid()
    p=s['plan']
    _validate_plan(p)
    deps=p['dependencies']
    done=s['done']
    attempts=s['attempts']
    repairs=s['repairs']
    failure=s['failure']
    finished=s['finished']
    if not isinstance(done,dict) or not isinstance(attempts,dict):
        _invalid()
    if type(repairs)!=int or not 0<=repairs<=eng.LIMITS['replans']:
        _invalid()
    if type(finished)!=bool:
        _invalid()
    contract=p.get('delivery')
    delivery_step=contract['step'] if isinstance(contract,dict) else None
    for k,item in done.items():
        if not isinstance(k,str) or k not in deps or not isinstance(item,dict):
            _invalid()
        if set(item)-{'key','output','validation'} or 'key' not in item or 'output' not in item:
            _invalid()
        if not (_hex64(item['key']) and _hex64(item['output'])) or item['output']==EMPTY_SHA:
            _invalid()
        if k==delivery_step:
            receipt=item.get('validation')
            if (not isinstance(receipt,dict) or receipt.get('passed') is not True
                    or receipt.get('scope')!='structure'
                    or receipt.get('format')!=contract['format']
                    or receipt.get('sha256')!=item['output']):
                _invalid()
        elif 'validation' in item:
            _invalid()
    for k in done:
        if any(dep not in done for dep in deps[k]):
            _invalid()
    for k in done:
        if done[k]['key']!=key(s,k):
            _invalid()
    for k,value in attempts.items():
        if not isinstance(k,str) or k not in deps:
            _invalid()
        if type(value)!=int or not 0<=value<=eng.LIMITS['retries']:
            _invalid()
    if failure is not None:
        if not isinstance(failure,dict) or set(failure)!={'step','score','previous'}:
            _invalid()
        step=failure['step']
        score=failure['score']
        previous=failure['previous']
        if not isinstance(step,str) or step not in deps or step in done:
            _invalid()
        if type(score)!=int or not 0<=score<=100:
            _invalid()
        if previous is not None and (type(previous)!=int or not 0<=previous<=100):
            _invalid()
    if 'scores' in s:
        scores=s['scores']
        if not isinstance(scores,dict):
            _invalid()
        for k,value in scores.items():
            if not isinstance(k,str) or k not in deps:
                _invalid()
            if type(value)!=int or not 0<=value<=100:
                _invalid()
        if failure is not None and failure['step'] in scores and scores[failure['step']]!=failure['score']:
            _invalid()
    if finished:
        if failure is not None or set(done)!=set(deps):
            _invalid()


def read(path,graph):
    try:
        raw=Path(path).read_text(encoding='utf8')
    except UnicodeError:
        raise ValueError('Invalid checkpoint encoding') from None
    try:
        s=json.loads(raw)
    except (ValueError,RecursionError):
        raise ValueError('Invalid checkpoint') from None
    if not isinstance(s,dict) or not isinstance(s.get('plan'),dict):
        raise ValueError('Invalid checkpoint')
    p=s['plan']
    if p.get('version')!=eng.VERSION or p.get('graph')!=eng.digest(graph):
        raise ValueError('Stale plan. Make a fresh plan.')
    _validate_shape(s)
    return s


def key(s,k):
    p=s['plan']
    return eng.digest([p['version'],p['graph'],p['model_hash'],p['inputs_hash'],p['recipe'],p['excluded'],p['profile'],k,
                       [(a,s['done'][a]['output']) for a in p['dependencies'][k]]])


def status(s):
    _validate_shape(s)
    ready=[]
    if s['finished']:
        state='finished'
    elif s['failure']:
        state='blocked' if exhausted(s) else 'repair'
    else:
        for group in s['plan']['stages']:
            ready=[k for k in group if k not in s['done']]
            if ready:
                break
        state='ready' if ready else 'verified'
    return dict(status=state,next=ready,completed=sorted(s['done']),failure=s['failure'],
                repairs=s['repairs'],keys={k:key(s,k) for k in ready},plan_id=s['plan']['plan_id'])


def exhausted(s):
    bad=s['failure']
    return (s['repairs']>=eng.LIMITS['replans'] or s['attempts'].get(bad['step'],0)>=eng.LIMITS['retries']
            or (bad['previous'] is not None and bad['score']-bad['previous']<eng.LIMITS['min_gain']))


def verify(s,k,artifact,failed,score):
    if k not in status(s)['next']:
        raise ValueError('Step not ready')
    if failed:
        if artifact or type(score)!=int or not 0<=score<=100:
            raise ValueError('Failure needs a score from 0 to 100 and no artifact')
        history=s.setdefault('scores',{})
        s['failure']=dict(step=k,score=score,previous=history.get(k))
        history[k]=score
    else:
        if not artifact or score is not None:
            raise ValueError('Pass an output file after checking the result')
        contract=s['plan'].get('delivery',{})
        if contract.get('step')==k:
            if __package__:
                from .vea_validate import validate
            else:
                from vea_validate import validate
            receipt=validate(artifact,contract['format'])
            s['done'][k]=dict(key=key(s,k),output=receipt['sha256'],validation=receipt)
            return
        h=hashlib.sha256()
        with open(artifact,'rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):
                h.update(chunk)
        if h.digest()==hashlib.sha256().digest():
            raise ValueError('Empty artifact')
        s['done'][k]=dict(key=key(s,k),output=h.hexdigest())


def repair(s,target,graph):
    _validate_shape(s)
    if not s['failure'] or exhausted(s):
        raise ValueError('Repair unavailable. Review failed checks manually.')
    bad=s['failure']['step']
    target=target or bad
    deps=s['plan']['dependencies']
    if target!=bad and (target not in deps[bad] or target not in graph[bad].get('repairs',[])):
        raise ValueError('Choose the failed step or one of its repair targets')
    stale={target}
    for group in s['plan']['stages']:
        for k in group:
            if stale.intersection(deps[k]):
                stale.add(k)
    for k in stale:
        s['done'].pop(k,None)
    s['attempts'][bad]=s['attempts'].get(bad,0)+1
    s['repairs']+=1
    s['failure']=None
    return sorted(stale)


def reuse(s,old):
    _validate_shape(s)
    _validate_shape(old)
    if 'memory' in old['plan']['dependencies'] or 'memory' in s['plan']['dependencies']:
        raise ValueError('Private plans cannot reuse checkpoints')
    if not old['finished']:
        raise ValueError('Reuse requires a finished checkpoint')
    for group in s['plan']['stages']:
        for k in group:
            item=old['done'].get(k)
            if item and set(s['plan']['dependencies'][k])<=s['done'].keys() and item['key']==key(s,k):
                s['done'][k]=item
    _validate_shape(s)
