"""Local format checks only. Never render a file or echo its contents."""
from html.parser import HTMLParser
import json
from pathlib import Path
import hashlib
import math
import sys
import re
import unicodedata

FORMATS=('html','json','srt','video-plan')


def visible(text):
    """Return True when text contains at least one visible character."""
    return any(not ch.isspace() and not unicodedata.category(ch).startswith(('Z', 'C', 'M'))
               for ch in text)


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.stack=[]
        self.title=[]
        self.closed=False

    VOID=set("area base br col embed hr img input link meta param source track wbr".split())

    def handle_data(self, data):
        if 'title' in self.stack:
            self.title.append(data)
        if not self.stack and data.strip():
            raise ValueError("Text outside document")

    def handle_startendtag(self, name, attrs):
        if name not in self.VOID:
            raise ValueError("Use explicit closing tags")
        self.handle_starttag(name, attrs)

    def handle_starttag(self,name,attrs):
        if self.closed or (not self.stack and name!='html') or (self.stack and name=='html'):
            raise ValueError("Expected one HTML root")
        if 'title' in self.stack or len(attrs)!=len(dict(attrs)):
            raise ValueError("Unexpected title markup or duplicate attribute")
        self.tags.append(name)
        if name not in self.VOID:
            self.stack.append(name)

    def handle_endtag(self,name):
        if not self.stack or self.stack.pop()!=name:
            raise ValueError("Mismatched HTML closing tag")
        if name=='html':
            self.closed=True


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


MAX_BYTES=8*1024*1024


def finite(number):
    value=float(number)
    if not math.isfinite(value):
        raise ValueError("Nonfinite JSON number")
    return value


def read_local(path):
    source=Path(path)
    if not source.is_file():
        raise ValueError("Expected a regular file")
    with source.open("rb") as stream:
        return stream.read(MAX_BYTES+1)


def check_bytes(raw,fmt):
    if fmt not in FORMATS:
        raise ValueError('Choose html, json, srt or video-plan')
    if not 0<len(raw)<=MAX_BYTES:
        raise ValueError('Expected a nonempty file of at most 8 MiB')
    body=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
    if '\x00' in body:
        raise ValueError("NUL in text artifact")
    body=body.strip(' \t\n')
    if not body or body.startswith(('~~~','```')) or body.endswith(('~~~','```')):
        raise ValueError('Expected raw file contents without Markdown fences')
    result=dict(format=fmt,passed=True,sha256=hashlib.sha256(raw).hexdigest(),scope="structure")
    if fmt in ('json', 'video-plan'):
        value=json.loads(body,object_pairs_hook=unique,parse_constant=reject_constant,parse_float=finite)
        if fmt=='video-plan':
            if __package__:
                from .vea_video import check_plan
            else:
                from vea_video import check_plan
            result.update(check_plan(value))
    elif fmt=='html':
        doc=Document()
        doc.feed(body)
        doc.close()
        if (not re.match(r'(?i)^(?:<!doctype\s+html\s*>\s*)?<html(?:\s|>)',body)
                or not body.lower().endswith('</html>') or doc.tags.count('html')!=1
                or doc.stack or not doc.closed or doc.tags.count('title')!=1
                or not visible(''.join(doc.title))):
            raise ValueError('Expected a standalone HTML document with a title and closing html tag')
    else:
        last=0
        cues=re.split(r'\n[ \t]*\n+',body)
        for i,cue in enumerate(cues,1):
            lines=cue.splitlines()
            if len(lines)<3 or lines[0]!=str(i) or not visible(''.join(lines[2:])) or any('-->' in x for x in lines[2:]):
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


def validate(path,fmt=None):
    return check_bytes(read_local(path),fmt or Path(path).suffix[1:].lower())


def inspect(path,fmt=None):
    if path=='-':
        if not fmt:
            raise ValueError('stdin needs --format')
        return check_bytes(sys.stdin.buffer.read(MAX_BYTES+1),fmt)
    return validate(path,fmt)
