"""Invoice PDF. Fixed-point arithmetic and a small PDF writer with byte-stable output."""
import datetime
from decimal import Decimal, ROUND_HALF_UP
import re

from . import metrics

PLACES = dict(IDR=0, JPY=0)
LABELS = {
    'id': dict(title='INVOICE', to='Ditagihkan kepada', issued='Tanggal', due='Jatuh tempo', amount_due='Jumlah tagihan',
               item='Deskripsi', qty='Jumlah', price='Harga satuan', amount='Total', subtotal='Subtotal', discount='Diskon',
               total='Total', paid='Sudah dibayar', pay='Pembayaran', notes='Catatan', page='Halaman', of='dari', tax_id='NPWP',
               account='a.n.', months='Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember'),
    'en': dict(title='INVOICE', to='Billed to', issued='Issued', due='Due', amount_due='Amount due',
               item='Description', qty='Quantity', price='Unit price', amount='Amount', subtotal='Subtotal', discount='Discount',
               total='Total', paid='Already paid', pay='Payment', notes='Notes', page='Page', of='of', tax_id='Tax ID',
               account='Account name', months='January February March April May June July August September October November December')}
INK, MUTED, LINE = '#16181D', '#565B66', '#D5D8DE'
WIDTH, HEIGHT = 595.28, 841.89


def number(value, places, language):
    text = f'{value:,.{places}f}'
    return text.translate(str.maketrans(',.', '.,')) if language == 'id' else text


def money(value, spec):
    sign = '-' if value < 0 else ''
    text = number(abs(value), PLACES.get(spec['currency'], 2), spec['language'])
    if spec['currency'] == 'IDR' and spec['language'] == 'id':
        return sign+'Rp'+text
    return f"{sign}{spec['currency']} {text}"


def day(iso, language):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {LABELS[language]['months'].split()[d.month-1]} {d.year}"


def prepare(rules, spec, assumed):
    """Fill derived defaults, then add exact totals under a private key."""
    problems = []
    issued = datetime.date.fromisoformat(spec['issue_date'])
    if 'number' not in spec:
        spec['number'] = f'INV-{issued:%Y%m%d}-001'
        assumed.append(dict(path='number', value=spec['number']))
    if 'due_date' not in spec:
        try:
            spec['due_date'] = (issued+datetime.timedelta(days=14)).isoformat()
        except OverflowError:
            spec['due_date'] = spec['issue_date']
        assumed.append(dict(path='due_date', value=spec['due_date']))
    if spec['due_date'] < spec['issue_date']:
        problems.append(dict(path='due_date', problem='is before the issue date', fix='Check both dates.'))
    unit = Decimal(1).scaleb(-PLACES.get(spec['currency'], 2))
    exact = lambda v: v.quantize(unit, ROUND_HALF_UP)
    for path in ['paid_amount', 'stated_total', *(f'items[{i}].unit_price' for i in range(len(spec['items'])))]:
        value = spec['items'][int(re.search(r'\d+', path).group())]['unit_price'] if path[0] == 'i' else spec.get(path, 0)
        if Decimal(str(value)) != exact(Decimal(str(value))):
            problems.append(dict(path=path, problem=f"has fractions that {spec['currency']} does not use", fix='Send a whole amount.'))
    lines = [exact(Decimal(str(i['quantity']))*Decimal(str(i['unit_price']))) for i in spec['items']]
    subtotal = sum(lines)
    discount = exact(subtotal*Decimal(str(spec['discount_percent']))/100)
    tax = exact((subtotal-discount)*Decimal(str(spec['tax_percent']))/100)
    total = subtotal-discount+tax
    paid = Decimal(str(spec['paid_amount']))
    if paid > total:
        problems.append(dict(path='paid_amount', problem=f'is above the total of {money(total, spec)}', fix='Check the deposit with the user.'))
    if 'stated_total' in spec and Decimal(str(spec['stated_total'])) != total:
        problems.append(dict(path='stated_total', problem=f'differs from the calculated total of {money(total, spec)}',
                             fix='Recheck prices, quantities, discount and tax. If they match the request, tell the user about the difference.'))
    return problems, dict(lines=lines, subtotal=subtotal, discount=discount, tax=tax, total=total, paid=paid, due=total-paid)


