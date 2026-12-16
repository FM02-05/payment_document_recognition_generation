"""Сборка выборки: python -m docgen.build --out data [--smoke] [--workers N]"""
from __future__ import annotations
import argparse, csv, json, os, random, sys, time
from multiprocessing import Pool
import numpy as np
from . import payment_order, invoice, upd, degrade
from .schema import RECOGNIZE, ALL_FIELDS

DOCS = {
    "payment_order": ("po", payment_order),
    "invoice": ("inv", invoice),
    "upd": ("upd", upd),
}
N_VALUES, N_REG = 50, 20
FORMATS = ["photo", "png", "pdf"]
# split назначается набору реквизитов целиком (все его файлы в одной части): 36 train / 7 test / 7 val на вид
N_HOLDOUT = 14  # test + val
LEVELS = [0, 1, 2, 3, 4, 0, 1, 2, 3, 4, 1, 3, 2, 4]   # качество 0..4 по 14 вариантам
EXT = {"photo": "jpg", "png": "png", "pdf": "pdf"}

def _norm(s):
    import re
    return re.sub(r"[\W_]+", "", s.lower())

def prune_fields(v, mod):
    """В эталон (fields) оставляем только реквизиты, которые реально напечатаны в шаблоне."""
    rng = random.Random("prune")
    _, toks, _ = mod.render(v, rng, dict(scale=1.0, dx=0, dy=0, ink=(0, 0, 0)))
    seen = {}
    for t in toks:
        if t["field"]:
            seen.setdefault(t["field"], []).append(t["text"])
    # все распознаваемые поля присутствуют всегда; "" — на бланке не напечатано
    v["fields"] = {k: v["rf"].get(k, "") if k in seen else "" for k in RECOGNIZE[v["doc_type"]]}

def assign_split(vals):
    """Равномерная выборка test/val по сценариям и шаблонам одного вида документа."""
    order = sorted(vals, key=lambda v: (v.get("scenario", ""), v["template"], v["value_id"]))
    for v in order:
        v["split"] = "train"
    for j in range(N_HOLDOUT):
        order[int((j + 0.5) * len(order) / N_HOLDOUT)]["split"] = "test" if j % 2 == 0 else "val"

def make_values(seed):
    vals = []
    for dtype, (pre, mod) in DOCS.items():
        bank = mod.BANK_STYLES
        for i in range(N_VALUES):
            tpl = "regulated" if i < N_REG else bank[(i - N_REG) % len(bank)]
            vid = f"{pre}_{i:03d}"
            rng = random.Random(f"{seed}:{vid}")
            v = mod.make_value(rng, vid, tpl)
            v["group"] = "regulated" if tpl == "regulated" else "bank"
            prune_fields(v, mod)
            vals.append(v)
        assign_split(vals[-N_VALUES:])
    return vals

def jitter(rng, dtype, template):
    landscape = dtype == "upd"
    if landscape:
        sc, dx, dy = rng.uniform(0.95, 0.985), rng.uniform(-6, 6), rng.uniform(-4, 2)
    else:
        sc, dx, dy = rng.uniform(0.97, 1.015), rng.uniform(-8, 8), rng.uniform(-8, 8)
    if dtype == "payment_order" and template == "regulated" and rng.random() < 0.65:
        ink = (rng.uniform(0.7, 0.9), 0, 0)
    else:
        g = rng.uniform(0, 0.18); ink = (g, g, g + rng.choice([0, 0, 0.05]))
    g = rng.uniform(0, 0.12)
    return dict(scale=sc, dx=dx, dy=dy, ink=ink, fg=(g, g, g))

_VALS = None
def _init(vals, out, seed):
    global _VALS, _OUT, _SEED
    _VALS = {v["value_id"]: v for v in vals}; _OUT = out; _SEED = seed

