# Methodology

This document specifies **exactly** how the reconciliation works. Every rule here is
implemented in `app/services/` and covered by an automated test. Where a configurable option
exists, the default is stated.

Contents

1. [Processing pipeline](#1-processing-pipeline)
2. [CSV ingestion](#2-csv-ingestion)
3. [Validation](#3-validation)
4. [Normalisation](#4-normalisation)
5. [Duplicate detection](#5-duplicate-detection)
6. [Matching](#6-matching)
7. [Aggregation](#7-aggregation)
8. [Status determination and tolerance](#8-status-determination-and-tolerance)
9. [Exception classification](#9-exception-classification)
10. [KPI calculation](#10-kpi-calculation)
11. [Report generation](#11-report-generation)
12. [Worked example](#12-worked-example)

---

## 1. Processing pipeline

```
invoice CSV ─┐
             ├─► load ─► parse rows ─┐
payment CSV ─┘                       ├─► duplicate screening ─► matching ─► aggregation
                                     │                                        │
                             invoice records                          invoice & payment results
                             payment records                                  │
                                                                     status + exceptions
                                                                              │
                                                                       KPIs / exports
```

`reconcile()` in `app/services/reconciliation_engine.py` is the single entry point:

```python
invoices = build_invoice_records(invoice_frame, invoice_mapping, config)
payments = build_payment_records(payment_frame, payment_mapping, config)
duplicates = detect_duplicates(payments)
outcome   = match_payments(invoices, payments, duplicates, config)
invoice_results = _build_invoice_results(invoices, outcome, duplicates, config)
payment_results = _build_payment_results(outcome, duplicates, config)
summary = build_summary(invoices=invoice_results, payments=payment_results, ...)
```

Nothing is mutated between steps; each step returns new typed objects. The whole run is
therefore reproducible from the two input files plus the configuration.

## 2. CSV ingestion

Implemented in `csv_loader.py`.

| Check | Behaviour on failure |
|---|---|
| File chosen | "Please choose a CSV file before uploading." |
| Extension is `.csv` | Rejected with the offending extension named |
| Not empty / not only whitespace | Rejected |
| ≤ 5 MB | Rejected with the actual size |
| ≥ 2 columns in the header | Rejected (needs at least an identifier and an amount) |
| Unique header names | Rejected — pandas would silently rename `Amount` → `Amount.1` |
| Header **and** ≥ 1 data row | Rejected |
| ≤ 20,000 rows | Rejected with the row count |

Then:

- **Encoding**: first of `utf-8-sig`, `utf-8`, `cp1252`, `latin-1` that decodes; the choice is
  reported on the preview page.
- **Delimiter**: `csv.Sniffer` over the first 8 KB, restricted to `,` `;` `\t` `|`; falls back
  to the delimiter that appears most often in the header line.
- **Types**: read with `dtype=str, keep_default_na=False`, so a blank cell is `""` (not `NaN`)
  and **no numeric coercion** can strip leading zeros or round money.
- **Blank lines**: completely blank rows are removed and counted in a warning; the number of
  rows read is reported.

## 3. Validation

Two distinct checks (`validation.py`).

### 3.1 File-level quality report (preview page, non-destructive)

- exact duplicate rows (`DataFrame.duplicated`);
- blank-cell count per column, and columns that are ≥ 50 % blank;
- columns with repeated values (informational — expected for vendor/date, suspicious for IDs);
- single-row files (results would be trivial).

### 3.2 Row-level parsing (creates typed records)

Invoice rules:

| Condition | `valid` | Issue code |
|---|---|---|
| Invoice ID blank | False | `MISSING_INVOICE_ID` |
| Amount blank | False | `MISSING_INVOICE_AMOUNT` |
| Amount not numeric | False | `INVALID_INVOICE_AMOUNT` |
| Amount negative | False | `NEGATIVE_INVOICE_AMOUNT` |
| Amount zero | False | `ZERO_INVOICE_AMOUNT` |
| Date unparseable | True | `INVALID_INVOICE_DATE` (warning only) |

Payment rules:

| Condition | `valid` | Issue code |
|---|---|---|
| Invoice reference blank | False | `MISSING_REFERENCE` |
| Amount blank / invalid / negative / zero | False | `MISSING_PAYMENT_AMOUNT`, `INVALID_PAYMENT_AMOUNT`, `NEGATIVE_PAYMENT_AMOUNT`, `ZERO_PAYMENT_AMOUNT` |
| Date unparseable | True | `INVALID_PAYMENT_DATE` (warning only) |
| Transaction ID blank | True | *(not an issue — but confirmed duplicate detection is impossible)* |

**Invariant:** every input row produces exactly one record. Invalid rows are *flagged and
excluded from allocation*, never deleted, so they always appear in the exports.

## 4. Normalisation

`normalization.py` — normalisation produces a comparison key while the original value is
preserved for display and export.

| Function | Rule | Example |
|---|---|---|
| `clean_text` | strip, collapse whitespace (incl. NBSP/tab/newline) | `"  Sharma  Traders "` → `"Sharma Traders"` |
| `normalize_key` | `clean_text` + upper-case — used for invoice IDs, references, transaction IDs | `" inv-0007 "` → `"INV-0007"` |
| `normalize_vendor` | upper-case, punctuation → space, collapse spaces | `"Sharma Traders Pvt. Ltd."` → `"SHARMA TRADERS PVT LTD"` |
| `parse_amount` | strip currency tokens/spaces/thousands separators; `(x)` → `−x`; `Decimal`; quantise 2 dp `ROUND_HALF_UP` | `"₹4,500.00"` → `4500.00` |
| `parse_date` | explicit format list; ISO first; DD/MM vs MM/DD controlled by `dayfirst` | `"03/04/2024"` → 2024‑03‑04 (default) |

Identifiers are **never** converted to numbers, so `INV-0007` and `0007` cannot collide by
accident, and no leading zero is lost.

## 5. Duplicate detection

`duplicate_detection.py`. Detection runs on **all** parsed payment rows, before allocation.

Let `T(r)` be the normalised transaction ID of row `r` and let

```
sig(r) = (reference_key(r), vendor_key(r), amount(r), payment_date(r))
```

**Confirmed duplicate** — group rows by non-empty `T(r)`. Any group with ≥ 2 rows yields a
confirmed group: the row with the smallest original row number is retained, every later row is
excluded from all totals. Rows with a blank transaction ID can never be confirmed.

**Suspected duplicate** — among rows not already confirmed, group by `sig(r)`. A group with
≥ 2 rows (different transaction IDs, or blank ones) yields a suspected group, with the first
row retained.

Policy applied at allocation time (`potential_duplicate_policy`):

| Value | Confirmed rows | Suspected rows |
|---|---|---|
| `hold` (default) | excluded | **excluded**, flagged, affected invoice → REVIEW REQUIRED |
| `include` | excluded | **counted**, flagged, invoice keeps its computed status |

Held value is reported as `Σ amount` of the excluded rows, grouped by duplicate group.

Why split the two? A repeated transaction ID is a data-integrity fact (an ID is unique by
construction), whereas identical reference/vendor/amount/date with *different* IDs is only
consistent with a double payment — it may equally be two genuine equal instalments on the same
day. The system therefore asserts the first and asks a human about the second.

## 6. Matching

`matching_engine.py`. For each payment row, in this order:

```
1  if not payment.valid                       -> status INVALID RECORD,   reason INVALID_PAYMENT_FIELDS
2  if row is a confirmed duplicate            -> excluded,               reason DUPLICATE_TRANSACTION_ID
3  if row is a suspected duplicate and policy = hold
                                              -> excluded,               reason SUSPECTED_DUPLICATE_HELD
4  candidates = invoice_index[reference_key]
   if candidates is empty                     -> UNMATCHED,              REFERENCE_NOT_FOUND
   if |candidates| > 1                        -> UNMATCHED,              AMBIGUOUS_INVOICE_REFERENCE
5  if vendor_check and both vendors non-empty and different
      and hold_vendor_mismatch                -> UNMATCHED (held),       VENDOR_MISMATCH
6  if payment_date < invoice_date and flag on  -> allocate + advisory     PAYMENT_BEFORE_INVOICE
7  otherwise                                  -> MATCHED, allocated
```

The invoice index is `normalize_key(invoice_id) → [invoice rows]`. A key with more than one
row marks those invoices `DUPLICATE_INVOICE_ID`, and every payment referencing the key becomes
ambiguous — the engine never chooses between the duplicates.

**No payment is allocated twice:** every payment row is processed once and appears in at most
one of `by_invoice` (allocated) or `held_by_invoice` (linked for reporting but not counted).

## 7. Aggregation

For invoice `i`:

```
paid(i)       = Σ amount(p)  for p allocated to i
held(i)       = Σ amount(p)  for p held against i   (duplicates, vendor mismatches, invalid rows)
txn_count(i)  = |{p allocated to i}|
diff          = invoice_amount(i) − paid(i)
outstanding(i)= max(diff, 0)
overpaid(i)   = max(−diff, 0)
```

All sums use `Decimal` and are quantised once at the end (`money_sum`).

## 8. Status determination and tolerance

```
decide_status(amount, paid, tol):
    if amount is None:            return REVIEW REQUIRED      # invalid invoice amount
    if paid == 0:                 return UNPAID
    d = paid − amount
    if |d| <= tol:                return PAID
    if d < 0:                     return PARTIALLY PAID
    return OVERPAID
```

`REVIEW REQUIRED` overrides the result whenever the invoice carries any exception code:

- invalid invoice record (missing/invalid/negative/zero amount or missing ID);
- duplicate invoice ID;
- any payment held against it (confirmed duplicate, suspected duplicate under `hold`,
  vendor mismatch, invalid payment row);
- an unparseable invoice date is **not** sufficient on its own (advisory only).

Tolerance: user-entered, `0.00 ≤ tol ≤ 1000.00`, default `0.00`. Boundaries are inclusive
(`|d| = tol` → PAID). Because everything is `Decimal`, `0.10 + 0.20 − 0.30 == 0` exactly; with
binary floats it would be ≈ 5.5e‑17.

## 9. Exception classification

| Code | Attached to | Meaning |
|---|---|---|
| `REFERENCE_NOT_FOUND` | payment | Reference not present in the invoice file |
| `MISSING_INVOICE_REFERENCE` | payment | No reference on the payment row |
| `AMBIGUOUS_INVOICE_REFERENCE` | payment | Reference maps to > 1 invoice row |
| `VENDOR_MISMATCH` | payment + invoice | Payment vendor differs from invoice vendor |
| `INVALID_PAYMENT_FIELDS` | payment | Row failed validation |
| `DUPLICATE_TRANSACTION_ID` | payment + invoice | Reused transaction ID (excluded) |
| `SUSPECTED_DUPLICATE_HELD` | payment + invoice | Suspected duplicate, held |
| `SUSPECTED_DUPLICATE_COUNTED` | invoice | Suspected duplicate counted (`include` policy) |
| `PAYMENT_BEFORE_INVOICE` | payment | Payment dated before the invoice |
| `UNDERPAID` | invoice | PARTIALLY PAID explanation |
| `OVERPAID` | invoice | OVERPAID explanation |
| `INVALID_INVOICE_RECORD` | invoice | Invalid invoice fields |
| `DUPLICATE_INVOICE_ID` | invoice | Two invoice rows share an ID |
| `INVALID_INVOICE_DATE` / `INVALID_PAYMENT_DATE` | invoice / payment | Unparseable date |

Each exception also carries a plain-language note (for example *"Transaction ID 'TXN-5006'
appears on 2 rows. Only the first row (CSV row 6) is counted…"*) so a reviewer does not have to
decode codes.

## 10. KPI calculation

`summary_metrics.py`, computed from the result objects only:

```
total_invoice_records        = |invoices|
total_payment_records        = |payment rows read|          # before duplicate screening
total_invoice_value          = Σ invoice_amount             # valid amounts only
total_raw_payment_value      = Σ amount(p)  all payments
eligible_payment_value       = Σ amount(p)  where allocated
held_payment_value           = Σ amount(p)  where not allocated
total_outstanding_value      = Σ outstanding(i)
total_overpaid_value         = Σ overpaid(i)
paid_invoices                = |{i : status(i) = PAID}|      (and the same for the others)
review_invoices              = |{i : status(i) = REVIEW REQUIRED}|
confirmed_duplicate_rows     = rows excluded as reused transaction IDs
suspected_duplicate_rows     = rows excluded/flagged as suspected duplicates
unmatched_payment_records    = |{p : match_status = UNMATCHED}|    (duplicates excluded)
unmatched_payment_value      = Σ amount(p) over those rows
payment_rows_with_exceptions = |{p : exception_codes ≠ ∅}|
reconciliation_rate_pct      = 100 · paid_invoices / |invoices|
```

**Invariant checked by a test:** `eligible_payment_value + held_payment_value =
total_raw_payment_value` exactly. "Unmatched" is deliberately narrower than "held": a duplicate
is held but not unmatched, so the two figures never overlap.

## 11. Report generation

`report_generator.py` renders each export from the stored result document, so screen and file
can never disagree.

- CSVs are written with `csv.writer`, `\r\n` line endings and a UTF‑8 BOM (Excel-friendly);
- money columns are pre-formatted strings with exactly two decimals;
- `unmatched_payments.csv` excludes duplicates (they are in `duplicate_payments.csv`);
- `reconciliation_summary.csv` repeats the definition of every KPI and the run configuration;
- the PDF (ReportLab) contains the summary, status distribution, exception counts, duplicate
  summary, a method section and a limitations note; if ReportLab is not installed the route
  explains that the PDF is optional instead of failing.

## 12. Worked example

From `sample_data/` (synthetic). Default configuration, tolerance `0.00`.

**Case A — instalments vs duplicate (INV-1001 / INV-1006).**

```
INV-1001  amount 10,000.00
  TXN-5001  6,000.00  2024-02-02   matched  -> allocated
  TXN-5002  4,000.00  2024-02-09   matched  -> allocated     (different date ⇒ not a duplicate)
  paid = 10,000.00  ⇒ |paid − amount| = 0 ≤ 0  ⇒ PAID

INV-1006  amount 12,500.00
  TXN-5006  12,500.00  row 6  retained
  TXN-5006  12,500.00  row 7  confirmed duplicate ⇒ excluded
  paid = 12,500.00, held = 12,500.00
  amount matches, but an open exception exists ⇒ REVIEW REQUIRED
```

**Case B — suspected duplicate (INV-1014).**

```
INV-1014  30,000.00
  TXN-5013  30,000.00  2024-02-13  retained and counted
  TXN-5014  30,000.00  2024-02-13  sig() identical, different ID ⇒ suspected duplicate
policy = hold      ⇒ paid 30,000.00, held 30,000.00 ⇒ REVIEW REQUIRED
policy = include   ⇒ paid 60,000.00                 ⇒ OVERPAID (30,000.00)
```

**Case C — vendor mismatch (INV-1008).**

```
invoice vendor "Chambal Papers"   payment vendor "Chambal Paper Mills"
reference matches, but the vendor differs and hold_vendor_mismatch = on
  ⇒ payment not allocated (held 15,000.00), invoice REVIEW REQUIRED, outstanding 15,000.00
```

**Case D — normalisation (INV-0042).** Payment reference `" inv-0042 "` normalises to
`INV-0042`, which equals the invoice key ⇒ PAID, and the leading zero is preserved in every
report.

**Run totals** (verified by `python scripts/reconcile_sample.py`):

```
invoices 16 · payments 16 · invoice value 199,300.00
raw payments 199,434.50 = eligible 125,134.50 + held 74,300.00
outstanding 74,565.50 · overpaid 400.00
PAID 4 · PARTIALLY PAID 2 · UNPAID 3 · OVERPAID 1 · REVIEW REQUIRED 6
confirmed duplicates 1 · suspected duplicates 1 · unmatched 3 (31,800.00)
```