class Pages:
    """Draw from the top-left corner and record every text box for the layout check."""
    def __init__(self):
        self.ops, self.boxes = [], []
        self.new()

    def new(self):
        self.ops.append([])
        self.boxes.append([])

    @staticmethod
    def rgb(color):
        return ' '.join(f'{int(color[i:i+2], 16)/255:.3f}' for i in (1, 3, 5))

    def text(self, x, y, text, size=9.5, bold=False, color=INK, right=False, page=-1):
        w = metrics.width(text, size, bold)
        x = x-w if right else x
        raw = text.encode('cp1252').hex()
        self.ops[page].append(f"BT /F{2 if bold else 1} {size:g} Tf {self.rgb(color)} rg {x:.2f} {HEIGHT-y:.2f} Td <{raw}> Tj ET")
        self.boxes[page].append((x, y-.72*size, x+w, y+.2*size, text))

    def rect(self, x, y, w, h, color):
        self.ops[-1].append(f'{self.rgb(color)} rg {x:.2f} {HEIGHT-y-h:.2f} {w:.2f} {h:.2f} re f')

    def bytes(self, title, language):
        count = len(self.ops)
        kids = ' '.join(f'{7+2*i} 0 R' for i in range(count))
        label = (b'\xfe\xff'+title.encode('utf-16-be')).hex()
        objects = [f'<< /Type /Catalog /Pages 2 0 R /Lang ({language}) /ViewerPreferences << /DisplayDocTitle true >> >>',
                   f'<< /Type /Pages /Kids [{kids}] /Count {count} >>',
                   '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
                   '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
                   f'<< /Title <{label}> /Producer (VEA) >>',
                   '<< /Font << /F1 3 0 R /F2 4 0 R >> >>']
        for i, ops in enumerate(self.ops):
            body = '\n'.join(ops)
            objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {HEIGHT}] /Resources 6 0 R /Contents {8+2*i} 0 R >>')
            objects.append(f'<< /Length {len(body)} >>\nstream\n{body}\nendstream')
        # Leave streams uncompressed. Compressor output varies between Python builds.
        out, offsets = b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n', []
        for i, body in enumerate(objects, 1):
            offsets.append(len(out))
            out += f'{i} 0 obj\n{body}\nendobj\n'.encode('ascii')
        start = len(out)
        out += f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode()
        out += b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
        return out+f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()


def render(rules, spec, sums):
    lab = LABELS[spec['language']]
    design, tone = rules['design'], rules['palette'][spec['accent']]
    m, body = design['margin_pt'], design['body_pt']
    right, bottom = WIDTH-m, HEIGHT-m-24
    pdf = Pages()

    def party(x, y, who, limit):
        for line in metrics.wrap(who['name'], limit, 11, True):
            pdf.text(x, y, line, 11, True)
            y += 14
        rows = [who.get('address'), who.get('email'), who.get('phone'), f"{lab['tax_id']} {who['tax_id']}" if 'tax_id' in who else None]
        for row in filter(None, rows):
            for line in metrics.wrap(row, limit, 9):
                pdf.text(x, y, line, 9, color=MUTED)
                y += 12.5
        return y

    pdf.text(right, m+20, lab['title'], design['title_pt'], True, tone['solid'], True)
    number_lines = metrics.wrap(spec['number'], 200, 10, True)
    for i, line in enumerate(number_lines):
        pdf.text(right, m+38+13*i, line, 10, True, right=True)
    y = max(party(m, m+10, spec['seller'], 280), m+38+13*len(number_lines))+18
    pdf.text(m, y, lab['to'], 8.5, color=MUTED)
    dates = [(lab['issued'], spec['issue_date']), (lab['due'], spec['due_date'])]
    for i, (label, value) in enumerate(dates):
        pdf.text(right-150, y+15+15*i, label, 9, color=MUTED)
        pdf.text(right, y+15+15*i, day(value, spec['language']), 9, True, right=True)
    y = max(party(m, y+15, spec['buyer'], 280), y+45)+8
    pdf.rect(m, y, right-m, 44, tone['tint'])
    pdf.text(m+14, y+26, lab['amount_due'], 10, True, tone['solid'])
    pdf.text(right-14, y+28, money(sums['due'], spec), design['total_pt'], True, tone['solid'], True)
    y += 70

    edges = (right-232, right-116, right)
    def header(y):
        pdf.text(m, y, lab['item'], 8.5, True, MUTED)
        for edge, key in zip(edges, ('qty', 'price', 'amount')):
            pdf.text(edge, y, lab[key], 8.5, True, MUTED, True)
        pdf.rect(m, y+7, right-m, .8, INK)
        return y+23
    y = header(y)
    room = edges[0]-m-74
    for item, amount in zip(spec['items'], sums['lines']):
        lines = metrics.wrap(item['description'], room, body)
        if y+13*len(lines) > bottom:
            pdf.new()
            y = header(m+10)
        qty = Decimal(str(item['quantity'])).normalize()
        shown = number(qty, max(0, -qty.as_tuple().exponent), spec['language'])
        for i, line in enumerate(lines):
            pdf.text(m, y+13*i, line, body)
        pdf.text(edges[0], y, ' '.join(filter(None, (shown, item.get('unit')))), body, right=True)
        pdf.text(edges[1], y, money(Decimal(str(item['unit_price'])), spec), body, right=True)
        pdf.text(edges[2], y, money(amount, spec), body, right=True)
        y += 13*len(lines)
        pdf.rect(m, y-3, right-m, .5, LINE)
        y += 13

    rows = [(lab['subtotal'], sums['subtotal'])]
    percent = lambda v: number(Decimal(str(v)).normalize(), max(0, -Decimal(str(v)).normalize().as_tuple().exponent), spec['language'])+'%'
    if spec['discount_percent']:
        rows.append((f"{lab['discount']} {percent(spec['discount_percent'])}", -sums['discount']))
    if spec['tax_percent']:
        rows.append((f"{spec['tax_label']} {percent(spec['tax_percent'])}", sums['tax']))
    rows.append((lab['total'], sums['total']))
    if spec['paid_amount']:
        rows += [(lab['paid'], -sums['paid']), (lab['amount_due'], sums['due'])]
    if y+17*len(rows)+10 > bottom:
        pdf.new()
        y = m+10
    y += 6
    strong = {lab['total'], lab['amount_due']}
    for label, value in rows:
        if label == rows[-1][0]:
            pdf.rect(edges[0]-40, y-11, right-edges[0]+40, .8, INK)
            y += 4
        pdf.text(edges[0]-40, y, label, body, label in strong)
        pdf.text(right, y, money(value, spec), body, label in strong, right=True)
        y += 17

    pay = spec.get('payment', {})
    blocks = [(lab['pay'], [' '.join(filter(None, (pay.get('bank'), pay.get('account_number')))),
                            f"{lab['account']} {pay['account_name']}" if 'account_name' in pay else None, pay.get('instructions')]),
              (lab['notes'], [spec.get('notes')])]
    for title, texts in blocks:
        lines = [line for t in filter(None, texts) for line in metrics.wrap(t, right-m, body)]
        if not lines:
            continue
        if y+16+13.5*len(lines) > bottom:
            pdf.new()
            y = m-6
        y += 16
        pdf.text(m, y, title, body, True)
        for line in lines:
            y += 13.5
            pdf.text(m, y, line, body)
        y += 8
    for i in range(len(pdf.ops)):
        pdf.text(m, HEIGHT-m, spec['number'], 8, color=MUTED, page=i)
        pdf.text(right, HEIGHT-m, f"{lab['page']} {i+1} {lab['of']} {len(pdf.ops)}", 8, color=MUTED, right=True, page=i)
    return pdf.bytes(f"{lab['title']} {spec['number']}", spec['language']), pdf


