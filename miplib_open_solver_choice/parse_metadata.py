#!/usr/bin/env python3
"""Parse instance_details HTML pages into structured metadata JSON."""
import json
import os
import re

BASE = "/HOME/xiongzhaoyang/miplib_open_solver_choice"
PAGES = os.path.join(BASE, "pages")

SIZE_ROWS = ["Variables", "Constraints", "Binaries", "Integers", "Continuous",
             "Implicit Integers", "Fixed Variables", "Nonzero Density", "Nonzeroes"]
CLASS_ROWS = ["Total", "Empty", "Free", "Singleton", "Aggregations", "Precedence",
              "Variable Bound", "Set Partitioning", "Set Packing", "Set Covering",
              "Cardinality", "Invariant Knapsack", "Equation Knapsack", "Bin Packing",
              "Knapsack", "Integer Knapsack", "Mixed Binary", "General Linear", "Indicator"]


def to_text(html: str) -> str:
    seg = re.sub(r"<script[\s\S]*?</script>", "", html)
    seg = re.sub(r"<style[\s\S]*?</style>", "", seg)
    text = re.sub(r"<[^>]+>", "|", seg)
    return re.sub(r"\s+", " ", text)


def grab_kv_rows(text: str, start: int, end: int, names: list) -> dict:
    """Rows look like: | Name | orig | presolved | surrounded by empty cells."""
    out = {}
    cells = [c.strip() for c in text[start:end].split("|")]
    i = 0
    while i < len(cells):
        c = cells[i]
        if c in names and c not in out:
            vals = []
            j = i + 1
            while j < len(cells) and len(vals) < 2:
                if cells[j]:
                    vals.append(cells[j])
                j += 1
            if len(vals) == 2:
                out[c] = vals
                i = j
                continue
        i += 1
    return out


def parse_page(path: str, name: str) -> dict:
    html = open(path).read()
    text = to_text(html)
    md = {"name": name}

    # tags from h3 tag links (before summary table)
    h3m = re.search(r"<h3>([\s\S]*?)</h3>\s*<div", html)
    if h3m:
        md["tags"] = re.findall(r'href="tag_([a-z_0-9]+)\.html"', h3m.group(1))

    # summary table: <th>Submitter</th> .. first tbody row
    j = html.find("<th>Submitter</th>")
    if j != -1:
        seg = html[j:j + 3000]
        tr = re.search(r"<tbody>\s*<tr[^>]*>([\s\S]*?)</tr>", seg)
        if tr:
            tds = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", td)).strip()
                   for td in re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr.group(1))]
            keys = ["submitter", "variables", "constraints", "density",
                    "status", "group", "objective", "mps_file"]
            for key, val in zip(keys, tds):
                if val in ("–", ""):
                    md[key] = None
                else:
                    md[key] = val
            for f in ("variables", "constraints"):
                if md.get(f):
                    try:
                        md[f] = int(md[f])
                    except ValueError:
                        pass

    # description: first <p> after the summary table
    if j != -1:
        pm = re.search(r"</tbody>\s*</table>\s*<p>([\s\S]*?)</p>", html[j:])
        if pm:
            desc = re.sub(r"<[^>]+>", " ", pm.group(1))
            md["description"] = re.sub(r"\s+", " ", desc).strip()[:600]

    # size properties (Original / Presolved)
    s = text.find("Size Related Properties")
    c = text.find("Constraint Classification Properties")
    if s != -1 and c != -1:
        md["size"] = grab_kv_rows(text, s, c, SIZE_ROWS)
    if c != -1:
        st = text.find("Structure", c)
        kv = grab_kv_rows(text, c, st if st != -1 else len(text), CLASS_ROWS)
        md["constraint_types"] = {
            k: int(v[0].replace(",", "")) for k, v in kv.items()
            if v[0].replace(",", "").isdigit()
        }

    # best known solutions: rows in the table after "Best Known Solution"
    b = html.find("Best Known Solution")
    sols = []
    if b != -1:
        k = html.find("<tbody>", b)
        end = html.find("</tbody>", k) if k != -1 else -1
        if k != -1 and end != -1:
            for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", html[k:end]):
                tds = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", td)).strip()
                       for td in re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr)]
                if len(tds) >= 9:
                    sols.append({
                        "objective": tds[1],
                        "submitter": tds[6],
                        "date": tds[7],
                        "description": tds[8],
                    })
    md["best_known"] = sols[:6]
    md["n_best_known_listed"] = len(sols)
    md["llm4mip_flag"] = any("LLM4MIP" in s["description"] for s in sols)

    return md


def main():
    names = sorted(n.strip() for n in open(os.path.join(BASE, "data/open_instances.txt")) if n.strip())
    all_md = {}
    missing = []
    for name in names:
        path = os.path.join(PAGES, f"{name}.html")
        if not os.path.exists(path) or os.path.getsize(path) < 5000:
            missing.append(name)
            continue
        try:
            all_md[name] = parse_page(path, name)
        except Exception as e:
            print(f"PARSE FAIL {name}: {e}")
            missing.append(name)
    out = os.path.join(BASE, "data/metadata.json")
    with open(out, "w") as f:
        json.dump(all_md, f, ensure_ascii=False, indent=1)
    print(f"parsed={len(all_md)} missing={len(missing)} -> {out}")
    if missing:
        print("missing:", missing[:20])


if __name__ == "__main__":
    main()
