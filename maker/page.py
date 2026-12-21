"""One standalone landing page. Every supplied text is escaped and no script is emitted."""
from html import escape
from html.parser import HTMLParser
import re

if __package__ and '.' in __package__:
    from ..vea_validate import check_bytes
else:
    from vea_validate import check_bytes

LABELS = {'id': dict(skip='Langsung ke isi', contact='Kontak', whatsapp='WhatsApp', email='Email', phone='Telepon', address='Alamat', hours='Jam buka'),
          'en': dict(skip='Skip to content', contact='Contact', whatsapp='WhatsApp', email='Email', phone='Phone', address='Address', hours='Hours')}
INK, MUTED, PAPER, RULE = '#17191E', '#545A66', '#FFFFFF', '#DCDFE5'
FACES = dict(modern='system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif',
             classic='"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua",Georgia,serif')

CSS = '''*,*::before,*::after{box-sizing:border-box}
html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;color:INK;background:PAPER;font:BODYpx/1.6 SANS;overflow-wrap:break-word}
h1,h2,h3,p,ul,ol,dl,dd,figure,blockquote{margin:0;padding:0}
h1,h2{font-family:FACE;font-weight:WEIGHT;letter-spacing:TRACK;line-height:1.08;text-wrap:balance}
h2{font-size:clamp(1.75rem,1.2rem + 2.2vw,2.75rem);max-width:20ch}
h3{font-size:1.125rem;line-height:1.35}
a{color:SOLID;text-underline-offset:.2em}
a:focus-visible,summary:focus-visible{outline:3px solid INK;outline-offset:3px;border-radius:4px}
.wrap{width:min(WIDTHpx,100% - 2.5rem);margin-inline:auto}
.skip{position:absolute;left:-999px;top:0;padding:.75rem 1rem;background:PAPER;color:INK;z-index:2}
.skip:focus{left:1rem}
.bar{display:flex;flex-wrap:wrap;gap:.5rem 1.5rem;align-items:center;justify-content:space-between;padding-block:1.25rem}
.bar strong{font:WEIGHT 1.25rem/1.2 FACE}
.bar a{display:inline-flex;align-items:center;min-height:TOUCHpx;font-weight:600}
.button{display:inline-flex;align-items:center;justify-content:center;min-height:56px;padding:.75rem 1.75rem;border-radius:10px;background:SOLID;color:PAPER;font-weight:650;font-size:1.0625rem;text-decoration:none;text-align:center}
.button:hover{background:INK}
.lead{font-size:clamp(1.125rem,1rem + .6vw,1.375rem);line-height:1.5;color:MUTED;max-width:38ch}
.note{color:MUTED;font-size:.9375rem}
.act{display:flex;flex-wrap:wrap;gap:.75rem 1.25rem;align-items:center}
.hero h1{font-size:clamp(2.5rem,1.4rem + 5vw,5rem)}
.split .hero{display:grid;gap:2.5rem;padding-block:clamp(2rem,6vw,5rem) clamp(3rem,8vw,6.5rem)}
.split .words{display:grid;gap:1.75rem;justify-items:start;align-content:center}
.split .facts{background:SOLID;color:PAPER;border-radius:16px;padding:clamp(1.5rem,4vw,2.75rem);display:grid;gap:1.5rem;align-content:end}
.split .facts dd{font:WEIGHT clamp(1.375rem,1.1rem + 1.2vw,2rem)/1.2 FACE}
.facts dt{font-size:.9375rem}
.poster .top{background:SOLID;color:PAPER}
.poster .top a:not(.button),.poster .top .lead,.poster .top .note{color:PAPER}
.poster .top a:focus-visible{outline-color:PAPER}
.poster .hero{display:grid;gap:2rem;justify-items:start;padding-block:clamp(3rem,10vw,8rem) clamp(2.5rem,6vw,5rem)}
.poster .hero h1{font-size:clamp(2.75rem,1rem + 8.5vw,7.5rem);line-height:1.06;max-width:14ch}
.poster .top .button{background:PAPER;color:INK}
.poster .top .button:hover{background:TINT}
.poster .facts{display:grid;gap:1.25rem 2rem;padding-block:1.75rem 2.25rem;border-top:1px solid PAPER}
.poster .facts dd{font-weight:650;font-size:1.125rem}
section{padding-block:clamp(3rem,7vw,5.5rem)}
section>.wrap{display:grid;gap:clamp(1.75rem,4vw,3rem)}
section+section>.wrap{border-top:1px solid RULE;padding-top:clamp(3rem,7vw,5.5rem)}
section+section{padding-top:0}
.grid{display:grid;gap:2rem;list-style:none}
.grid p,.offers p,.story p,details p{color:MUTED;max-width:62ch}
.grid h3{margin-bottom:.375rem}
.steps{counter-reset:n}
.steps li{counter-increment:n;display:grid;grid-template-columns:2.75rem 1fr;gap:.75rem}
.steps li::before{content:counter(n);font:WEIGHT 2rem/1 FACE;color:SOLID}
.offers{list-style:none}
.offers li{display:grid;grid-template-columns:1fr auto;gap:.125rem 1.5rem;padding-block:1.125rem;border-bottom:1px solid RULE}
.offers li:first-child{border-top:1px solid RULE}
.offers .price{font-weight:650;font-variant-numeric:tabular-nums;text-align:right}
.offers p{grid-column:1/-1}
.story{display:grid;gap:1rem}
.quotes{display:grid;gap:2.5rem}
.quotes blockquote{font:WEIGHT clamp(1.375rem,1.1rem + 1.4vw,2.125rem)/1.3 FACE;max-width:28ch}
html[lang] blockquote{quotes:"\201c" "\201d"}
blockquote::before{content:open-quote}
blockquote::after{content:close-quote}
.quotes figcaption{margin-top:.75rem;color:MUTED}
details{border-bottom:1px solid RULE}
details:first-child{border-top:1px solid RULE}
summary{cursor:pointer;font-weight:650;padding-block:1.125rem;min-height:TOUCHpx}
details p{padding-bottom:1.25rem}
.end{background:TINT}
.end .wrap{display:grid;gap:2.5rem;padding-block:clamp(3rem,7vw,5.5rem)}
.end .go{display:grid;gap:1.5rem;justify-items:start;align-content:start}
.end dl{display:grid;gap:1.25rem}
.end dt{color:MUTED;font-size:.9375rem}
.end dd{white-space:pre-line}
.end dd a{display:inline-block;padding-block:.375rem}
@media (min-width:56rem){
.split .hero{grid-template-columns:minmax(0,1.55fr) minmax(0,1fr)}
.split .hero.solo{grid-template-columns:1fr}
.poster .facts{grid-template-columns:repeat(auto-fit,minmax(12rem,1fr))}
section>.wrap{grid-template-columns:minmax(0,1fr) minmax(0,1.7fr)}
.grid{grid-template-columns:repeat(2,minmax(0,1fr))}
.steps{grid-template-columns:1fr}
.end .wrap{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr)}
}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
@media print{.button{border:1px solid INK}}'''


