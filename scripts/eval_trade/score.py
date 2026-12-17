"""Score saved API responses against the golden set, per field and per doc type.

usage: python scripts/eval_trade/score.py DIR [--golden ~/Documents/OCR/_golden] [--fields] [--errors]

Golden file (one per sample): {"source", "endpoint", "exclude", "data", "uncertain": [paths], "ocr_limited": [paths]}
  data mirrors the API "data" (a list when the endpoint returns one object per page); dates "dd/MM/yyyy".
Each golden leaf (including nulls) is one check. A missing item row counts as wrong for each of its fields.
"uncertain" paths are skipped. "ocr_limited" paths (printed, but absent from the OCR text) are scored but
also reported apart, so "attainable" = accuracy without them.
Stability = share of checks that got the same verdict in every run.
filled = accuracy on golden non-null values; fp = share of golden nulls that got a value (invented/misplaced).
"""
import argparse
import difflib
import glob
import json
import os
import re
from collections import defaultdict


def flat(d, p=""):
    out = {}
    if isinstance(d, list):
        for i, x in enumerate(d):
            out.update(flat(x, f"{p}[{i}]"))
    elif isinstance(d, dict):
        for k, v in d.items():
            out.update(flat(v, f"{p}.{k}" if p else k))
    else:
        out[p] = d
    return out


def norm_text(s):
    return re.sub(r"[^0-9A-Z]", "", str(s).upper())


def same(exp, got):
    if exp is None or got is None:
        return exp is None and got is None
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        try:
            return abs(float(got) - float(exp)) <= max(0.005, abs(float(exp)) * 1e-6)
        except (TypeError, ValueError):
            return False
    return norm_text(exp) == norm_text(got)


def close(exp, got):
    if exp is None or got is None or isinstance(exp, (int, float)):
        return False
    return difflib.SequenceMatcher(None, norm_text(exp), norm_text(got)).ratio() >= 0.9


def skipped(path, prefixes):
    return any(path == p or path.startswith(p + ".") or path.startswith(p + "[") for p in prefixes)


def field_key(path):
    """'[1].itemList[3].amount' -> 'itemList[].amount' (aggregate across pages and rows)."""
    return re.sub(r"\[\d+\]", "[]", re.sub(r"^\[\d+\]\.", "", path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--golden", default=os.path.expanduser("~/Documents/OCR/_golden"))
    ap.add_argument("--fields", action="store_true", help="per-field accuracy table")
    ap.add_argument("--errors", action="store_true", help="list every wrong value")
    a = ap.parse_args()

    runs = sorted(glob.glob(os.path.join(a.dir, "run*")))
    by_type = defaultdict(lambda: defaultdict(int))
    by_field = defaultdict(lambda: [0, 0])
    errors = []
    for gpath in sorted(glob.glob(os.path.join(a.golden, "*", "*.json"))):
        g = json.load(open(gpath))
        if g.get("exclude"):
            continue
        name = os.path.splitext(os.path.basename(gpath))[0]
        ep = g["endpoint"]
        exp = flat(g["data"])
        skip, limited = g.get("uncertain", []), g.get("ocr_limited", [])
        verdicts = defaultdict(list)
        for run in runs:
            rp = os.path.join(run, ep, name + ".json")
            if not os.path.exists(rp):
                continue
            got = flat(json.load(open(rp)).get("data"))
            for path, ev in exp.items():
                if skipped(path, skip):
                    continue
                gv = got.get(path)
                ok = same(ev, gv)
                verdicts[path].append(ok)
                t = by_type[ep]
                t["checks"] += 1
                t["ok"] += ok
                t["close"] += (not ok) and close(ev, gv)
                if not skipped(path, limited):
                    t["att_checks"] += 1
                    t["att_ok"] += ok
                if ev is None:
                    t["null_checks"] += 1
                    t["fp"] += gv is not None
                else:
                    t["val_checks"] += 1
                    t["val_ok"] += ok
                fk = by_field[(ep, field_key(path))]
                fk[0] += 1
                fk[1] += ok
                if not ok:
                    errors.append((ep, name, os.path.basename(run), path, ev, gv, skipped(path, limited)))
        for path, vs in verdicts.items():
            by_type[ep]["paths"] += 1
            by_type[ep]["stable"] += len(set(vs)) == 1
        by_type[ep]["docs"] += 1

    print(f"runs={len(runs)}  dir={a.dir}")
    print(f"{'endpoint':26} {'docs':>4} {'checks':>7} {'acc':>7} {'attain':>7} {'+close':>7} {'stable':>7}"
          f" {'filled':>7} {'fp':>6}")
    tot = defaultdict(int)
    for ep, t in sorted(by_type.items()):
        for k, v in t.items():
            tot[k] += v
        _row(ep, t)
    _row("TOTAL", tot)
    if a.fields:
        print("\nper field (accuracy over all runs):")
        for (ep, fk), (n, ok) in sorted(by_field.items(), key=lambda x: (x[0][0], x[1][1] / x[1][0])):
            print(f"  {ep:26} {fk:40} {ok}/{n} {ok / n:6.1%}")
    if a.errors:
        print("\nerrors (ep, doc, run, path: expected -> got) [OCR = printed but not in OCR text]:")
        for ep, name, run, path, ev, gv, lim in errors:
            print(f"  {ep} | {name} | {run} | {path}: {str(ev)[:60]!r} -> {str(gv)[:60]!r}{'  [OCR]' if lim else ''}")


def _row(label, t):
    pct = lambda a, b: f"{a / b:6.1%}" if b else "   n/a"  # noqa: E731
    print(f"{label:26} {t['docs']:>4} {t['checks']:>7} {pct(t['ok'], t['checks']):>7} "
          f"{pct(t['att_ok'], t['att_checks']):>7} {pct(t['ok'] + t['close'], t['checks']):>7} "
          f"{pct(t['stable'], t['paths']):>7} {pct(t['val_ok'], t['val_checks']):>7} {pct(t['fp'], t['null_checks']):>6}")


if __name__ == "__main__":
    main()
