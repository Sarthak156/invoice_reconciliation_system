# Testing

Automated and manual verification of the Invoice Reconciliation and Payment Audit System.

**Status of the verification run documented here**

| Item | Value |
|---|---|
| Command | `python -m pytest -q` |
| Result | **132 passed** in ~3 s (observed 2.80 s – 3.20 s across repeated runs) |
| Environment | Python 3.13.18, pandas 2.2.3, Flask 3.1.3, pytest 9.0.3, Linux (also verified on Windows 11 in development) |
| Warnings | none failing (deprecation warnings are filtered in `pytest.ini`) |
| Failures at final run | 0 |

All datasets used by the tests are **synthetic** and constructed inside the test file with
`tests/conftest.py::make_csv`, so each expected value is arithmetically verifiable by hand.

---

## 1. Testing strategy

| Level | What it proves | Where |
|---|---|---|
| **Unit tests** | Money parsing, normalisation, loader limits, duplicate detection, matching rules, status decisions, tolerance boundaries, KPI arithmetic | `test_validation.py`, `test_matching.py`, `test_duplicates.py`, `test_reconciliation.py` |
| **Component tests** | Each service module in isolation, without Flask or a browser | as above |
| **Integration tests** | Full request cycle with Flask's test client: upload → map → reconcile → dashboard → download | `test_routes.py`, `test_uploads.py` |
| **Export tests** | CSV structure and content, PDF signature | `test_exports.py` |
| **Manual/exploratory** | Real browser session with CSRF enabled over HTTP, responsive layout, chart rendering, PDF readability | §6 of this document |

Test data is always minimal and purposeful: a paid invoice is one invoice plus one payment of
the same amount, so `PAID` cannot come from anywhere but the rule under test.

---

## 2. Unit test inventory (93 tests)

### 2.1 Money, dates, identifiers and CSV loading — `test_validation.py` (37 tests)

| Test ID | Input | Expected | Actual (run) |
|---|---|---|---|
| V-01…V-09 | `"1000"`, `"1000.5"`, `"1,234.56"`, `" 2 500.75 "`, `"₹4,500.00"`, `"$99.99"`, `"(250.00)"`, `"-75.25"`, `"INR 1200"` | Parsed to `Decimal` with 2 dp; `(x)` → negative | Pass |
| V-10…V-15 | `""`, `"   "`, `"N/A"`, `"abc"`, `"12.3.4"`, `"-"` | `None` + `MISSING_AMOUNT` / `INVALID_AMOUNT` | Pass |
| V-16 | `0.10 + 0.20` | `Decimal("0.30")` exactly; `2.005 → 2.01` | Pass |
| V-17…V-19 | `"2024-03-01"`, `"03/04/2024"` (both day-first settings), `"31/02/2024"` | ISO wins; DD/MM vs MM/DD switch; invalid date code | Pass |
| V-20 | `"  INV-0007  "`, vendor `"Sharma Traders Pvt. Ltd."` | Key `INV-0007` (leading zeros kept); vendor `SHARMA TRADERS PVT LTD` | Pass |
| V-21 | `Invoice ID;Amount` with `;` delimiter | Delimiter `;`, identifier stays text | Pass |
| V-22…V-24 | `b""`, `b"\n\n"`, `b"   "` | `CSVLoadError` | Pass |
| V-25 | single-column file | `CSVLoadError` | Pass |
| V-26 | `Amount,Amount` header | `CSVLoadError` | Pass |
| V-27 | header only, no data row | `CSVLoadError` | Pass |
| V-28 | 50 rows with `max_rows=10` | `CSVLoadError` | Pass |
| V-29 | file with blank lines | 1 row read + "blank row(s) were ignored" warning | Pass |
| V-30 | duplicated row + blank vendor | `duplicate_rows == 1`, `blank_counts["VendorName"] == 1` | Pass |
| V-31 | headers `Invoice Number`, `Total`, `Supplier`, `Bill Date` | Mapped to `invoice_id`, `invoice_amount`, `vendor` | Pass |
| V-32 | mapping missing `invoice_amount` | Error "…is required and must be mapped…" | Pass |
| V-33 | same column mapped twice | Error "…more than one field" | Pass |
| V-34 | mapping references absent column | Error naming the column | Pass |
| V-35 | 4 invoice rows: valid, `N/A` amount, bad date, blank ID | 4 records kept; only #1 valid; bad date is a warning; blank ID invalid | Pass |
| V-36 | payment rows: `-500` amount, blank reference | Both invalid with the right codes | Pass |
| V-37 | 2 rows, one invalid | `local_quality`: 2 records, 1 invalid, code counted once | Pass |

