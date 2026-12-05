#!/usr/bin/env python3
"""Download instance_details pages for all open instances from miplib.zib.de."""
import os
import sys
import time
import urllib.request

BASE = "/HOME/xiongzhaoyang/miplib_open_solver_choice"
PAGES = os.path.join(BASE, "pages")

def fetch(name: str) -> bool:
    out = os.path.join(PAGES, f"{name}.html")
    if os.path.exists(out) and os.path.getsize(out) > 5000:
        return True
    url = f"https://miplib.zib.de/instance_details_{name}.html"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", errors="replace")
            if "instance_details" in html or "<h1" in html:
                with open(out, "w") as f:
                    f.write(html)
                return True
            time.sleep(2 * (attempt + 1))
        except Exception as e:
            print(f"  retry {name} ({attempt+1}): {e}", flush=True)
            time.sleep(2 * (attempt + 1))
    return False

def main():
    names = [n.strip() for n in open(os.path.join(BASE, "data/open_instances.txt")) if n.strip()]
    ok = fail = 0
    for i, name in enumerate(names, 1):
        if fetch(name):
            ok += 1
        else:
            fail += 1
            print(f"FAILED: {name}", flush=True)
        if i % 25 == 0:
            print(f"[{i}/{len(names)}] ok={ok} fail={fail}", flush=True)
        time.sleep(0.4)
    print(f"DONE ok={ok} fail={fail} total={len(names)}", flush=True)

if __name__ == "__main__":
    main()
