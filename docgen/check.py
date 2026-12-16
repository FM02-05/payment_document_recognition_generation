"""Самопроверка разметки: поля из эталона собираются из токенов; токены лежат внутри страницы.
python -m docgen.check"""
from __future__ import annotations
import random, re, sys
from collections import defaultdict
from . import build

def norm(s): return re.sub(r"[\W_]+", "", s.lower())

def main(seed=42, n_jit=14):
    vals = build.make_values(seed); bad = 0; oob = 0; checked = 0; miss = defaultdict(int); oobk = defaultdict(int)
    for v in vals:
        mod = build.DOCS[v["doc_type"]][1]
        for k in range(n_jit):
            rng = random.Random(f"chk:{v['value_id']}:{k}")
            pdf, toks, (W, H) = mod.render(v, rng, build.jitter(rng, v["doc_type"], v["template"]))
            by = defaultdict(list)
            for t in toks:
                if t["field"]: by[t["field"]].append(t["text"])
                b = t["bbox"]
                if b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > H:
                    oob += 1; oobk[(v["doc_type"], v["template"])] += 1
            for fld, gt in v["fields"].items():
                got = norm("".join(by.get(fld, [])))
                checked += 1
                g = norm(gt)
                if (got != "") if not g else not (got and got.replace(g, "") == ""):
                    bad += 1
                    if k == 0:
                        key = (v["doc_type"], v["template"], fld); miss[key] += 1
                        if miss[key] == 1: print("MISMATCH", v["value_id"], v["template"], fld, repr(gt)[:60], "<>", "".join(by.get(fld, []))[:60])
    print("OOB by template:", dict(oobk))
    print(f"values={len(vals)} fields checked={checked} mismatches={bad} out_of_page_tokens={oob}")
    return bad + oob

if __name__ == "__main__":
    sys.exit(1 if main() else 0)
