# Trade documents evaluation

Scores the `/trade/*` endpoints against a hand-checked golden set, so prompt changes are kept only when they
help on the whole set (the LLM is not deterministic, so compare several runs).

Golden set (outside the repo, holds real company data): `~/Documents/OCR/_golden/<endpoint>/<name>.json`

```json
{
  "source": "BILL OF LADING/HBL.pdf",          // relative to ~/Documents/OCR
  "endpoint": "bill-of-lading",
  "exclude": false, "exclude_reason": "",
  "data": { "...": "every schema field, null when not printed; dates dd/MM/yyyy" },
  "uncertain": ["paths skipped in scoring (ambiguous / pending BA decision)"],
  "ocr_limited": ["paths printed on the document but absent from the OCR text"],
  "notes": ""
}
```

Run (API on the VM, VPN on):

```bash
python scripts/eval_trade/run_eval.py --out /tmp/eval_$(date +%m%d_%H%M) --runs 3
python scripts/eval_trade/score.py /tmp/eval_XXXX            # summary per endpoint
python scripts/eval_trade/score.py /tmp/eval_XXXX --fields   # accuracy per field
python scripts/eval_trade/score.py /tmp/eval_XXXX --errors   # every wrong value
```

Columns: `acc` all checks (null == null counts as correct); `filled` only golden non-null values; `fp` golden nulls that got a value; `attain` without `ocr_limited` paths (what a prompt can reach); `+close` also counts
text with ≥ 90 % similarity; `stable` share of checks with the same verdict in every run.
Text is compared on upper-case letters and digits only; numbers with a 1e-6 relative tolerance.

Rule for prompt changes: fix only LLM errors seen in ≥ 2 samples, rerun, keep the change only if `attain`
does not drop for any endpoint.
