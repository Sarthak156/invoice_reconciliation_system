# Invoice Reconciliation and Payment Audit System

A Flask web application that reconciles an **invoice register** against a **payment
transaction file**, classifies every invoice, explains every exception, and exports an
auditable set of reports.

Built as an undergraduate mini project for a data-analytics / financial-systems subject.
It is a **data reconciliation and audit** tool: deterministic rule-based matching, data
validation, duplicate detection, aggregation and exception reporting. There is no machine
learning in the project, and none is needed for the problem it solves.

> **Educational scope.** This is not a certified accounting or audit system and must not be
> used as the sole basis for financial decisions. Every figure depends on the uploaded files.

---

## Table of contents

1. [Abstract](#1-abstract)
2. [Problem statement](#2-problem-statement)
3. [Objectives](#3-objectives)
4. [Features](#4-features)
5. [Technology stack](#5-technology-stack)
6. [Architecture and folder structure](#6-architecture-and-folder-structure)
7. [Prerequisites](#7-prerequisites)
8. [Windows installation (VS Code + virtual environment)](#8-windows-installation-vs-code--virtual-environment)
9. [Running the application](#9-running-the-application)
10. [CSV file format](#10-csv-file-format)
11. [Column mapping](#11-column-mapping)
12. [Reconciliation workflow](#12-reconciliation-workflow)
13. [Matching rules](#13-matching-rules)
14. [Duplicate detection rules](#14-duplicate-detection-rules)
15. [Status definitions](#15-status-definitions)
16. [Dashboard metrics](#16-dashboard-metrics)
17. [Exports](#17-exports)
18. [Testing](#18-testing)
19. [Troubleshooting](#19-troubleshooting)
20. [Security and data handling](#20-security-and-data-handling)
21. [Limitations](#21-limitations)
22. [Future enhancements](#22-future-enhancements)
23. [Reference repository attribution](#23-reference-repository-attribution)
24. [Documentation index](#24-documentation-index)

---

## 1. Abstract

Accounts payable teams receive supplier invoices and, separately, records of the payments
that were actually made. Before books can be closed, the two sets must be reconciled:
which invoices are settled, which are partly paid, which are unpaid, which were paid twice,
and which payments cannot be traced to any invoice. Done manually in a spreadsheet this is
slow, hard to audit and easy to get wrong.

This project implements that reconciliation as a small Flask application. The user uploads
two CSV files, maps each file's columns to logical fields such as *invoice ID* and *invoice
amount*, chooses the tolerance and duplicate policy, and receives a dashboard plus five CSV
reports (and an optional PDF). Matching is deterministic and explainable: a payment is
associated with an invoice **only** by an exact, normalised invoice reference; vendor names
are used only as a consistency check; ambiguity always produces a review flag rather than a
guess. All monetary arithmetic uses Python's `Decimal`, and every duplicate row is retained
in the exception report.

## 2. Problem statement

Given an invoice file *I* and a payment file *P* whose column names may differ arbitrarily,
determine for every invoice whether it is paid, partially paid, unpaid or overpaid; detect
duplicate payments and payments without a matching invoice; quantify the outstanding and
overpaid amounts; and produce an auditable report — without ever counting one payment twice,
and without silently discarding or altering any record.

## 3. Objectives

1. Accept two independent user-uploaded CSV files and validate them (extension, size,
   encoding, delimiter, structure, data quality).
2. Allow the user to map arbitrary column names onto reconciliation fields through dropdowns.
3. Normalise identifiers, dates and money safely, reporting rather than hiding problems.
4. Match payments to invoices with deterministic, documented rules.
5. Detect confirmed and suspected duplicate payments with an explicit, configurable policy.
6. Classify each invoice (PAID / PARTIALLY PAID / UNPAID / OVERPAID / REVIEW REQUIRED) using
   `Decimal` arithmetic and a configurable tolerance.
7. Present the results on a professional dashboard with KPIs, charts and filterable tables.
8. Export five CSV reports (and an optional PDF) generated from the latest run only.
9. Cover the whole engine with automated tests and document every decision.

## 4. Features

**Data ingestion**
- Drag-and-drop or file-picker upload of two independent CSVs.
- Extension, size (5 MB), row-count (20,000) and structure validation.
- Delimiter auto-detection (`,` `;` tab `|`) and encoding fallback (UTF-8 → CP1252 → Latin-1).
- All columns read as **text**, so identifiers such as `INV-0007` keep their leading zeros.
- First-10-rows preview, column list, blank-cell counts, duplicate-row detection and
  data-quality warnings.

**Mapping and configuration**
- Dropdowns per logical field with automatic suggestions from the header names.
- Required-field enforcement and duplicate-column protection.
- Configurable monetary tolerance, ambiguous-date interpretation (DD/MM vs MM/DD),
  vendor consistency checks, vendor-mismatch holding and duplicate policy.

**Reconciliation engine**
- Exact-reference matching only; no fuzzy, approximate or vendor-name-based matching.
- Duplicate transaction IDs (confirmed) and algorithmic look-alikes (suspected), reported
  separately and handled by a documented policy.
- Vendor consistency check, ambiguous-reference detection, payment-before-invoice advisory.
- Invoice-level aggregation with paid, outstanding, overpaid and held amounts.
- Per-row reason codes and plain-language explanations for every exception.

**Dashboard and reporting**
- 11 KPI cards, 6 interactive charts (Chart.js, bundled locally — no CDN needed).
- Filterable, sortable invoice and payment tables.
- Dedicated exception worklist with an exception-code glossary.
- Five CSV exports plus an optional formatted PDF; downloads are tied to the current run.

**Engineering**
- 132 automated tests, all passing (see [section 18](#18-testing)).
- Per-session temporary workspace, CSRF protection, no secrets in source.
- Zero-database design: nothing financial is retained after the session is cleared.

## 5. Technology stack

| Layer | Technology | Role |
|---|---|---|
| Language | Python 3.11+ (verified on 3.11 and 3.13) | application logic |
| Web framework | Flask 3.x | routing, sessions, template rendering |
| CSRF | Flask-WTF | protection of every state-changing form |
| Data processing | pandas 2.x | CSV parsing, data frames, filtering |
| Numerics | NumPy (pandas dependency) | numeric helpers for chart payloads |
| Money | Python `decimal.Decimal` | all monetary parsing, sums and comparisons |
| Templating | Jinja2 | server-side rendering |
| Front end | HTML5, CSS3 (hand-written, no framework), vanilla JavaScript | responsive UI |
| Charts | Chart.js 4.4.1 (bundled in `app/static/js/vendor/`) | interactive charts, offline-capable |
| PDF (optional) | ReportLab | formatted PDF report |
| Tests | pytest | 132 automated tests |

No Node.js, React, Docker, database server, paid API or external credential is required.
No network access is needed at runtime: CSS, JavaScript and chart assets are all local.

## 6. Architecture and folder structure

```
invoice-reconciliation-system/
├── app.py                       # development entry point (python app.py)
├── requirements.txt
├── pytest.ini
├── .env.example                 # optional environment overrides
├── .gitignore
├── README.md
├── app/
│   ├── __init__.py              # application factory, CSRF, error pages, session wiring
│   ├── config.py                # configuration, secret-key handling
│   ├── workspace.py             # per-session temporary workspace + cleanup
│   ├── routes/
│   │   ├── main.py              # home, about, sample downloads, session reset
│   │   ├── uploads.py           # upload, preview/validation, column mapping
│   │   ├── reconciliation.py    # setup, run, dashboard, exceptions
│   │   ├── exports.py           # report listing and downloads
│   │   └── helpers.py           # shared route helpers (filters, result loading)
│   ├── services/                # <-- all reconciliation logic, Flask-free
│   │   ├── money.py             # Decimal parsing/quantising/formatting
│   │   ├── normalization.py     # identifier/date/vendor normalisation
│   │   ├── models.py            # dataclasses: records, results, configuration
│   │   ├── csv_loader.py        # secure CSV ingestion
│   │   ├── mapping.py           # field catalogue + mapping suggestions
│   │   ├── validation.py        # quality report + typed row building
│   │   ├── duplicate_detection.py
│   │   ├── matching_engine.py   # payment -> invoice allocation
│   │   ├── reconciliation_engine.py  # orchestration + status decisions
│   │   ├── summary_metrics.py   # KPIs, chart series, breakdowns
│   │   └── report_generator.py  # CSV + PDF exports
│   ├── templates/               # base + 8 pages + error page
│   └── static/
│       ├── css/style.css
│       ├── js/app.js, js/dashboard.js
│       ├── js/vendor/chart.umd.js
│       └── images/favicon.svg
├── tests/                       # 7 test modules + conftest.py  (132 tests)
├── docs/                        # project report, design, methodology, guide, testing, viva
├── sample_data/                 # synthetic sample CSVs + explanation
├── scripts/reconcile_sample.py  # headless demonstration / verification
├── tools/capture_screenshots.py # regenerates docs/screenshots
├── results/                     # output of the headless script (git-ignored)
└── instance/                    # runtime workspace + secret key (git-ignored)
```

**Layering.** Routes never contain reconciliation logic; services never import Flask, so the
engine can be tested without an application context. The services package is a dependency
chain: `money` → `normalization` → `models` → `validation`/`duplicate_detection` →
`matching_engine` → `reconciliation_engine` → `summary_metrics`/`report_generator`.

Full architecture, data-flow and sequence diagrams: [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md).

## 7. Prerequisites

- Windows 10/11, macOS or Linux.
- Python 3.11 or newer (`python --version`). Python 3.13 was used for the verification run.
- VS Code with the Python extension (recommended, not required).
- A modern browser (Edge, Chrome, Firefox).

## 8. Windows installation (VS Code + virtual environment)

Open **PowerShell** in the folder that should contain the project.

```powershell
# 1. Get the project (or copy the folder and skip this step)
git clone <your-repository-url> invoice-reconciliation-system
cd invoice-reconciliation-system

# 2. Create and activate a virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1
#    If PowerShell blocks the script, run once:
#    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 3. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. Run the application
python app.py
```

Then open <http://127.0.0.1:5000>.

In VS Code: *File → Open Folder* → select the project, then `Ctrl+Shift+P` →
**Python: Select Interpreter** → choose `.\venv\Scripts\python.exe`. Press `F5` to debug.

**macOS / Linux**

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python app.py
```

### Optional environment configuration

Copy `.env.example` to `.env` only if you need to change something. Without it the app uses a
sane default: a random secret key is generated once and stored in `instance/secret_key`
(already git-ignored). You can also export `IR_SECRET_KEY`, `IR_HOST`, `IR_PORT`, `IR_DEBUG`.

## 9. Running the application

```bash
python app.py            # http://127.0.0.1:5000
python scripts/reconcile_sample.py   # headless run on the sample data (writes results/)
python -m pytest -q      # run the test suite
```

The development server is single-process and intended for local use. For a classroom demo on
a shared machine you can use a production WSGI server instead:

```bash
pip install waitress
waitress-serve --listen=127.0.0.1:5000 app:create_app
```

## 10. CSV file format

Both files are ordinary comma-separated files with a header row. Column names are free-form —
the mapping step defines what each column means.

### Invoice file

| Logical field | Required | Example column names | Notes |
|---|---|---|---|
| Invoice ID / number | **Yes** | `InvoiceNumber`, `Invoice ID`, `inv_no`, `Bill No` | Matching key; text, leading zeros preserved |
| Invoice amount | **Yes** | `InvoiceAmount`, `Total`, `Amount`, `Gross Amount` | Non-negative number |
| Vendor ID or name | No | `VendorName`, `Supplier`, `Vendor ID` | Consistency check only |
| Invoice date | No | `InvoiceDate`, `Bill Date`, `Date` | Used for the "paid before invoice" warning |
| Currency | No | `Currency`, `CCY` | Recorded for information; no conversion |

### Payment file

| Logical field | Required | Example column names | Notes |
|---|---|---|---|
| Invoice reference | **Yes** | `RemittanceRef`, `Invoice Ref`, `Reference`, `Against Invoice` | The only field that creates a match |
| Payment amount | **Yes** | `PaidAmount`, `Amount Paid`, `Amount` | Non-negative number |
| Transaction ID | Strongly recommended | `TxnID`, `UTR`, `Cheque No`, `Payment ID` | Enables confirmed duplicate detection |
| Vendor ID or name | No | `VendorName`, `Supplier` | Compared with the invoice vendor |
| Payment date | No | `PaymentDate`, `Value Date` | Used for duplicate detection and date warnings |
| Transaction / bank reference | No | `BankRef`, `UTR`, `Narration` | Audit trail only |
| Currency | No | `Currency` | Recorded for information |

**Money formatting accepted:** `1000`, `1000.50`, `1,234.56`, `₹4,500.00`, `$99.99`,
`INR 1200`, `(250.00)` (accounting negative). Values that cannot be parsed, are negative or
are zero are **flagged and excluded from matching** — they are still reported.

**Dates accepted:** ISO (`2024-03-01`) always; `DD/MM/YYYY`, `DD-MM-YYYY`, `DD.MM.YYYY`,
`DD Mon YYYY` and the `MM/DD/YYYY` family, with the ambiguous order controlled by the
*day-first* setting.

Limits: 5 MB and 20,000 rows per file; at least two columns; unique header names.

Sample templates (synthetic, clearly labelled): [`sample_data/`](sample_data/SAMPLE_DATA_README.md).

## 11. Column mapping

1. Upload a file — the app suggests a mapping from the header names and shows it selected.
2. Open **Column mapping** and confirm or correct each dropdown.
3. Required fields (`Invoice ID`, `Invoice amount`, `Invoice reference`, `Payment amount`)
   must be mapped. One CSV column can be mapped to only one field.
4. Save both mappings; the **Reconciliation setup** step unlocks.

Example: an invoice file with `InvoiceNumber` and a payment file with `RemittanceRef` are
mapped to `invoice_id` and `invoice_reference` respectively, which is what tells the engine
that the two columns are the same real-world key.

## 12. Reconciliation workflow

```
Upload invoice CSV ─┐
                    ├─► Validate ─► Map columns ─► Configure ─► Reconcile ─► Dashboard
Upload payment CSV ─┘                                                          │
                                                            Exceptions ◄───────┤
                                                            Reports    ◄───────┘
```

1. **Upload** both files (any order; each can be replaced).
2. **Preview & validate** — structural and data-quality report, first 10 rows.
3. **Map columns** — dropdowns, with suggestions.
4. **Configure** — tolerance, duplicate policy, vendor checks, date interpretation.
5. **Run** — the engine writes one result document for this session.
6. **Review** — dashboard KPIs and charts, exception worklist.
7. **Download** — five CSV reports and the optional PDF.

Replacing a file, changing a mapping or starting a new run deletes the previous result, so
the screen and the downloads always describe the files that are currently uploaded.

## 13. Matching rules

Applied in this fixed priority order:

1. **Duplicate screening.** A confirmed duplicate transaction ID is never allocated.
2. **Exact invoice reference.** The payment's remittance reference must equal an invoice ID
   after normalisation (trim, collapse inner spaces, ignore case). *This is the only rule that
   creates an association.*
3. **Uniqueness.** If the reference matches more than one invoice row, the payment is
   unmatched (`AMBIGUOUS_INVOICE_REFERENCE`) — no guessing.
4. **Vendor consistency.** If both sides carry a vendor and they differ, the payment is held
   (`VENDOR_MISMATCH`) and the invoice becomes REVIEW REQUIRED (configurable).
5. **Date sanity.** A payment dated before its invoice gets an advisory
   `PAYMENT_BEFORE_INVOICE` code; the status is unaffected.

There is **no** fuzzy name matching, no amount-based matching and no date-window matching.
Vendor names are never sufficient to create a match.

## 14. Duplicate detection rules

| Category | Detection | Default treatment |
|---|---|---|
| **Confirmed** | The same transaction ID appears on more than one row (case/space insensitive). | First occurrence in file order is counted; later occurrences are excluded from all totals and reported. |
| **Suspected** | Different rows share invoice reference, vendor, amount **and** payment date but carry different transaction IDs. | Policy `hold` (default): excluded from totals, flagged, affected invoice → REVIEW REQUIRED. Policy `include`: counted, still flagged. |

Rows with identical reference but different dates or amounts are **not** flagged: those are
ordinary instalments. Suspected duplicates are never described as fraud — they are
observations for a human to resolve. All duplicate rows stay in the results and in
`duplicate_payments.csv`.

## 15. Status definitions

With `paid` = total eligible allocated payments, `amount` = invoice amount, `tol` = tolerance:

| Status | Condition |
|---|---|
| **PAID** | `|paid − amount| ≤ tol` |
| **PARTIALLY PAID** | `paid < amount − tol` |
| **UNPAID** | `paid = 0` and no payment is held back against the invoice |
| **OVERPAID** | `paid > amount + tol` |
| **REVIEW REQUIRED** | Invalid invoice fields, duplicate invoice ID, or payments held back for vendor mismatch / suspected duplication — takes precedence over every amount-based status |

Amounts are `Decimal` values quantised to two places with `ROUND_HALF_UP`; comparisons never
use binary floating point. A REVIEW REQUIRED invoice still shows what has been received, but
is never presented as settled.

## 16. Dashboard metrics

| KPI | Definition |
|---|---|
| Total invoice records | Rows in the invoice file |
| Total payment records | Rows in the payment file (including duplicates) |
| Total invoice value | Sum of valid invoice amounts |
| Total raw payment value | Sum of every parsable payment amount, before duplicate policy |
| Total eligible payment value | Sum of payments actually allocated to invoices |
| Held / unallocated value | Raw minus eligible (duplicates, vendor conflicts, invalid rows) |
| Outstanding value | Unpaid balance on unpaid / partially paid / review invoices |
| Overpaid value | Amount received above the invoice amount |
| Fully paid / Partially paid / Unpaid / Overpaid / Review required | Invoice counts per status |
| Confirmed / Suspected duplicate rows | Counts by duplicate category |
| Unmatched payments | Payments with no confident invoice match (and their value) |
| Records requiring review | Review invoices + payment rows carrying an exception code |

Charts: invoice status distribution, invoice value vs allocated payments by status, matched
vs unmatched payments, eligible vs held payment value, exceptions by category, outstanding
amount by vendor. All series are computed from the current run.

## 17. Exports

| File | Contents |
|---|---|
| `invoice_reconciliation.csv` | One row per invoice: amount, paid, outstanding, overpaid, held, matched transaction count, status, exception codes and notes |
| `payment_reconciliation.csv` | One row per payment: matched invoice, matching status, whether it was counted, duplicate flag, notes |
| `unmatched_payments.csv` | Payments with no confident match (duplicates are in the duplicate file, so nothing is double-counted) |
| `duplicate_payments.csv` | Confirmed and suspected duplicates, clearly labelled, with group keys |
| `reconciliation_summary.csv` | Every KPI with its definition, status counts, monetary totals and run configuration |
| `reconciliation_report.pdf` | Optional formatted report: summary, status distribution, exception counts, method, limitations |

Every file is generated on click from the stored result of the latest run, and every download
URL carries the run id, so an old result can never be downloaded by accident.

## 18. Testing

```bash
python -m pytest -q            # 132 tests
python -m pytest -v            # verbose
python -m pytest tests/test_reconciliation.py -q   # one module
python -m pytest -q -k duplicate                   # by keyword
```

| Test module | Tests | Covers |
|---|---|---|
| `test_validation.py` | 37 | money/date/identifier parsing, loader limits and rejections, quality report, mapping validation, typed records |
| `test_matching.py` | 13 | exact reference match, normalisation, missing/ambiguous reference, vendor rules, partial instalments, date advisory |
| `test_duplicates.py` | 10 | confirmed vs suspected detection, policy effects, "no double counting" |
| `test_reconciliation.py` | 25 | all five statuses, tolerance boundaries, Decimal precision, review precedence, totals invariants |
| `test_uploads.py` | 13 | upload acceptance and every rejection path, replacement, removal |
| `test_exports.py` | 8 | CSV structure and content of all five files, PDF generation |
| `test_routes.py` | 26 | page guards, full workflow, downloads, stale-run protection, session isolation, CSRF, error pages |

**Verified result at the time of writing:** `132 passed in ~3s` (Python 3.13.18; observed
2.80 s – 3.20 s across repeated executions).
Per-test detail and the manually executed functional cases are in
[`docs/TESTING.md`](docs/TESTING.md).

## 19. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ModuleNotFoundError: No module named 'flask'` | The virtual environment is not activated. Run `.\venv\Scripts\Activate.ps1` (Windows) and reinstall requirements. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that PowerShell window. |
| Port 5000 already in use | `set IR_PORT=5001` (PowerShell: `$env:IR_PORT=5001`) and restart, or stop the other process. |
| "The invoice file has a header row but no data rows" | The file contains only a header. Export the data rows too. |
| "The file header contains duplicate column names" | Rename the duplicated header in the CSV (pandas cannot map two identical names). |
| Everything shows REVIEW REQUIRED | Required fields are mapped to the wrong columns — check the mapping, especially invoice amount vs payment amount. |
| "No invoice with ID … exists" for many payments | The invoice ID and the payment reference are formatted differently, or the mapping points at the wrong column. Compare the preview rows. *Normalisation handles case and spacing only, not different numbering schemes.* |
| Download says the results belong to an earlier run | The file or the rules changed after the last run. Run the reconciliation again. |
| PDF button reports the optional package is missing | `pip install reportlab`. |
| Upload rejected as larger than 6 MB | The request limit is 6 MB and the per-file limit is 5 MB; split the file. |
| Data still visible after a demo | Click **Clear session data** in the sidebar, or stop the app and delete `instance/sessions/`. |

## 20. Security and data handling

- **Size limits** — 5 MB / 20,000 rows per file, 6 MB per HTTP request (Flask
  `MAX_CONTENT_LENGTH`), plus extension whitelisting.
- **No execution** — uploaded files are parsed as text only; nothing is imported or executed.
- **Filename sanitisation** — only the base name is kept, for display; the stored file is
  always written as `invoice.csv` / `payment.csv` inside the session folder.
- **Session isolation** — the workspace directory name is a 32-hex random id taken from the
  signed session cookie; no route accepts a path from the user. Downloads are served by a
  route, never from a public/static URL.
- **Stale-result prevention** — new uploads, mapping changes and new runs delete the previous
  result document; download links carry the current run id.
- **CSRF protection** — Flask-WTF on every state-changing form (upload, mapping, reconcile,
  remove, reset); cookies are `HttpOnly` + `SameSite=Lax`.
- **No global mutable state** — each request loads its own session state document; nothing is
  cached per-user in module globals.
- **Secrets out of source** — `IR_SECRET_KEY` from the environment, otherwise a random key in
  the git-ignored `instance/secret_key`.
- **Retention** — nothing is kept: session folders expire after 12 hours on start-up, and
  *Clear session data* deletes the folder immediately.
- **Error handling** — friendly error pages (400/404/413/500) with logging on the server; no
  traceback is ever shown to the user.

## 21. Limitations

1. Educational tool — not a certified accounting, ERP or audit system; no double-entry
   postings, no GAAP/IFRS treatment.
2. Matching requires an invoice reference on each payment; there is no fuzzy or
   partial-reference matching by design.
3. Multi-currency reconciliation is not implemented: currency is recorded, never converted.
4. Negative amounts (credit notes, refunds) are rejected as invalid rather than netted off.
5. One payment covering several invoices (one-to-many settlement) is not supported; such a
   payment surfaces as unmatched or for review.
6. Line-item / purchase-order-level three-way matching is out of scope; the unit of
   reconciliation is the invoice document.
7. No database, no user accounts, no persistent audit log — data is deliberately temporary.
8. Session state lives on one machine's file system, so the app is single-node by design.
9. Results are only as good as the uploaded files; duplicates are *flagged*, never proven
   fraudulent.

## 22. Future enhancements

- Multi-currency handling with documented FX rates.
- Credit-note / refund support with net settlement.
- One-to-many matching (one payment across multiple invoices, part payments across several).
- Optional line-item / PO-based three-way match.
- Pluggable authentication and an activity log for a multi-user deployment.
- Database persistence (SQLite → PostgreSQL) with historical run comparison.
- Scheduled reconciliation of files dropped into a folder.
- Additional export formats (Excel workbook with one sheet per report).

## 23. Reference repository attribution

This project was informed by the public reference repository
[Mounesht0/invoice-reconciliation-system](https://github.com/Mounesht0/invoice-reconciliation-system)
(a Streamlit demonstration of invoice/payment matching).

What was taken from it: the *concept* of comparing an invoice file with a payment file on the
invoice reference, and the overall upload → reconcile → chart → export flow.

What was **not** taken: no source code was copied. The reference repository's README shows an
MIT badge but **no `LICENSE` file is present in the repository**, so its code was treated as
study material only. Its implementation is also ~100 lines with fixed column names
(`invoice_id`, `reference`, `amount`) and it classifies *any* invoice with two or more
payments as `DUPLICATE PAYMENT`, which is incorrect for legitimate instalments. This project
replaces that logic with the documented rules in
[`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

Third-party components: Flask, pandas, NumPy, Flask-WTF, ReportLab (all BSD/MIT/Apache-2.0
licensed), and Chart.js 4.4.1 (MIT) vendored at
`app/static/js/vendor/chart.umd.js` so the app works without a CDN.

## 24. Documentation index

| Document | Purpose |
|---|---|
| [`docs/PROJECT_REPORT.md`](docs/PROJECT_REPORT.md) | Full academic mini-project report (8 chapters, preliminary pages, references, appendices) |
| [`docs/SYSTEM_DESIGN.md`](docs/SYSTEM_DESIGN.md) | Architecture, modules, data-flow / use-case / activity / sequence diagrams |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Matching logic, duplicate policy, statuses, monetary maths, pseudocode |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | Step-by-step usage with screenshots and error-message reference |
| [`docs/TESTING.md`](docs/TESTING.md) | Test strategy, 132 automated tests, manual functional cases, actual results |
| [`docs/VIVA_QUESTIONS.md`](docs/VIVA_QUESTIONS.md) | 36 viva questions with short answers |
| [`sample_data/SAMPLE_DATA_README.md`](sample_data/SAMPLE_DATA_README.md) | What each synthetic sample row is designed to prove |
| [`docs/screenshots/`](docs/screenshots/) | Real screenshots captured from the running application |
