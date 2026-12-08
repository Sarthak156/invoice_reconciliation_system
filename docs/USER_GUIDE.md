# User Guide

A complete walk-through of the Invoice Reconciliation and Payment Audit System, from installing
it to reading the reports. Screenshots come from an actual run on the synthetic sample data.

---

## 1. Starting the application

```powershell
cd invoice-reconciliation-system
.\venv\Scripts\Activate.ps1
python app.py
```

Open <http://127.0.0.1:5000>. The console prints the address; press `Ctrl+C` to stop.

The sidebar shows the eight steps of the workflow. Steps that need uploaded files appear
dimmed until the files exist.

![Home page](screenshots/01_home.png)

*The overview page: what the project does, where you are in the workflow, and what the system
detects. If a reconciliation already exists, the four KPI values for the current run appear at
the top.*

## 2. Upload the two CSV files

Open **Upload files**.

![Upload page - empty state](screenshots/02_upload_empty.png)

1. Drag a `.csv` file onto the **Invoice register** box, or click it to use the file picker.
2. Press **Upload file**. The page reports how many rows and columns were read and which
   columns were auto-mapped.
3. Repeat for the **Payment transactions** box with the payment file.

Each card then shows the file name, row count, column count, size, and every column name as a
chip. Use **Remove file** to delete one file (this also clears any existing results), or simply
upload a replacement.

**Limits and rejections**

| Situation | Message / behaviour |
|---|---|
| Not a `.csv` | "'.xlsx' files are not supported…" |
| Empty file | "The invoice file is empty…" |
| Only a header row | "…has a header row but no data rows." |
| One column only | "…contains only one column…" |
| Duplicate header names | "The file header contains duplicate column names: Amount" |
| > 5 MB or > 20,000 rows | Rejected with the actual size / row count |
| > 6 MB request | HTTP 413 page ("Upload too large") |

Semicolon, tab and pipe delimiters are detected automatically, as are UTF‑8, Windows‑1252 and
Latin‑1 encodings.

## 3. Preview and validate

Open **Preview & validate**. For each file you get:

- data rows, columns, exact duplicate rows, number of columns containing blanks;
- structural warnings (for example "3 completely blank row(s) were ignored");
- a list of data-quality issues with a severity badge;
- every column with its blank count;
- the first 10 rows **exactly as uploaded** (nothing cleaned yet).

![Preview and validation](screenshots/03_preview_validation.png)

Nothing on this page modifies your data — it only describes it. Individual invalid values are
reported later, row by row, once the columns are mapped.

## 4. Map the columns

Open **Column mapping**.

![Column mapping](screenshots/04_column_mapping.png)

- Each logical field has a dropdown listing the columns found in your file.
- Suggestions are pre-selected from the header names — **check them**, because a header such as
  `Amount` could mean either an invoice total or a payment amount depending on the file.
- Fields marked `*` are required. A column can be mapped to one field only.
- Save each file's mapping with its own button.

If a required field is left unmapped the save is refused and the previous mapping is kept.

**Which columns matter most**

| Mapping | Consequence if missing or wrong |
|---|---|
| Invoice ID ↔ Payment invoice reference | No payment can be matched; everything becomes UNPAID |
| Invoice amount | Every invoice becomes REVIEW REQUIRED |
| Payment amount | Payments are unusable and flagged |
| Transaction ID | Only suspected duplicates can be detected (no confirmed ones) |
| Vendor | Vendor consistency checks are skipped |

## 5. Configure the rules

Open **Reconciliation setup**.

![Reconciliation setup](screenshots/05_reconciliation_setup.png)

| Setting | Default | Meaning |
|---|---|---|
| Tolerance | `0.00` | `PAID` when the difference is ≤ this value. Leave at `0.00` for an exact match; use a small value only for documented rounding differences. |
| Suspected duplicates | Hold for review | Held amounts are excluded from totals and the invoice becomes REVIEW REQUIRED. `Count them, but flag` counts them and keeps a note. |
| Check vendor consistency | On | Compare the payment vendor with the invoice vendor *after* the reference matched. |
| Hold vendor mismatches | On | A mismatch is not allocated and the invoice needs review. |
| Flag payments dated before the invoice | On | Advisory note only. |
| Ambiguous dates are day-first | Off | Turn on for `DD/MM/YYYY` files. ISO dates are always read correctly. |

The right-hand panel recaps the files and the mapping that will be used. Press **Run
reconciliation**. A new run replaces the previous result.

## 6. Read the dashboard

![Dashboard](screenshots/06_dashboard.png)

**Volume and value** — invoice records, payment records, total invoice value, eligible payment
value.

**Invoice status** — fully paid, partially paid, unpaid, overpaid, review required. The five
counts always add up to the number of invoice records.

**Money movement** — raw payment value (what the file says), held/unallocated value, outstanding
value, records requiring review. A second row shows suspected duplicates, confirmed duplicates
and unmatched payments.

**Charts** (hover for exact figures):

1. Invoice status distribution (doughnut with percentages).
2. Paid versus outstanding amounts, per status group.
3. Matched versus unmatched payments.
4. Eligible versus held payment value.
5. Exceptions by category.
6. Outstanding amount by vendor (needs a mapped vendor column).

