"""Local format checks only. Never render a file or echo its contents."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re

FORMATS=('html','json','srt')


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.ends=[]

    def handle_starttag(self,name,attrs):
        self.tags.append(name)

    def handle_endtag(self,name):
        self.ends.append(name)


def unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError('Duplicate JSON key')
    return result


def reject_constant(value):
    raise ValueError('Invalid JSON constant')


def millis(stamp):
    match=re.fullmatch(r'([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})',stamp)
    if not match:
        raise ValueError('Invalid SRT timestamp')
    h,m,s,ms=map(int,match.groups())
    return ((h*60+m)*60+s)*1000+ms


def validate(path,fmt=None):
    source=Path(path)
    fmt=fmt or source.suffix[1:].lower()
    if fmt not in FORMATS:
        raise ValueError('Choose html, json or srt')
    if not source.is_file() or not 0<source.stat().st_size<=8*1024*1024:
        raise ValueError('Expected a nonempty file of at most 8 MiB')
    body=source.read_text(encoding='utf-8-sig').strip()
    if not body or body.startswith(('~~~','```')) or body.endswith(('~~~','```')):
        raise ValueError('Expected raw file contents without Markdown fences')
    result=dict(format=fmt,passed=True)
    if fmt=='json':
        json.loads(body,object_pairs_hook=unique,parse_constant=reject_constant)
    elif fmt=='html':
        doc=Document()
        doc.feed(body)
        doc.close()
        if (not re.match(r'(?i)^(?:<!doctype\s+html\s*>\s*)?<html(?:\s|>)',body)
                or not body.lower().endswith('</html>') or doc.tags.count('html')!=1
                or doc.ends.count('html')!=1 or 'title' not in doc.tags):
            raise ValueError('Expected a standalone HTML document with a title and closing html tag')
    else:
        last=0
        cues=re.split(r'\n[ \t]*\n+',body)
        for i,cue in enumerate(cues,1):
            lines=cue.splitlines()
            if len(lines)<3 or lines[0]!=str(i) or not ''.join(lines[2:]).strip() or any('-->' in x for x in lines[2:]):
                raise ValueError(f'Invalid SRT cue {i}')
            times=lines[1].split(' --> ')
            if len(times)!=2:
                raise ValueError(f'Invalid SRT interval {i}')
            start,end=map(millis,times)
            if start<last or end<=start:
                raise ValueError(f'Overlapping or nonpositive SRT interval {i}')
            last=end
        result.update(cues=len(cues),end_ms=last)
    return result