### 2.2 Matching — `test_matching.py` (13 tests)

| Test ID | Scenario | Expected | Actual |
|---|---|---|---|
| M-01 | Invoice `INV-1001`, payment ref `INV-1001` | Allocated | Pass |
| M-02 | Payment ref `" inv-0007 "` vs invoice `INV-0007` | Allocated (case/space insensitive) | Pass |
| M-03 | Payment ref `INV-999` | Not allocated, `REFERENCE_NOT_FOUND` | Pass |
| M-04 | Vendor "Chambal Papers" vs "Chambal Paper Mills" | Held, `VENDOR_MISMATCH`, not in `by_invoice` | Pass |
| M-05 | Same, `hold_vendor_mismatch=False` | Allocated | Pass |
| M-06 | Same, `vendor_check=False` | Allocated | Pass |
| M-07 | Same vendor, different reference | **Not** allocated (vendor never matches) | Pass |
| M-08 | Blank invoice vendor, ref matches | Allocated | Pass |
| M-09 | Two invoice rows with the same ID | Payment unmatched, `AMBIGUOUS_INVOICE_REFERENCE`, index reports 2 | Pass |
| M-10 | Payment with no reference | Not allocated, `INVALID_PAYMENT_FIELDS` | Pass |
| M-11 | Two instalments 400 + 600 on a 1,000 invoice | Both allocated to the same invoice | Pass |
| M-12 | Payment dated before the invoice | Allocated **and** advisory note | Pass |
| M-13 | Index of 3 invoices with a repeated ID | Group order preserved | Pass |

### 2.3 Duplicates — `test_duplicates.py` (10 tests)

| Test ID | Scenario | Expected | Actual |
|---|---|---|---|
| D-01 | `T-1` three times | 2 confirmed rows; first retained | Pass |
| D-02 | `TXN-9` vs `" txn-9 "` | 1 confirmed row | Pass |
| D-03 | Same ref/vendor/amount/date, IDs T-1/T-2 | 0 confirmed, 1 **suspected** | Pass |
| D-04 | Same ref, amount, different dates | Not a duplicate | Pass |
| D-05 | Same ref, different amounts | Not a duplicate | Pass |
| D-06 | Two blank transaction IDs, different refs | Not confirmed, no group | Pass |
| D-07 | Duplicate of 700.00 | `held_amount == 700.00` | Pass |
| D-08 | Confirmed duplicate under `hold` and `include` | Both exclude the second row | Pass |
| D-09 | Suspected duplicate, policy `hold` | 1 eligible, 1 held | Pass |
| D-10 | Suspected duplicate, policy `include` | 2 eligible, second still flagged | Pass |

### 2.4 Reconciliation engine — `test_reconciliation.py` (25 tests)

| Test ID | Scenario | Expected | Actual |
|---|---|---|---|
| R-01 | 1,000 invoice + 1,000 payment | PAID, outstanding 0.00 | Pass |
| R-02 | Invoice without payment | UNPAID, outstanding 1,000.00 | Pass |
| R-03 | 250 + 250 against 1,000 | PARTIALLY PAID, paid 500.00, 2 transactions | Pass |
| R-04 | 1,200 against 1,000 | OVERPAID, overpaid 200.00 | Pass |
| R-05 | 999.99 against 1,000 | PARTIALLY PAID (payment exists ≠ paid) | Pass |
| R-06…R-12 | Tolerance matrix (see below) | Exact boundary behaviour | Pass |
| R-13 | 0.10 + 0.20 against 0.30 | PAID (Decimal, not float) | Pass |
| R-14 | `T-1` twice for 1,000 | REVIEW REQUIRED, paid 1,000 (once), held 1,000 | Pass |
| R-15 | Suspected duplicate, policy `hold` | REVIEW REQUIRED, paid 1,000 | Pass |
| R-16 | Suspected duplicate, policy `include` | PAID 2,000 with `SUSPECTED_DUPLICATE_COUNTED` | Pass |
| R-17 | Vendor mismatch | REVIEW REQUIRED, paid 0.00, held 1,000.00 | Pass |
| R-18 | Duplicate invoice ID + one payment | Both REVIEW REQUIRED, payment UNMATCHED | Pass |
| R-19 | Invoice amount `not-a-number` | REVIEW REQUIRED, `INVALID_INVOICE_RECORD` | Pass |
| R-20 | Payment with blank reference | INVALID RECORD, invoice UNPAID | Pass |
| R-21 | Payment for `INV-404` | UNMATCHED, invoice UNPAID, KPI counts 1 | Pass |
| R-22 | 2 invoices, 3 payments (one confirmed duplicate) | raw 2,500 = eligible 1,500 + held 1,000 | Pass |
| R-23 | 3 invoices, 2 payments | 1 PAID, 1 PARTIAL, 1 UNPAID; sum of statuses = 3 | Pass |
| R-24 | Result serialisation | `json.dumps(result.to_dict())` succeeds | Pass |

