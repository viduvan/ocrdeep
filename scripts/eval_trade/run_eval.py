"""Send every golden sample to its /trade/* endpoint N times and save the responses.

usage: python scripts/eval_trade/run_eval.py --out DIR [--runs 3] [--workers 3]
       [--golden ~/Documents/OCR/_golden] [--samples ~/Documents/OCR] [--base http://172.16.2.187:8888]
       [--only bill-of-lading,...]
Output: DIR/run<k>/<endpoint>/<golden name>.json (API response + _wall, _source)
"""
import argparse
import glob
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests


def load_golden(golden_dir):
    items = []
    for path in sorted(glob.glob(os.path.join(golden_dir, "*", "*.json"))):
        g = json.load(open(path))
        if g.get("exclude"):
            continue
        items.append((os.path.splitext(os.path.basename(path))[0], g))
    return items


def post(base, samples, out_dir, run, name, g):
    dest = os.path.join(out_dir, f"run{run}", g["endpoint"], name + ".json")
    if os.path.exists(dest):
        return name, "cached"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    src = os.path.join(samples, g["source"])
    t = time.time()
    try:
        with open(src, "rb") as f:
            r = requests.post(f"{base}/trade/{g['endpoint']}", files={"file": (os.path.basename(src), f)}, timeout=900)
        body = r.json()
        body["_status"] = r.status_code
    except Exception as e:  # noqa: BLE001 - keep going, record the failure
        body = {"_status": "client_error", "error": repr(e)}
    body["_wall"] = round(time.time() - t, 1)
    body["_source"] = g["source"]
    json.dump(body, open(dest, "w"), ensure_ascii=False, indent=1)
    return name, body["_status"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--golden", default=os.path.expanduser("~/Documents/OCR/_golden"))
    ap.add_argument("--samples", default=os.path.expanduser("~/Documents/OCR"))
    ap.add_argument("--base", default=os.environ.get("TRADE_API", "http://172.16.2.187:8888"))
    ap.add_argument("--only", default="", help="comma-separated endpoints")
    a = ap.parse_args()
    items = load_golden(a.golden)
    if a.only:
        keep = set(a.only.split(","))
        items = [(n, g) for n, g in items if g["endpoint"] in keep]
    for run in range(1, a.runs + 1):
        with ThreadPoolExecutor(a.workers) as ex:
            for name, status in ex.map(lambda ng: post(a.base, a.samples, a.out, run, *ng), items):
                print(f"run{run} {status} {name}", flush=True)


if __name__ == "__main__":
    main()
