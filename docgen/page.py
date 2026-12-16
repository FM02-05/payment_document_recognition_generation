"""Страница PDF (PyMuPDF) с одновременной записью токенов (слово, bbox, класс, поле).
Шрифты вшиваются как Type0/Identity-H с подмножеством и ToUnicode — открываются одинаково в Preview,
Chrome/pdf.js, Acrobat и импортёрах (в отличие от простых TrueType-подмножеств reportlab).
Координаты дизайна — в «единицах дизайна» (px исходного образца); u переводит их в pt.
Все bbox в выходных данных — pt, начало координат в левом верхнем углу."""
from __future__ import annotations
import io, os
import fitz
from .schema import RECOGNIZE

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
_FILES = {
    "serif": "LiberationSerif-Regular.ttf", "serif-b": "LiberationSerif-Bold.ttf", "serif-i": "LiberationSerif-Italic.ttf",
    "sans": "LiberationSans-Regular.ttf", "sans-b": "LiberationSans-Bold.ttf", "sans-i": "LiberationSans-Italic.ttf",
    "dejavu": "DejaVuSans.ttf", "dejavu-b": "DejaVuSans-Bold.ttf", "dejavu-i": "DejaVuSans-Oblique.ttf",
}
_fonts: dict[str, fitz.Font] = {}
def get_font(name):
    if name not in _fonts:
        _fonts[name] = fitz.Font(fontfile=os.path.join(FONT_DIR, _FILES[name]))
    return _fonts[name]

# ---- классы токенов по имени поля
LABEL_BY_SUFFIX = {
    "inn": "INN", "kpp": "KPP", "bik": "BIK", "acct": "ACC", "corr": "CORR_ACC", "amount": "AMOUNT",
    "amount_words": "AMOUNT_WORDS", "name": "NAME", "bank_name": "BANK_NAME", "address": "ADDRESS",
    "purpose": "PURPOSE", "kbk": "KBK", "doc_no": "DOC_NO", "doc_date": "DOC_DATE",
    "vat_amount": "VAT", "vat_rate": "VAT", "item_name": "ITEM_NAME", "total": "TOTAL",
    # новые поля платёжного поручения
    "pay_kind": "PAY_KIND", "op_type": "OP_TYPE", "kvd": "KVD", "order_no": "PAY_ORDER", "uin": "UIN",
    "status": "PAYER_STATUS", "oktmo": "OKTMO", "basis": "TAX_BASIS", "period": "TAX_PERIOD",
    "tax_doc_no": "TAX_DOC_NO", "tax_doc_date": "TAX_DOC_DATE",
}

# номер поля платёжного поручения (форма 0401060) по имени поля эталона
PP_FIELD_NO = {
    "doc_no": 3, "doc_date": 4, "pay_kind": 5, "amount_words": 6, "amount": 7,
    "payer.name": 8, "payer.acct": 9, "payer.bank_name": 10, "payer.bik": 11, "payer.corr": 12,
    "payee.bank_name": 13, "payee.bik": 14, "payee.corr": 15, "payee.name": 16, "payee.acct": 17,
    "op_type": 18, "kvd": 20, "order_no": 21, "uin": 22, "purpose": 24, "payer.inn": 60, "payee.inn": 61,
    "status": 101, "payer.kpp": 102, "payee.kpp": 103, "kbk": 104, "oktmo": 105, "basis": 106,
    "period": 107, "tax_doc_no": 108, "tax_doc_date": 109,
}
# приоритет распознавания (1 — наивысший) из требований к «Уверенности»
PP_PRIORITY = {7: 1, 13: 3, 14: 1, 15: 1, 16: 1, 17: 1, 18: 3, 19: 3, 20: 1, 21: 1, 22: 1, 23: 3, 24: 1, 61: 1,
               101: 2, 103: 1, 104: 1, 105: 1, 106: 1, 107: 1, 108: 1, 109: 1, 110: 3}
INV_PRIORITY = {"payee.bank_name": 3, "payee.bik": 1, "payee.corr": 3, "payee.name": 1, "payee.acct": 1, "purpose": 1,
                "payee.inn": 1, "payee.kpp": 1, "total": 1, "vat_amount": 1, "amount": 1, "doc_no": 1, "doc_date": 1}

def label_of(field):
    if not field:
        return "O", None
    role, _, suf = field.rpartition(".")
    suf = suf or role
    if suf == "item_name":
        role = None
    return LABEL_BY_SUFFIX.get(suf, "O"), (role or None)

