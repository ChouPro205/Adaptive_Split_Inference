"""Compute T4 from the sealed DS2 DPU and CPU prediction archives."""
import argparse
import csv
import hashlib
import io
import json
import math
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

CPU_SHA = "e2c4dece1df77c56d690e326430576431b14cc5199f8fdebce934594fb1759e4"
CPU_FILES = {
    "summary.json": "5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78",
    "predictions.csv": "dc691039b1f22b9ef2faae80cd738e024801653487c7afcbe7432131eb13607e",
}
PATHS = {f"dpu_s{i}": f"int8_s{i}" for i in range(10)} | {"dpu_s0c": "s0c"}
LOGITS = [f"logit_{c}" for c in "NSVFQ"]
N = 49687


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse_row(row):
    require(None not in row and all(v is not None for v in row.values()), "Malformed CSV row")
    ident = (int(row["row_index"]), row["record_id"], row["patient_id"],
             int(row["r_peak_sample"]), int(row["true_class"]))
    p = int(row["predicted_class"])
    logits = tuple(float(row[k]) for k in LOGITS)
    require(0 <= ident[-1] <= 4 and 0 <= p <= 4 and all(map(math.isfinite, logits)), "Invalid class/logit")
    require(p == max(range(5), key=logits.__getitem__), "Argmax differs")
    return ident, p, logits


def metrics(labels, predictions):
    c = [[0]*5 for _ in range(5)]
    for y, p in zip(labels, predictions):
        c[y][p] += 1
    tp = [c[i][i] for i in range(5)]
    support = [sum(row) for row in c]
    pred = [sum(row[i] for row in c) for i in range(5)]
    def rate(a,b):
        return Fraction(a,b) if b else Fraction(0)
    f1 = sum((rate(2*tp[i], support[i]+pred[i]) for i in range(4)), Fraction(0))/4
    return c, sum(tp), f1, {k: rate(tp[i], n) for i, label in [(1,"S"),(2,"V")]
                    for k,n in [(f"Se_{label}",support[i]),(f"P_{label}",pred[i])]}


def report(rows, cpu, indices, name, threshold):
    comparator = PATHS[name]
    ref = "s0c" if name == "dpu_s0c" else "fp32_A"
    y = [rows[i][0][-1] for i in indices]
    p = [rows[i][1] for i in indices]
    bad = [j for j,i in enumerate(indices) if rows[i][3] == 0]
    adjusted = p.copy()
    for j in bad:
        adjusted[j] = 4 if y[j] != 4 else 0
    bad_set = set(bad)
    keep = [j for j in range(len(y)) if j not in bad_set]
    c, correct, f1, rates = metrics(y, adjusted)
    _, ref_correct, _, ref_rates = metrics(y, [cpu[ref][i][1] for i in indices])
    _, _, primary, _ = metrics([y[j] for j in keep], [p[j] for j in keep])
    drops = {k: ref_rates[k]-rates[k] for k in rates}
    comparisons = {}
    for method in dict.fromkeys((comparator,"fp32_A")):
        match = sum(rows[i][1] == cpu[method][i][1] for i in indices)
        max_error = max(abs(a-b) for i in indices for a,b in zip(rows[i][2],cpu[method][i][2]))
        comparisons[method] = dict(matched=match, agreement=match/len(indices), max_abs_logit_error=max_error)
    return dict(samples=len(indices), confusion_matrix=c, correct=correct, accuracy=correct/len(indices),
                macro_f1_NSVF_fixed4=float(primary), macro_f1_exact=str(primary),
                macro_f1_mismatches_wrong=float(f1), xc_mismatches=len(bad),
                reference=ref, tier1_difference=ref_correct-correct,
                tier1_pass=200*(ref_correct-correct)<len(indices),
                rates={k:float(v) for k,v in rates.items()},
                tier2_drops={k:float(v) for k,v in drops.items()},
                tier2_pass=all(v<=Fraction(1,50) for v in drops.values()),
                gate_19_20_pass=primary>=threshold, comparisons=comparisons)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu",type=Path,required=True)
    parser.add_argument("--dpu",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    require(digest(args.cpu.read_bytes())==CPU_SHA,"Wrong CPU archive")
    with ZipFile(args.cpu) as z:
        files={name:z.read("ds2_cpu_round_20261210/"+name) for name in CPU_FILES}
    require(all(digest(files[k])==v for k,v in CPU_FILES.items()),"Wrong CPU member SHA")
    summary=json.loads(files["summary.json"])
    require(summary["rows"]==["test_main","test_aux22"] and summary["excluded_record_for_first_row"]=="202","Wrong CPU profile")
    cpu={key:[] for key in ("fp32_A",*PATHS.values())}
    for r in csv.DictReader(io.StringIO(files["predictions.csv"].decode("utf-8"))):
        if r["path"] in cpu:
            cpu[r["path"]].append(parse_row(r))
    ids=[r[0] for r in cpu["fp32_A"]]
    require(len(ids)==N and all(x[0]==i for i,x in enumerate(ids)),"Wrong CPU row count/order")
    require(all([r[0] for r in p]==ids for p in cpu.values()),"CPU paths misaligned")
    main_indices=[i for i,x in enumerate(ids) if x[1]!="202"]
    require(len(main_indices)==47552,"Wrong main row")
    _,_,baseline,_=metrics([ids[i][-1] for i in main_indices],[cpu["fp32_A"][i][1] for i in main_indices])
    threshold=baseline*Fraction(19,20)
    require(threshold==Fraction(summary["gate"]["threshold_exact"]),"CPU gate differs")
    result={"inputs":{"cpu_zip_sha256":CPU_SHA,"dpu_zip_sha256":digest(args.dpu.read_bytes()),
                      "script_sha256":digest(Path(__file__).read_bytes())},
            "threshold_exact":str(threshold),"paths":{}}
    with ZipFile(args.dpu) as z:
        manifest=dict((name,sha) for sha,name in (line.split() for line in z.read("SHA256SUMS.txt").decode().splitlines()))
        require(set(manifest)=={name+".csv" for name in PATHS},"Wrong DPU inventory")
        for name in PATHS:
            raw=z.read(name+".csv")
            require(digest(raw)==manifest[name+".csv"],f"Wrong SHA: {name}")
            rows=[]
            for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
                xc=int(r["xc_match"]) if name=="dpu_s0c" else 1
                require(xc in (0,1),"Invalid xc_match")
                rows.append((*parse_row(r),xc))
            require(len(rows)==N and [r[0] for r in rows]==ids,f"Wrong rows/order: {name}")
            result["paths"][name]={"sha256":manifest[name+".csv"],
                "test_main":report(rows,cpu,main_indices,name,threshold),
                "test_aux22":report(rows,cpu,list(range(N)),name,threshold)}
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
