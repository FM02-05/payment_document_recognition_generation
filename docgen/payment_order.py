"""Платёжное поручение (форма 0401060, Положение Банка России № 762-П)."""
from __future__ import annotations
import datetime as dt
import random
from decimal import Decimal
from . import fin
from .page import Page

U = 595.3 / 915.0      # px образца -> pt
W, H = 595.3, 841.9
BLUE = (0.12, 0.33, 0.75)

STYLES = {
    "regulated": dict(font="serif", fs=14.5, hdr=True, stamp=None, vidcode=True, dates=False, N="№", bold_title=True),
    "sber": dict(font="serif", fs=14.5, stamp="sber", vidcode=True, dates=True, N="№", bold_title=True, footer="1/1", small_bank=True),
    "vtb": dict(font="serif", fs=14.5, stamp="vtb", vidcode=True, dates=True, N="№", bold_title=False),
    "ozon": dict(font="dejavu", fs=12.5, stamp="ozon", vidcode=True, dates=True, N="№", bold_title=False),
    "kontur": dict(font="serif", fs=14.5, stamp=None, vidcode=False, dates=False, N="№", bold_title=False),
    "raif": dict(font="sans", fs=13.5, stamp="raif", vidcode=False, dates=True, N="N", bold_title=False, footer="upno"),
}
BANK_STYLES = ["sber", "vtb", "ozon", "kontur", "raif"]

# ---------------------------------------------------------------- значение документа
TAX_KBK = ["18210102010011000110", "18210301000011000110", "18210101011011000110", "18210501011011000110", "18210202010061010160"]
TAX_NAMES = ["УФК по г. Москве (ИФНС России № {n} по г. Москве)", "УФК по Санкт-Петербургу (ИФНС России № {n} по Санкт-Петербургу)",
             "Казначейство России (ФНС России)"]
PERSON_PURPOSES = [  # (назначение, КВД (поле 20), очередность (поле 21))
    ("Заработная плата за {m} 2026 г. НДФЛ не облагается", "1", "3"),
    ("Аванс по трудовому договору № {n} за {m}. Без НДС", "1", "3"),
    ("Отпускные за {m} 2026 г. Без НДС", "1", "3"),
    ("Алименты по исполнительному листу № {n} за {m} 2026 г.", "2", "1"),
    ("Материальная помощь в связи с рождением ребёнка. Без НДС", "4", "5"),
    ("Вознаграждение по договору подряда № {n} от {d}. Без НДС", "1", "5"),
    ("Возмещение подотчётных средств по авансовому отчёту № {n}", "", "5"),
]

# сценарии раздаются по номеру документа, чтобы доли были точными и поля 104-109 встречались во всех шаблонах
SCENARIOS = ["commerce"] * 8 + ["enp"] * 3 + ["tax"] * 3 + ["customs"] * 2 + ["person"] * 4
random.Random(7).shuffle(SCENARIOS)
CUSTOMS_KBK = ["15311009000010000110", "15311011010011000110", "15311011160011000110"]
CUSTOMS_BASIS = ["ИН", "УВ", "ИЛ", "ПБ", "ПР", "ТГ", "ТБ", "ТД", "ПВ", "ПК", "КЭ", "00"]

