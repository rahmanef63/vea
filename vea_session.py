"""Local, opt-in checkpoints. No model calls or automatic task execution."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
if __package__:
    from . import vea_engine as eng
else:
    import vea_engine as eng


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


def read(path,graph):
    s=json.loads(Path(path).read_text())
    p=s['plan']
    if p['version']!=eng.VERSION or p['graph']!=eng.digest(graph) or p['plan_id']!=eng.digest(
            {k:v for k,v in p.items() if k!='plan_id'}):
        raise ValueError('Stale plan. Make a fresh plan.')
    return s


def key(s,k):
    p=s['plan']
    return eng.digest([p['version'],p['graph'],p['model_hash'],p['inputs_hash'],p['recipe'],p['excluded'],p['profile'],k,
                       [(a,s['done'][a]['output']) for a in p['dependencies'][k]]])


def status(s):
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
        if artifact or score is None or not 0<=score<=100:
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
    if 'memory' in old['plan']['dependencies'] or 'memory' in s['plan']['dependencies']:
        raise ValueError('Private plans cannot reuse checkpoints')
    if not old['finished']:
        raise ValueError('Reuse requires a finished checkpoint')
    for group in s['plan']['stages']:
        for k in group:
            item=old['done'].get(k)
            if item and set(s['plan']['dependencies'][k])<=s['done'].keys() and item['key']==key(s,k):
                s['done'][k]=item
