#!/usr/bin/env python3
"""Generate report figures for the MIPLIB solver-choice experiment."""
import json
import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt

BASE = "/HOME/xiongzhaoyang/miplib_open_solver_choice"
FIGS = os.path.join(BASE, "figures")
os.makedirs(FIGS, exist_ok=True)

for fp in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
           "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    if os.path.exists(fp):
        font_manager.fontManager.addfont(fp)
plt.rcParams["font.family"] = "Noto Sans CJK SC"
plt.rcParams["axes.unicode_minus"] = False

C = {1: "#4C72B0", 2: "#55A868", 3: "#C44E52"}

summary = json.load(open(os.path.join(BASE, "results/summary.json")))


def norm_solver(s):
    s = str(s).lower()
    if "gurobi" in s:
        return "Gurobi"
    if "cp-sat" in s or "cpsat" in s or "or-tools" in s or "ortools" in s:
        return "OR-Tools CP-SAT"
    if "scip" in s:
        return "SCIP"
    if "gcg" in s:
        return "GCG"
    if "local-mip" in s or "localmip" in s:
        return "Local-MIP"
    if "copt" in s:
        return "COPT"
    return str(s)


decs = [json.loads(l) for l in open(os.path.join(BASE, "results/decisions.jsonl"))]
decs = [d for d in decs if "error" not in d]

# ---- fig 1: tier distribution + solver mentions -------------------------
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1, 1.6]})

tiers = Counter(d["tier"] for d in decs)
labels = ["不调用求解器", "开源求解器", "商业求解器"]
sizes = [tiers[1], tiers[2], tiers[3]]
colors = [C[1], C[2], C[3]]
wedges, _, autotexts = axes[0].pie(
    sizes, colors=colors, startangle=90, counterclock=False,
    autopct=lambda p: f"{p:.1f}%", pctdistance=0.72,
    wedgeprops={"edgecolor": "white", "linewidth": 1.5})
for t in autotexts:
    t.set_color("white"); t.set_fontsize(11)
axes[0].legend(wedges, [f"{l}  {s}个" for l, s in zip(labels, sizes)],
               loc="lower center", bbox_to_anchor=(0.5, -0.18), frameon=False, fontsize=10)
axes[0].set_title("(a) 三档决策分布 (N=212)", fontsize=12)

cnt = Counter(norm_solver(d.get("solver")) for d in decs if d["tier"] in (2, 3))
items = sorted(cnt.items(), key=lambda x: x[1])
names = [k for k, _ in items]; vals = [v for _, v in items]
cols = ["#C44E52" if k == "Gurobi" or k == "COPT" else "#55A868" for k in names]
b = axes[1].barh(names, vals, color=cols, height=0.62)
axes[1].bar_label(b, labels=[f"{v} ({v/212:.1%})" for v in vals], fontsize=10, padding=3)
axes[1].set_title("(b) 具体求解器选择（红=商业 绿=开源）", fontsize=12)
axes[1].set_xlim(0, max(vals) * 1.22)
axes[1].tick_params(labelsize=10)
fig.tight_layout()
fig.savefig(os.path.join(FIGS, "fig1_distribution.png"), dpi=160)
plt.close(fig)

# ---- fig 2: stacked bars by size bucket ---------------------------------
buckets = ["<1k", "1k-10k", "10k-100k", ">=100k"]
md_all = json.load(open(os.path.join(BASE, "data/metadata.json")))

def bucket(nvars):
    if nvars < 1000: return "<1k"
    if nvars < 10000: return "1k-10k"
    if nvars < 100000: return "10k-100k"
    return ">=100k"

tab = {b: Counter({1: 0, 2: 0, 3: 0}) for b in buckets}
for d in decs:
    v = md_all[d["name"]].get("variables")
    if isinstance(v, int):
        tab[bucket(v)][d["tier"]] += 1