**Tolerance matrix (R-06…R-12)** — invoice 1,000.00:

| Paid | Tolerance | Expected | Actual |
|---|---|---|---|
| 1,000.00 | 0.00 | PAID | Pass |
| 999.99 | 0.00 | PARTIALLY PAID | Pass |
| 999.99 | 0.01 | PAID | Pass |
| 1,000.01 | 0.01 | PAID | Pass |
| 1,000.02 | 0.01 | OVERPAID | Pass |
| 999.50 | 0.50 | PAID (exactly at the boundary) | Pass |
| 999.49 | 0.50 | PARTIALLY PAID (one paisa beyond) | Pass |
| 999.51 | 0.50 | PAID (0.49 short) | Pass |

> The last two rows were originally written the other way round; running the tests exposed the
> arithmetic mistake in the *expectation*, and the table above is the corrected, verified form.
> This is documented because it is exactly the kind of boundary error the tolerance test exists
> to catch.

---

## 3. Integration test inventory (39 tests)

### 3.1 Uploads — `test_uploads.py` (13 tests)

| Test ID | Input | Expected | Actual |
|---|---|---|---|
| U-01 | GET `/upload` with no files | 200, empty state, "Not uploaded" | Pass |
| U-02 | 2-row invoice CSV | 200, filename + "2 rows" reported | Pass |
| U-03 | Preview after upload | Column names and `INV-1` visible | Pass |
| U-04 | `notes.xlsx` | "not supported" | Pass |
| U-05 | 0-byte file | "empty" message | Pass |
| U-06 | single-column CSV | "only one column" | Pass |
| U-07 | header-only payment CSV | "no data rows" | Pass |
| U-08 | duplicate headers | "duplicate column names" | Pass |
| U-09 | > 1 MB (test limit) | 413 or "exceeds" message | Pass |
| U-10 | second upload replaces the first | New filename shown, old one gone | Pass |
| U-11 | POST `/upload/invoice/remove` | File removed, results cleared | Pass |
| U-12 | POST without a file part | "choose a csv file" | Pass |
| U-13 | POST `/upload/banana` | "unknown upload type" | Pass |

### 3.2 Routes, workflow, isolation — `test_routes.py` (26 tests)

| Test ID | Scenario | Expected | Actual |
|---|---|---|---|
| T-01 | GET `/` | Hero + workflow rendered | Pass |
| T-02 | GET `/about` | Matching rules, statuses, duplicate policy, limitations present | Pass |
| T-03 | GET `/sample/invoices.csv`, `/sample/payments.csv` | 200, `text/csv` | Pass |
| T-04 | GET `/static/css/style.css` | 200, contains design tokens | Pass |
| T-05…T-07 | `/dashboard`, `/exceptions`, `/downloads` before a run | Redirect + "Run a reconciliation" | Pass |
| T-08 | `/mapping` with no files | "Upload both CSV files" | Pass |
| T-09 | Mapping form missing a required field | Rejected, previous mapping kept | Pass |
| T-10 | POST `/reconcile` after removing the payment file | "Both files must be uploaded and mapped" | Pass |
| T-11 | Full workflow (3 invoices, 3 payments) | Dashboard shows 6,000.00 invoice value, 1,500.00 eligible, 900.00 unmatched | Pass |
| T-12 | Exceptions page | `INV-404` and `REFERENCE_NOT_FOUND` listed | Pass |
| T-13 | Mapping page | Dropdown contains `InvoiceAmount`; label "Invoice reference (remittance reference)" | Pass |
| T-14 | Mapping to a non-existent column | "not present in the uploaded file" | Pass |
| T-15 | Tolerance `abc` | "must be a number" | Pass |
| T-16 | Duplicate policy `include` | Recorded and shown on the downloads page | Pass |
| T-17 | All five CSV downloads | 200, `Content-Disposition: attachment`, body > 40 bytes | Pass |
| T-18 | PDF download | 200 (file or graceful message) | Pass |
| T-19 | `/download/whatever` | 404 | Pass |
| T-20 | Download with a stale `?run=` id | "earlier run", latest results kept | Pass |
| T-21 | New upload after a run | Dashboard redirects again (results invalidated) | Pass |
| T-22 | Two clients (two sessions) | Second sees no files and no results | Pass |
| T-23 | POST `/session/reset` | Files and results deleted | Pass |
| T-24 | POST without CSRF token (CSRF on) | 400 + "security token" | Pass |
| T-25 | GET `/does-not-exist` | 404 page "Page not found" | Pass |
| T-26 | Response headers | `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` | Pass |

