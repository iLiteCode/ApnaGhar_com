"""A4 single-page ApnaGhar payment receipt (ReportLab). Pure rendering: everything printed comes from the `data` snapshot passed in."""
import io
import os
from decimal import Decimal

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

RED, NAVY, INK, GREY, LINE, SOFT, GREEN = (HexColor(c) for c in ('#D61F45', '#17253A', '#1F2937', '#6B7280', '#E5E7EB', '#FFF5F7', '#15803D'))
W, H = A4
M = 36
_FONT_PAIRS = (('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
               ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/arialbd.ttf'))
_fonts = {}


def fonts():
    """(regular, bold, rupee sign). Falls back to Helvetica and "Rs." when no font with the rupee sign is installed."""
    if not _fonts:
        for regular, bold in _FONT_PAIRS:
            if os.path.exists(regular) and os.path.exists(bold):
                pdfmetrics.registerFont(TTFont('AG', regular))
                pdfmetrics.registerFont(TTFont('AG-Bold', bold))
                _fonts.update(r='AG', b='AG-Bold', inr='\u20b9')
                break
        else:
            _fonts.update(r='Helvetica', b='Helvetica-Bold', inr='Rs. ')
    return _fonts['r'], _fonts['b'], _fonts['inr']


def indian(amount_minor):
    """12345678 paise -> '1,23,456.78' (Indian digit grouping)."""
    sign = '-' if amount_minor < 0 else ''
    rupees, paise = divmod(abs(int(amount_minor)), 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ','.join(([head] if head else []) + groups + [tail])
    return f'{sign}{s}.{paise:02d}'


_ONES = ('', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen',
         'Seventeen', 'Eighteen', 'Nineteen')
_TENS = ('', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety')


def _words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return (_TENS[n // 10] + ' ' + _ONES[n % 10]).strip()
    if n < 1000:
        return (_ONES[n // 100] + ' Hundred ' + _words(n % 100)).strip()
    for size, name in ((10000000, 'Crore'), (100000, 'Lakh'), (1000, 'Thousand')):
        if n >= size:
            return (_words(n // size) + f' {name} ' + _words(n % size)).strip()
    return ''


def in_words(amount_minor):
    rupees, paise = divmod(int(amount_minor), 100)
    out = f"Rupees {_words(rupees) or 'Zero'}"
    if paise:
        out += f' and {_words(paise)} Paise'
    return out + ' Only'


class _Page:
    def __init__(self, c):
        self.c = c
        self.r, self.b, self.inr = fonts()

    def money(self, minor):
        return f'{self.inr}{indian(minor)}'

    def text(self, x, y, value, size=8.5, bold=False, color=INK, align='left', width=None):
        c, font = self.c, self.b if bold else self.r
        value = str(value)
        if width:                                   # shrink, then cut, so nothing runs into its neighbour
            while size > 6 and pdfmetrics.stringWidth(value, font, size) > width:
                size -= 0.4
            if pdfmetrics.stringWidth(value, font, size) > width:
                while value and pdfmetrics.stringWidth(value + '…', font, size) > width:
                    value = value[:-1]
                value += '…'
        c.setFont(font, size)
        c.setFillColor(color)
        {'left': c.drawString, 'right': c.drawRightString, 'center': c.drawCentredString}[align](x, y, value)

    def wrap(self, x, y, value, width, size=8.5, lines=2, color=INK, bold=False, leading=None, align='left'):
        parts = simpleSplit(str(value), self.b if bold else self.r, size, width)
        if len(parts) > lines:
            parts = parts[:lines]
            parts[-1] = parts[-1][:-1] + '…'
        for part in parts:
            self.text(x, y, part, size, bold, color, align, width)
            y -= leading or size * 1.35
        return y

    def house(self, x, y, s, body=RED, door=white):
        c = self.c
        c.setFillColor(body)
        p = c.beginPath()
        p.moveTo(x, y + s * .52)
        p.lineTo(x + s * .5, y + s)
        p.lineTo(x + s, y + s * .52)
        p.lineTo(x + s * .86, y + s * .52)
        p.lineTo(x + s * .86, y)
        p.lineTo(x + s * .14, y)
        p.lineTo(x + s * .14, y + s * .52)
        p.close()
        c.drawPath(p, fill=1, stroke=0)
        c.setFillColor(door)
        for dx, dy in ((.32, .30), (.54, .30), (.32, .08), (.54, .08)):
            c.rect(x + s * dx, y + s * dy, s * .14, s * .14, fill=1, stroke=0)

    def lines_of(self, value, width, size=8.4, limit=2):
        """Break a long value (names, e-mail addresses without spaces) over at most `limit` lines instead of cutting it."""
        out, line = [], ''
        for word in str(value).split():
            candidate = f'{line} {word}'.strip()
            if pdfmetrics.stringWidth(candidate, self.b, size) <= width:
                line = candidate
                continue
            if line:
                out.append(line)
            line = word
            while pdfmetrics.stringWidth(line, self.b, size) > width:
                cut = len(line) - 1
                while cut > 1 and pdfmetrics.stringWidth(line[:cut], self.b, size) > width:
                    cut -= 1
                out.append(line[:cut])
                line = line[cut:]
        out.append(line)
        return out if len(out) <= limit else out[:limit - 1] + [''.join(out[limit - 1:])]

    def box(self, x, top, w, h, title, fill=white):
        c = self.c
        c.setStrokeColor(LINE)
        c.setFillColor(fill)
        c.roundRect(x, top - h, w, h, 5, fill=0, stroke=1)
        c.setFillColor(SOFT)
        c.rect(x + 1, top - 17, w - 2, 16, fill=1, stroke=0)
        self.text(x + 8, top - 12, title.upper(), 8, True, RED)

    def pairs(self, x, y, rows, label_w, value_w, step=13.5):
        for label, value in rows:
            self.text(x, y, label, 7.8, False, GREY, width=label_w - 4)
            self.text(x + label_w, y, value or 'Not provided', 8.4, True, INK, width=value_w)
            y -= step
        return y


def render(data, logo_bytes=None):
    """data: see receipts.receipt_data(). Returns the PDF bytes."""
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4, pageCompression=1)
    c.setTitle(f"ApnaGhar Receipt {data['number']}")
    c.setAuthor(data['company']['name'])
    p = _Page(c)
    company, customer, sub, pay, tax = (data[k] for k in ('company', 'customer', 'subscription', 'payment', 'tax'))
    sample, test = data.get('sample'), data.get('mode') != 'live'

    c.saveState()                                   # watermark (the transparency is part of the colour, so it survives setFillColor)
    p.house(W / 2 - 130, H / 2 - 150, 260, Color(RED.red, RED.green, RED.blue, alpha=0.045), Color(1, 1, 1, alpha=0))
    c.restoreState()
    if sample or test:
        c.saveState()
        c.setFillColor(RED)
        c.setFillAlpha(0.09)
        c.translate(W / 2, H / 2 - 20)
        c.rotate(38)
        c.setFont(p.b, 50 if sample else 66)
        c.drawCentredString(0, 0, 'SAMPLE – NOT VALID' if sample else 'TEST PAYMENT')
        c.restoreState()

    c.setFillColor(NAVY)
    c.rect(0, H - 8, W, 8, fill=1, stroke=0)
    c.setFillColor(RED)
    c.rect(0, H - 11, W, 3, fill=1, stroke=0)

    top = H - 34
    drawn = False
    if logo_bytes:
        try:
            img = ImageReader(io.BytesIO(logo_bytes))
            iw, ih = img.getSize()
            scale = min(120 / iw, 44 / ih)
            c.drawImage(img, M, top - ih * scale, iw * scale, ih * scale, mask='auto')
            drawn = True
        except Exception:     # noqa: BLE001 - fall back to the drawn mark
            drawn = False
    if not drawn:
        p.house(M, top - 36, 36)
        p.text(M + 44, top - 20, 'Apna', 20, True, NAVY)
        p.text(M + 44 + pdfmetrics.stringWidth('Apna', p.b, 20), top - 20, 'Ghar', 20, True, RED)
    p.text(M, top - 52, 'Find. Buy. Rent. Live Better.', 8.5, False, GREY)

    rx, rw, y = W - M, 270, top - 6
    y = p.wrap(rx, y, company['name'], rw, 11, 2, NAVY, True, align='right')
    if company.get('address'):
        y = p.wrap(rx, y, company['address'], rw, 8, 3, GREY, align='right')
    for line in (' · '.join(x for x in (company.get('email'), company.get('phone')) if x), company.get('website'), f"GSTIN: {company['gstin']}" if company.get('gstin') else ''):
        if line:
            y = p.wrap(rx, y, line, rw, 8, 1, GREY, align='right')

    y = min(y, top - 62) - 6
    c.setStrokeColor(LINE)
    c.line(M, y, W - M, y)
    y -= 22
    title = 'TAX INVOICE CUM PAYMENT RECEIPT' if data.get('tax_invoice') else 'SUBSCRIPTION PAYMENT RECEIPT'
    p.text(W / 2, y, title, 14, True, NAVY, 'center', 380)
    p.text(W / 2, y - 13, 'Customer Copy', 8.5, False, GREY, 'center')
    status = 'SAMPLE' if sample else pay['status'].upper().replace('_', ' ')
    c.setFillColor(GREEN if status == 'PAID' else RED)
    c.roundRect(W - M - 74, y - 12, 74, 22, 11, fill=1, stroke=0)
    p.text(W - M - 37, y - 5, status, 9.5 if len(status) < 9 else 6.5, True, white, 'center')
    y -= 24
    if sample or test:
        c.setFillColor(RED)
        c.roundRect(M, y - 17, W - 2 * M, 17, 4, fill=1, stroke=0)
        p.text(W / 2, y - 12, 'SAMPLE – NOT VALID FOR PAYMENT' if sample else 'TEST PAYMENT – NOT A VALID TAX INVOICE', 9.5, True, white, 'center')
        y -= 24

    half = (W - 2 * M - 10) / 2
    h = 116
    p.box(M, y, half, h, 'Receipt information')
    p.pairs(M + 8, y - 30, [('Receipt number', data['number']), ('Receipt date', data['date']), ('Financial year', data['financial_year']),
                            ('Transaction ID', data['transaction_id']), ('Payment status', 'Sample' if sample else pay['status'].replace('_', ' ').title())], 74, half - 90)
    bx = M + half + 10
    p.box(bx, y, half, h, 'Billed to')
    yy = y - 30
    for label, value in (('Customer ID', customer['id']), ('Name', customer['name']), ('E-mail', customer['email']), ('Mobile', customer['mobile']),
                         ('Address', customer.get('address'))):
        p.text(bx + 8, yy, label, 7.8, False, GREY)
        for part in p.lines_of(value or 'Not provided', half - 72):
            p.text(bx + 64, yy, part, 8.4, True, INK, width=half - 72)
            yy -= 10
        yy -= 3.5
    y -= h + 9

    benefits = sub['benefits'][:6]
    h = 90 + 11 * max(1, (len(benefits) + 1) // 2)
    p.box(M, y, W - 2 * M, h, 'Subscription')
    p.text(M + 8, y - 31, sub['plan_name'], 11.5, True, NAVY, width=W - 2 * M - 16)
    p.wrap(M + 8, y - 43, sub.get('description') or '', W - 2 * M - 16, 8, 1, GREY)
    col = (W - 2 * M - 16) / 4
    for i, (label, value) in enumerate((('Start date', sub['start']), ('Expiry date', sub['expiry']), ('Validity', sub['validity']), ('Total units', str(sub['units'])))):
        p.text(M + 8 + i * col, y - 57, label, 7.5, False, GREY)
        p.text(M + 8 + i * col, y - 69, value, 9, True, INK, width=col - 8)
    p.text(M + 8, y - 82, 'Purchased benefits', 7.5, False, GREY)
    for i, b in enumerate(benefits):
        p.text(M + 8 + (i % 2) * (W - 2 * M - 16) / 2, y - 93 - 11 * (i // 2), f"• {b['label']}: {b['units']} units", 8.2, False, INK, width=(W - 2 * M) / 2 - 16)
    y -= h + 9

    cols = [('#', 20, 'left'), ('Description', 150, 'left'), ('Original price', 72, 'right'), ('Discount', 66, 'right'), ('Taxable', 70, 'right'), ('Tax', 56, 'right'),
            ('Amount', W - 2 * M - 434, 'right')]
    c.setFillColor(NAVY)
    c.rect(M, y - 18, W - 2 * M, 18, fill=1, stroke=0)
    x = M
    for label, w, align in cols:
        p.text(x + 6 if align == 'left' else x + w - 6, y - 12, label, 7.8, True, white, align, w - 8)
        x += w
    y -= 18
    discount = pay['original_minor'] - pay['paid_minor'] + (tax.get('tax_minor', 0) if tax.get('applied') and not tax.get('inclusive') else 0)
    values = ['1', f"{sub['plan_name']} subscription", p.money(pay['original_minor']),
              (p.money(discount) + (f" ({pay['discount_percent']}%)" if pay.get('discount_percent') else '')) if discount > 0 else '—',
              p.money(tax['taxable_minor']) if tax.get('applied') else '—', p.money(tax['tax_minor']) if tax.get('applied') else '—', p.money(pay['paid_minor'])]
    x = M
    for (label, w, align), value in zip(cols, values):
        p.text(x + 6 if align == 'left' else x + w - 6, y - 15, value, 8.4, False, INK, align, w - 10)
        x += w
    y -= 24
    c.setStrokeColor(LINE)
    c.line(M, y, W - M, y)

    def total_line(label, value, strong=False):
        nonlocal y
        y -= 14 if not strong else 19
        p.text(W - M - 110, y, label, 8.4 if not strong else 10.5, strong, NAVY if strong else GREY, 'right')
        p.text(W - M - 6, y, value, 8.4 if not strong else 12, True, RED if strong else INK, 'right', 104)
    if tax.get('applied'):
        total_line('Taxable value', p.money(tax['taxable_minor']))
        for label, rate, amount in tax['lines']:
            total_line(f'{label} @ {Decimal(rate):f}%', p.money(amount))
    total_line('Total amount paid', p.money(pay['paid_minor']), True)
    y -= 15
    p.text(M, y, 'Amount in words:', 7.8, False, GREY)
    y = p.wrap(M + 76, y, in_words(pay['paid_minor']), W - 2 * M - 76, 8.6, 2, INK, True)
    if tax.get('applied'):
        details = ' · '.join(x for x in (f"SAC: {tax['sac']}" if tax.get('sac') else '', f"Place of supply: {tax['place']}" if tax.get('place') else '',
                                          'Prices include tax' if tax.get('inclusive') else 'Tax added to price') if x)
        y = p.wrap(M, y, details, W - 2 * M, 7.8, 1, GREY)
    y -= 4

    h = 74
    p.box(M, y, W - 2 * M, h, 'Transaction details')
    p.pairs(M + 8, y - 31, [('Payment gateway', 'Razorpay'), ('Payment method', pay['method']), ('Payment date', pay['paid_at'])], 82, half - 96)
    p.pairs(bx + 8, y - 31, [('Payment ID', pay['payment_id']), ('Order ID', pay['order_id']), ('Outstanding', p.money(0))], 62, half - 76)
    y -= h

    fy = 98
    c.setStrokeColor(RED)
    c.setLineWidth(1.2)
    c.line(M, fy, W - M, fy)
    c.setLineWidth(1)
    p.text(W / 2, fy - 15, 'Thank you for choosing ApnaGhar.', 10.5, True, NAVY, 'center')
    yy = p.wrap(W / 2, fy - 28, company.get('footer') or 'Keep this receipt for future reference.', W - 2 * M, 8, 2, INK, align='center')
    p.text(W / 2, yy - 1, 'This is a computer-generated payment receipt. No physical signature is required.', 7.8, False, GREY, 'center')
    support = ' · '.join(x for x in (f"Support: {company['email']}" if company.get('email') else '', company.get('phone'), company.get('website')) if x)
    p.text(W / 2, yy - 13, support, 7.8, False, GREY, 'center', W - 2 * M)
    c.setFillColor(NAVY)
    c.rect(0, 0, W, 8, fill=1, stroke=0)
    c.showPage()
    c.save()
    return out.getvalue()
