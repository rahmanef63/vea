"""Editable PPTX decks from plain Open XML. No template file and no third-party library."""
import io
import posixpath
import re
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo

from . import metrics

W, H, EMU = 960, 540, 12700
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
BASE = {'light': dict(bg='#FFFFFF', ink='#16181D', muted='#565B66', line='#D5D8DE'),
        'dark': dict(bg='#14161B', ink='#F5F6F8', muted='#B4B9C4', line='#3A3F4A')}
# Lighter accents keep large numbers readable on the dark background.
BRIGHT = dict(cobalt='#9DB2FF', forest='#8AD3A2', ocean='#7FCFDC', brick='#FFB09E', plum='#EBA5DC', graphite='#D9DCE3')


def prepare(rules, spec, assumed):
    problems = []
    topics = {s['topic'] for s in spec['slides']}
    for need in ('problem', 'solution'):
        if spec['purpose'] == 'pitch' and need not in topics:
            problems.append(dict(path='slides', problem=f'has no slide with topic "{need}"',
                                 fix='Add it from the brief, ask the user, or set purpose to general.'))
    seen = {}
    for i, s in enumerate(spec['slides']):
        key = s['title'].casefold()
        if key in seen:
            problems.append(dict(path=f'slides[{i}].title', problem=f'repeats slides[{seen[key]}].title', fix='State a different claim.'))
        seen.setdefault(key, i)
    kinds = [s['layout'] for s in spec['slides']]
    for i in range(2, len(kinds)):
        if kinds[i] == kinds[i-1] == kinds[i-2]:
            problems.append(dict(path=f'slides[{i}].layout', problem='is the third identical layout in a row', fix='Use a layout that suits the content, or reorder.'))
    if kinds.count('bullets')*2 > len(kinds):
        problems.append(dict(path='slides', problem='has bullets on more than half of the slides', fix='Turn a sequence into steps, numbers into metrics or an idea into a statement.'))
    return problems, {}


