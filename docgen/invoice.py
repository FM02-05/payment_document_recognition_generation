"""Счёт на оплату: регламентированный (по образцу Контур/1С), Райффайзен, СберБизнес."""
from __future__ import annotations
import datetime as dt, io
from decimal import Decimal
import qrcode
from . import fin
from .page import Page

U = 595.3 / 915.0
W, H = 595.3, 841.9
BANK_STYLES = ["raif", "sber"]
GRAY = (0.45, 0.45, 0.45)
GREEN = (0.1, 0.6, 0.2)

def make_value(rng, vid: str, template: str) -> dict:
    kinds = ["ooo", "ip", "ao", "ooo"]
    sup = fin.make_party(rng, rng.choice(kinds)); buy = fin.make_party(rng, rng.choice(kinds))
    n_items = rng.choice([1, 1, 2, 2, 3, 4])
    items = []
    for it in rng.sample(fin.ITEMS, n_items):
        qty = Decimal(rng.choice([1, 1, 1, 2, 3, 5, 10, 12, 20]))
        price = Decimal(rng.randrange(it[3], it[4])) if rng.random() < 0.7 else fin.money(Decimal(rng.randrange(it[3] * 100, it[4] * 100)) / 100)
        items.append({"name": it[0], "unit": it[1], "qty": qty, "price": fin.money(price), "sum": fin.money(qty * price)})
    total = sum((i["sum"] for i in items), Decimal("0.00"))
    rate = rng.choice(fin.VAT_RATES)
    vat = fin.vat_in(total, rate)
    date = fin.rand_date(rng)
    no = str(rng.choice([rng.randrange(1, 20), rng.randrange(1, 300), rng.randrange(1, 5000)]))
    wstyle = {"regulated": "digits", "raif": "words", "sber": "short"}[template]
    words = fin.amount_words(total, wstyle)
    if template == "regulated":
        words = words.lower()
    d = {"sup_name": sup["name"] if sup["kind"] != "ip" else fin.ip_name_variants(sup, rng),
         "buy_name": buy["name"] if buy["kind"] != "ip" else fin.ip_name_variants(buy, rng),
         "sup_kpp": sup["kpp"], "buy_kpp": buy["kpp"],
         "phone": f"8 ({rng.randrange(300, 999)}) {rng.randrange(100, 999)}-{rng.randrange(10, 99)}-{rng.randrange(10, 99)}",
         "email": f"info{rng.randrange(1, 99)}@{rng.choice(['mail.ru', 'yandex.ru', 'example.ru'])}",
         "due": date + dt.timedelta(days=rng.randrange(3, 15)),
         "basis": rng.choice(["", "", f"Договор № {rng.randrange(1, 90)}/{rng.choice([25, 26])} от {fin.d_dot(date - dt.timedelta(days=rng.randrange(10, 200)))}"]),
         "vat_rate": rate}
    if rate is None:
        d["vat_tail"] = "без НДС"; d["vat_col"] = "Без НДС"
    else:
        d["vat_tail"] = f"включая НДС {rate}%"; d["vat_col"] = f"{rate}%"
    purpose = f"Оплата по счету № {no} от {fin.d_dot(date)}"
    fields = {"total": f"{total:.2f}", "doc_no": no, "doc_date": fin.d_dot(date), "amount": f"{total:.2f}", "amount_words": words, "purpose": purpose,
              "payee.name": d["sup_name"], "payee.inn": sup["inn"], "payee.kpp": sup["kpp"], "payee.acct": sup["acct"],
              "payee.bank_name": sup["bank"]["form"], "payee.bik": sup["bank"]["bik"], "payee.corr": sup["bank"]["corr"],
              "payee.address": sup["address"],
              "payer.name": d["buy_name"], "payer.inn": buy["inn"], "payer.kpp": buy["kpp"], "payer.address": buy["address"]}
    if rate:
        fields["vat_amount"] = f"{vat:.2f}"
    for i, it in enumerate(items):
        fields[f"items.{i}.item_name"] = it["name"]
    disp_items = [{**it, "qty": str(it["qty"]), "price": str(it["price"]), "sum": str(it["sum"])} for it in items]
    return {"doc_type": "invoice", "value_id": vid, "template": template, "fields": fields, "rf": fields,
            "items": disp_items, "total": str(total), "vat": str(vat),
            "disp": {**d, "due": fin.d_words(d["due"]), "sup_inn": sup["inn"], "buy_inn": buy["inn"], "sup_kind": sup["kind"],
                     "sup_fio": " ".join(sup["fio"]), "buy_fio": " ".join(buy["fio"]),
                     "sup_addr": sup["address"], "buy_addr": buy["address"], "sup_ogrn": sup["ogrn"]}}

