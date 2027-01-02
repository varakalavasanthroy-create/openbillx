from grove.extraction import ReceiptEvidence, fields, parse_tsv


def test_field_evidence_binds_raster_coordinates_confidence_and_checked_amounts():
    raw = b"""level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
5\t1\t1\t1\t1\t1\t4\t7\t9\t11\t91.2\tTotal
5\t1\t1\t1\t1\t2\t19\t6\t8\t14\t82.5\t22.60
"""
    text, regions = parse_tsv(raw)
    amount = fields(text, regions)["evidence"]["total_minor"]
    assert amount == {
        "value": 2260,
        "box": {"left": 4, "top": 6, "width": 23, "height": 14},
        "confidence": 82.5,
        "reason": None,
    }
    labeled = """Merchant: Example
Invoice no: INV-01
Date: २०२६-०२-२८
Tea 2 x 10.00 = 20.00
Subtotal 20.00
CGST 1.80
SGST 1.80
Tax 3.60
Discount 1.00
Total INR 22.60
Payment: CASH
Serial: T-1
Warranty: 1 year"""
    evidence = ReceiptEvidence.model_validate(fields(labeled)["evidence"])
    assert evidence.requires_review and evidence.merchant.value == "Example"
    assert evidence.invoice_number.value == "INV-01"
    assert evidence.purchased_on.value == "2026-02-28"
    assert evidence.items[0].total_minor == 2000
    assert evidence.gstin.reason == "not_found_or_invalid"
    assert evidence.currency.value == "INR" and evidence.total_minor.value == 2260
    assert evidence.tax_minor.value == 360 and evidence.payment_text.value == "CASH"
    assert evidence.serial.value == "T-1" and evidence.warranty.value == "1 year"
    assert evidence.warnings == ["gstin_missing_or_invalid"]


def test_ambiguous_candidates_and_bad_arithmetic_require_review():
    noisy = """Total 2.00
Total 3.00
Date 2026-02-29
Tea 2 x 1.00 = 3.00
CGST 1.00
Tax 2.00"""
    result = fields(noisy)
    assert result["suggested_total_minor"] is None and result["suggested_items"] == []
    assert result["evidence"]["total_minor"]["reason"] == "conflicting_values"
    assert {
        "line_arithmetic_mismatch",
        "tax_components_inconsistent",
        "tax_sum_mismatch",
        "invalid_calendar_date",
        "total_minor_ambiguous",
    } <= set(result["warnings"])
    different = fields("Tea 2 x 1.00 = 2.00\nSubtotal 1.50\nTax 0.50\nTotal 3.00")
    assert {"line_sum_mismatch", "subtotal_tax_total_mismatch"} <= set(different["warnings"])
