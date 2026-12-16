"""УПД (универсальный передаточный документ, приложение 1 к ПП РФ № 1137): ландшафтная страница."""
from __future__ import annotations
import datetime as dt
from decimal import Decimal
from . import fin
from .page import Page

W, H = 841.9, 595.3
U = 841.9 / 1300.0
BANK_STYLES = ["sber", "raif"]
UNITS = {"усл": "", "шт": "796", "мес": "362", "компл": "839", "пач": "778"}

def make_value(rng, vid: str, template: str) -> dict:
    kinds = ["ooo", "ip", "ao", "ooo"]
    sel = fin.make_party(rng, rng.choice(kinds)); buy = fin.make_party(rng, rng.choice(kinds))
    rate = rng.choice(fin.VAT_RATES)
    items = []
    for it in rng.sample(fin.ITEMS, rng.choice([1, 1, 2, 3])):
        qty = Decimal(rng.choice([1, 1, 2, 3, 5, 10]))
        price = fin.money(Decimal(rng.randrange(it[3], it[4])))
        sn = fin.money(qty * price)
        tax = fin.money(sn * (rate or 0) / 100) if rate else Decimal("0.00")
        items.append({"name": it[0], "unit": it[1], "ucode": it[2], "qty": str(qty), "price": str(price),
                      "sum_net": str(sn), "tax": str(tax), "gross": str(sn + tax)})
    total = sum((Decimal(i["gross"]) for i in items), Decimal("0.00"))
    tax_total = sum((Decimal(i["tax"]) for i in items), Decimal("0.00"))
    net_total = sum((Decimal(i["sum_net"]) for i in items), Decimal("0.00"))
    date = fin.rand_date(rng)
    no = str(rng.choice([rng.randrange(1, 30), rng.randrange(1, 400), rng.randrange(1, 9999)]))
    def nm(party):
        if template == "sber":
            return party["name"].upper()
        return party["name"] if party["kind"] != "ip" else fin.ip_name_variants(party, rng)
    def ad(party):
        return f"РОССИЯ, {party['city']}" if template == "sber" else party["address"]
    d = {"sel_name": nm(sel), "buy_name": nm(buy), "sel_addr": ad(sel), "buy_addr": ad(buy),
         "sel_kpp": sel["kpp"], "buy_kpp": buy["kpp"], "sel_kind": sel["kind"], "sel_ogrn": sel["ogrn"],
         "sel_fio": " ".join(sel["fio"]), "buy_fio": " ".join(buy["fio"]),
         "status": "1" if rate is not None else rng.choice(["1", "2"]), "rate": rate,
         "basis": rng.choice(["Без документа-основания", f"Счет на оплату № {rng.randrange(1, 300)} от {fin.d_dot(date - dt.timedelta(days=rng.randrange(1, 20)))}",
                              f"Договор № {rng.randrange(1, 90)}/{rng.choice([25, 26])} от {fin.d_dot(date - dt.timedelta(days=rng.randrange(20, 300)))}"]),
         "net_total": str(net_total), "tax_total": str(tax_total)}
    fields = {"doc_no": no, "doc_date": fin.d_dot(date), "amount": f"{total:.2f}",
              "payee.name": d["sel_name"], "payee.address": d["sel_addr"], "payee.inn": sel["inn"], "payee.kpp": sel["kpp"],
              "payer.name": d["buy_name"], "payer.address": d["buy_addr"], "payer.inn": buy["inn"], "payer.kpp": buy["kpp"]}
    if rate:
        fields["vat_amount"] = f"{tax_total:.2f}"
    if template == "sber":
        fields.update({"payee.acct": sel["acct"], "payee.bank_name": sel["bank"]["short"], "payee.corr": sel["bank"]["corr"], "payee.bik": sel["bank"]["bik"]})
    for i, it in enumerate(items):
        fields[f"items.{i}.item_name"] = it["name"]
    return {"doc_type": "upd", "value_id": vid, "template": template, "fields": fields, "rf": fields, "items": items,
            "total": str(total), "disp": d}

def _m(x): return fin.fmt_money(Decimal(x))

C = [30, 55, 148, 328, 372, 417, 505, 558, 645, 750, 797, 845, 932, 1033, 1073, 1150, 1270]

