"""Paired exact McNemar test, YOLOE vs SAM3 held-out v2 arms, per question kind.

    uv run python scripts/heldout_compare.py
    -> evaluation/reports/heldout_v2/sam3/mcnemar_vs_yoloe.json
"""
import json
from math import comb
from pathlib import Path
base = Path("outputs/evaluation/heldout_v2")
y = {r["id"]+r["wearer"]: r for r in json.loads((base/"yoloe/rows.json").read_text())}
s = {r["id"]+r["wearer"]: r for r in json.loads((base/"sam3/rows.json").read_text())}
keys = sorted(set(y) & set(s))
def exact(b, c):
    n = b + c
    if n == 0: return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)
def tf(v): return v in (True, "True", "true", 1)
out = {"paired_questions": len(keys)}
from collections import Counter
out["kinds"] = dict(Counter(y[k]["kind"] for k in keys))
for kind, field in [("where", "answer_correct"), ("where", "memory_correct"), ("where", "recall_at_3"), ("abstain", "answer_correct"), ("when", "answer_correct"), ("stale", "answer_correct")]:
    ks = [k for k in keys if y[k]["kind"] == kind]
    a = [tf(y[k][field]) for k in ks]; b2 = [tf(s[k][field]) for k in ks]
    yo = sum(1 for i in range(len(ks)) if a[i] and not b2[i]); so = sum(1 for i in range(len(ks)) if b2[i] and not a[i])
    out[f"{kind}:{field}"] = {"n": len(ks), "yoloe": sum(a), "sam3": sum(b2), "only_yoloe": yo, "only_sam3": so, "p_exact_mcnemar": round(exact(yo, so), 4)}
print(json.dumps(out, indent=1))
Path("evaluation/reports/heldout_v2/sam3/mcnemar_vs_yoloe.json").write_text(json.dumps(out, indent=1) + "\n")
