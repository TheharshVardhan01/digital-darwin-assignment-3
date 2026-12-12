"""Automatic consistency checks on all rows + export 100 random rows for manual review.

python check_data.py --data data
Checks: schema and label sets, 80-200 words, and every non-null value is supported by the text
(company / city / numbers appear in the post).  Writes data/review_100.csv (fill the 'ok' and 'note' columns by hand).
"""
import argparse
import csv
import json
import random
import re

from common import FIELDS, ROLE_CATS, WORK_MODES


def fmt(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def problems(row):
    o, t = row["output"], row["input"]
    p = []
    if set(o) != set(FIELDS):
        p.append("bad keys")
    if o["role_category"] not in ROLE_CATS:
        p.append("role_category")
    if o["work_mode"] not in WORK_MODES + [None]:
        p.append("work_mode")
    if not 80 <= len(t.split()) <= 200:
        p.append("length")
    for k in ("company", "location"):
        if o[k] is not None and o[k] not in t:
            p.append(f"{k} not in text")
    if o["salary_lpa_max"] is not None and not re.search(rf"(?<![\d.]){re.escape(fmt(o['salary_lpa_max']))}(?![\d])", t):
        p.append("salary not in text")
    if o["min_experience_years"] not in (None, 0) and not re.search(rf"(?<![\d.]){o['min_experience_years']}(?!\d)", t):
        p.append("experience not in text")
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    allrows = []
    for split in ("train", "val", "test"):
        rows = [json.loads(l) for l in open(f"{a.data}/{split}.jsonl", encoding="utf-8")]
        bad = [(r["id"], problems(r)) for r in rows if problems(r)]
        print(f"{split}: {len(rows)} rows, {len(bad)} with problems", bad[:5])
        allrows += rows
    ids = [r["id"] for r in allrows]
    print("unique ids:", len(set(ids)) == len(ids), "| unique texts:", len({r["input"] for r in allrows}) == len(allrows))
    sample = random.Random(0).sample(allrows, 100)
    with open(f"{a.data}/review_100.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "input"] + FIELDS + ["ok", "note"])
        for r in sample:
            w.writerow([r["id"], r["input"]] + [r["output"][k] for k in FIELDS] + ["", ""])
    print("wrote", f"{a.data}/review_100.csv")


if __name__ == "__main__":
    main()
