#!/usr/bin/env python3
"""Aggregate GLM solver-choice decisions into summary stats + report."""
import json
import os
import re
from collections import Counter, defaultdict

BASE = "/HOME/xiongzhaoyang/miplib_open_solver_choice"

COMMERCIAL = {"gurobi", "copt", "cplex", "xpress", "mosek", "cuopt", "fico xpress", "ibm cplex"}
OPEN = {"highs", "scip", "cbc", "clp", "glpk", "or-tools", "ortools", "cp-sat", "cpsat",
        "or-tools cp-sat", "google or-tools", "pulp", "ipopt", "bonmin", "couenne", "minotaur",
        "local-mip", "localmip"}


def solver_group(solver):
    if solver in (None, "", "null", "无", "None"):
        return "none"
    s = str(solver).lower()
    for name in COMMERCIAL:
        if name in s:
            return "commercial"
    for name in OPEN:
        if name in s:
            return "open"
    return "other"


def size_bucket(md):
    v = md.get("variables")
    if not isinstance(v, int):
        return "?"
    if v < 1000:
        return "<1k"
    if v < 10000:
        return "1k-10k"
    if v < 100000:
        return "10k-100k"
    return ">=100k"


def main():
    md_all = json.load(open(os.path.join(BASE, "data/metadata.json")))
    decs = {}
    with open(os.path.join(BASE, "results/decisions.jsonl")) as f:
        for line in f:
            r = json.loads(line)
            if r.get("tier") is not None and "error" not in r:
                decs[r["name"]] = r

    n = len(decs)
    tiers = Counter(d["tier"] for d in decs.values())
    groups = Counter(solver_group(d.get("solver")) for d in decs.values())
    solvers = Counter(str(d.get("solver")).split("（")[0].split("(")[0].strip()
                      for d in decs.values() if solver_group(d.get("solver")) != "none")

    def cross(keyfn):
        out = defaultdict(Counter)
        for name, d in decs.items():
            out[keyfn(name, d)][d["tier"]] += 1
        return {k: dict(v) for k, v in sorted(out.items())}

    x_llm = cross(lambda n, d: "有LLM4MIP记录" if md_all[n].get("llm4mip_flag") else "无LLM4MIP记录")
    x_size = cross(lambda n, d: size_bucket(md_all[n]))
    x_bk = cross(lambda n, d: "有已知可行解" if md_all[n].get("best_known") else "无可行解记录")
    x_group3 = cross(lambda n, d: solver_group(d.get("solver")))

    # tag x tier-3 rate
    tag_stat = defaultdict(lambda: [0, 0])
    for name, d in decs.items():
        for t in md_all[name].get("tags", []):
            tag_stat[t][1] += 1
            if d["tier"] == 3:
                tag_stat[t][0] += 1
    tag_rate = sorted(((t, a, b, round(a / b, 2)) for t, (a, b) in tag_stat.items() if b >= 10),
                      key=lambda x: -x[3])

    # keyword themes in reasoning/strategy
    themes = {
        "对称性": r"对称", "big-M/弱LP": r"big.?M|弱.*LP|松弛", "分解": r"分解|decompos|Benders|Dantzig",
        "启发式/热启动": r"启发|heuristic|MIPStart|热启动|warm", "切割平面": r"切割|cutting|cut",
        "理论证明/不可行": r"证明|不可行|infeasib| certify|论证", "图/网络结构": r"图|网络|graph|network",
        "并行/GPU": r"并行|多线程|GPU|cuda", "历史纪录参考": r"纪录|LLM4MIP|cuOpt|基线|baseline",
    }
    theme_hits = {k: sum(1 for d in decs.values()
                         if re.search(v, (d.get("strategy") or "") + (d.get("reasoning") or ""), re.I))
                  for k, v in themes.items()}

    tokens_in = sum((d.get("usage") or {}).get("prompt_tokens", 0) for d in decs.values())
    tokens_out = sum((d.get("usage") or {}).get("completion_tokens", 0) for d in decs.values())

    summary = {
        "n_instances": n,
        "tier_distribution": {str(k): v for k, v in sorted(tiers.items())},
        "cost_group_distribution": dict(groups),
        "solver_mentions": dict(solvers.most_common()),
        "by_llm4mip_flag": x_llm,
        "by_size_bucket": x_size,
        "by_has_best_known": x_bk,
        "cost_group_by_tier_consistency": x_group3,
        "tier3_rate_by_tag(min10)": [[t, a, b, r] for t, a, b, r in tag_rate],
        "reasoning_themes": dict(sorted(theme_hits.items(), key=lambda x: -x[1])),
        "tokens": {"prompt": tokens_in, "completion": tokens_out},
    }
    with open(os.path.join(BASE, "results/summary.json"), "w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    mismatches = [d["name"] for d in decs.values()
                  if (d["tier"] == 1 and solver_group(d.get("solver")) != "none")
                  or (d["tier"] == 2 and solver_group(d.get("solver")) != "open")
                  or (d["tier"] == 3 and solver_group(d.get("solver")) != "commercial")]
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"\n档位与求解器组不一致: {len(mismatches)} -> {mismatches[:10]}")


if __name__ == "__main__":
    main()