def _m(x): return fin.fmt_money(Decimal(x))

def _qr(v):
    f = v["rf"]
    s = (f"ST00012|Name={f['payee.name']}|PersonalAcc={f['payee.acct']}|BankName={f['payee.bank_name']}|BIC={f['payee.bik']}"
         f"|CorrespAcc={f['payee.corr']}|PayeeINN={f['payee.inn']}|Sum={int(Decimal(f['amount']) * 100)}|Purpose={f['purpose']}")
    img = qrcode.QRCode(border=0, box_size=3, error_correction=qrcode.constants.ERROR_CORRECT_M)
    img.add_data(s); img.make(fit=True)
    return img.make_image().convert("RGB")

def _table_rows(p, v, y, cols, fs, F, name_w, leading, min_h, draw_cell):
    """Рисует строки позиций, возвращает y низа."""
    for i, it in enumerate(v["items"]):
        n = len(p.wrap(it["name"], name_w, fs, F))
        h = max(min_h, n * leading + 12)
        draw_cell(i, it, y, h)
        y += h
    return y

# ================================================================ регламентированный
def _reg(p, v, rng):
    F, fs = "sans", 13; f = v["rf"]; d = v["disp"]; L = p.text
    L(55, 70, d["sup_name"], fs + 0.5, F, field="payee.name")
    p.para(55, 100, 700, d["sup_addr"], fs, 16, F, field="payee.address")
    L(55, 118, "Телефон: " + d["phone"], fs, F); L(55, 134, "Эл. почта: " + d["email"], fs, F)
    L(55, 173, "Образец заполнения платежного поручения", 10.5, F)
    p.rect(47, 188, 823, 154, 1)
    p.line(47, 265, 870, 265); p.line(543, 188, 543, 342); p.line(604, 188, 604, 265)
    L(55, 211, f["payee.bank_name"], fs, F, field="payee.bank_name"); L(55, 255, "Банк получателя", 10.5, F)
    L(551, 209, "БИК", fs, F); L(614, 209, f["payee.bik"], fs, F, field="payee.bik")
    L(551, 246, "Сч. №", fs, F); L(614, 246, f["payee.corr"], fs, F, field="payee.corr")
    p.line(99, 265, 99, 289); p.line(287, 265, 287, 289); p.line(345, 265, 345, 289)
    L(55, 283, "ИНН", fs, F); L(108, 283, f["payee.inn"], fs, F, field="payee.inn")
    L(297, 283, "КПП", fs, F); L(355, 283, f["payee.kpp"], fs, F, field="payee.kpp")
    L(551, 283, "Сч. №", fs, F); L(614, 283, f["payee.acct"], fs, F, field="payee.acct")
    p.line(47, 289, 543, 289)
    L(55, 310, f["payee.name"], fs, F, field="payee.name"); L(55, 334, "Получатель", 10.5, F)
    w = L(55, 362, "Назначение платежа:", fs - 1, F) + 6
    L(55 + w, 362, f["purpose"], fs - 1, F, field="purpose")
    # заголовок
    parts = [("Счёт №", None), (f["doc_no"], "doc_no"), ("от", None), (f["doc_date"], "doc_date")]
    tw = sum(p.sw(t, F + "-b", 22) for t, _ in parts) + 3 * 6
    x = 457 - tw / 2
    for t, fld in parts:
        x += L(x, 396, t, 22, F + "-b", field=fld, color=p.ink if fld else None) + 6
    L(55, 437, "Поставщик:", fs - 1, F); L(151, 437, d["sup_fio"] if False else f["payee.name"], fs - 1, F, field="payee.name")
    L(55, 453, "Покупатель:", fs - 1, F)
    parts = [(f["payer.name"] + ",", "payer.name"), ("ИНН:", None), (f["payer.inn"] + ("," if f["payer.kpp"] else ""), "payer.inn")]
    if f["payer.kpp"]:
        parts += [("КПП:", None), (f["payer.kpp"], "payer.kpp")]
    p.seq(151, 453, parts, fs - 1, F)
    # таблица
    X = [55, 105, 383, 495, 578, 704, 873]
    y0 = 487
    p.rect(55, y0, 818, 53, 2)
    for xx in X[1:-1]:
        p.line(xx, y0, xx, y0 + 53, 2)
    hdr = ["№ п/п", "Предмет счета", "Ед. изм.", "Кол-во", "Цена, руб.", "Сумма, руб."]
    for i, t in enumerate(hdr):
        if t == "№ п/п":
            L((X[0] + X[1]) / 2, 508, "№", fs, F, align="c"); L((X[0] + X[1]) / 2, 524, "п/п", fs, F, align="c")
        else:
            L((X[i] + X[i + 1]) / 2, 518, t, fs, F, align="c")
    y = y0 + 53
    def cell(i, it, y, h):
        p.rect(55, y, 818, h, 2)
        for xx in X[1:-1]:
            p.line(xx, y, xx, y + h, 2)
        L((X[0] + X[1]) / 2, y + 22, str(i + 1), fs - 1, F, align="c")
        p.para(113, y + 22, 262, it["name"], fs - 1, 16, F, field=f"items.{i}.item_name")
        L(X[2] + 8, y + 22, it["unit"] if it["unit"] else "", fs - 1, F); L(X[3] + 8, y + 22, it["qty"].replace(".0", "") if it["qty"] != "1" or True else "", fs - 1, F)
        L(X[4] + 8, y + 22, _m(it["price"]), fs - 1, F); L(X[5] + 8, y + 22, _m(it["sum"]), fs - 1, F)
    y = _table_rows(p, v, y, X, fs, F, 262, 16, 50, cell)
    L(868, y + 22, "Итого к оплате:", fs - 1, F, align="r", color=None) if False else None
    amt = _m(f["amount"]); w = p.sw(amt, F, fs - 1)
    L(868, y + 20, amt, fs - 1, F, field="amount", align="r"); L(868 - w - 5, y + 20, "Итого к оплате:", fs - 1, F, align="r")
    if "vat_amount" in f:
        vt = _m(f["vat_amount"]); w = p.sw(vt, F, fs - 1)
        L(868, y + 38, vt, fs - 1, F, field="vat_amount", align="r"); L(868 - w - 5, y + 38, "В том числе НДС:", fs - 1, F, align="r")
    else:
        L(868, y + 38, "В том числе НДС: Без НДС" if d["vat_rate"] is None else "В том числе НДС: 0%", fs - 1, F, align="r")
    yy = y + 78
    w = L(55, yy, "Всего к оплате:", fs, F) + 6
    w += L(55 + w, yy, f["amount_words"], fs, F, field="amount_words")
    L(55 + w, yy, ", " + d["vat_tail"] + ".", fs, F)
    p.line(55, yy + 20, 868, yy + 20, 2, color=GRAY)
    ys = yy + 100
    L(55, ys, "Поставщик", fs - 1, F)
    L(202, ys, "Индивидуальный предприниматель" if d["sup_kind"] == "ip" else "Генеральный директор", fs - 1, F)
    L(868, ys, d["sup_fio"], fs - 1, F, align="r")
    p.line(153, ys + 8, 672, ys + 8); p.line(693, ys + 8, 876, ys + 8)
    for xx, t in ((270, "должность"), (578, "подпись"), (785, "расшифровка подписи")):
        L(xx, ys + 22, t, 9.5, F, align="c")
    L(868, 1262, "1", 11, F, align="r")