def run_task(task):
    vid, fmt, k = task
    v = _VALS[vid]; dtype = v["doc_type"]; mod = DOCS[dtype][1]
    split = v["split"]; level = LEVELS[k]
    stem = f"{vid}_{fmt}_{k:02d}"
    d = os.path.join(_OUT, split, dtype, fmt); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, stem + "." + EXT[fmt])
    rng = random.Random(f"{_SEED}:{vid}:{fmt}:{k}")
    nrng = np.random.default_rng(rng.getrandbits(64))
    pdf, toks, size = mod.render(v, rng, jitter(rng, dtype, v["template"]))
    if fmt == "pdf" and level <= 1:
        data, out_toks, unit, osize = pdf, [dict(t) for t in toks], "pt", size
    elif fmt == "pdf":
        img, tk, scale = degrade.scan_like(pdf, toks, size, level, rng, nrng)
        data = degrade.image_pdf(img, size, q=85 - 8 * level)
        out_toks = [{**t, "bbox": [round(c / scale, 2) for c in t["bbox"]], "quad": [round(c / scale, 2) for c in t["quad"]]} for t in tk]
        unit, osize = "pt", size
    elif fmt == "png":
        img, out_toks, _ = degrade.scan_like(pdf, toks, size, level, rng, nrng)
        data, unit, osize = degrade.png_bytes(img), "px", (img.shape[1], img.shape[0])
    else:
        img, out_toks, osize = degrade.photo(pdf, toks, size, level, rng, nrng)
        data, unit = degrade.jpg_bytes(img, 90), "px"
    with open(path, "wb") as f:
        f.write(data)
    ann = {"file": os.path.relpath(path, _OUT), "doc_type": dtype, "value_id": vid, "template": v["template"], "group": v["group"],
           "format": fmt, "variant": k, "split": split, "quality_level": level, "page": {"width": round(osize[0], 2), "height": round(osize[1], 2), "unit": unit},
           "fields": v["fields"], "tokens": out_toks}
    with open(os.path.join(d, stem + ".json"), "w", encoding="utf-8") as f:
        json.dump(ann, f, ensure_ascii=False)
    return [ann["file"], dtype, vid, v["template"], v["group"], fmt, k, split, level, osize[0], osize[1], unit, len(out_toks)]

def write_ground_truth(out):
    """ground_truth.csv: строка на каждый файл, столбец на каждое распознаваемое поле."""
    rows = []
    for root, _, files in os.walk(out):
        for fn in files:
            if fn.endswith(".json"):
                with open(os.path.join(root, fn), encoding="utf-8") as f:
                    j = json.load(f)
                rows.append([j["doc_type"], j["value_id"], j["file"], j["template"], j["format"], j["variant"], j["split"], j["quality_level"]]
                            + [j["fields"].get(k, "") for k in ALL_FIELDS])
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    with open(os.path.join(out, "ground_truth.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["doc_type", "value_id", "file", "template", "format", "variant", "split", "quality_level"] + ALL_FIELDS)
        w.writerows(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data"); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--smoke", action="store_true", help="по одному значению каждого шаблона каждого вида")
    ap.add_argument("--no-resume", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    vals = make_values(a.seed)
    if a.smoke:
        seen, sel = set(), []
        for v in vals:
            key = (v["doc_type"], v["template"])
            if key not in seen:
                seen.add(key); sel.append(v)
        vals = sel
    with open(os.path.join(a.out, "values.jsonl"), "w", encoding="utf-8") as f:
        for v in vals:
            f.write(json.dumps({k: x for k, x in v.items() if k != "rf"}, ensure_ascii=False, default=str) + "\n")
    tasks = []
    for v in vals:
        for fmt in FORMATS:
            for k in range(14):
                p = os.path.join(a.out, v["split"], v["doc_type"], fmt, f"{v['value_id']}_{fmt}_{k:02d}.json")
                if a.no_resume or not os.path.exists(p):
                    tasks.append((v["value_id"], fmt, k))
    print(f"values={len(vals)} tasks={len(tasks)} workers={a.workers}", flush=True)
    rows, t0 = [], time.time()
    with Pool(a.workers, initializer=_init, initargs=(vals, a.out, a.seed)) as pool:
        for i, r in enumerate(pool.imap_unordered(run_task, tasks, chunksize=4), 1):
            rows.append(r)
            if i % 200 == 0:
                print(f"{i}/{len(tasks)}  {time.time() - t0:.0f}s", flush=True)
    # манифест собираем по аннотациям на диске (устойчиво к докачке)
    hdr = ["file", "doc_type", "value_id", "template", "group", "format", "variant", "split", "quality_level", "width", "height", "unit", "n_tokens"]
    allrows = []
    for root, _, files in os.walk(a.out):
        for fn in files:
            if fn.endswith(".json") and fn != "values.jsonl":
                with open(os.path.join(root, fn), encoding="utf-8") as f:
                    j = json.load(f)
                allrows.append([j["file"], j["doc_type"], j["value_id"], j["template"], j["group"], j["format"], j["variant"], j["split"],
                                j["quality_level"], j["page"]["width"], j["page"]["height"], j["page"]["unit"], len(j["tokens"])])
    allrows.sort()
    with open(os.path.join(a.out, "manifest.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(allrows)
    write_ground_truth(a.out)
    print(f"done: {len(allrows)} files in manifest, {time.time() - t0:.0f}s")

if __name__ == "__main__":
    main()