### 3.3 Exports — `test_exports.py` (8 tests)

| Test ID | Check | Expected | Actual |
|---|---|---|---|
| E-01 | `invoice_reconciliation.csv` | Header starts at "Invoice ID"; one row per invoice; statuses REVIEW REQUIRED / PARTIALLY PAID / UNPAID | Pass |
| E-02 | `payment_reconciliation.csv` | "Counted In Totals" = YES, YES, NO, NO; statuses MATCHED / UNMATCHED / DUPLICATE… | Pass |
| E-03 | `unmatched_payments.csv` | Duplicates excluded; `INV-404` present | Pass |
| E-04 | `duplicate_payments.csv` | 1 row, category starts "CONFIRMED", counted NO | Pass |
| E-05 | `reconciliation_summary.csv` | Every KPI has a non-empty definition; run id and file names present | Pass |
| E-06 | All six artifacts registered and buildable | Filenames exactly match the specification | Pass |
| E-07 | PDF | Starts with `%PDF`, > 1,000 bytes (skipped only if ReportLab absent) | Pass |
| E-08 | Unknown artifact key | `KeyError` | Pass |

---

## 4. Invariants verified by the suite

1. `eligible_payment_value + held_payment_value == total_raw_payment_value` (test R-22).
2. Each eligible payment is allocated **at most once** (tests D-08, R-14, R-22).
3. Confirmed duplicates never inflate reconciled totals under either policy (tests D-08, R-14).
4. `Σ status_counts == number of invoice records` (test R-23).
5. Every input row produces exactly one output record — nothing is deleted (test V-35).
6. A payment is never associated by vendor name alone (test M-07).
7. Ambiguity yields an exception, never a guess (tests M-09, R-18).
8. Results from a previous run can never be downloaded (tests T-20, T-21).
9. Sessions cannot read each other's data (test T-22).

---

## 5. How to reproduce

```bash
python -m venv venv && source venv/bin/activate     # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q                                  # 132 passed
python -m pytest tests/test_reconciliation.py -v      # per-test detail
python -m pytest -q -k "duplicate or tolerance"       # focused subset
```

Headless functional verification of the sample data (no browser):

```bash
python scripts/reconcile_sample.py
```

Expected console output (verified): invoices 16, payments 16, invoice value 199,300.00, raw
payments 199,434.50 = eligible 125,134.50 + held 74,300.00, outstanding 74,565.50, overpaid
400.00, statuses 4/2/3/1/6, confirmed duplicate rows 1, suspected 1, unmatched 3.

---

## 6. Manual functional verification performed

Executed against the running development server (real HTTP, CSRF **enabled**, Chromium via
Playwright). Every step below was performed and observed, not assumed.