# ================================================================ Райффайзен
def _raif(p, v, rng):
    F, fs = "sans", 13.5; f = v["rf"]; d = v["disp"]; L = p.text
    p.rect(50, 31, 680, 219, 1); p.line(500, 31, 500, 178); p.line(50, 98, 730, 98); p.line(50, 178, 730, 178)
    p.para(58, 52, 430, f["payee.bank_name"], fs, 18, F, field="payee.bank_name"); L(58, 88, "Банк получателя", 11, F, color=GRAY)
    w = L(508, 52, "БИК", fs, F) + 6; L(508 + w, 52, f["payee.bik"], fs, F, field="payee.bik")
    w = L(508, 82, "Счет", fs, F) + 6; L(508 + w, 82, f["payee.corr"], fs, F, field="payee.corr")
    L(58, 122, "ИНН", fs, F); L(100, 122, f["payee.inn"], fs, F, field="payee.inn")
    L(260, 122, "КПП", fs, F); L(300, 122, f["payee.kpp"], fs, F, field="payee.kpp")
    p.para(58, 148, 430, f["payee.name"], fs, 18, F, field="payee.name"); L(58, 172, "Получатель", 11, F, color=GRAY)
    L(508, 122, "Счет", fs, F); L(508, 148, f["payee.acct"], fs, F, field="payee.acct")
    L(58, 205, f["purpose"], fs, F, field="purpose")
    L(58, 237, "Назначение платежа (пожалуйста, укажите это назначение при оплате счета)", 11, F, color=GRAY)
    p.image(_qr(v), 745, 31, 128, 128)
    for i, t in enumerate(["Для оплаты отсканируйте код", "в мобильном приложении,", "платежном терминале", "или передайте сотруднику", "банка"]):
        L(745, 180 + i * 11, t, 8.5, F)
    parts = [("Счет №", None), (f["doc_no"], "doc_no"), ("от", None), (f["doc_date"], "doc_date")]
    x = 50
    for t, fld in parts:
        x += L(x, 335, t, 30, F, field=fld, color=p.ink if fld else None) + 10
    L(50, 400, "Поставщик:", fs, F)
    y = p.seq(161, 400, [(f["payee.name"] + ",", "payee.name"), ("ИНН", None), (f["payee.inn"] + ",", "payee.inn")], fs, F)
    yy = p.para(161, 418, 700, f["payee.address"].replace("г. ", "Г "), fs, 18, F, field="payee.address")
    L(50, yy + 18, "Плательщик:", fs, F)
    parts = [(f["payer.name"] + ",", "payer.name"), ("ИНН", None), (f["payer.inn"] + ("," if f["payer.kpp"] else ""), "payer.inn")]
    if f["payer.kpp"]:
        parts += [("КПП", None), (f["payer.kpp"] + ",", "payer.kpp")]
    p.seq(161, yy + 18, parts, fs, F)
    yy2 = p.para(161, yy + 36, 700, f["payer.address"].replace("г. ", "Г "), fs, 18, F, field="payer.address")
    y0 = yy2 + 22
    p.line(50, y0, 873, y0, 1); p.line(50, y0 + 36, 873, y0 + 36, 1)
    L(50, y0 + 24, "№", fs, F); L(84, y0 + 24, "Наименование товара или услуги", fs, F); L(392, y0 + 24, "Кол-во", fs, F)
    L(718, y0 + 24, "Цена", fs, F, align="r"); L(737, y0 + 24, "НДС", fs, F); L(873, y0 + 24, "Сумма", fs, F, align="r")
    y = y0 + 36
    def cell(i, it, y, h):
        L(50, y + 25, str(i + 1), fs, F)
        p.para(84, y + 25, 290, it["name"], fs, 18, F, field=f"items.{i}.item_name")
        L(392, y + 25, it["qty"].replace(".0", "") + " " + it["unit"], fs, F)
        L(718, y + 25, _m(it["price"]), fs, F, align="r"); L(737, y + 25, d["vat_col"] if d["vat_rate"] is not None else "-", fs, F)
        L(873, y + 25, _m(it["sum"]), fs, F, align="r")
        p.line(50, y + h, 873, y + h, 0.7, color=GRAY)
    y = _table_rows(p, v, y, None, fs, F, 290, 18, 36, cell)
    if "vat_amount" in f:
        vt = _m(f["vat_amount"]); w = p.sw(vt, F, fs)
        L(873, y + 25, vt, fs, F, field="vat_amount", align="r"); L(873 - w - 5, y + 25, f"Включая НДС {d['vat_rate']}%:", fs, F, align="r")
    else:
        L(873, y + 25, "Без НДС", fs, F, align="r")
    amt = _m(f["amount"]); w = p.sw(amt, F, fs)
    L(873, y + 50, amt, fs, F, field="amount", align="r"); L(873 - w - 5, y + 50, "Итого к оплате:", fs, F, align="r")
    n = len(v["items"])
    word = {1: "одно наименование", 2: "два наименования", 3: "три наименования", 4: "четыре наименования"}[n]
    L(50, y + 110, f"Всего {word}, на сумму {_m(f['amount']).replace(',00', '')} руб.", fs, F)
    w = L(50, y + 136, f["amount_words"], fs, F, field="amount_words")
    L(50 + w, y + 136, ", " + d["vat_tail"], fs, F)
    ys = y + 210
    L(50, ys, "Руководитель", fs + 1, F); p.line(190, ys + 3, 376, ys + 3, 1)
    L(500, ys, "Бухгалтер", fs + 1, F); p.line(605, ys + 3, 790, ys + 3, 1)
    p.rect(80, 1226, 28, 28, 0, fill=(1, 0.9, 0)); L(94, 1246, "X", 18, F + "-b", align="c", color=(0, 0, 0))
    L(115, 1241, "Райффайзен", 9, F + "-b"); L(115, 1252, "Банк", 9, F + "-b")
    L(520, 1238, "Документ сформирован в Raiffeisen Business Online", 13, F, align="c")
    L(520, 1256, "АО «Райффайзенбанк». Генеральная лицензия Банка России № 3292 от 17.02.2015", 13, F, align="c")

