"""Rule-based post-extraction validator for invoice data.
Fixes critical fields, cross-checks amounts and computes per-field confidence.
"""
import logging
import re

logger = logging.getLogger(__name__)


class InvoiceValidator:
    """Validate and fix LLM extraction output for critical fields."""

    def validate(self, invoice: dict, raw_text: str, zoom_text: str = "") -> dict:
        """Validate and fix LLM output in place; adds _flags and _confidence."""
        flags = {}
        combined_text = raw_text + "\n" + (zoom_text or "")

        self._validate_amounts(invoice, flags)
        self._validate_dates(invoice, flags)
        self._validate_tax_codes(invoice, flags)
        self._verify_against_raw_text(invoice, combined_text, flags)
        self._clean_template_placeholders(invoice)

        invoice["_flags"] = flags
        invoice["_confidence"] = self._compute_confidence(invoice, combined_text)

        return invoice

    def _validate_amounts(self, invoice: dict, flags: dict):
        """Cross-check item math, item sum vs total, and preTax + tax vs total."""
        items = invoice.get("itemList", []) or []

        for i, item in enumerate(items):
            qty = item.get("quantity")
            price = item.get("unitPrice")
            amount = item.get("amount")

            if (
                qty is not None
                and price is not None
                and amount is not None
                and qty > 0
                and price > 0
                and amount > 0
            ):
                expected = round(qty * price, 2)
                if abs(expected - amount) > 0.5:
                    # Try fixing 1000x scale errors from thousand-separator misparsing
                    # Price too small, e.g. 42.000 parsed as 42.0
                    corrected_p_large = qty * (price * 1000)
                    if abs(corrected_p_large - amount) < amount * 0.02:
                        item["unitPrice"] = price * 1000
                        logger.info(f"[Validator] Fixed item {i} unitPrice: {price} -> {price * 1000}")
                        continue

                    # Qty too large, e.g. 761.425,000 parsed as 761425000.0
                    corrected_q_small = (qty / 1000) * price
                    if abs(corrected_q_small - amount) < amount * 0.02:
                        item["quantity"] = qty / 1000
                        logger.info(f"[Validator] Fixed item {i} quantity: {qty} -> {qty / 1000}")
                        continue

                    # Price too large, e.g. 64.355,000 parsed as 64355000.0
                    corrected_p_small = qty * (price / 1000)
                    if abs(corrected_p_small - amount) < amount * 0.02:
                        item["unitPrice"] = price / 1000
                        logger.info(f"[Validator] Fixed item {i} unitPrice: {price} -> {price / 1000}")
                        continue

                    # Qty too small
                    corrected_q_large = (qty * 1000) * price
                    if abs(corrected_q_large - amount) < amount * 0.02:
                        item["quantity"] = qty * 1000
                        logger.info(f"[Validator] Fixed item {i} quantity: {qty} -> {qty * 1000}")
                        continue

                    flags[f"item_{i}_math"] = (
                        f"MISMATCH: {qty}×{price}={expected} ≠ {amount}"
                    )

        total = invoice.get("totalAmount")
        item_sum = sum(
            item.get("amount", 0) or 0 for item in items
        )

        if total and item_sum > 0:
            # GTGT invoices: items may be pre-tax while total includes tax
            pre_tax = invoice.get("preTaxPrice")
            if pre_tax and pre_tax > 0:
                diff_pretax = abs(pre_tax - item_sum) / max(pre_tax, item_sum)
                diff_total = abs(total - item_sum) / max(total, item_sum)
                if diff_pretax > 0.02 and diff_total > 0.02:
                    flags["total_vs_items"] = (
                        f"total={total}, preTax={pre_tax}, sum(items)={item_sum}"
                    )
            else:
                diff_pct = abs(total - item_sum) / max(total, item_sum)
                if diff_pct > 0.02:
                    flags["total_vs_items"] = (
                        f"total={total}, sum(items)={item_sum}, diff={diff_pct:.1%}"
                    )

        pre_tax = invoice.get("preTaxPrice")
        tax_amount = invoice.get("taxAmount")
        if pre_tax is not None and total:
            tax_amount = invoice.get("taxAmount") or 0
            expected_total = round(pre_tax + tax_amount, 2)
            if abs(expected_total - total) > 1.0:
                flags["pretax_plus_tax"] = (
                    f"preTax({pre_tax})+tax({tax_amount})="
                    f"{expected_total} ≠ total({total})"
                )

    def _validate_dates(self, invoice: dict, flags: dict):
        """Reject obviously invalid dates."""
        date_val = invoice.get("invoiceDate")
        if date_val and isinstance(date_val, str):
            m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(date_val))
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                if not (1900 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31):
                    flags["invalid_date"] = f"Out of range: {date_val}"
                    invoice["invoiceDate"] = None

    def _validate_tax_codes(self, invoice: dict, flags: dict):
        """Flag suspiciously short tax codes."""
        for field in ["sellerTaxCode", "buyerTaxCode"]:
            val = invoice.get(field)
            if val:
                clean = str(val).replace(" ", "").replace("-", "")
                if len(clean) < 5:
                    flags[f"{field}_short"] = f"Suspiciously short: {val}"

    def _verify_against_raw_text(
        self, invoice: dict, raw_text: str, flags: dict
    ):
        """Flag critical values not found in the source text (possible hallucinations)."""
        critical_fields = [
            "invoiceID",
            "sellerName",
            "buyerName",
            "sellerTaxCode",
            "buyerTaxCode",
        ]

        for field in critical_fields:
            val = invoice.get(field)
            if val and str(val) not in raw_text:
                if str(val).lower() not in raw_text.lower():
                    # Tax codes may be spaced out in the source, e.g. "01 07 50 04 14"
                    if field.endswith("TaxCode"):
                        clean_val = str(val).replace(" ", "").replace("-", "")
                        raw_no_spaces = raw_text.replace(" ", "")
                        if clean_val in raw_no_spaces:
                            continue
                    flags[f"{field}_not_in_source"] = (
                        f"Value '{val}' not found in raw text"
                    )

    def _clean_template_placeholders(self, invoice: dict):
        """Null out template placeholders such as [Sender.Company] or [Invoice.No]."""
        placeholder_pattern = re.compile(r'^\[[\w.]+\]$')

        for key, val in invoice.items():
            if (
                isinstance(val, str)
                and placeholder_pattern.match(val)
            ):
                invoice[key] = None

        for item in invoice.get("itemList", []) or []:
            for key, val in item.items():
                if (
                    isinstance(val, str)
                    and placeholder_pattern.match(val)
                ):
                    item[key] = None

    def _compute_confidence(self, invoice: dict, raw_text: str) -> dict:
        """Score each field HIGH (verbatim in text), MEDIUM (partial word match) or LOW (not found)."""
        confidence = {}
        skip_fields = {"itemList", "_flags", "_confidence"}


        for field, value in invoice.items():
            if value is None or field in skip_fields:
                continue

            val_str = str(value)

            if val_str in raw_text:
                confidence[field] = "HIGH"
                continue

            # Numbers may appear with VN thousand separators, e.g. 4.463.014
            try:
                num_val = float(val_str)
                int_val = int(num_val) if num_val == int(num_val) else None
                if int_val is not None:
                    vn_formatted = f"{int_val:,}".replace(",", ".")
                    if vn_formatted in raw_text or str(int_val) in raw_text:
                        confidence[field] = "HIGH"
                        continue
                # Float string without trailing .0
                if val_str.endswith(".0"):
                    if val_str[:-2] in raw_text:
                        confidence[field] = "HIGH"
                        continue
            except (ValueError, TypeError):
                pass

            if len(val_str) > 3:
                words = [w for w in val_str.split() if len(w) > 2]
                if words:
                    found = sum(
                        1 for w in words if w in raw_text
                    )
                    ratio = found / len(words)
                    if ratio >= 0.5:
                        confidence[field] = "MEDIUM"
                    else:
                        confidence[field] = "LOW"
                else:
                    confidence[field] = "MEDIUM"
            else:
                confidence[field] = (
                    "HIGH" if val_str in raw_text else "LOW"
                )

        return confidence

    def get_summary(self, invoice: dict) -> dict:
        """Summarize flag and confidence counts."""
        flags = invoice.get("_flags", {})
        confidence = invoice.get("_confidence", {})

        return {
            "total_flags": len(flags),
            "flags": list(flags.keys()),
            "confidence_high": sum(
                1 for v in confidence.values() if v == "HIGH"
            ),
            "confidence_medium": sum(
                1 for v in confidence.values() if v == "MEDIUM"
            ),
            "confidence_low": sum(
                1 for v in confidence.values() if v == "LOW"
            ),
            "low_confidence_fields": [
                k for k, v in confidence.items() if v == "LOW"
            ],
        }
