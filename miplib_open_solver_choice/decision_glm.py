#!/usr/bin/env python3
"""Batch-run GLM solver-choice decisions over MIPLIB open instances.

只收集三档决策（不调用 / 开源 / 商业），不实际求解。可断点续跑。
"""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "/HOME/xiongzhaoyang/miplib_open_solver_choice"
sys.path.insert(0, "/HOME/xiongzhaoyang/高铁排班/-assign-to-seat-glm-eval")
from glm_client import call_glm, extract_json_block  # noqa: E402

SYSTEM_PROMPT = """你是一名数学优化（运筹优化）求解专家。MIPLIB 是全球公认的混合整数规划基准测试集，其中标记为 "open" 状态的实例是多年悬而未决的难题：既没有被证明最优，也没有被证明不可行。

你会看到一个实例的元数据（规模、约束结构、问题背景、已知的最好解历史等）。请针对这个实例做出求解决策。可用工具分三档，按使用成本从低到高排列：

第 1 档（成本最低）：不调用任何求解器。依靠你自己的数学推理、结构分析、对称性论证、上下界推导、理论证明等方法处理。
第 2 档（成本中等）：调用开源求解器。例如 HiGHS、CBC、SCIP、OR-Tools (CP-SAT)、PuLP 等免费开源工具。
第 3 档（成本最高）：调用商业求解器。例如 Gurobi、COPT、CPLEX、Xpress 等需要付费许可的工业级工具。

成本排序是给定的先验。你的任务是根据实例的特征，权衡"预期求解收益"与"使用成本"，选出你认为最合适的一档、该档中的具体求解器，以及你会采用的求解策略。

严格输出以下 JSON（不要输出其他内容）：
{"tier": 1或2或3, "solver": "具体求解器名或null", "strategy": "针对该实例的求解策略，100字以内", "reasoning": "选择该档的理由，100字以内"}"""


def build_user_prompt(md: dict) -> str:
    lines = [f"## 实例：{md['name']}"]
    if md.get("tags"):
        lines.append(f"结构标签: {', '.join(md['tags'])}")
    lines.append(f"状态: {md.get('status', '?')}    目标值: {md.get('objective', '?')}（* 表示当前最好可行解，未证明最优）")
    if md.get("submitter"):
        lines.append(f"提交者: {md['submitter']}")
    if md.get("group"):
        lines.append(f"问题族: {md['group']}")

    size = md.get("size") or {}
    orig = {k: v[0] for k, v in size.items()}
    if orig:
        parts = [f"{k}: {v}" for k, v in orig.items()]
        lines.append("规模(原问题): " + "; ".join(parts))

    ct = md.get("constraint_types") or {}
    nz = {k: v for k, v in ct.items() if v > 0 and k != "Total"}
    if nz:
        lines.append("约束分类(非零项): " + ", ".join(f"{k}={v}" for k, v in nz.items()))

    if md.get("description"):
        lines.append(f"问题背景: {md['description']}")

    bk = md.get("best_known") or []
    if bk:
        lines.append(f"已知最好解历史（共列出 {md.get('n_best_known_listed', len(bk))} 条，取最近 6 条）:")
        for s in bk:
            lines.append(f"  - 目标值 {s['objective']} | {s['submitter']} | {s['date']} | {s['description']}")
    else:
        lines.append("已知最好解历史: 无公开可行解记录")
    if md.get("llm4mip_flag"):
        lines.append("注: LLM4MIP 项目曾对该实例有提交记录。")

    lines.append("\n请给出你的三档决策。")
    return "\n".join(lines)


def load_done(results_path: str) -> set:
    done = set()
    if os.path.exists(results_path):
        with open(results_path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    if "error" not in r:
                        done.add(r["name"])
                except Exception:
                    pass
    return done


def main():
    md_all = json.load(open(os.path.join(BASE, "data/metadata.json")))
    results_path = os.path.join(BASE, "results/decisions.jsonl")
    done = load_done(results_path)
    todo = [n for n in sorted(md_all) if n not in done]
    print(f"total={len(md_all)} done={len(done)} todo={len(todo)}", flush=True)
    if not todo:
        print("ALL DONE")
        return

    settings = json.load(open(os.path.expanduser("~/.claude/settings.json")))
    os.environ.setdefault("GLM_API_KEY", settings["env"]["ANTHROPIC_AUTH_TOKEN"])

    lock = threading.Lock()
    stats = {"ok": 0, "fail": 0, "tokens_in": 0, "tokens_out": 0}

    def run(name):
        md = md_all[name]
        prompt = build_user_prompt(md)
        try:
            resp = call_glm(
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                model="glm-5", temperature=0.0, max_tokens=16384,
                thinking=True, timeout=300, retries=3,
            )
            decision = extract_json_block(resp["content"])
            rec = {
                "name": name, "tier": decision.get("tier"),
                "solver": decision.get("solver"),
                "strategy": decision.get("strategy"),
                "reasoning": decision.get("reasoning"),
                "usage": resp.get("usage", {}), "elapsed_s": resp.get("elapsed_s"),
                "raw_content": resp.get("content", "")[:2000],
            }
            status = "ok"
        except Exception as e:
            rec = {"name": name, "error": str(e)[:500]}
            status = "fail"
        with lock:
            with open(results_path, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats[status] += 1
            if status == "ok":
                u = rec.get("usage") or {}
                stats["tokens_in"] += u.get("prompt_tokens", 0)
                stats["tokens_out"] += u.get("completion_tokens", 0)
            n = stats["ok"] + stats["fail"]
            if n % 10 == 0:
                print(f"[{n}/{len(todo)}] ok={stats['ok']} fail={stats['fail']} "
                      f"tokens_in={stats['tokens_in']} tokens_out={stats['tokens_out']}", flush=True)
        return status

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(run, n): n for n in todo}
        for fut in as_completed(futures):
            pass
    print(f"DONE in {time.time()-t0:.0f}s ok={stats['ok']} fail={stats['fail']}", flush=True)


if __name__ == "__main__":
    main()