def digits(number, assumed=None):
    value = re.sub(r'\D', '', number)
    if number.strip()[0] != '+' and value.startswith('0'):
        value = '62'+value[1:]
        if assumed is not None:
            assumed.append(dict(path='contact.whatsapp', value='+'+value))
    return value


def prepare(rules, spec, assumed):
    problems = []
    contact = spec.get('contact', {})
    if 'href' in spec['cta']:
        target = spec['cta']['href']
    elif 'whatsapp' in contact:
        target = 'https://wa.me/'+digits(contact['whatsapp'], assumed)
    elif 'email' in contact:
        target = 'mailto:'+contact['email']
    elif 'phone' in contact:
        target = 'tel:'+re.sub(r'[^\d+]', '', contact['phone'])
    else:
        target = ''
        problems.append(dict(path='cta.href', problem='has no target', fix='Ask where the button should lead, or add WhatsApp, email or phone to contact.'))
    if 'href' not in spec['cta'] and target:
        assumed.append(dict(path='cta.href', value=target))
    if 'description' not in spec:
        text = spec['lead']
        spec['description'] = text if len(text) <= 160 else text[:157].rsplit(' ', 1)[0].rstrip(',;:.')+'…'
    return problems, dict(target=target)


def render(rules, spec, ready):
    e, lab, d = escape, LABELS[spec['language']], rules['design']
    tone = rules['palette'][spec['accent']]
    classic = spec['voice'] == 'classic'
    swap = dict(INK=INK, PAPER=PAPER, MUTED=MUTED, RULE=RULE, SOLID=tone['solid'], TINT=tone['tint'], BODY=str(d['body_px']),
                WIDTH=str(d['content_width_px']), TOUCH=str(d['touch_target_px']), SANS=FACES['modern'], FACE=FACES[spec['voice']],
                WEIGHT='600' if classic else '750', TRACK='-.015em' if classic else '-.03em')
    css = re.sub(r'\b(?:'+'|'.join(swap)+r')(?=px|\b)', lambda m: swap[m.group()], CSS)
    href = e(ready['target'])
    button = f'<a class="button" href="{href}">{e(spec["cta"]["label"])}</a>'
    note = f'<p class="note">{e(spec["cta"]["note"])}</p>' if 'note' in spec['cta'] else ''
    facts = ''
    if 'facts' in spec:
        facts = '<dl class="facts'+(' wrap' if spec['look'] == 'poster' else '')+'">'+''.join(
            f'<div><dt>{e(f["label"])}</dt><dd>{e(f["value"])}</dd></div>' for f in spec['facts'])+'</dl>'
    words = f'<h1>{e(spec["headline"])}</h1>\n<p class="lead">{e(spec["lead"])}</p>\n<div class="act">{button}{note}</div>'
    bar = f'<header class="bar wrap"><strong>{e(spec["brand"])}</strong><a href="#contact">{lab["contact"]}</a></header>'
    if spec['look'] == 'split':
        top = f'{bar}\n<main id="main">\n<div class="hero wrap{"" if facts else " solo"}"><div class="words">{words}</div>{facts}</div>'
    else:
        top = f'<div class="top">{bar}\n<div class="hero wrap" id="main">{words}</div>\n{facts}</div>\n<main>'
    blocks = []
    for i, s in enumerate(spec['sections'], 1):
        kind = s['kind']
        if kind == 'story':
            inner = '<div class="story">'+''.join(f'<p>{e(p)}</p>' for p in s['text'].split('\n') if p)+'</div>'
        elif kind == 'offers':
            inner = '<ul class="offers">'+''.join(f'<li><h3>{e(o["name"])}</h3><span class="price">{e(o["price"])}</span>'
                                                  +(f'<p>{e(o["text"])}</p>' if 'text' in o else '')+'</li>' for o in s['items'])+'</ul>'
        elif kind == 'quotes':
            inner = '<div class="quotes">'+''.join(f'<figure><blockquote>{e(q["quote"])}</blockquote><figcaption>{e(q["person"])}</figcaption></figure>' for q in s['items'])+'</div>'
        elif kind == 'faq':
            inner = '<div>'+''.join(f'<details><summary>{e(q["question"])}</summary><p>{e(q["answer"])}</p></details>' for q in s['items'])+'</div>'
        else:
            tag, name = ('ol', 'grid steps') if kind == 'steps' else ('ul', 'grid')
            inner = f'<{tag} class="{name}">'+''.join(f'<li><div><h3>{e(o["name"])}</h3><p>{e(o["text"])}</p></div></li>' for o in s['items'])+f'</{tag}>'
        blocks.append(f'<section aria-labelledby="s{i}"><div class="wrap"><h2 id="s{i}">{e(s["title"])}</h2>\n{inner}</div></section>')
    rows = ''
    for key, value in spec.get('contact', {}).items():
        link = {'whatsapp': 'https://wa.me/'+digits(value) if key == 'whatsapp' else '', 'email': 'mailto:'+value,
                'phone': 'tel:'+re.sub(r'[^\d+]', '', value)}.get(key)
        shown = f'<a href="{e(link)}">{e(value)}</a>' if link else e(value)
        rows += f'<div><dt>{lab[key]}</dt><dd>{shown}</dd></div>'
    title = f'{spec["brand"]} · {spec["headline"]}'
    meta = f'<meta name="description" content="{e(spec["description"])}">\n<meta property="og:title" content="{e(title)}">\n<meta property="og:description" content="{e(spec["description"])}">\n<meta property="og:type" content="website">'
    if 'url' in spec:
        meta += f'\n<link rel="canonical" href="{e(spec["url"])}">\n<meta property="og:url" content="{e(spec["url"])}">'
    html = f'''<!doctype html>
<html lang="{spec['language']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
{meta}
<meta name="theme-color" content="{tone['solid'] if spec['look'] == 'poster' else PAPER}">
<style>
{css}
</style>
</head>
<body class="{spec['look']}">
<a class="skip" href="#main">{lab['skip']}</a>
{top}
{chr(10).join(blocks)}
</main>
<footer class="end" id="contact"><div class="wrap"><div class="go"><h2>{e(spec['brand'])}</h2>{button}</div>{f'<dl>{rows}</dl>' if rows else ''}</div></footer>
</body>
</html>
'''
    return html.encode('utf8'), None


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.text, self.ids = [], [], set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        self.text.append('\n')

    def handle_data(self, data):
        self.text.append(data)