# ================================================================ СберБизнес
def _group_acct(a): return f"{a[:5]} {a[5:8]} {a[8]} {a[9:13]} {a[13:]}"

def _sber(p, v, rng):
    F, fs = "dejavu", 12.5; f = v["rf"]; d = v["disp"]; L = p.text
    L(235, 48, "Оплату необходимо произвести до", fs, F); L(235 + p.sw("Оплату необходимо произвести до ", F, fs), 48, d["due"], fs, F + "-b")
    p.image(_qr(v), 741, 38, 160, 160)
    p.rect(37, 229, 864, 146, 1); p.line(508, 229, 508, 375); p.line(37, 289, 901, 289); p.line(255, 289, 255, 311); p.line(37, 311, 508, 311)
    p.line(508, 262, 901, 262)
    p.para(44, 247, 455, f["payee.bank_name"], fs, 16, F, field="payee.bank_name"); L(44, 283, "Банк получателя", 11, F, color=GRAY)
    L(516, 247, "БИК", fs, F); L(612, 247, f["payee.bik"], fs, F, field="payee.bik")
    L(516, 281, "Счёт №", fs, F); L(612, 281, _group_acct(f["payee.corr"]), fs, F, field="payee.corr")
    L(44, 305, "ИНН", fs, F); L(95, 305, f["payee.inn"], fs, F, field="payee.inn"); L(262, 305, f["payee.kpp"], fs, F, field="payee.kpp")
    p.para(44, 328, 455, f["payee.name"].upper() if d["sup_kind"] != "ip" else f["payee.name"], fs, 16, F, field="payee.name")
    L(44, 369, "Получатель", 11, F, color=GRAY)
    L(516, 369, "Счёт №", fs, F); L(612, 369, _group_acct(f["payee.acct"]), fs, F, field="payee.acct")
    parts = [("Счёт на оплату №", None), (f["doc_no"], "doc_no"), ("от", None), (f["doc_date"], "doc_date")]
    x = 33
    for t, fld in parts:
        x += L(x, 412, t, 24, F + "-b", field=fld, color=p.ink if fld else None) + 8
    p.line(33, 425, 901, 425, 2)
    L(33, 452, "Поставщик:", fs, F)
    y = p.seq(145, 452, [(f["payee.name"] + ",", "payee.name"), ("ИНН", None), (f["payee.inn"], "payee.inn")], fs, F)
    L(33, 507, "Покупатель:", fs, F)
    parts = [(f["payer.name"] + ",", "payer.name"), ("ИНН", None), (f["payer.inn"] + ("," if f["payer.kpp"] else ""), "payer.inn")]
    if f["payer.kpp"]:
        parts += [("КПП", None), (f["payer.kpp"], "payer.kpp")]
    p.seq(145, 507, parts, fs, F)
    L(33, 568, "Основание:", fs, F); L(125, 568, d["basis"], fs, F)
    w = L(33, 598, "Назначение платежа:", fs, F) + 8
    L(33 + w, 598, f["purpose"], fs, F, field="purpose")
    X = [33, 77, 385, 516, 583, 645, 730, 901]; y0 = 623
    p.rect(33, y0, 868, 32, 1)
    for xx in X[1:-1]:
        p.line(xx, y0, xx, y0 + 32, 1)
    for i, t in enumerate(["№", "Товары (работы, услуги)", "Кол-во", "Ед. изм.", "НДС", "Цена за ед.", "Сумма"]):
        L((X[i] + X[i + 1]) / 2, y0 + 21, t, 11.5, F, align="c")
    y = y0 + 32
    def cell(i, it, y, h):
        p.rect(33, y, 868, h, 1)
        for xx in X[1:-1]:
            p.line(xx, y, xx, y + h, 1)
        cy = y + 18
        L(55, cy, str(i + 1), 11, F, align="c")
        p.para(82, cy, 295, it["name"], 10.5, 15, F, field=f"items.{i}.item_name")
        L(X[3] - 8, cy, _m(it["qty"]), 10.5, F, align="r"); L((X[3] + X[4]) / 2, cy, it["unit"], 10.5, F, align="c")
        L((X[4] + X[5]) / 2, cy, "Без НДС" if d["vat_rate"] is None else f"{d['vat_rate']} %", 10, F, align="c")
        L(X[6] - 8, cy, _m(it["price"]), 10.5, F, align="r"); L(X[7] - 14, cy, _m(it["sum"]), 10.5, F, align="r")
    y = _table_rows(p, v, y, X, fs, F, 295, 15, 28, cell)
    n = len(v["items"])
    L(33, y + 30, f"Всего наименований {n} на {_m(f['amount'])} руб.", fs, F)
    p.para(33, y + 55, 440, f["amount_words"], fs, 16, F + "-b", field="amount_words")
    L(500, y + 30, "Итого:", fs, F + "-b"); L(886, y + 30, _m(f["total"]), fs, F + "-b", field="total", align="r")
    if "vat_amount" in f:
        L(500, y + 55, "В том числе НДС:", fs, F + "-b"); L(886, y + 55, _m(f["vat_amount"]), fs, F + "-b", field="vat_amount", align="r")
    else:
        L(500, y + 55, "Без НДС", fs, F + "-b")
    L(500, y + 80, "Итого к оплате:", fs, F + "-b"); L(886, y + 80, _m(f["amount"]), fs, F + "-b", field="amount", align="r")
    p.line(33, y + 108, 901, y + 108, 1.5)
    ys = y + 150
    for j, (t1, t2) in enumerate([("Руководитель организации", "или иное уполномоченное лицо"), ("Главный бухгалтер", "или иное уполномоченное лицо")]):
        yy = ys + j * 68
        L(33, yy, t1, fs, F); L(33, yy + 17, " " + t2, fs, F)
        p.line(358, yy + 6, 590, yy + 6); p.line(636, yy + 6, 865, yy + 6)
        L(474, yy + 22, "Подпись", 10.5, F, align="c"); L(750, yy + 22, "ФИО", 10.5, F, align="c")
    L(752, ys + 160, "М. П.", 11, F + "-b", align="c"); p.line(660, ys + 142, 845, ys + 142)
    L(100, 1252, "СБЕР", 27, F + "-b", color=GREEN); L(222, 1252, "Бизнес", 27, F, color=GREEN)
    L(338, 1238, "Создано в СберБизнес", 12.5, F); L(338, 1258, "ПАО Сбербанк, генеральная лицензия № 1481 от 11.08.2015", 12.5, F)
    L(550, 28, "", 1, F)

def render(v, rng, jit, style=None):
    t = style or v["template"]
    p = Page(W, H, U, jit, "invoice")
    {"regulated": _reg, "raif": _raif, "sber": _sber}[t](p, v, rng)
    pdf, toks = p.finish()
    return pdf, toks, (W, H)