| # | Step | Observed result | Status |
|---|---|---|---|
| F-01 | Start `python app.py`, open `/` | 200, hero renders, workflow shows 0 of 4 done | Verified |
| F-02 | GET `/about` | 200, all nine documented sections present | Verified |
| F-03 | Upload `sample_invoices.csv` through the file picker | Redirect to preview; "16 rows, 5 columns, 5 column(s) auto-mapped" | Verified |
| F-04 | Upload `sample_payments.csv` | Redirect to preview; 16 rows, 6 columns, 6 auto-mapped | Verified |
| F-05 | Preview page | Two sections, first 10 rows, blank-cell chips, no fatal issues | Verified |
| F-06 | Mapping page | All fields pre-selected (`InvoiceNumber`, `RemittanceRef`, …) | Verified |
| F-07 | Save both mappings | Redirect to setup with a success message | Verified |
| F-08 | Run with defaults | 302 → dashboard, "Reconciliation complete — 16 invoices, 16 payments, 6 invoice(s) requiring review." | Verified |
| F-09 | Dashboard KPIs | 199,300.00 / 199,434.50 / 125,134.50 / 74,300.00 / 74,565.50 / 400.00; statuses 4·2·3·1·6 | Verified |
| F-10 | Dashboard charts | All six charts render (browser console: no errors); chart JSON parses | Verified |
| F-11 | Sort a table column | Rows re-order, `aria-sort` updates | Verified |
| F-12 | Filter invoices by `REVIEW REQUIRED` | 6 rows listed, counter updates | Verified |
| F-13 | Exceptions page | `INV-9999`, `VENDOR_MISMATCH`, `DUPLICATE_TRANSACTION_ID`, glossary visible | Verified |
| F-14 | Download all six reports | Each returns `attachment`; CSV headers correct; PDF opens (`%PDF`) | Verified |
| F-15 | Re-run with *Count them, but flag* | INV-1014 → OVERPAID 60,000.00; review count 6 → 5; eligible 155,134.50; held 44,300.00 | Verified |
| F-16 | Upload a new file after a run | Dashboard redirects to setup; old download links report an earlier run | Verified |
| F-17 | Open a second browser profile | Empty workspace; no files, no results | Verified |
| F-18 | Clear session data | Files, results and workspace deleted | Verified |
| F-19 | Mobile viewport (390 × 844) | Sidebar becomes off-canvas, KPI cards stack 2-up, no horizontal page scroll | Verified |
| F-20 | Wrong file type (`.xlsx`) | Error flash, no state change | Verified |

Screenshots for F-05…F-14 and F-19 are in [`docs/screenshots/`](screenshots/) and are generated
by `tools/capture_screenshots.py`, which drives the real UI — no mock-ups.

---

## 7. Defects found and fixed during testing

Honest record of what the test pass actually caught:

| # | Defect | Detected by | Fix |
|---|---|---|---|
| 1 | Header suggestions missed `InvoiceAmount`/`PaidAmount` because punctuation was turned into spaces | Manual run on sample data | Header normalisation reduced to alphanumeric characters; synonyms extended |
| 2 | Duplicate CSV headers were silently renamed by pandas (`Amount.1`), so the rejection never fired | V-26 | Duplicate check moved to the raw header line before pandas parses |
| 3 | Blank-line warning never appeared (pandas removes blank lines before the frame is built) | V-29 | Blank lines counted from the raw text |
| 4 | `unmatched_payment_value` included held duplicates, so it disagreed with the unmatched count | Manual review of KPI consistency | Unmatched value computed from rows whose status is UNMATCHED |
| 5 | Two dashboard charts stayed blank — the JSON payload given to Chart.js lacked `exception_categories` and `vendor_outstanding` | Browser console check (`Cannot read properties of undefined`) | Payload assembled in the dashboard route |
| 6 | `/reconcile` trusted the stored mapping; an incomplete mapping could start a meaningless run | T-09/T-10 review | Mapping re-validated inside the run route before reading data |
| 7 | Upload page dropzone collapsed on narrow screens (a `<label>` is inline; block children overflowed it) | Mobile screenshot F-19 | `display: block; width: 100%` on `.dropzone` |
| 8 | `load_csv()` rejected `pathlib.Path` inputs | Headless script `scripts/reconcile_sample.py` | Accept `os.PathLike` |
| 9 | Tolerance test expectations were inverted for the 999.49/999.51 rows | R-06…R-12 | Expectations corrected against the documented rule |

---

## 8. What is *not* covered

- **Performance at scale** — the 20,000-row limit is enforced, but no timing benchmark is
  claimed. The sample run (16 + 16 rows) completes in well under a second.
- **Browser matrix** — only Chromium was automated; the CSS uses no vendor-specific feature that
  would break in Firefox or Safari, but that is a design argument, not a test result.
- **Concurrency** — the development server is single-threaded; multi-user behaviour is simulated
  only by two test clients.
- **Accessibility audit** — keyboard navigation, focus styles, labels and contrast were designed
  in, but no automated audit (e.g. axe) was run.
- **Financial correctness beyond the rules** — the system verifies its own documented rules; it
  cannot judge whether an invoice itself is legitimate.