def render(v, rng, jit, style=None):
    t = style or v["template"]
    f = v["rf"]; d = v["disp"]
    F = {"regulated": "sans", "sber": "dejavu", "raif": "sans"}[t]
    fs = {"regulated": 10.5, "sber": 9.5, "raif": 10}[t]
    LE, CE = (1085, 1092) if t == "sber" else (1210, 1215)
    p = Page(W, H, U, jit, "upd"); L = p.text
    FB = F + "-b"
    lb = FB if t == "sber" else F          # жирные подписи в Сбере
    # ---- шапка слева
    if t == "raif":
        L(30, 22, "Документ сформирован в Raiffeisen Business Online", 9, F); L(30, 34, "АО «Райффайзенбанк»", 9, F)
    if t == "regulated":
        L(1295, 20, "Подготовлено с использованием системы КонсультантПлюс", 8, F, align="r")
    if t == "sber":
        for i, s in enumerate(["Приложение № 1", "к постановлению", "Правительства", "Российской Федерации", "от 26 декабря 2011 г.", "№ 1137 (в ред.", "Постановления", "Правительства РФ", "от 23.01.2026 № 26)"]):
            L(1295, 40 + i * 11, s, 8.5, F, align="r")
    else:
        for i, s in enumerate(["Приложение № 1 к постановлению Правительства Российской Федерации", "от 26 декабря 2011 г. № 1137", "(в ред. Постановления Правительства РФ от 23.01.2026 № 26)"][:3]):
            if t == "raif":
                L(1295, 32 + i * 10, s, 7.5, F, align="r")
    for i, s in enumerate(["Универсальный", "передаточный", "документ"]):
        L(30, 55 + i * 14, s, fs + 1, FB if t != "regulated" else F)
    L(30, 126, "Статус:", fs + 1, FB if t == "sber" else F); p.rect(68, 111, 34, 21, 1); L(85, 127, d["status"], fs + 2, F, align="c", color=p.ink)
    for i, s in enumerate(["1 - счет-фактура и", "передаточный документ", "(акт)", "2 - передаточный", "документ (акт)"]):
        L(30, 158 + i * 10, s, 7.5, F)
    p.line(148, 38, 148, 337, 2)

    def row(y, label, code, value=None, parts=None, bold=False):
        L(158, y, label, fs, FB if bold else lb)
        p.line(388, y + 3, LE, y + 3, 0.8); L(CE, y, code, fs - 0.5, F)
        if parts:
            p.seq(392, y - 1, parts, fs, F, gap=0)
        elif value:
            L(392, y - 1, value, fs, F)
    # №/дата
    L(158, 58, "Счет-фактура №", fs + 0.5, FB if t == "sber" else F)
    p.line(290, 61, 388, 61, 0.8); L(337, 57, f["doc_no"], fs + 0.5, F, field="doc_no", align="c")
    L(388, 58, "от", fs + 0.5, F); p.line(408, 61, 540, 61, 0.8); L(474, 57, f["doc_date"], fs + 0.5, F, field="doc_date", align="c")
    L(548, 58, "(1)", fs, F)
    L(158, 76, "Исправление №", fs + 0.5, FB if t == "sber" else F); p.line(290, 79, 388, 79, 0.8); L(388, 76, "от", fs + 0.5, F); p.line(408, 79, 540, 79, 0.8); L(548, 76, "(1а)", fs, F)
    row(97, "Продавец", "(2)", bold=True); L(392, 96, f["payee.name"], fs, F, field="payee.name")
    row(113, "Адрес", "(2а)"); L(392, 112, f["payee.address"], fs, F, field="payee.address")
    row(130, "ИНН/КПП продавца", "(2б)", parts=[(f["payee.inn"], "payee.inn")] + ([("/", None), (f["payee.kpp"], "payee.kpp")] if f["payee.kpp"] else []))
    row(147, "Грузоотправитель и его адрес", "(3)", value="он же")
    row(164, "Грузополучатель и его адрес", "(4)", value=f["payer.name"] + ", " + f["payer.address"])
    if t == "sber":
        row(181, "Банковские реквизиты", "(5)")
        p.seq(392, 180, [("р/с", None), (f["payee.acct"], "payee.acct"), ("в", None), (f["payee.bank_name"] + ",", "payee.bank_name"),
                         ("к/с", None), (f["payee.corr"] + ",", "payee.corr"), ("БИК", None), (f["payee.bik"], "payee.bik")], fs, F)
    else:
        row(181, "К платежно-расчетному документу, №", "(5)", value="—")
    row(198, "Документ об отгрузке: наименование, №", "(5а)", value=f"УПД. Счет-фактура и передаточный документ № {f['doc_no']} от {f['doc_date']}")
    L(158, 215, "К счету-фактуре (счетам-фактурам), выставленному (выставленным) при получении оплаты, частичной оплаты", fs - 1.5, lb)
    L(158, 226, "или иных платежей в счет предстоящих поставок товаров (выполнения работ, оказания услуг), передачи имущественных прав", fs - 1.5, lb)
    p.line(388, 242, LE, 242, 0.8); L(CE, 240, "(5б)", fs - 0.5, F)
    row(259, "Покупатель", "(6)", bold=True); L(392, 258, f["payer.name"], fs, F, field="payer.name")
    row(275, "Адрес", "(6а)"); L(392, 274, f["payer.address"], fs, F, field="payer.address")
    row(291, "ИНН/КПП покупателя", "(6б)", parts=[(f["payer.inn"], "payer.inn")] + ([("/", None), (f["payer.kpp"], "payer.kpp")] if f["payer.kpp"] else []))
    row(307, "Валюта: наименование, код", "(7)", value="Российский рубль, 643")
    L(158, 323, "Идентификатор государственного контракта,", fs - 0.5, lb); L(158, 334, "договора (соглашения) (при наличии)", fs - 0.5, lb)
    p.line(388, 336, LE, 336, 0.8); L(CE, 334, "(8)", fs - 0.5, F)

    # ---- таблица
    y0, yh, yn = 343, 441, 455
    p.rect(30, y0, 1240, yn - y0, 1)
    for i, x in enumerate(C[1:-1], 1):
        top = y0
        if i in (5, 14):
            top = 388
        p.line(x, top, x, yn, 1)
    p.line(30, yh, 1270, yh, 1); p.line(372, 388, 505, 388, 1); p.line(1033, 388, 1150, 388, 1)
    hs = 8
    def hc(i, text, ytop=y0 + 4, ybot=yh, align="c"):
        cx = (C[i] + C[i + 1]) / 2
        lines = p.wrap(text, C[i + 1] - C[i] - 6, hs, F)
        yy = ytop + ((ybot - ytop) - len(lines) * 10) / 2 + 8
        for k, ln in enumerate(lines):
            L(cx, yy + k * 10, ln, hs, F, align="c")
    hc(0, "№ п/п"); hc(1, "Код товара/ работ, услуг"); hc(2, "Наименование товара (описание выполненных работ, оказанных услуг), имущественного права")
    hc(3, "Код вида товара"); L((372 + 505) / 2, 373, "Единица измерения", hs, F, align="c")
    hc(4, "код", 388, yh); hc(5, "условное обозначение (национальное)", 388, yh); hc(6, "Количество (объем)")
    hc(7, "Цена (тариф) за единицу измерения"); hc(8, "Стоимость товаров (работ, услуг), имущественных прав без налога - всего")
    hc(9, "В том числе сумма акциза"); hc(10, "Налоговая ставка"); hc(11, "Сумма налога, предъявляемая покупателю")
    hc(12, "Стоимость товаров (работ, услуг), имущественных прав с налогом - всего")
    L((1033 + 1150) / 2, 373, "Страна происхождения", 7, F, align="c"); L((1033 + 1150) / 2, 382, "товара", 7, F, align="c"); hc(13, "цифро-вой код", 388, yh); hc(14, "краткое наименование", 388, yh)
    hc(15, "Регистрационный номер декларации на товары или регистрационный номер партии товара, подлежащего прослеживаемости")
    for i, lab in enumerate(["1", "А", "1а", "1б", "2", "2а", "3", "4", "5", "6", "7", "8", "9", "10", "10а", "11"]):
        L((C[i] + C[i + 1]) / 2, yh + 12, lab, hs + 0.5, F, align="c")
    y = yn
    rate = d["rate"]
    for i, it in enumerate(v["items"]):
        n = len(p.wrap(it["name"], 165, 9, F)); h = max(22, n * 11 + 10)
        p.line(30, y + h, 1270, y + h, 0.8)
        cy = y + 15
        cells = [str(i + 1), "—", None, "—", str(it["ucode"]) if it["ucode"] else "-", it["unit"], it["qty"], _m(it["price"]), _m(it["sum_net"]),
                 "без акциза", "без НДС" if rate is None else f"{rate}%", "без НДС" if rate is None else _m(it["tax"]), _m(it["gross"]), "—", "—", "—"]
        for k, c in enumerate(cells):
            if c is None:
                p.para(152, cy - 2, 172, it["name"], 9, 11, F, field=f"items.{i}.item_name")
            elif c:
                L((C[k] + C[k + 1]) / 2, cy, c, 9, F, align="c")
        y += h
    yt = y + 18
    p.line(30, yt, 1270, yt, 1)
    L(160, y + 13, "Всего к оплате (9)", fs, FB)
    L(697, y + 13, _m(d["net_total"]), 9, F, align="c"); L(773, y + 13, "X", 9, F, align="c")
    if "vat_amount" in f:
        L(888, y + 13, _m(f["vat_amount"]), 9, F, field="vat_amount", align="c")
    else:
        L(888, y + 13, "без НДС", 9, F, align="c")
    L(982, y + 13, _m(f["amount"]), 9, F, field="amount", align="c")
    for x in (645, 750, 845, 932, 1033):
        p.line(x, y, x, yt, 1)
    p.line(645, y, 1033, y, 1)
    p.line(148, y, 148, yt, 0)
    # ---- блок подписей
    b = yt + 12
    L(30, b + 22, "Документ", fs - 0.5, F); L(30, b + 33, "составлен на", fs - 0.5, F); L(30, b + 50, "1", fs, F, color=p.ink); L(46, b + 50, "листах", fs - 0.5, F)
    p.line(148, b - 12, 148, b + 86, 2)
    L(158, b + 12, "Руководитель организации", fs, F); L(158, b + 24, "или иное уполномоченное лицо", fs, F)
    p.line(380, b + 24, 510, b + 24); p.line(520, b + 24, 690, b + 24)
    L(445, b + 33, "(подпись)", 7.5, F, align="c"); L(605, b + 33, "(ф.и.о.)", 7.5, F, align="c")
    L(700, b + 12, "Главный бухгалтер", fs, F); L(700, b + 24, "или иное уполномоченное лицо", fs, F)
    p.line(885, b + 24, 1010, b + 24); p.line(1020, b + 24, 1250, b + 24)
    L(947, b + 33, "(подпись)", 7.5, F, align="c"); L(1135, b + 33, "(ф.и.о.)", 7.5, F, align="c")
    L(158, b + 56, "Индивидуальный предприниматель", fs, F); L(158, b + 68, "или иное уполномоченное лицо", fs, F)
    p.line(380, b + 68, 510, b + 68); p.line(520, b + 68, 690, b + 68)
    L(445, b + 77, "(подпись)", 7.5, F, align="c"); L(605, b + 77, "(ф.и.о.)", 7.5, F, align="c")
    if d["sel_kind"] == "ip":
        L(1010, b + 62, "№ " + d["sel_ogrn"], fs, F, align="c", color=p.ink)
    p.line(800, b + 68, 1250, b + 68)
    L(1025, b + 77, "(основной государственный регистрационный номер индивидуального", 7.5, F, align="c"); L(1025, b + 86, "предпринимателя и дата присвоения такого номера)", 7.5, F, align="c")
    # ---- нижняя часть
    o = b + 98
    L(30, o, "Основание передачи (сдачи)/получения (приемки)", fs, F); p.line(330, o + 3, 1240, o + 3); L(335, o - 1, d["basis"], fs, F)
    L(1250, o, "[10]", fs, F); L(785, o + 11, "(договор; доверенность и др.)", 7.5, F, align="c")
    o2 = o + 22
    L(30, o2, "Данные о транспортировке и грузе", fs, F); p.line(240, o2 + 3, 1240, o2 + 3); L(1250, o2, "[11]", fs, F)
    L(740, o2 + 11, "(транспортная накладная, поручение экспедитору, экспедиторская/складская расписка и др./масса нетто/брутто груза)", 7, F, align="c")
    p.line(650, o2 + 14, 650, o2 + 152, 2)
    o3 = o2 + 28
    for x0, lab, code in ((30, "Товар (груз) передал/услуги, результаты работ, права сдал", "[12]"), (665, "Товар (груз) получил/услуги, результаты работ, права принял", "[17]")):
        L(x0, o3, lab, fs - 0.5, F); xe = x0 + 600
        p.line(x0, o3 + 22, x0 + 150, o3 + 22); p.line(x0 + 160, o3 + 22, x0 + 300, o3 + 22); p.line(x0 + 310, o3 + 22, x0 + 605 - 10, o3 + 22)
        L(x0 + 75, o3 + 31, "(должность)", 7.5, F, align="c"); L(x0 + 230, o3 + 31, "(подпись)", 7.5, F, align="c"); L(x0 + 450, o3 + 31, "(ф.и.о.)", 7.5, F, align="c")
        L(x0 + 592, o3 + 12, code, fs - 0.5, F, align="r")
    L(30, o3 + 41, "Дата отгрузки, передачи (сдачи)", fs - 0.5, F)
    dd = dt.datetime.strptime(f["doc_date"], "%d.%m.%Y").date()
    L(210, o3 + 40, f"« {dd.day} »  {fin.MONTHS[dd.month - 1]}  20 {str(dd.year)[2:]} г.", fs, F, color=p.ink)
    L(665, o3 + 41, "Дата получения (приемки)", fs - 0.5, F); L(830, o3 + 41, "«   »                    20      г.", fs, F)
    L(30, o3 + 56, "Иные сведения об отгрузке, передаче", fs - 0.5, F); L(665, o3 + 56, "Иные сведения о получении, приемке", fs - 0.5, F)
    p.line(30, o3 + 70, 640, o3 + 70); p.line(665, o3 + 70, 1270, o3 + 70)
    L(30, o3 + 90, "Ответственный за правильность оформления факта хозяйственной жизни", fs - 0.5, F); L(665, o3 + 90, "Ответственный за правильность оформления факта хозяйственной жизни", fs - 0.5, F)
    p.line(30, o3 + 107, 640, o3 + 107); p.line(665, o3 + 107, 1270, o3 + 107)
    L(30, o3 + 126, "Наименование экономического субъекта - составителя документа (в т.ч. комиссионера/агента)", fs - 1, F)
    L(665, o3 + 126, "Наименование экономического субъекта - составителя документа", fs - 1, F)
    sel_s = f["payee.name"] + ", " + f["payee.inn"]; buy_s = f["payer.name"] + ", " + f["payer.inn"] + (", " + f["payer.kpp"] if f["payer.kpp"] else "")
    p.line(30, o3 + 143, 640, o3 + 143); p.line(665, o3 + 143, 1270, o3 + 143)
    L(34, o3 + 140, sel_s, fs - 0.5, F); L(669, o3 + 140, buy_s, fs - 0.5, F)
    L(60, o3 + 160, "М.П.", fs, F); L(695, o3 + 160, "М.П.", fs, F)
    if t == "sber":
        L(30, 895, "Универсальный передаточный документ", 8, F); L(30, 906, f"№ {f['doc_no']} от {f['doc_date']}", 8, F)
        L(1270, 903, "Страница 1 из 1", 8, F, align="r"); L(580, 897, "Создано в СберБизнес", 10.5, FB); L(580, 910, "ПАО Сбербанк, генеральная лицензия № 1481 от 11.08.2015", 9.5, F)
        L(440, 908, "СБЕР Бизнес", 18, FB, color=(0.1, 0.6, 0.2), align="c")
    if t == "raif":
        L(30, 910, f"УПД № {f['doc_no']} от {f['doc_date']}, лист 1 из 1", 8, F)
    pdf, toks = p.finish()
    return pdf, toks, (W, H)