def parsed(ctx):
    reader = Reader()
    reader.feed(ctx['raw'].decode('utf8'))
    reader.close()
    return reader


def structure(ctx):
    try:
        check_bytes(ctx['raw'], 'html')
    except ValueError as error:
        return [str(error)]
    count = sum(tag == 'h1' for tag, _ in parsed(ctx).tags)
    return [] if count == 1 else [f'The page has {count} main headings.']


def headings(ctx):
    levels = [int(tag[1]) for tag, _ in parsed(ctx).tags if re.fullmatch('h[1-6]', tag)]
    return ['Heading levels skip a step.'] if any(b > a+1 for a, b in zip([0, *levels], levels)) else []


def links(ctx):
    page = parsed(ctx)
    bad = [a.get('href', '') for tag, a in page.tags if tag == 'a' and not (
        re.match(r'https?://|mailto:|tel:', a.get('href', '')) or a.get('href', '#')[1:] in page.ids)]
    return [f'Link has no valid target: {bad[0]}'] if bad else []


def standalone(ctx):
    page = parsed(ctx)
    text = ctx['raw'].decode('utf8')
    css = text.split('<style>', 1)[1].split('</style>', 1)[0]
    loads = [t for t, a in page.tags if t in ('script', 'iframe', 'img', 'object', 'embed', 'form', 'base', 'video', 'audio')
             or t == 'link' and a.get('rel') != 'canonical' or any(k.startswith('on') or k in ('src', 'srcset') for k in a)]
    return ['The page would run code or load another file.'] if loads or 'url(' in css or '@import' in css else []