def make_value(rng, vid: str, template: str) -> dict:
    st = STYLES[template]
    scen = SCENARIOS[int(vid.split("_")[1]) % len(SCENARIOS)]
    budget = scen in ("enp", "tax", "customs")
    payer = fin.make_party(rng, rng.choice(["ooo", "ip", "ip", "ao"]))
    date = fin.rand_date(rng)
    month = fin.MONTHS_NOM[(date.month - 2) % 12]
    inv_no = rng.randrange(1, 400)
    inv_date = date - dt.timedelta(days=rng.randrange(1, 25))
    kvd, order_no, oktmo, basis, period, tdoc_no, tdoc_date, kbk = "", "5", "", "", "", "", "", ""
    uin = "0" if st["stamp"] in ("sber", "vtb", "ozon") or template == "regulated" else ""
    amount_base = rng.choice([100, 1000, 5000, 10000, 50000, 120000]) * rng.randrange(1, 10)
    if scen == "enp":
        payee = {"kind": "treasury", "name": fin.TREASURY["name"], "inn": fin.TREASURY["inn"], "kpp": fin.TREASURY["kpp"],
                 "acct": fin.TREASURY["acct"], "address": "",
                 "bank": {"short": "", "form": fin.BANK_TREASURY["name"], "city": "", "bik": fin.BANK_TREASURY["bik"], "corr": fin.BANK_TREASURY["corr"]}}
        kbk = fin.TREASURY["kbk"]; oktmo = basis = period = tdoc_no = tdoc_date = "0"
        purpose = rng.choice(["ЕНП//НДС не облагается", "ЕНП", "ЕНП НДС не облагается."])
    elif scen == "tax":
        n = rng.randrange(1, 50)
        ti = make_inspectorate(rng, n)
        payee = ti
        kbk = rng.choice(TAX_KBK); oktmo = rng.choice([f"{rng.randrange(10, 99)}{rng.randrange(100000, 999999)}", f"{rng.randrange(10, 99)}{rng.randrange(100000, 999999)}{rng.randrange(100, 999)}"])
        basis, period, tdoc_no, tdoc_date = "0", "0", "0", "0"
        purpose = rng.choice([f"Налог на доходы физических лиц за {month} 2026 г. НДС не облагается",
                              f"Единый налог по УСН за {rng.choice(['1', '2', '3', '4'])} квартал 2026 г. НДС не облагается",
                              f"Страховые взносы за {month} 2026 г. НДС не облагается"])
    elif scen == "customs":
        payee = make_inspectorate(rng, 1)
        payee["name"] = "Межрегиональное операционное УФК (ФТС России)"
        kbk = rng.choice(CUSTOMS_KBK); oktmo = f"{rng.randrange(10, 99)}{rng.randrange(100000, 999999)}"
        basis = rng.choice(CUSTOMS_BASIS)
        period = f"1{rng.randrange(10 ** 7):07d}"   # поле 107: код таможенного органа
        if basis == "00":
            tdoc_no = tdoc_date = "0"
        else:
            tdoc_no = str(rng.randrange(10 ** 5, 10 ** rng.randrange(7, 16)))
            tdoc_date = fin.d_dot(inv_date)
        purpose = rng.choice(["Уплата таможенных платежей. НДС не облагается",
                              "Авансовые платежи в счет будущих таможенных платежей. НДС не облагается",
                              f"Таможенная пошлина по декларации № {rng.randrange(10 ** 6, 10 ** 7)}. НДС не облагается"])
    elif scen == "person":
        payee = fin.make_party(rng, "fl")
        tpl, kvd, order_no = rng.choice(PERSON_PURPOSES)
        purpose = tpl.format(m=month, n=rng.randrange(1, 200), d=fin.d_dot(inv_date))
        amount_base = rng.choice([5000, 12000, 30000, 45000, 80000]) + rng.randrange(0, 9) * 1000
    else:
        payee = fin.make_party(rng, rng.choice(["ooo", "ip", "ip", "ao"]))
        vat_rate = rng.choice(fin.VAT_RATES)
        item = rng.choice(fin.ITEMS)[0].lower()
    amount = fin.money(Decimal(amount_base) + (Decimal(rng.randrange(0, 100)) / 100 if rng.random() < 0.5 else 0))
    if scen == "commerce":
        if vat_rate is None:
            vat_txt = rng.choice(["НДС не облагается.", "Без НДС.", "НДС не облагается"])
        else:
            vat_txt = f"В т.ч. НДС {vat_rate}% {fin.fmt_money(fin.vat_in(amount, vat_rate), ' ', '-')} руб." if vat_rate else "НДС 0%."
        purpose = rng.choice([
            f"Оплата по счету № {inv_no} от {fin.d_dot(inv_date)} за {item}. {vat_txt}",
            f"Оплата по договору № {rng.randrange(1, 90)}/{rng.choice([24, 25, 26])} от {fin.d_dot(inv_date)} за {item}. {vat_txt}",
            f"Оплата по счету № {inv_no} от {fin.d_dot(inv_date)}. {vat_txt}",
        ])
    purpose = purpose[:210]
    if budget:
        if rng.random() < 0.25:
            uin = str(rng.randrange(10 ** 19, 10 ** 20)) if rng.random() < 0.7 else str(rng.randrange(10 ** 24, 10 ** 25))
        else:
            uin = "0"
    doc_no = str(rng.choice([rng.randrange(1, 30), rng.randrange(1, 500), rng.randrange(1, 9999), rng.randrange(10000, 999999)]))
    status = ""
    if budget:
        status = "09" if payer["kind"] == "ip" else "01"
        if scen == "customs":
            status = "17" if payer["kind"] == "ip" else "06"
    elif st["vidcode"]:
        status = "01"
    d = {}
    d["payer_name"] = payer["name"] if payer["kind"] != "ip" else fin.ip_name_variants(payer, rng)
    if payee["kind"] == "ip":
        d["payee_name"] = fin.ip_name_variants(payee, rng)
    elif payee["kind"] == "fl":
        d["payee_name"] = rng.choice([payee["name"], payee["name"].upper()])
    elif payee["kind"] == "treasury":
        d["payee_name"] = payee["name"] if scen != "enp" or rng.random() > 0.3 else "МИ ФНС РОССИИ ПО УПРАВЛЕНИЮ ДОЛГОМ"
    else:
        d["payee_name"] = payee["name"]
    d["payer_addr"] = ("//" + payer["address"].replace(", г.", ", г").replace(", ул.", ", ул") + "//") if rng.random() < 0.25 else ""
    d["payer_bank"] = payer["bank"]["form"] + rng.choice(["", "", ", " + payer["bank"]["city"], " " + payer["bank"]["city"]])
    d["payee_bank"] = payee["bank"]["form"] + (rng.choice(["", ", " + payee["bank"]["city"]]) if (not budget and payee["bank"]["city"]) else "")
    d["payee_kpp"] = payee["kpp"] if payee["kpp"] else rng.choice(["0", ""])
    d["payer_kpp"] = payer["kpp"] if payer["kpp"] else "0"
    d["amount_txt"] = fin.fmt_pp_amount(amount, "")      # поле 7: цифрами без пробелов
    d["pay_kind"] = rng.choice(["", "", "", "срочно", "срочно", "электронно", "обычный"])
    d["recv_date"] = date
    d["debit_date"] = date + dt.timedelta(days=rng.choice([0, 0, 1]))
    d["sign"] = " ".join(payer["fio"])
    d["status_word"] = rng.choice(["ИСПОЛНЕН", "ПРОВЕДЕНО", "ИСПОЛНЕНО", "ЗАЧИСЛЕНО"])
    d["stamp_time"] = f"{rng.randrange(8, 20):02d}:{rng.randrange(60):02d}:{rng.randrange(60):02d}"
    d.update(status=status, kvd=kvd, order_no=order_no, uin=uin, oktmo=oktmo, basis=basis, period=period,
             tdoc_no=tdoc_no, tdoc_date=tdoc_date)
    fields = {
        "doc_no": doc_no, "doc_date": fin.d_dot(date), "amount": f"{amount:.2f}", "amount_words": fin.amount_words(amount, "digits"),
        "purpose": purpose, "op_type": "01", "order_no": order_no,
        "payer.name": d["payer_name"], "payer.inn": payer["inn"], "payer.kpp": d["payer_kpp"], "payer.acct": payer["acct"],
        "payer.bank_name": d["payer_bank"], "payer.bik": payer["bank"]["bik"], "payer.corr": payer["bank"]["corr"],
        "payee.name": d["payee_name"], "payee.inn": payee["inn"], "payee.kpp": d["payee_kpp"], "payee.acct": payee["acct"],
        "payee.bank_name": d["payee_bank"], "payee.bik": payee["bank"]["bik"], "payee.corr": payee["bank"]["corr"],
    }
    for k_, v_ in (("status", status), ("kvd", kvd), ("uin", uin), ("kbk", kbk), ("oktmo", oktmo), ("basis", basis),
                   ("period", period), ("tax_doc_no", tdoc_no), ("tax_doc_date", tdoc_date), ("pay_kind", d["pay_kind"])):
        if v_:
            fields[k_] = v_
    if d["payer_addr"]:
        fields["payer.address"] = d["payer_addr"]
    d["kbk"] = kbk
    return {"doc_type": "payment_order", "value_id": vid, "template": template, "scenario": scen, "tax": budget,
            "fields": fields, "rf": fields, "disp": {**d, "recv_date": fin.d_dot(d["recv_date"]), "debit_date": fin.d_dot(d["debit_date"])},
            "doc_no": doc_no, "doc_date": fin.d_dot(date), "amount_words": fields["amount_words"], "purpose": purpose,
            "sign_name": d["sign"]}