**Tables** — the invoice table shows invoice ID, vendor, date, invoice amount, paid,
outstanding, overpaid, held, transaction count, status and exception notes. The payment table
shows transaction ID, reference, vendor, date, amount, matched invoice, status, whether it was
counted, and the notes. Click any column header to sort; use the filter bar to search or filter
by status/vendor.

For speed the on-screen tables show up to 300 invoices and 250 payments; the exports always
contain everything.

## 7. Work the exceptions

![Exceptions](screenshots/07_exceptions.png)

Four sections, in review order:

1. **Invoice exceptions** — invoices that are REVIEW REQUIRED or carry a code, with paid/held
   amounts and the explanation.
2. **Unmatched payments** — payments with no confident invoice association, with the reason
   (`REFERENCE_NOT_FOUND`, `MISSING_INVOICE_REFERENCE`, `VENDOR_MISMATCH`,
   `AMBIGUOUS_INVOICE_REFERENCE`, `INVALID_PAYMENT_FIELDS`).
3. **Duplicate payments** — every row with a `Confirmed` or `Suspected` badge, whether it was
   counted, and the duplicate group.
4. **Complete payment exception list** plus an **exception-code glossary** with the
   plain-language meaning and occurrence count of every code in this run.

Filters: free-text search (reference, transaction ID, vendor, note), status, and exception code.
Every filter also applies to the other sections, and the URL keeps the filter so a view can be
bookmarked or screenshotted.

## 8. Download the reports

![Downloads](screenshots/08_downloads.png)

| File | What to do with it |
|---|---|
| `invoice_reconciliation.csv` | Invoice-level audit trail; open in Excel and filter by status |
| `payment_reconciliation.csv` | Payment-level audit trail, including "Counted In Totals" |
| `unmatched_payments.csv` | Give to the AP team to chase references |
| `duplicate_payments.csv` | Recovery-review list; confirmed vs suspected columns |
| `reconciliation_summary.csv` | Attach to your report; every KPI with its definition |
| `reconciliation_report.pdf` | Printable one-document summary with the method |

The download links are tied to the current run id. If you upload a new file or run again, old
links stop working and say so, instead of silently serving outdated numbers.

## 9. Clearing your data

Use **Clear session data** in the sidebar (bottom) to delete the uploaded files and all results
immediately. Session folders are also deleted automatically after 12 hours on a fresh start of
the application. Nothing is written outside `instance/`.

## 10. Mobile use

![Dashboard on a phone](screenshots/10_dashboard_mobile.png)

The layout collapses to a single column at 960 px; the sidebar becomes an off-canvas menu opened
with the hamburger button (also closable with `Esc`). Tables scroll horizontally rather than
shrinking to unreadable text.

## 11. Worked demonstration (5 minutes, for a viva)

Use the synthetic files in `sample_data/` (also downloadable from the upload page).

1. Upload `sample_invoices.csv` (16 rows) and `sample_payments.csv` (16 rows).
2. Accept the suggested mappings (invoice: `InvoiceNumber`, `InvoiceAmount`, `VendorName`,
   `InvoiceDate`, `Currency`; payment: `RemittanceRef`, `PaidAmount`, `TxnID`, `VendorName`,
   `PaymentDate`, `BankRef`).
3. Run with the default settings and show these expected results:

| Evidence to point at | What it proves |
|---|---|
| INV-1001: two payments 6,000 + 4,000 → **PAID** | Instalments are summed, not called duplicates |
| INV-1006: `TXN-5006` twice → **REVIEW REQUIRED**, held 12,500 | Confirmed duplicate excluded from totals |
| INV-1014: two 30,000 payments, same day → **REVIEW REQUIRED** | Suspected duplicate held by policy |
| INV-1008: "Chambal Paper Mills" ≠ "Chambal Papers" → **REVIEW REQUIRED** | Vendor consistency check |
| `INV-0042` matched by `" inv-0042 "` → **PAID** | Normalisation, leading zeros preserved |
| INV-1009 `N/A` amount → **REVIEW REQUIRED** | Invalid data is flagged, not dropped |
| INV-1011 twice → both **REVIEW REQUIRED**, payment unmatched | Ambiguity is never guessed |
| INV-1005: 8,000 against 7,600 → **OVERPAID** 400 | Overpayment detection |
| Totals: 199,434.50 raw = 125,134.50 eligible + 74,300.00 held | No payment counted twice |

4. Re-run with *Suspected duplicates: Count them, but flag* → INV-1014 becomes **OVERPAID**
   (60,000 against 30,000) and the held value drops — the same data, a different documented
   policy.

## 12. Error messages you may meet

| Message | Meaning and next step |
|---|---|
| "Please choose a CSV file before uploading." | The form was submitted without a file. |
| "The invoice file could not be parsed as CSV: …" | Ragged rows or a broken quote. Re-export the CSV. |
| "'Invoice amount' is required and must be mapped to a CSV column." | Map the amount field. |
| "Column 'X' was selected for more than one field." | Give each field a different column. |
| "The monetary tolerance must be a number…" | Enter a value like `0.00` or `1.50`. |
| "Fix the column mapping before running the reconciliation." | A stored mapping no longer matches the file: re-map and run. |
| "Those results belong to an earlier run." | You used an old link; go to **Download reports** again. |
| "Your session form expired" (400) | The CSRF token was stale after a long pause: reload the page. |
| "Run a reconciliation to see the dashboard." | No current result — run the engine first. |
