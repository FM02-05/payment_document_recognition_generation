"""Какие реквизиты распознаёт модель и передаёт на форму. Всё прочее на бланке печатается, но размечается как O.
После изменения списков нужно пересобрать выборку."""

RECOGNIZE = {
    "payment_order": [
        "amount", "payer.name", "payer.inn", "payer.acct", "payee.name", "payee.inn", "payee.acct", "payee.bik",
        "payer.kpp", "payee.kpp", "purpose",
        "status", "kvd", "order_no", "uin",
        "kbk", "oktmo", "basis", "period", "tax_doc_no", "tax_doc_date",  # поля 104-109
    ],
    "invoice": [
        "doc_no", "doc_date", "amount", "vat_amount", "payee.name", "payee.inn", "payee.kpp", "payee.acct",
        "payee.bik", "payer.name", "payer.inn", "payer.kpp", "purpose",
    ],
    "upd": ["amount", "vat_amount", "payee.name", "payee.inn", "payee.kpp", "payer.name", "payer.inn", "payer.kpp"],
}

ALL_FIELDS = list(dict.fromkeys(f for fields in RECOGNIZE.values() for f in fields))