def make_inspectorate(rng, n):
    """Получатель налогового платежа (классический платёж: ИФНС + казначейский счёт)."""
    inn = fin.make_inn(rng, 10)
    return {"kind": "treasury", "name": rng.choice(TAX_NAMES).format(n=n), "inn": inn, "kpp": inn[:4] + "01001",
            "acct": "03100643" + "".join(str(rng.randrange(10)) for _ in range(12)), "address": "",
            "bank": {"short": "", "form": "ГУ Банка России по ЦФО//УФК по г. Москве, г. Москва", "city": "",
                     "bik": "004525988", "corr": "40102810545370000003"}}

# ---------------------------------------------------------------- вёрстка
def render(v: dict, rng, jit: dict, style_name: str | None = None):
    st = STYLES[style_name or v["template"]]
    d = v["disp"]; f = v["rf"]
    F, fs = st["font"], st["fs"]
    p = Page(W, H, U, jit, "payment_order")
    L = lambda *a, **k: p.text(*a, **k)

    # шапка
    if st.get("hdr"):
        for i, t in enumerate(["Приложение 2", "к Положению Банка России", "от 29 июня 2021 года № 762-П",
                               "«О правилах осуществления", "перевода денежных средств»"]):
            L(718, 62 + i * 15, t, 11, F)
        L(883, 150, "(форма)", fs, F, align="r")
    p.line(85, 198, 240, 198); p.line(332, 198, 487, 198)
    L(162, 211, "Поступ. в банк плат.", fs - 2, F, align="c"); L(410, 211, "Списано со сч. плат.", fs - 2, F, align="c")
    if st["dates"]:
        L(162, 192, d["recv_date"], fs - 1, F, align="c"); L(410, 192, d["debit_date"], fs - 1, F, align="c")
    p.rect(818, 181, 65, 18, 1); L(850, 195, "0401060", fs - 1, F, align="c")

    # заголовок
    tf = F + "-b" if st["bold_title"] else F
    x = 92 if not st.get("hdr") else 92
    w = L(x, 256, "ПЛАТЕЖНОЕ ПОРУЧЕНИЕ " + st["N"], fs + 2.5, tf)
    L(x + w + 8, 256, v["doc_no"], fs + 2.5, tf, field="doc_no")
    p.line(487, 261, 640, 261); L(563, 254, v["doc_date"], fs, F, field="doc_date", align="c"); L(563, 275, "Дата", fs - 1, F, align="c")
    p.line(662, 261, 817, 261); L(740, 254, d["pay_kind"], fs, F, field="pay_kind", align="c"); L(740, 275, "Вид платежа", fs - 1, F, align="c")
    p.rect(850, 232, 33, 29, 1)
    L(866, 252, d["status"], fs, F, align="c", field="status")

    # сумма прописью
    L(92, 304, "Сумма", fs, F); L(92, 322, "прописью", fs, F); p.line(175, 288, 175, 352)
    p.para(182, 306, 690, v["amount_words"], fs, 19, F, field="amount_words")

    # сетка
    p.line(84, 353, 883, 353)
    p.line(525, 353, 525, 750)
    # левый блок: плательщик
    L(92, 370, "ИНН", fs, F); L(133, 370, f["payer.inn"], fs, F, field="payer.inn")
    p.line(305, 353, 305, 375); L(313, 370, "КПП", fs, F); L(353, 370, d["payer_kpp"], fs, F, field="payer.kpp")
    p.line(84, 375, 525, 375)
    y = p.para(92, 395, 425, f["payer.name"], fs, 18, F, field="payer.name")
    if d["payer_addr"]:
        p.para(92, y, 425, d["payer_addr"], fs, 18, F, field="payer.address")
    L(92, 480, "Плательщик", fs, F); p.line(84, 485, 525, 485)
    bs = fs - 2.5 if st.get("small_bank") else fs
    p.para(92, 500, 425, d["payer_bank"], bs, 17, F, field="payer.bank_name")
    L(92, 545, "Банк плательщика", fs, F); p.line(84, 550, 883, 550)
    p.para(92, 565, 425, d["payee_bank"], bs, 17, F, field="payee.bank_name")
    L(92, 613, "Банк получателя", fs, F); p.line(84, 619, 525, 619)
    L(92, 636, "ИНН", fs, F); L(133, 636, f["payee.inn"], fs, F, field="payee.inn")
    p.line(305, 619, 305, 641); L(313, 636, "КПП", fs, F); L(353, 636, d["payee_kpp"], fs, F, field="payee.kpp")
    p.line(84, 641, 525, 641)
    p.para(92, 660, 425, f["payee.name"], fs, 18, F, field="payee.name")
    L(92, 745, "Получатель", fs, F)
    # правый блок
    p.line(525, 419, 883, 419); p.line(525, 485, 883, 485); p.line(525, 507, 883, 507); p.line(525, 619, 883, 619)
    L(533, 369, "Сумма", fs, F); L(598, 369, d["amount_txt"], fs, F, field="amount")
    L(533, 440, "Сч. №", fs, F); L(598, 440, f["payer.acct"], fs, F, field="payer.acct")
    L(533, 500, "БИК", fs, F); L(598, 500, f["payer.bik"], fs, F, field="payer.bik")
    L(533, 528, "Сч. №", fs, F); L(598, 528, f["payer.corr"], fs, F, field="payer.corr")
    L(533, 566, "БИК", fs, F); L(598, 566, f["payee.bik"], fs, F, field="payee.bik")
    L(533, 590, "Сч. №", fs, F); L(598, 590, f["payee.corr"], fs, F, field="payee.corr")
    L(533, 637, "Сч. №", fs, F); L(598, 637, f["payee.acct"], fs, F, field="payee.acct")
    p.line(525, 685, 883, 685); p.line(676, 685, 676, 750); p.line(805, 685, 805, 750)
    p.line(525, 708, 805, 708); p.line(525, 731, 805, 731)
    L(533, 701, "Вид оп.", fs, F); L(598, 701, "01", fs, F, field="op_type")
    L(686, 701, "Срок плат.", fs, F); L(533, 723, "Наз. пл.", fs, F)
    L(686, 723, "Очер. плат.", fs, F); L(775, 723, d["order_no"], fs, F, field="order_no"); L(598, 723, d["kvd"], fs, F, field="kvd")
    L(533, 745, "Код", fs, F)
    u_ = d["uin"]
    if len(u_) <= 4:
        L(598, 745, u_, fs, F, field="uin")
    else:
        h_ = (len(u_) + 1) // 2
        L(598, 739, u_[:h_], 8.5, F, field="uin"); L(598, 750, u_[h_:], 8.5, F, field="uin")
    L(686, 745, "Рез. поле", fs, F)
    # строка КБК
    p.line(84, 750, 883, 750); p.line(84, 772, 883, 772)
    for xx in (283, 416, 460, 570, 724, 834):
        p.line(xx, 750, xx, 772)
    if v["tax"]:
        L(107, 766, d["kbk"], fs, F, field="kbk")
        for cx, k_ in ((350, "oktmo"), (438, "basis"), (515, "period"), (647, "tdoc_no"), (779, "tdoc_date")):
            L(cx, 766, d[k_], fs - (1.5 if len(d[k_]) > 8 else 0), F, align="c", field={"tdoc_no": "tax_doc_no", "tdoc_date": "tax_doc_date"}.get(k_, k_))
    # назначение
    p.para(92, 800, 790, v["purpose"], fs, 18, F, field="purpose")
    L(92, 895, "Назначение платежа", fs, F); p.line(84, 902, 883, 902)
    L(455, 917, "Подписи", fs, F, align="c"); L(768, 917, "Отметки банка", fs, F, align="c")
    L(200, 977, "М.П.", fs, F, align="c")
    p.line(350, 965, 614, 965); p.line(350, 1030, 614, 1030)
    if st["stamp"] in ("sber", "raif", "kontur") or (st["stamp"] is None and rng.random() < 0.5 and style_name != "regulated"):
        L(482, 959, v["sign_name"], fs, F + "-i" if style_name == "regulated" else F, align="c", color=p.ink)
    if style_name == "regulated":
        L(482, 959, v["sign_name"].split()[0], fs, F + "-i", align="c", color=p.ink)

    # штампы банка
    sm = fs - 2.5
    def box(x, y, w, h):
        p.rect(x, y, w, h, 1.3, color=BLUE)
    bank_payer = f["payer.bik"]
    if st["stamp"] == "sber":
        box(704, 932, 180, 100)
        L(794, 955, "ПАО Сбербанк России", sm + 0.5, F, color=BLUE, align="c")
        L(794, 983, "БИК " + f["payer.bik"], sm + 0.5, F, color=BLUE, align="c")
        L(794, 1003, d["status_word"], sm + 0.5, F, color=BLUE, align="c")
        L(794, 1023, d["debit_date"], sm + 0.5, F, color=BLUE, align="c")
    elif st["stamp"] == "vtb":
        box(45, 1000, 273, 75)
        L(181, 1018, "Подписано ЭП", sm - 2, F, color=BLUE, align="c")
        L(181, 1040, v["sign_name"], fs - 1.5, F + "-b", color=BLUE, align="c")
        L(181, 1060, "ЭП верна", sm - 2, F, color=BLUE, align="c")
        box(638, 932, 242, 120)
        L(646, 951, d["payer_bank"][:34].upper(), sm - 2.5, F, color=BLUE)
        L(646, 966, "БИК " + f["payer.bik"], sm - 2.5, F, color=BLUE)
        L(646, 981, "к/с " + f["payer.corr"], sm - 2.5, F, color=BLUE)
        L(646, 1007, "В обработке", fs + 1, F + "-b", color=BLUE)
        L(646, 1032, d["debit_date"] + " " + d["stamp_time"], sm, F, color=BLUE)
    elif st["stamp"] == "ozon":
        p.rect(600, 975, 270, 100, 1.3, color=(0, 0, 0))
        for i, t in enumerate([d["debit_date"], d["status_word"], f["payer.bank_name"] if False else d["payer_bank"].split(",")[0][:30],
                               "БИК " + f["payer.bik"], "К/С " + f["payer.corr"]]):
            L(735, 992 + i * 17, t, sm, F, color=(0, 0, 0), align="c")
    elif st["stamp"] == "raif":
        box(660, 932, 224, 112)
        L(772, 947, d["payer_bank"][:40].upper(), sm - 3.5, F, color=BLUE, align="c")
        L(772, 972, "БИК " + f["payer.bik"], sm, F, color=BLUE, align="c")
        L(772, 993, d["status_word"], sm, F, color=BLUE, align="c")
        L(772, 1014, d["debit_date"].replace(".", " "), sm, F, color=BLUE, align="c")
        L(772, 1034, f["payer.corr"], sm, F, color=BLUE, align="c")
    if st.get("footer") == "1/1":
        L(870, 1240, "1/1", fs + 3, F, align="r", color=(0, 0, 0))
    if st.get("footer") == "upno":
        L(75, 1190, "УПНО:", fs + 1, F); L(150, 1190, "10" + f["payer.bik"] + "000" + "".join(ch for ch in f["doc_date"] if ch.isdigit()) + "0003000700"[:10], fs + 1, F)
    pdf, toks = p.finish()
    return pdf, toks, (W, H)