def spec_of(doc_type, field):
    """(номер поля ПП или None, приоритет распознавания или None)."""
    if not field:
        return None, None
    if doc_type == "payment_order":
        n = PP_FIELD_NO.get(field)
        return n, PP_PRIORITY.get(n)
    if doc_type == "invoice":
        return None, INV_PRIORITY.get(field)
    return None, None

BLACK = (0, 0, 0)

class Page:
    def __init__(self, W, H, u, jitter, doc_type=None):
        self.W, self.H, self.u, self.doc_type = W, H, u, doc_type
        self.s = jitter["scale"]
        self.dx, self.dy = jitter["dx"], jitter["dy"]
        self.ink = jitter["ink"]          # цвет значений
        self.fg = jitter.get("fg", BLACK)  # цвет подписей/линий
        self.doc = fitz.open()
        self.page = self.doc.new_page(width=W, height=H)
        self.tokens = []

    # --- преобразования
    @property
    def k(self): return self.u * self.s
    def X(self, x): return x * self.k + self.dx
    def Y(self, y): return y * self.k + self.dy
    def sw(self, text, font, size): return get_font(font).text_length(text, fontsize=size)

    def _c(self, color): return tuple(color) if color is not None else tuple(self.fg)

    # --- примитивы
    def line(self, x1, y1, x2, y2, lw=1.0, color=None):
        self.page.draw_line((self.X(x1), self.Y(y1)), (self.X(x2), self.Y(y2)), color=self._c(color), width=max(0.25, lw * self.k))

    def rect(self, x, y, w, h, lw=1.0, color=None, fill=None):
        r = fitz.Rect(self.X(x), self.Y(y), self.X(x) + w * self.k, self.Y(y) + h * self.k)
        self.page.draw_rect(r, color=self._c(color) if lw else None, fill=fill, width=max(0.25, lw * self.k) if lw else 0)

    def image(self, img, x, y, w, h):
        b = io.BytesIO(); img.save(b, "PNG")
        r = fitz.Rect(self.X(x), self.Y(y), self.X(x) + w * self.k, self.Y(y) + h * self.k)
        self.page.insert_image(r, stream=b.getvalue())

    def text(self, x, y, s, size=14, font="serif", field=None, color=None, align="l"):
        """Рисует строку с базовой линией y. field -> класс токена по имени поля. Возвращает ширину."""
        if s is None or s == "":
            return 0
        w = self.sw(s, font, size)
        if align == "c": x -= w / 2
        elif align == "r": x -= w
        if color is None:
            color = self.ink if field else self.fg
        tw = fitz.TextWriter(self.page.rect)
        tw.append((self.X(x), self.Y(y)), s, font=get_font(font), fontsize=size * self.k)
        tw.write_text(self.page, color=tuple(color))
        if field and field not in RECOGNIZE.get(self.doc_type, ()):
            field = None  # напечатано, но не распознаётся
        label, role = label_of(field)
        spec, prio = spec_of(self.doc_type, field)
        i = 0
        for word in s.split(" "):
            if word:
                x0 = x + self.sw(s[:i], font, size)
                x1 = x0 + self.sw(word, font, size)
                t = {"text": word,
                     "bbox": [round(self.X(x0), 2), round(self.Y(y - 0.80 * size), 2), round(self.X(x1), 2), round(self.Y(y + 0.22 * size), 2)],
                     "label": label, "role": role, "field": field}
                if field and self.doc_type in ("payment_order", "invoice"):
                    t["priority"] = prio
                    if self.doc_type == "payment_order":
                        t["spec_field"] = spec
                self.tokens.append(t)
            i += len(word) + 1
        return w

    def wrap(self, s, width, size, font):
        words, lines, cur = s.split(" "), [], ""
        for w in words:
            t = (cur + " " + w) if cur else w
            if self.sw(t, font, size) <= width or not cur:
                cur = t
            else:
                lines.append(cur); cur = w
        if cur: lines.append(cur)
        return lines

    def para(self, x, y, width, s, size, leading, font="serif", field=None, color=None, align="l"):
        lines = self.wrap(s, width, size, font)
        for i, ln in enumerate(lines):
            self.text(x, y + i * leading, ln, size, font, field, color, align)
        return y + len(lines) * leading

    def seq(self, x, y, parts, size, font="serif", gap=None):
        """parts: [(text, field)] — подряд в одной строке; пробел между частями."""
        gap = size * 0.28 if gap is None else gap
        for t, f in parts:
            x += self.text(x, y, t, size, font, f) + gap
        return x

    def finish(self):
        self.doc.set_metadata({"title": "document", "producer": "docgen", "creator": "docgen"})
        self.doc.subset_fonts()
        out = self.doc.tobytes(garbage=4, deflate=True)
        self.doc.close()
        return out, self.tokens