class Slide:
    def __init__(self, path, colors, bg):
        self.path, self.colors, self.bg = path, colors, bg
        self.shapes, self.problems = [], []

    def _frame(self, x, y, w, h):
        return f'<a:xfrm><a:off x="{round(x*EMU)}" y="{round(y*EMU)}"/><a:ext cx="{round(w*EMU)}" cy="{round(h*EMU)}"/></a:xfrm>'

    def rect(self, x, y, w, h, color):
        n = len(self.shapes)+2
        self.shapes.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="Shape {n}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{self._frame(x, y, w, h)}'
                           f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="{color[1:]}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>')

    def text(self, field, texts, x, y, w, h, size, color, bold=False, align='l', anchor='t', bullet=False, title=False, gap=0):
        """Measure first. A text that needs more room is reported, never shrunk."""
        texts = [texts] if isinstance(texts, str) else texts
        indent = size*1.1 if bullet else 0
        # Leave 3% for small differences between renderers.
        count = [len(metrics.wrap(t, (w-indent)*.97, size, bold)) for t in texts]
        need = sum(count)*size*1.2+gap*(len(texts)-1)
        if need > h+.5:
            spare = max(1, round(sum(map(len, texts))*(1-h/need)))
            self.problems.append(dict(path=self.path+field, problem=f'needs {need:.0f} pt of height and has {h:.0f} pt',
                                      fix=f'Shorten it by about {spare} characters or split the slide.'))
        longest = max((word for t in texts for word in t.split()), key=lambda word: metrics.width(word, size, bold), default='')
        if metrics.width(longest, size, bold) > (w-indent)*.97:
            self.problems.append(dict(path=self.path+field, problem=f'has a word wider than its column: "{longest[:40]}"', fix='Use a shorter word or fewer columns.'))
        n = len(self.shapes)+2
        run = f'<a:rPr lang="{self.lang}" sz="{round(size*100)}" b="{int(bold)}" dirty="0"><a:solidFill><a:srgbClr val="{color[1:]}"/></a:solidFill><a:latin typeface="Arial"/><a:cs typeface="Arial"/></a:rPr>'
        paras = ''
        for i, t in enumerate(texts):
            space = f'<a:spcBef><a:spcPts val="{round(gap*100) if i else 0}"/></a:spcBef>'
            mark = '<a:buFont typeface="Arial"/><a:buChar char="•"/>' if bullet else '<a:buNone/>'
            margin = f'marL="{round(indent*EMU)}" indent="{-round(indent*EMU)}"' if bullet else 'marL="0" indent="0"'
            paras += f'<a:p><a:pPr {margin} algn="{align}"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc>{space}{mark}</a:pPr><a:r>{run}<a:t>{escape(t)}</a:t></a:r></a:p>'
        holder = '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr>' if title else '<p:cNvSpPr txBox="1"/><p:nvPr/>'
        name = 'Title' if title else f'Text {n}'
        self.shapes.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{n}" name="{name}"/>{holder}</p:nvSpPr><p:spPr>{self._frame(x, y, w, h)}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
                           f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}"><a:noAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')

    def xml(self):
        return (f'{HEAD}<p:sld {NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{self.bg[1:]}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                f'<p:spTree>{TREE}{"".join(self.shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


TREE = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'


def shown(value, language):
    text = f'{value:,.2f}'.rstrip('0').rstrip('.')
    return text.translate(str.maketrans(',.', '.,')) if language == 'id' else text


def draw(slide, s, d, c, language):
    m = d['margin_pt']
    room = W-2*m
    top, floor = 168, 470
    kind = s['layout']
    label, body = d['label_pt'], d['body_pt']
    if kind == 'statement':
        slide.rect(m, top+6, 5, 200, c['accent'])
        slide.text('.text', s['text'], m+30, top, room*.78, 212, 26, c['ink'], anchor='ctr')
    elif kind == 'bullets':
        slide.text('.points', s['points'], m, top, room*.86, floor-top, body+2, c['ink'], bullet=True, gap=16)
    elif kind in ('metrics', 'steps', 'team'):
        rows = s[{'metrics': 'metrics', 'steps': 'steps', 'team': 'people'}[kind]]
        gap = 32
        w = (room-gap*(len(rows)-1))/len(rows)
        # One shared height keeps the second row aligned when a single name wraps.
        named = max(len(metrics.wrap(r.get('name', ''), w*.97, body+2*(kind == 'team'), True)) for r in rows)*(body+2)*1.2
        for i, row in enumerate(rows):
            x = m+i*(w+gap)
            slide.rect(x, top+12, w, 2, c['accent'] if kind != 'team' else c['line'])
            at = f".{'people' if kind == 'team' else kind}[{i}]"
            if kind == 'metrics':
                size = d['metric_pt'] if len(rows) < 4 else 42
                slide.text(at+'.value', row['value'], x, top+36, w, size*1.25, size, c['accent'], True)
                slide.text(at+'.label', row['label'], x, top+48+size*1.25, w, 100, label+1, c['ink'])
            elif kind == 'steps':
                slide.text(at, str(i+1), x, top+30, w, 44, 34, c['accent'], True)
                slide.text(at+'.name', row['name'], x, top+80, w, min(named, 54), body, c['ink'], True)
                slide.text(at+'.text', row['text'], x, top+88+named, w, 150, label, c['muted'])
            else:
                slide.text(at+'.name', row['name'], x, top+32, w, min(named, 54), body+2, c['ink'], True)
                slide.text(at+'.role', row['role'], x, top+36+named, w, 44, label, c['accent'], True)
                if 'note' in row:
                    slide.text(at+'.note', row['note'], x, top+88+named, w, 150, label, c['muted'])
    elif kind == 'compare':
        w = (room-32)/2
        tall = max(sum(len(metrics.wrap(t, (w-56-(body-1)*1.1)*.97, body-1)) for t in s[k]['points'])*(body-1)*1.2+13*(len(s[k]['points'])-1) for k in ('left', 'right'))
        tall = min(max(tall+116, 200), floor-top)
        for i, side in enumerate(('left', 'right')):
            x = m+i*(w+32)
            fill, ink, head = (c['accent_solid'], '#FFFFFF', '#FFFFFF') if i else (c['panel'], c['ink'], c['ink'])
            slide.rect(x, top, w, tall, fill)
            slide.text(f'.{side}.heading', s[side]['heading'], x+28, top+26, w-56, 30, 22, head, True)
            slide.text(f'.{side}.points', s[side]['points'], x+28, top+80, w-56, tall-100, body-1, ink, bullet=True, gap=13)
    elif kind == 'chart':
        bars, base, peak = s['bars'], floor-34, max(b['value'] for b in s['bars'])
        slot = room/len(bars)
        slide.text('.unit', s['unit'], m, top-6, room, 20, label-2, c['muted'])
        for i, bar in enumerate(bars):
            tall = (base-top-54)*bar['value']/peak if peak else 0
            x, w = m+i*slot, slot*.62
            if tall >= .5:
                slide.rect(x, base-tall, w, tall, c['accent'] if i == len(bars)-1 else c['bar'])
            slide.text(f'.bars[{i}].value', shown(bar['value'], language), x, base-tall-28, slot-6, 24, 18, c['ink'], True)
            slide.text(f'.bars[{i}].label', bar['label'], x, base+10, slot-6, 20, label-1, c['muted'])
        slide.rect(m, base, room, 1, c['line'])
    elif kind == 'quote':
        slide.text('.quote', '“'+s['quote']+'”', m, top, room*.88, 220, 30, c['ink'])
        slide.text('.person', s['person'], m, top+240, room*.88, 26, label+1, c['accent'], True)
    if 'source' in s:
        slide.text('.source', ('Sumber: ' if language == 'id' else 'Source: ')+s['source'], m, 482, room-60, 16, d['minimum_pt'], c['muted'])


def package(slides, spec, rules):
    palette, tone = BASE[spec['background']], rules['palette'][spec['accent']]
    parts = {}
    def rels(path, rows):
        parts[path] = HEAD+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(
            f'<Relationship Id="rId{i}" Type="{t}" Target="{target}"/>' for i, (t, target) in enumerate(rows, 1))+'</Relationships>'
    rels('_rels/.rels', [(REL+'/officeDocument', 'ppt/presentation.xml'),
                         ('http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties', 'docProps/core.xml'),
                         (REL+'/extended-properties', 'docProps/app.xml')])
    count = len(slides)
    parts['ppt/presentation.xml'] = (f'{HEAD}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'
        +''.join(f'<p:sldId id="{256+i}" r:id="rId{i+3}"/>' for i in range(count))
        +f'</p:sldIdLst><p:sldSz cx="{W*EMU}" cy="{H*EMU}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    rels('ppt/_rels/presentation.xml.rels', [(REL+'/slideMaster', 'slideMasters/slideMaster1.xml'), (REL+'/theme', 'theme/theme1.xml'),
                                             *((REL+'/slide', f'slides/slide{i+1}.xml') for i in range(count))])
    holder = (f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="{56*EMU}" y="{48*EMU}"/><a:ext cx="{848*EMU}" cy="{84*EMU}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
              '<p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US"/><a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>')
    bg = '<p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
    parts['ppt/slideMasters/slideMaster1.xml'] = (f'{HEAD}<p:sldMaster {NS}><p:cSld>{bg}<p:spTree>{TREE}{holder}</p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle><a:lvl1pPr algn="l"><a:defRPr sz="3200" b="1"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></p:titleStyle><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
    rels('ppt/slideMasters/_rels/slideMaster1.xml.rels', [(REL+'/slideLayout', '../slideLayouts/slideLayout1.xml'), (REL+'/theme', '../theme/theme1.xml')])
    parts['ppt/slideLayouts/slideLayout1.xml'] = f'{HEAD}<p:sldLayout {NS} type="titleOnly" preserve="1"><p:cSld name="Title"><p:spTree>{TREE}{holder}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
    rels('ppt/slideLayouts/_rels/slideLayout1.xml.rels', [(REL+'/slideMaster', '../slideMasters/slideMaster1.xml')])
    accents = [tone['solid'], *(rules['palette'][k]['solid'] for k in sorted(rules['palette']) if k != spec['accent'])]
    named = [('dk1', palette['ink']), ('lt1', palette['bg']), ('dk2', tone['solid']), ('lt2', tone['tint']),
             *((f'accent{i}', v) for i, v in enumerate(accents, 1)), ('hlink', tone['solid']), ('folHlink', palette['muted'])]
    font = '<a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/>'
    flat = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    parts['ppt/theme/theme1.xml'] = (f'{HEAD}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="VEA"><a:themeElements><a:clrScheme name="VEA">'
        +''.join(f'<a:{k}><a:srgbClr val="{v[1:]}"/></a:{k}>' for k, v in named)
        +f'</a:clrScheme><a:fontScheme name="VEA"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme><a:fmtScheme name="VEA"><a:fillStyleLst>{flat*3}</a:fillStyleLst><a:lnStyleLst>'
        +''.join(f'<a:ln w="{w}">{flat}</a:ln>' for w in (6350, 12700, 19050))
        +f'</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>"*3}</a:effectStyleLst><a:bgFillStyleLst>{flat*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')
    for i, slide in enumerate(slides, 1):
        parts[f'ppt/slides/slide{i}.xml'] = slide.xml()
        rels(f'ppt/slides/_rels/slide{i}.xml.rels', [(REL+'/slideLayout', '../slideLayouts/slideLayout1.xml')])
    parts['docProps/core.xml'] = (f'{HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                                  f'<dc:title>{escape(spec["company"])}</dc:title><dc:creator>VEA</dc:creator><dc:language>{spec["language"]}</dc:language></cp:coreProperties>')
    parts['docProps/app.xml'] = f'{HEAD}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>VEA</Application><Slides>{count}</Slides></Properties>'
    main = 'application/vnd.openxmlformats-officedocument.presentationml.'
    types = [('/ppt/presentation.xml', main+'presentation.main+xml'), ('/ppt/slideMasters/slideMaster1.xml', main+'slideMaster+xml'),
             ('/ppt/slideLayouts/slideLayout1.xml', main+'slideLayout+xml'), ('/ppt/theme/theme1.xml', 'application/vnd.openxmlformats-officedocument.theme+xml'),
             ('/docProps/core.xml', 'application/vnd.openxmlformats-package.core-properties+xml'), ('/docProps/app.xml', 'application/vnd.openxmlformats-officedocument.extended-properties+xml'),
             *((f'/ppt/slides/slide{i}.xml', main+'slide+xml') for i in range(1, count+1))]
    first = '[Content_Types].xml'
    parts[first] = (HEAD+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                    +''.join(f'<Override PartName="{n}" ContentType="{t}"/>' for n, t in types)+'</Types>')
    out = io.BytesIO()
    # Stored entries with a fixed date keep the archive identical on every machine.
    with ZipFile(out, 'w') as z:
        for name in [first, *sorted(k for k in parts if k != first)]:
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, parts[name].encode('utf8'))
    return out.getvalue()


def render(rules, spec, _):
    d, base, tone = rules['design'], BASE[spec['background']], rules['palette'][spec['accent']]
    dark = spec['background'] == 'dark'
    c = dict(base, accent=BRIGHT[spec['accent']] if dark else tone['solid'], accent_solid=tone['solid'],
             panel='#23262E' if dark else '#F1F2F5', bar='#4A505E' if dark else '#C3C8D2')
    m, room = d['margin_pt'], W-2*d['margin_pt']
    slides = []
    def add(path, bg):
        s = Slide(path, c, bg)
        s.lang = 'id-ID' if spec['language'] == 'id' else 'en-US'
        slides.append(s)
        return s
    cover = add('', tone['solid'])
    cover.text('company', spec['company'], m, 120, room, 150, d['cover_pt'], '#FFFFFF', True, anchor='b', title=True)
    cover.text('tagline', spec['tagline'], m, 290, room*.72, 92, 26, '#FFFFFF')
    credit = [spec[k] for k in ('presenter', 'date') if k in spec]
    if credit:
        cover.text('presenter', credit, m, 440, room, 48, d['label_pt'], '#FFFFFF')
    for i, s in enumerate(spec['slides']):
        slide = add(f'slides[{i}]', c['bg'])
        slide.text('.title', s['title'], m, 48, room, d['title_lines']*d['title_pt']*1.2+2, d['title_pt'], c['ink'], True, title=True)
        draw(slide, s, d, c, spec['language'])
        slide.text('', spec['company'], m, 504, 500, 16, d['minimum_pt'], c['muted'])
        slide.text('', str(i+2), W-m-50, 504, 50, 16, d['minimum_pt'], c['muted'], align='r')
    end = add('closing', tone['solid'])
    end.text('.title', spec['closing']['title'], m, 96, room*.9, 150, 40, '#FFFFFF', True, title=True)
    end.text('.ask', spec['closing']['ask'], m, 270, room*.76, 130, 26, '#FFFFFF')
    if 'contact' in spec['closing']:
        end.text('.contact', spec['closing']['contact'], m, 458, room, 26, d['label_pt']+2, '#FFFFFF', True)
    return package(slides, spec, rules), slides


def layout(ctx):
    return [p for slide in ctx['canvas'] for p in slide.problems]


def container(ctx):
    with ZipFile(io.BytesIO(ctx['raw'])) as z:
        listed = set(z.namelist())
        if z.testzip():
            return ['The archive is damaged. Report this as a VEA defect.']
        for name in listed:
            root = ElementTree.fromstring(z.read(name))
            if name.endswith('.rels'):
                base = posixpath.dirname(posixpath.dirname(name))
                for row in root:
                    if posixpath.normpath(posixpath.join(base, row.get('Target'))) not in listed:
                        return ['A slide link is broken. Report this as a VEA defect.']
    return []


def read_back(raw):
    with ZipFile(io.BytesIO(raw)) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)), key=lambda n: int(re.search(r'\d+', n).group()))
        return [[t.text or '' for t in ElementTree.fromstring(z.read(n)).iter('{http://schemas.openxmlformats.org/drawingml/2006/main}t')] for n in names]


def content(ctx):
    pages = [' \n'.join(p) for p in read_back(ctx['raw'])]
    out = []
    for path, value in ctx['strings']:
        if path in ('purpose', 'language', 'accent', 'background') or path.endswith(('.layout', '.topic')):
            continue
        m = re.match(r'slides\[(\d+)\]', path)
        page = pages[int(m.group(1))+1] if m else pages[-1] if path.startswith('closing') else pages[0]
        if value not in page:
            out.append(f'{path} is missing from its slide.')
    return out


# Story, title and variety failures stop in prepare(), before anything is drawn.
CHECKS = dict(story=lambda ctx: [], titles=lambda ctx: [], variety=lambda ctx: [], layout=layout, package=container, content=content)
BEFORE = ()


def filename(spec):
    return 'deck-'+spec['company']


def summary(spec, _):
    order = ('problem', 'solution', 'product', 'market', 'model', 'traction', 'competition', 'team', 'plan')
    have = {s['topic'] for s in spec['slides']}
    out = dict(slides=len(spec['slides'])+2)
    if spec['purpose'] == 'pitch':
        out['topics_not_covered'] = [t for t in order if t not in have]
    return out