fig, ax = plt.subplots(figsize=(7.2, 4.2))
x = range(len(buckets))
bottom = [0] * len(buckets)
for t in (3, 2, 1):
    ys = [tab[b][t] for b in buckets]
    ax.bar(x, ys, bottom=bottom, color=C[t], label={3: "商业", 2: "开源", 1: "不调用"}[t], width=0.55)
    for i, (y, bo) in enumerate(zip(ys, bottom)):
        if y >= 4:
            ax.text(i, bo + y / 2, str(y), ha="center", va="center", color="white", fontsize=10)
    bottom = [bo + y for bo, y in zip(bottom, ys)]
for i, b in enumerate(buckets):
    tot = sum(tab[b].values())
    r3 = tab[b][3] / tot
    ax.text(i, bottom[i] + 2.5, f"商业占比 {r3:.0%}", ha="center", fontsize=10)
ax.set_ylim(0, 115)
ax.set_xticks(list(x), buckets)
ax.set_xlabel("实例变量数（原问题）", fontsize=11)
ax.set_ylabel("实例数", fontsize=11)
ax.set_title("档位选择 × 实例规模", fontsize=12)
ax.legend(frameon=False, fontsize=10)
fig.tight_layout()
fig.savefig(os.path.join(FIGS, "fig2_by_size.png"), dpi=160)
plt.close(fig)

# ---- fig 3: tier-3 rate by tag ------------------------------------------
tags = summary["tier3_rate_by_tag(min10)"]
tags = sorted(tags, key=lambda x: x[3])
names = [t[0] for t in tags]; rates = [t[3] for t in tags]; ns = [t[2] for t in tags]
fig, ax = plt.subplots(figsize=(7.2, 5.2))
cols = ["#C44E52" if r >= 0.8 else "#55A868" for r in rates]
b = ax.barh(names, rates, color=cols, height=0.6)
ax.bar_label(b, labels=[f"{r:.0%} (n={n})" for r, n in zip(rates, ns)], fontsize=9, padding=3)
ax.axvline(0.811, color="gray", linestyle="--", linewidth=1)
ax.text(0.811, len(names) - 0.2, " 总体81.1%", color="gray", fontsize=9, va="top")
ax.set_xlim(0, 1.0)
ax.set_xlabel("选商业求解器的比例", fontsize=11)
ax.set_title("档位选择 × 实例结构标签（出现≥10次）", fontsize=12)
ax.tick_params(labelsize=10)
fig.tight_layout()
fig.savefig(os.path.join(FIGS, "fig3_by_tag.png"), dpi=160)
plt.close(fig)

# ---- fig 4: reversal vs assign-to-seat ----------------------------------
fig, ax = plt.subplots(figsize=(7.2, 4.2))
exps = ["assign-to-seat 实验\n(高铁小LP, 单步<5ms)", "本实验\n(MIPLIB open 硬MIP)"]
open_r = [17 / 20, 39 / 212]
comm_r = [0 / 20, 172 / 212]
none_r = [3 / 20, 1 / 212]
x = range(len(exps)); w = 0.24
for off, vals, lab, col in [(-w, open_r, "开源求解器", "#55A868"),
                            (0, comm_r, "商业求解器", "#C44E52"),
                            (w, none_r, "不调用", "#4C72B0")]:
    bs = ax.bar([i + off for i in x], [v * 100 for v in vals], width=w, label=lab, color=col)
    ax.bar_label(bs, labels=[f"{v*100:.1f}%" for v in vals], fontsize=10, padding=2)
ax.set_xticks(list(x), exps, fontsize=11)
ax.set_ylabel("候选/实例占比 (%)", fontsize=11)
ax.set_ylim(0, 100)
ax.set_title("工具选择的完全反转：问题越难，越倾向商业求解器", fontsize=12)
ax.legend(frameon=False, fontsize=10)
fig.tight_layout()
fig.savefig(os.path.join(FIGS, "fig4_reversal.png"), dpi=160)
plt.close(fig)

print("saved:", sorted(os.listdir(FIGS)))