def read_back(raw):
    """Recover the drawn text from the file itself, in drawing order."""
    return [bytes.fromhex(h.decode()).decode('cp1252') for h in re.findall(rb'<([0-9a-f]*)> Tj', raw)]


def glyphs(ctx):
    bad = metrics.encodable(''.join(v for _, v in ctx['strings']))
    return [f"The typeface lacks {' '.join(f'U+{ord(c):04X}' for c in bad[:8])}. Replace these characters."] if bad else []


def layout(ctx):
    m = ctx['rules']['design']['margin_pt']
    out = []
    for page, boxes in enumerate(ctx['canvas'].boxes, 1):
        for i, a in enumerate(boxes):
            if a[0] < m-.5 or a[2] > WIDTH-m+.5 or a[1] < m-20 or a[3] > HEIGHT-m+4:
                out.append(f'Text leaves the margin on page {page}: "{a[4][:40]}". Shorten it.')
            for b in boxes[i+1:]:
                if a[0] < b[2]-.1 and b[0] < a[2]-.1 and a[1] < b[3]-.1 and b[1] < a[3]-.1:
                    out.append(f'Text overlaps on page {page}: "{a[4][:30]}" and "{b[4][:30]}". Shorten one or lower the amount.')
    return out[:5]


def arithmetic(ctx):
    """Use integers here, so a fault in the Decimal path cannot hide itself."""
    spec, sums = ctx['spec'], ctx['prepared']
    scale = 10**PLACES.get(spec['currency'], 2)
    half = lambda n, d: (2*n+d)//(2*d)
    whole = lambda v, k: int(Decimal(str(v))*k)
    lines = [half(whole(i['quantity'], 1000)*whole(i['unit_price'], scale), 1000) for i in spec['items']]
    base = sum(lines)
    cut = half(base*whole(spec['discount_percent'], 100), 10000)
    total = base-cut+half((base-cut)*whole(spec['tax_percent'], 100), 10000)
    due = total-whole(spec['paid_amount'], scale)
    drawn = read_back(ctx['raw'])
    expected = [money(Decimal(v)/scale, spec) for v in (*lines, base, total, due)]
    if [int(v*scale) for v in sums['lines']] != lines or int(sums['total']*scale) != total or any(e not in drawn for e in expected):
        return ['Printed amounts do not match the recomputed totals. Report this as a VEA defect.']
    return []


def content(ctx):
    drawn = re.sub(r'\s+', '', ''.join(read_back(ctx['raw'])))
    skip = ('language', 'currency', 'accent', 'issue_date', 'due_date') + (() if ctx['spec']['tax_percent'] else ('tax_label',))
    return [f'{path} is missing from the PDF.' for path, value in ctx['strings']
            if path not in skip and re.sub(r'\s+', '', value) not in drawn]


# Date and stated-total failures stop in prepare(), before anything is drawn.
CHECKS = dict(arithmetic=arithmetic, stated_total=lambda ctx: [], dates=lambda ctx: [], glyphs=glyphs, layout=layout, content=content)
BEFORE = ('glyphs',)


def filename(spec):
    return 'invoice-'+spec['number']


def summary(spec, sums):
    return dict(total=money(sums['total'], spec), amount_due=money(sums['due'], spec), due_date=spec['due_date'])