def ratio(a, b):
    def light(color):
        parts = [int(color[i:i+2], 16)/255 for i in (1, 3, 5)]
        r, g, b = (c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in parts)
        return .2126*r+.7152*g+.0722*b
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x+.05)/(y+.05)


def contrast(ctx):
    tone, least = ctx['rules']['palette'][ctx['spec']['accent']], ctx['rules']['design']['minimum_contrast']
    pairs = [(INK, PAPER), (MUTED, PAPER), (tone['solid'], PAPER), (INK, tone['tint']), (MUTED, tone['tint']), (tone['solid'], tone['tint'])]
    return [f'{a} on {b} is below {least}:1.' for a, b in pairs if ratio(a, b) < least]


def content(ctx):
    drawn = ' '.join(''.join(parsed(ctx).text).split())
    skip = ('language', 'look', 'voice', 'accent', 'description', 'url', 'cta.href')
    out = []
    for path, value in ctx['strings']:
        if path in skip or path.endswith('.kind'):
            continue
        parts = value.split('\n') if path.endswith('.text') else [value]
        if any(' '.join(p.split()) not in drawn for p in parts):
            out.append(f'{path} is missing from the page.')
    return out


CHECKS = dict(structure=structure, headings=headings, links=links, standalone=standalone, contrast=contrast, content=content)
BEFORE = ()


def filename(spec):
    return 'landing-'+spec['brand']


def summary(spec, ready):
    return dict(button_leads_to=ready['target'], sections=[s['kind'] for s in spec['sections']])
