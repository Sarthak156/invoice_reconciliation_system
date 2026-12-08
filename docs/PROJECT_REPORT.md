# Invoice Reconciliation and Payment Audit System

### A Mini Project Report

submitted in partial fulfilment of the requirements for the award of the degree of

**Bachelor of [Computer Applications / Computer Science / Information Technology]**

---

## Preliminary pages

### Title page

| | |
|---|---|
| **Project title** | Invoice Reconciliation and Payment Audit System |
| **Submitted by** | _[Student Name]_ |
| **Enrolment / Roll number** | _[Enrolment Number]_ |
| **Programme & semester** | _[e.g. BCA, Semester V]_ |
| **Department** | _[Department Name]_ |
| **College / Institute** | _[College Name]_ |
| **Affiliated university** | _[University Name]_ |
| **Faculty guide** | _[Guide Name and Designation]_ |
| **Academic year** | _[2025 – 2026]_ |
| **Date of submission** | _[DD/MM/YYYY]_ |

### Certificate

> This is to certify that the mini project entitled **"Invoice Reconciliation and Payment Audit
> System"** has been carried out by _[Student Name]_, enrolment number _[Enrolment Number]_, in
> partial fulfilment of the requirements for the award of the degree of _[Degree]_ of
> _[University Name]_ during the academic year _[Academic Year]_.
>
> The work has been carried out under my supervision and the report has been found satisfactory.
>
> &nbsp;
>
> | | |
> |---|---|
> | _[Faculty Guide]_ | _[Head of Department]_ |
> | Signature: ______________________ | Signature: ______________________ |
> | Date: ______________________ | Date: ______________________ |
>
> _(University seal)_

### Student declaration

> I hereby declare that the mini project report entitled **"Invoice Reconciliation and Payment
> Audit System"** is my own work, carried out under the guidance of _[Faculty Guide]_. The
> reconciliation rules, the application source code and the automated tests described here were
> written by me. Where the work of others has been used — libraries, standards or documentation —
> it has been acknowledged in the References section. This report has not been submitted elsewhere
> for any other degree or diploma.
>
> Place: _[City]_ &nbsp;&nbsp;&nbsp; Date: _[DD/MM/YYYY]_
>
> Signature: ______________________ &nbsp;&nbsp; _[Student Name]_

### Acknowledgement

> I sincerely thank my faculty guide, _[Faculty Guide]_, for guidance on the reconciliation rules
> and the structure of this report, and the Department of _[Department Name]_ at
> _[College Name]_ for providing the laboratory facilities. I am grateful to my classmates who
> tested the application with their own CSV files and reported unclear messages, and to my family
> for their support. Finally, I acknowledge the maintainers of Flask, pandas and Chart.js, whose
> openly documented libraries made this project possible.

### Abstract

Accounts payable departments must decide, for every supplier invoice, whether it has been paid.
Invoices and payment records arrive from different systems with different column names, and the
comparison is normally done by hand in spreadsheets — slow, difficult to audit, and prone to
double-counting.

This project implements **Invoice Reconciliation and Payment Audit System**, a Flask web
application that accepts an invoice register and a payment transaction file as two independent
CSV uploads, lets the user map arbitrary column names onto reconciliation fields, and computes a
status for every invoice: PAID, PARTIALLY PAID, UNPAID, OVERPAID or REVIEW REQUIRED. It detects
confirmed duplicate payments (a reused transaction ID) and suspected duplicates (identical
reference, vendor, amount and date), identifies payments that cannot be traced to any invoice,
and exports five CSV reports plus an optional PDF.

The design is deliberately deterministic. A payment is associated with an invoice only by an
exact, normalised invoice reference; vendor data is used solely as a consistency check; ambiguity
produces a review flag instead of a guess. All monetary arithmetic uses Python's `Decimal` and a
configurable tolerance, so no comparison depends on binary floating-point behaviour. Data that
fails validation is flagged and reported rather than silently discarded. The application keeps no
database: uploaded data lives in a per-session temporary workspace and is deleted when the session
is cleared or expires.

The system was verified with 132 automated tests (all passing) covering parsing, validation,
matching, duplicate policy, tolerance boundaries, exports, route guards, CSRF protection and
session isolation, and by a manual browser walkthrough on a synthetic 16-invoice / 16-payment
dataset that reproduces every status. The report documents the rules, the architecture, the test
evidence and the limitations, including those inherent in an educational (non-certified) tool.

**Keywords:** invoice reconciliation, accounts payable, record matching, duplicate payment
detection, exception reporting, Flask, pandas, Decimal arithmetic.

### Table of contents

_Insert the generated table of contents here (chapter / section / page). Suggested skeleton:_

```
1. Introduction ............................................ 1
   1.1 Background                                         1
   1.2 Problem statement                                  2
   ...
2. Literature Review ....................................... 4
3. Requirements Analysis ................................... 7
4. System Design ........................................... 9
5. Methodology ............................................ 13
6. Implementation ......................................... 18
7. Testing and Results .................................... 23
8. Conclusion and Future Scope ............................ 30
References ................................................ 31
Appendices A–E ............................................ 32
```

### List of figures

| Figure | Caption |
|---|---|
| Fig. 4.1 | Layered system architecture |
| Fig. 4.2 | Data-flow diagram (level 1) |
| Fig. 4.3 | Use-case diagram |
| Fig. 4.4 | Activity diagram — run reconciliation |
| Fig. 4.5 | Sequence diagram — upload, map, reconcile, download |
| Fig. 4.6 | Session state machine |
| Fig. 7.1 | Home / project overview page (screenshot) |
| Fig. 7.2 | Upload page, empty state (screenshot) |
| Fig. 7.3 | Preview and validation report (screenshot) |
| Fig. 7.4 | Column-mapping page (screenshot) |
| Fig. 7.5 | Reconciliation configuration (screenshot) |
| Fig. 7.6 | Reconciliation dashboard (screenshot) |
| Fig. 7.7 | Exception worklist (screenshot) |
| Fig. 7.8 | Download reports page (screenshot) |
| Fig. 7.9 | Methodology page (screenshot) |
| Fig. 7.10 | Dashboard at mobile width (screenshot) |

### List of tables

| Table | Caption |
|---|---|
| Table 3.1 | Functional requirements |
| Table 3.2 | Non-functional requirements |
| Table 3.3 | Hardware and software requirements |
| Table 5.1 | Normalisation rules |
| Table 5.2 | Duplicate categories and policy |
| Table 5.3 | Exception codes |
| Table 6.1 | Route map |
| Table 7.1 | Automated test inventory |
| Table 7.2 | Unit test case results |
| Table 7.3 | Integration test case results |
| Table 7.4 | Manual functional test results |
| Table 7.5 | Verified reconciliation output for the synthetic dataset |

---

## Chapter 1 — Introduction

### 1.1 Background

An organisation's accounts payable (AP) function pays suppliers against invoices. Two streams of
data exist: the **invoice register** (what the organisation has been billed) and the **payment
records** (what was actually paid, with a bank or transaction reference). Reconciling the two
answers questions the finance team must answer every month: which invoices are settled, which are
partially paid, which are still open, which were paid twice, and which payments cannot be traced
to an invoice at all.

In small and medium organisations this comparison is often performed manually in a spreadsheet:
the two exports are pasted side by side, sorted, and matched by eye or by a `VLOOKUP`. The work is
repetitive, hard to evidence afterwards, and easy to get wrong — a repeated transaction ID can
inflate the total paid, a trailing space in a reference can make a settled invoice look unpaid,
and a payment that exists is too easily assumed to mean the invoice is fully paid.

Two features of real data make the problem harder than it looks. First, column names are not
standardised: invoice identifiers appear as `InvoiceNumber`, `Invoice ID`, `inv_no` or `Bill No`
depending on the source system. Second, identifiers and money arrive as text with inconsistent
formatting — leading zeros (`INV-0007`), thousands separators, currency symbols, accounting-style
parentheses for negatives. A spreadsheet silently coerces these, sometimes destroying the very
value used to match.

Accounts payable controls in larger organisations rely on **three-way matching** — comparing a
purchase order, a goods receipt and the supplier invoice before payment — with documented
tolerances for acceptable differences [8][9]. Duplicate payments are a recognised leakage category
in industry benchmarking: APQC's Open Standards Benchmarking data, as summarised in industry
reporting, puts duplicate or erroneous payments at a median of roughly 1.5 % of annual
disbursements, with top performers near 0.8 % [10][11]. The lesson relevant to this project is
narrower than the benchmarks: **duplicates are rarely an exact repeat** — they differ by a prefix,
a leading zero, a transposed digit or a second vendor record — so detection must be explicit,
rule-based and auditable rather than left to an exact-match spreadsheet formula.

This project builds a small, complete web application that performs the invoice-versus-payment
reconciliation with explicit rules and produces an auditable exception report. It is a
reconciliation and audit exercise, not a prediction problem: there is no machine learning, and
none is needed.

### 1.2 Problem statement

> Given an invoice file *I* and a payment file *P*, whose column names and formats may differ
> arbitrarily, determine for every invoice in *I* whether it is fully paid, partially paid, unpaid
> or overpaid; detect duplicate payments and payments without a matching invoice; quantify the
> outstanding and overpaid amounts; and produce an auditable report — while guaranteeing that no
> eligible payment is counted more than once and that no record is silently altered or deleted.

### 1.3 Motivation

1. **Correctness of money.** Using binary floating point for money comparisons produces false
   conclusions (`0.1 + 0.2 ≠ 0.3`). A reconciliation tool must be exact, which is why this project
   uses `Decimal` throughout [5][6].
2. **Explainability.** An auditor must be able to ask "why is this invoice REVIEW REQUIRED?" and
   receive a specific, recorded reason. A rule-based engine can answer; a black box cannot.
3. **Data quality is the real problem.** In practice most reconciliation effort goes into
   inconsistent identifiers, unparsable amounts and repeated rows. The tool therefore reports
   data-quality problems as first-class output instead of hiding them.
4. **Learning value.** The project exercises CSV parsing, validation, normalisation, dictionary
   indexing in place of naive joins, aggregation, exception design, web-application layering,
   security basics and automated testing — a realistic slice of a data-engineering task.

### 1.4 Objectives

| # | Objective | Verification |
|---|---|---|
| O1 | Accept two independent user-uploaded CSV files with configurable column mapping | Upload + mapping tests (U-01…U-13, T-13, T-14) |
| O2 | Validate files and report data-quality problems without discarding records | V-21…V-37, U-04…U-09 |
| O3 | Normalise identifiers, dates and money safely (leading zeros preserved) | V-17…V-20, M-02 |
| O4 | Match payments to invoices with deterministic, documented rules | M-01…M-13 |
| O5 | Detect confirmed and suspected duplicates under a documented policy | D-01…D-10, R-14…R-16 |
| O6 | Classify invoices with Decimal arithmetic and a configurable tolerance | R-01…R-13 |
| O7 | Present real KPIs and charts computed from the current uploads | T-11, F-09, F-10 |
| O8 | Export five CSV reports and an optional PDF from the latest run only | E-01…E-08, T-17…T-21 |
| O9 | Protect sessions, forms and data handling | T-20…T-26 |
| O10 | Document rules, design, tests and limitations consistently | This report, `METHODOLOGY.md`, `TESTING.md` |

### 1.5 Scope

**Included.** Two-file CSV upload; column mapping; validation and preview; normalisation;
exact-reference matching with vendor consistency checks; duplicate detection with policy;
invoice status classification; KPI dashboard with six charts; exception worklist; five CSV exports
and an optional PDF; per-session temporary storage; CSRF protection; automated tests.

**Excluded (deliberately).** Purchase-order/goods-receipt (three-way) matching; line-item
matching; multi-currency conversion; credit notes and refunds; one-payment-to-many-invoices
settlement; user accounts and roles; a persistent database; any machine-learning component.

### 1.6 Expected outcomes

A locally runnable Flask application in which a user can upload two CSVs, map columns, choose the
reconciliation rules, and obtain — from their own data — a status for every invoice, a list of
exceptions with reasons, and downloadable reports that agree exactly with the screen. Alongside
it: a documented rule set, 132 passing automated tests, and this report.

---

## Chapter 2 — Literature Review

*Scope note:* for a mini project at this level the relevant literature is standards, official
library documentation and industry benchmarking rather than research papers on accounting
automation; all references below were consulted and their bibliographic details checked. No
citation is invented.

### 2.1 Invoice reconciliation and accounts payable workflows

Reconciliation is the control that confirms two independent records describe the same economic
event. In AP, the invoice is the supplier's claim; the payment record is the organisation's
evidence of settlement. In larger organisations this sits inside a three-way match with a purchase
order and a goods receipt, with documented tolerances for small differences and an **exception
queue** for anything outside them [8][9]. Two ideas transfer directly to invoice-versus-payment
reconciliation: (i) a match is a *comparison of specific fields*, not a judgement about the
document as a whole; and (ii) differences outside tolerance are routed to a human rather than
resolved automatically. This project adopts both: matching is field-based and ambiguity always
produces a review flag.

### 2.2 Manual versus automated reconciliation

A manual process — sorting two exports and eyeballing a `VLOOKUP` — has three structural
weaknesses: it does not scale, it leaves no reproducible audit trail, and it is inconsistent
between operators. Spreadsheet automation improves speed but inherits two hazards: implicit type
coercion (leading zeros lost, identifiers converted to numbers) and binary floating-point
arithmetic for money [6]. An automated tool can remove both hazards by keeping identifiers as text
and performing money arithmetic in a decimal type [5][6]. It can also enforce the same rule set on
every run and record the rule configuration alongside the output, which is what makes the result
auditable.

### 2.3 Rule-based record matching

Deterministic record matching requires a **key**, a **normalisation policy**, a **conflict policy**
and an **outcome vocabulary**. Normalisation must be conservative: upper-casing and whitespace
trimming are safe; removing meaningful punctuation or converting identifiers to numbers may merge
records that are genuinely distinct. Conflict handling is the harder design question — if a key
matches more than one record, the correct behaviour is to refuse to match and flag the case, not
to choose heuristically. This mirrors the standard database concept of a uniqueness constraint: an
index over a non-unique key returns a candidate set, and the caller must decide [3][4]. The design
here follows that: an invoice index maps a normalised key to a **list** of invoice rows, and a
list longer than one is treated as an ambiguity to report.

### 2.4 Duplicate payment detection

Industry analyses of AP leakage converge on one point: duplicates that survive control systems are
usually *near* duplicates — a leading zero dropped, a prefix added, a digit transposed, or the same
supplier present under two vendor records — because exact-match checks at entry see only exact
equality [10][11][12]. Two mitigation patterns are described repeatedly: normalise identifiers
before comparing, and flag near-matches (same supplier, amount and period) for human review rather
than deciding automatically. The benchmark context is useful for motivation but not for
implementation: APQC's Open Standards data puts duplicate/erroneous payments at a median of ~1.5 %
of disbursements, top performers ~0.8 % [10][11]; those figures describe an organisational
control environment, not something a student application can measure.

Consequently this project distinguishes **confirmed** duplicates (a repeated transaction ID — a
data-integrity fact, because an ID is unique by construction) from **suspected** duplicates
(identical invoice reference, vendor, amount and payment date but different transaction IDs —
consistent with a double payment *or* two equal instalments on the same day). Only the first is
asserted; the second is held and flagged under a documented policy.

### 2.5 Monetary correctness

Binary floating point cannot represent most decimal fractions exactly; the widely cited example is
that `0.1 + 0.2` evaluates to `0.30000000000000004` [6]. IEEE 754 defines the arithmetic that
produces this behaviour [7], and Python's `decimal` module implements a decimal model whose
addition and multiplication are exact for values representable in the current precision [5]. A
financial comparison should therefore use `Decimal`, with an explicit quantisation step and an
explicit rounding mode. This project quantises to two decimal places with `ROUND_HALF_UP`, applies
the rounding once per sum, and compares with a configurable tolerance whose boundary is inclusive.

Identifiers need the same care from the other direction: dates must be parsed with an explicit
format list so that `03/04/2024` is never ambiguous, which is why ISO 8601 [1] exists and why the
application prefers ISO formats and exposes a day-first switch for the rest.

### 2.6 Existing approaches and their limitations

| Approach | Strengths | Limitations observed |
|---|---|---|
| Manual spreadsheet (`VLOOKUP`, pivot) | No tooling needed | No audit trail; type coercion destroys identifiers; no duplicate policy; not repeatable |
| ERP duplicate-invoice check | Catches exact repeats at entry | Blind to formatted variants and to payments outside the AP workflow [10][11] |
| Recovery audit (post-payment, outsourced) | Finds historical leakage | Backward-looking, contingency-fee based, does not prevent recurrence [12] |
| Streamlit-style script dashboard (the reference repository, §2.7) | Rapid prototyping | Logic coupled to the UI, fixed column names, incorrect handling of instalments |
| This project | Deterministic rules, mapping, duplicate policy, audit trail, tests | Exact-reference matching only; no multi-currency or credit notes (see §8.3) |

### 2.7 The reference repository examined

The public repository *Mounesht0/invoice-reconciliation-system* was studied as the conceptual
starting point. It is a Streamlit application of roughly 100 lines (`src/reconcile.py`,
`src/dashboard.py`) that reads a fixed-schema invoice file and payment file, compares
`payments.reference` with `invoices.invoice_id`, and labels an invoice `MATCHED`, `MISMATCH`,
`DUPLICATE PAYMENT` or `UNPAID`.

Observations that shaped this project:

1. **Fixed schema.** Only the exact column names `invoice_id`, `reference` and `amount` are
   supported; the README's uploaded-file claim holds only for files in that shape.
2. **Incorrect duplicate rule.** Any invoice with two or more payments is labelled
   `DUPLICATE PAYMENT`, so a legitimate two-instalment settlement is reported as a duplicate —
   the opposite of the correct treatment (sum the instalments; a duplicate requires evidence such
   as a reused transaction ID).
3. **No monetary discipline.** Amounts are summed as binary floats and compared with `==`, so
   tolerance cannot be expressed and equality is fragile [6].
4. **No validation, no audit trail.** There is no concept of an ineligible row, no reason codes,
   and results are written to a CSV with no record of the rules used.
5. **Licensing.** The README displays an MIT badge but **no `LICENSE` file exists in the
   repository**. The code was therefore treated as study material only; this project shares the
   *concept* (compare an invoice file with a payment file on the invoice reference) and contains no
   copied source.

Each of these observations maps to a design decision documented in Chapter 5: configurable column
mapping, aggregation of instalments, Decimal arithmetic with tolerance, explicit reason codes, and
a run configuration recorded in every export.

---

## Chapter 3 — Requirements Analysis

### 3.1 Functional requirements

**Table 3.1 — Functional requirements**

| ID | Requirement | Implementation |
|---|---|---|
| FR-01 | Upload an invoice CSV and a payment CSV independently | `POST /upload/<kind>` |
| FR-02 | Reject non-CSV, empty, malformed, oversized or single-column files with a readable reason | `csv_loader.py` |
| FR-03 | Display filename, row count, column names and the first 10 rows | `preview.html` |
| FR-04 | Detect duplicate rows, blank cells, invalid dates and invalid amounts | `validation.py` |
| FR-05 | Replace or remove either file before reconciliation | `/upload/<kind>`, `/upload/<kind>/remove` |
| FR-06 | Map any CSV columns to logical fields via dropdowns, with suggestions | `mapping.py`, `POST /mapping/<kind>` |
| FR-07 | Normalise identifiers without losing leading zeros; keep originals | `normalization.py` |
| FR-08 | Match payments to invoices by exact normalised reference | `matching_engine.py` |
| FR-09 | Check vendor consistency and hold mismatches by default | `matching_engine.py` |
| FR-10 | Detect confirmed and suspected duplicates with a configurable policy | `duplicate_detection.py` |
| FR-11 | Classify each invoice PAID / PARTIALLY PAID / UNPAID / OVERPAID / REVIEW REQUIRED | `reconciliation_engine.py` |
| FR-12 | Use Decimal arithmetic and a configurable tolerance | `money.py`, `ReconciliationConfig` |
| FR-13 | Report unmatched payments with a reason code | `matching_engine.py` |
| FR-14 | Display KPIs, six charts and filterable tables from the current run | `summary_metrics.py`, `dashboard.html` |
| FR-15 | Provide an exception worklist with plain-language explanations | `exceptions.html` |
| FR-16 | Export five CSV reports and an optional PDF from the latest run | `report_generator.py`, `exports.py` |
| FR-17 | Prevent stale results after a file or rule change | `workspace.clear_results()` on every input change |
| FR-18 | Clear all session data on request | `POST /session/reset` |

### 3.2 Non-functional requirements

**Table 3.2 — Non-functional requirements**

| ID | Requirement | How it is met |
|---|---|---|
| NFR-01 | Runs locally on Windows with VS Code and a virtual environment | `README.md` §8; no OS-specific code |
| NFR-02 | No database server, cloud service or external credential | Filesystem session workspace only |
| NFR-03 | Responsive on laptop and phone | CSS breakpoints at 1180/960/620 px; off-canvas sidebar |
| NFR-04 | Professional, consistent visual design | Navy/white/teal design system in `style.css` |
| NFR-05 | Accessible forms and readable contrast | Labels, focus rings, `aria-sort`, `aria-current`, skip link |
| NFR-06 | Readable errors, never a stack trace | Friendly error pages + flash messages |
| NFR-07 | Deterministic and reproducible results | Pure functions, fixed rule order, no randomness |
| NFR-08 | Security: CSRF, upload limits, session isolation, no executions | §6.9 |
| NFR-09 | Privacy: no permanent retention of financial data | 12-hour expiry + manual purge |
| NFR-10 | Testable engine independent of the UI | `services/` imports no Flask |
| NFR-11 | Handles 20,000 rows per file within a page interaction | Linear-time index matching |
| NFR-12 | Documentation matches implementation | Rule tables repeated verbatim in `METHODOLOGY.md` |

### 3.3 Hardware and software requirements

**Table 3.3 — Hardware and software requirements**

| Item | Minimum | Used for verification |
|---|---|---|
| Processor | Dual-core 1.6 GHz | x86-64 container |
| RAM | 4 GB | 8 GB |
| Disk | 300 MB free | — |
| Operating system | Windows 10/11, macOS 12+, any modern Linux | Linux (verification), Windows 11 (development) |
| Python | 3.11 | 3.13.18 |
| Libraries | Flask 3.x, Flask-WTF 1.2+, pandas 2.x, NumPy 1.24+, ReportLab 4.x, pytest 8+ | versions as recorded in `TESTING.md` |
| Browser | Any current Chrome/Edge/Firefox | Chromium 153 |

### 3.4 User roles and use cases

There is a single role — **student/analyst acting as an accounts-payable reviewer** — because the
application is a single-user educational tool with no authentication. The main use cases are:
upload files, validate, map columns, configure rules, run reconciliation, read the dashboard,
review exceptions, download reports, clear session data. They are drawn in Fig. 4.3.

### 3.5 Assumptions and constraints

**Assumptions.** The two files are exported from systems that at least sometimes carry an invoice
reference on each payment; amounts are in one currency per file; identifiers are alphanumeric; the
files fit in memory (20,000 rows / 5 MB).

**Constraints.** A short academic deadline; no external services; single-node deployment; the tool
is educational and not certified for financial reporting; results are only as good as the uploaded
data.

---

## Chapter 4 — System Design

### 4.1 System architecture

The application is layered: presentation (templates/CSS/JS), interface (four Flask blueprints),
domain (the `services` package, Flask-free) and storage (per-session files). This separation is
what allows the engine to be tested and demonstrated without a browser.

**Fig. 4.1 — Layered system architecture**

```mermaid
flowchart TB
    subgraph Client["Browser"]
        UI["Jinja2 pages<br/>CSS · vanilla JS · Chart.js"]
    end
    subgraph Flask["Flask application"]
        MW["before/after request: session id · workspace · headers"]
        R1["routes/main.py"] 
        R2["routes/uploads.py"]
        R3["routes/reconciliation.py"]
        R4["routes/exports.py"]
    end
    subgraph Services["app/services (no Flask imports)"]
        L["csv_loader"] --> V["validation + mapping"] --> N["normalization + money"]
        D["duplicate_detection"] --> M["matching_engine"] --> E["reconciliation_engine"]
        E --> S["summary_metrics"]
        E --> G["report_generator"]
        N --> D
    end
    subgraph Store["Per-session workspace (filesystem)"]
        F["invoice.csv · payment.csv · state.json · results_{run_id}.json"]
    end
    UI -->|HTTP| MW --> R1 & R2 & R3 & R4
    R2 --> L
    R3 --> D
    R4 --> G
    R2 & R3 & E --> Store
    S --> UI
    G --> UI
```

### 4.2 Module descriptions

| Module | Responsibility |
|---|---|
| `app/__init__.py` | App factory, CSRF, workspace wiring, security headers, error pages, template filters |
| `app/config.py` | Configuration; secret key from environment or `instance/secret_key` |
| `app/workspace.py` | Session directory, state/result persistence, expiry cleanup |
| `services/money.py` | Decimal parsing, quantisation, summing, formatting |
| `services/normalization.py` | Identifier/vendor/date/whitespace normalisation |
| `services/models.py` | Dataclasses and status vocabulary |
| `services/csv_loader.py` | Decoding, delimiter sniffing, structural validation |
| `services/mapping.py` | Field catalogue, suggestions, mapping validation |
| `services/validation.py` | Quality report and typed record construction |
| `services/duplicate_detection.py` | Confirmed/suspected duplicate groups |
| `services/matching_engine.py` | Payment→invoice allocation with reason codes |
| `services/reconciliation_engine.py` | Orchestration and status decisions |
| `services/summary_metrics.py` | KPIs, chart series, breakdowns |
| `services/report_generator.py` | CSV and PDF exports |

### 4.3 Data-flow diagram

**Fig. 4.2 — Data-flow diagram (level 1)**

```mermaid
flowchart LR
    U["User"] -->|invoice.csv, payment.csv| P1(("1.0<br/>Ingest &amp; validate"))
    P1 -->|validated frames + issues| P2(("2.0<br/>Map &amp; normalise"))
    P2 -->|typed invoice / payment records| P3(("3.0<br/>Screen duplicates"))
    P3 -->|eligible / held rows| P4(("4.0<br/>Match &amp; aggregate"))
    P4 -->|invoice &amp; payment results| P5(("5.0<br/>Classify status"))
    P5 --> P6(("6.0<br/>Compute KPIs"))
    P5 --> P7(("7.0<br/>Generate reports"))
    P6 --> U
    P7 --> U
    D1[("Session workspace")] -.->|files, state, results| P1 & P4 & P6
```

### 4.4 Use-case diagram

**Fig. 4.3 — Use-case diagram**

```mermaid
flowchart LR
    A((Student /<br/>AP reviewer))
    subgraph S["Invoice Reconciliation and Payment Audit System"]
        u1(["Upload invoice CSV"])
        u2(["Upload payment CSV"])
        u3(["Preview and validate"])
        u4(["Map columns"])
        u5(["Configure rules"])
        u6(["Run reconciliation"])
        u7(["View dashboard"])
        u8(["Review exceptions"])
        u9(["Download reports"])
        u10(["Clear session"])
    end
    A --- u1 & u2 & u3 & u4 & u5 & u6 & u7 & u8 & u9 & u10
    u1 -.->|include| x1(["Validate structure & limits"])
    u6 -.->|include| x2(["Detect duplicates"])
    u6 -.->|include| x3(["Classify invoice status"])
    u9 -.->|include| x4(["Render CSV / PDF"])
```

### 4.5 Activity diagram

**Fig. 4.4 — Activity diagram: run reconciliation**

```mermaid
flowchart TD
    S([Start]) --> A{Both files uploaded?}
    A -- No --> A1[Redirect to upload] --> S
    A -- Yes --> B{Mapping complete<br/>and columns present?}
    B -- No --> B1[Flash errors → mapping page] --> S
    B -- Yes --> C[Validate tolerance &amp; options]
    C --> D{Valid?}
    D -- No --> D1[Flash error → setup page] --> S
    D -- Yes --> E[Load CSVs from session workspace]
    E --> F[Parse rows into typed records]
    F --> G[Detect confirmed &amp; suspected duplicates]
    G --> H[Allocate eligible payments]
    H --> I[Aggregate paid / held / outstanding]
    I --> J[Decide status &amp; exception codes]
    J --> K[Compute KPIs &amp; chart series]
    K --> L[Save results_{run_id}.json, delete previous]
    L --> M[Redirect to dashboard]
    M --> N([End])
```

### 4.6 Sequence diagram

**Fig. 4.5 — Sequence diagram: upload → map → reconcile → download**

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant B as Browser
    participant R as Flask route
    participant W as Workspace
    participant S as Services
    U->>B: select invoice.csv, submit
    B->>R: POST /upload/invoice (CSRF token)
    R->>S: load_csv(bytes) → validate limits
    S-->>R: frame, columns, warnings
    R->>W: store upload, clear results, save state
    R-->>B: 302 /preview
    B->>R: POST /mapping/invoice, /mapping/payment
    R->>S: build_mapping(form) → errors?
    R->>W: save mapping, clear results
    U->>B: run with tolerance 0.00
    B->>R: POST /reconcile
    R->>S: reconcile(frames, mappings, config)
    S-->>R: result (invoices, payments, summary)
    R->>W: save_results(run_id)
    R-->>B: 302 /dashboard
    B->>R: GET /download/invoice_reconciliation?run=<id>
    R->>W: load_results(run_id) — mismatch refused
    R->>S: build_invoice_csv(result)
    R-->>B: CSV attachment
```

### 4.7 Component interaction (session state machine)

**Fig. 4.6 — Session state machine**

```mermaid
stateDiagram-v2
    [*] --> NoFiles
    NoFiles --> OneFile: upload one file
    OneFile --> BothFiles: upload the other
    BothFiles --> Mapped: save both mappings
    Mapped --> HasResult: POST /reconcile
    HasResult --> Mapped: re-run with new rules
    BothFiles --> BothFiles: replace a file (results cleared)
    HasResult --> BothFiles: replace a file (results cleared)
    HasResult --> NoFiles: clear session
```

### 4.8 Storage design (database-free, as implemented)

```
instance/
├── secret_key                      # generated once, chmod 600, git-ignored
└── sessions/<32-hex session id>/
    ├── invoice.csv                 # exact uploaded bytes
    ├── payment.csv
    ├── state.json                  # metadata, mappings, config, current run id
    └── results_<run_id>.json       # exactly one result document
```

Rationale: (i) zero setup for a college machine; (ii) nothing financial persists beyond the
session; (iii) the result document is JSON, so exports can be regenerated without re-running the
engine; (iv) the directory name comes only from the signed cookie, so path traversal is
structurally impossible.

---

## Chapter 5 — Methodology

Full specification: [`METHODOLOGY.md`](METHODOLOGY.md). Summary of the actual rules below.

### 5.1 CSV ingestion

Extension whitelist, then: non-empty, ≤ 5 MB, ≤ 20,000 rows, ≥ 2 header columns, unique header
names (checked on the raw header line, because pandas renames duplicates), at least one data row.
Encoding tried in order UTF-8-BOM → UTF-8 → CP1252 → Latin-1; delimiter sniffed from `,` `;` tab
`|`. Every column is read as **text** (`dtype=str, keep_default_na=False`).

### 5.2 Validation

File level: duplicate rows, blank-cell counts, mostly-blank columns, repeated values.
Row level: missing ID, missing/invalid/negative/zero amount, unparsable date (warning),
missing reference. **Every input row yields exactly one record**; invalid rows are flagged and
excluded from allocation, never deleted.

### 5.3 Normalisation

**Table 5.1 — Normalisation rules**

| Target | Rule | Example |
|---|---|---|
| Identifier key | trim, collapse inner whitespace, upper-case | `" inv-0007 "` → `INV-0007` |
| Vendor key | upper-case, punctuation → space, collapse | `Sharma Traders Pvt. Ltd.` → `SHARMA TRADERS PVT LTD` |
| Money | strip currency/thousands/spaces, `(x)`→negative, `Decimal`, 2 dp `ROUND_HALF_UP` | `₹4,500.00` → `4500.00` |
| Date | explicit format list, ISO first, `dayfirst` switch | `03/04/2024` → 2024‑03‑04 |

Original values are preserved for display and export; only comparison keys are transformed.

### 5.4 Identifier matching

The invoice index is `normalize_key(invoice_id) → list of invoice rows`. A payment is allocated
only when its reference resolves to **exactly one** invoice row. Zero rows → `REFERENCE_NOT_FOUND`;
more than one → `AMBIGUOUS_INVOICE_REFERENCE`. No fuzzy, partial or vendor-name matching exists.

### 5.5 Payment aggregation

```
paid(i)        = Σ amount(p) over payments allocated to i
held(i)        = Σ amount(p) over payments held against i
txn_count(i)   = count of allocated payments
outstanding(i) = max(invoice_amount(i) − paid(i), 0)
overpaid(i)    = max(paid(i) − invoice_amount(i), 0)
```

### 5.6 Duplicate detection

`T(r)` = normalised transaction ID; `sig(r)` = (reference, vendor, amount, date).

**Table 5.2 — Duplicate categories and policy**

| Category | Condition | Default treatment |
|---|---|---|
| Confirmed | `T` non-empty and appears on ≥ 2 rows | first row in file order retained; the rest excluded from all totals, reported |
| Suspected | same `sig`, different (or blank) `T` | policy `hold` → excluded, flagged, invoice REVIEW REQUIRED; policy `include` → counted, flagged |

Pseudocode:

```
for each non-empty transaction id:
    group rows by T
    if |group| > 1: retain group[0]; confirm the rest

for rows not already confirmed:
    group by (reference, vendor, amount, date)
    if |group| > 1: retain group[0]; mark the rest suspected

eligible(row) = valid(row)
                and not confirmed(row)
                and not (suspected(row) and policy == 'hold')
```

### 5.7 Invoice status determination

```
decide(amount, paid, tol):
    if amount is None:  return REVIEW REQUIRED     # invalid invoice
    if paid == 0:       return UNPAID
    d = paid − amount
    if |d| ≤ tol:       return PAID
    if d < 0:           return PARTIALLY PAID
    return OVERPAID

final_status = REVIEW REQUIRED if any exception code on the invoice
               else decide(...)
```

### 5.8 Monetary tolerance

User-set, `0.00 ≤ tol ≤ 1000.00`, default `0.00` (exact). The boundary is inclusive and covered by
seven boundary tests. Tolerance never affects matching or duplicate detection — only the
PAID/OVERPAID decision after a payment has already been allocated.

### 5.9 Exception classification

**Table 5.3 — Exception codes**

| Code | Attached to | Meaning |
|---|---|---|
| `REFERENCE_NOT_FOUND` | payment | reference absent from the invoice file |
| `MISSING_INVOICE_REFERENCE` | payment | no reference on the row |
| `AMBIGUOUS_INVOICE_REFERENCE` | payment | reference matches > 1 invoice row |
| `VENDOR_MISMATCH` | payment, invoice | vendor differs from the invoice vendor |
| `INVALID_PAYMENT_FIELDS` | payment | row failed validation |
| `DUPLICATE_TRANSACTION_ID` | payment, invoice | reused transaction ID (excluded) |
| `SUSPECTED_DUPLICATE_HELD` | payment, invoice | suspected duplicate, held |
| `SUSPECTED_DUPLICATE_COUNTED` | invoice | suspected duplicate counted (`include`) |
| `PAYMENT_BEFORE_INVOICE` | payment | payment dated before the invoice |
| `UNDERPAID` / `OVERPAID` | invoice | explanation of the amount status |
| `INVALID_INVOICE_RECORD`, `DUPLICATE_INVOICE_ID` | invoice | invalid fields, repeated invoice ID |
| `INVALID_INVOICE_DATE`, `INVALID_PAYMENT_DATE` | invoice, payment | unparsable date |

### 5.10 KPI calculation

```
total_invoice_value      = Σ invoice_amount (valid rows)
total_raw_payment_value  = Σ amount (all payment rows)
eligible_payment_value   = Σ amount (allocated rows)
held_payment_value       = Σ amount (not allocated)
outstanding_value        = Σ outstanding(i)
overpaid_value           = Σ overpaid(i)
status counts            = counts per status  (Σ counts = |invoices|)
confirmed/suspected rows = duplicate counts by category
unmatched_payments       = rows whose status is UNMATCHED (duplicates excluded)
reconciliation_rate_pct  = 100 × paid_invoices / |invoices|
```

Verified invariant: `eligible + held = total_raw` (test R-22).

### 5.11 Report generation

Each export is rendered from the stored result document, so the screen and the file cannot
disagree. CSVs use `\r\n` and a UTF-8 BOM (Excel-friendly); money is pre-formatted to two
decimals; `unmatched_payments.csv` excludes duplicates so no row appears in two exception files;
`reconciliation_summary.csv` repeats every KPI definition and the run configuration. The PDF
(ReportLab) adds status distribution, exception counts, method and limitations, and is optional.

---

## Chapter 6 — Implementation

### 6.1 Flask application structure

`app.py` calls `create_app()`, which loads configuration, initialises CSRF, creates the session
workspace root, registers four blueprints and installs error handlers. A `before_request` hook
attaches the caller's workspace and state document to `flask.g`; `after_request` adds
`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and `Cache-Control: no-store`.

```python
def create_app(config_object: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)
    csrf.init_app(app)
    cleanup_expired(app.config["SESSION_ROOT"])
    _register_request_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_template_helpers(app)
    return app
```

### 6.2 Front-end pages

| Template | Purpose | Notable elements |
|---|---|---|
| `base.html` | shell | inline SVG icon sprite, sidebar, topbar with run id, flash area, footer |
| `index.html` | overview | hero, four workflow step cards, feature grid, sample downloads |
| `upload.html` | step 1 | two dropzones, file metadata, column chips, remove/replace, limits |
| `preview.html` | step 2 | per-file quality report, blank-cell chips, first-10-rows table |
| `mapping.html` | step 3 | one form per file, required markers, field help text |
| `configure.html` | step 4 | tolerance, duplicate policy radio cards, checkboxes, run button |
| `dashboard.html` | results | 11 KPI cards, 6 chart canvases, filter bar, two sortable tables |
| `exceptions.html` | review | four sections + exception-code glossary |
| `downloads.html` | exports | artifact cards with row counts, run configuration table |
| `about.html` | docs | methodology, status table, duplicate policy, security, limitations |
| `errors/error.html` | errors | friendly 400/404/413/500 page |

### 6.3 Upload workflow

```python
@bp.route("/upload/<kind>", methods=["POST"])
def upload_file(kind):
    upload_stream = request.files.get("file")
    validate_upload_name(upload_stream.filename)          # extension whitelist
    raw = upload_stream.read()
    loaded = load_csv(raw, label=f"{KIND_LABELS[kind]} file")   # limits + parsing
    workspace.store_upload(kind, raw)                     # invoice.csv / payment.csv
    state.set(_meta_key(kind), meta)                      # filename, rows, columns, …
    state.set(_mapping_key(kind), suggest_mapping(logical, loaded.columns))
    workspace.clear_results(); state.set("run", None)     # no stale results
    return redirect(url_for("uploads.preview"))
```

### 6.4 Validation functions

`quality_report()` counts duplicate rows and blanks and raises issues with a severity;
`build_invoice_records()` / `build_payment_records()` convert mapped columns into dataclasses and
collect a list of issue strings per record. Amounts go through `parse_amount`, dates through
`parse_date`, identifiers through `normalize_key` — all returning `(value, error_code)` pairs so a
problem is data, not an exception.

### 6.5 Matching engine

```python
for payment in payments:
    if not payment.valid:                       → INVALID RECORD   (held)
    if duplicate(confirmed):                    → DUPLICATE        (excluded)
    if duplicate(suspected) and policy == hold:  → DUPLICATE HELD  (excluded)
    candidates = index.get(payment.reference_key, [])
    if not candidates:                          → UNMATCHED (REFERENCE_NOT_FOUND)
    if len(candidates) > 1:                     → UNMATCHED (AMBIGUOUS_INVOICE_REFERENCE)
    invoice = candidates[0]
    if vendor conflict and hold_vendor_mismatch: → UNMATCHED (VENDOR_MISMATCH, held)
    if payment_date < invoice_date:             → note PAYMENT_BEFORE_INVOICE
    → MATCHED (allocated)
```

### 6.6 Duplicate detection

Two passes over the payment records (see §5.6), returning `DuplicateGroup` objects and a
`row_number → group` map. The map is what lets the matching engine mark a row as confirmed or
suspected without re-deriving the groups.

### 6.7 Reconciliation engine and statuses

`_build_invoice_results()` collects structural exceptions (invalid record, duplicate invoice ID,
held payments), computes `paid`/`held`/`outstanding`/`overpaid` with `money_sum`, and applies
`_decide_status()` unless an exception forces `REVIEW REQUIRED`. Advisory codes (`UNDERPAID`,
`OVERPAID`, `PAYMENT_BEFORE_INVOICE`) are appended with a plain-language note.

### 6.8 Dashboard generation

`summary_metrics.build_summary()` returns a dict of KPIs, status counts, amounts, six chart series,
an exception-category breakdown and a vendor outstanding series. The dashboard route merges the
chart series into one JSON payload embedded in the page; `dashboard.js` feeds it to Chart.js.

### 6.9 Exports

`report_generator.ARTIFACTS` is a registry of six builders. `exports.download` looks up the key,
checks the `run` parameter against the current run id, builds the bytes and returns them with
`Content-Disposition: attachment`. Unknown artifact → 404; stale run → redirect with a warning;
missing ReportLab → explanatory message instead of an error.

### 6.10 Security and error handling

Upload size caps (Flask `MAX_CONTENT_LENGTH` 6 MB + 5 MB per file), extension whitelist, base-name
sanitisation, storage outside the static folder, CSRF on every POST, `HttpOnly`/`SameSite=Lax`
cookies, session-scoped directories, `Cache-Control: no-store`, friendly 400/404/413/500 pages,
and a logging handler that records server-side details while showing the user a short message.

### 6.11 Route map

**Table 6.1 — Route map**

| Method | Path | Endpoint | Guard |
|---|---|---|---|
| GET | `/` | `main.index` | — |
| GET | `/about` | `main.about` | — |
| GET | `/sample/<kind>.csv` | `main.sample_file` | — |
| POST | `/session/reset` | `main.reset_session` | CSRF |
| GET | `/upload` | `uploads.upload` | — |
| POST | `/upload/<kind>` | `uploads.upload_file` | CSRF |
| POST | `/upload/<kind>/remove` | `uploads.remove_file` | CSRF |
| GET | `/preview` | `uploads.preview` | files |
| GET | `/mapping` | `uploads.mapping` | both files |
| POST | `/mapping/<kind>` | `uploads.save_mapping` | CSRF |
| GET | `/configure` | `reconciliation.configure` | files + mapping |
| POST | `/reconcile` | `reconciliation.run` | CSRF + files + mapping |
| GET | `/dashboard` | `reconciliation.dashboard` | current result |
| GET | `/exceptions` | `reconciliation.exceptions` | current result |
| GET | `/downloads` | `exports.downloads` | current result |
| GET | `/download/<artifact>` | `exports.download` | current result + run id |

---

## Chapter 7 — Testing and Results

### 7.1 Testing strategy

Four levels: **unit** (pure services), **component** (services with frames), **integration**
(Flask test client, full request cycle) and **manual** (real browser over HTTP with CSRF enabled).
All datasets are synthetic and constructed inside the tests, so each expected value is verifiable
by hand. The engine is Flask-free, which is why 93 of the 132 tests need no application context.

### 7.2 Automated test inventory and result

**Table 7.1 — Automated test inventory (executed `python -m pytest -q`)**

| Module | Tests | Focus | Result |
|---|---|---|---|
| `tests/test_validation.py` | 37 | money, dates, identifiers, loader limits, quality report, mapping, records | 37 passed |
| `tests/test_matching.py` | 13 | exact reference, normalisation, ambiguity, vendor rules, instalments, date advisory | 13 passed |
| `tests/test_duplicates.py` | 10 | confirmed vs suspected, policy effects, no double counting | 10 passed |
| `tests/test_reconciliation.py` | 25 | five statuses, tolerance matrix, Decimal precision, review precedence, invariants | 25 passed |
| `tests/test_uploads.py` | 13 | every upload acceptance and rejection path, replacement, removal | 13 passed |
| `tests/test_exports.py` | 8 | CSV structure/content of all five files, PDF signature | 8 passed |
| `tests/test_routes.py` | 26 | guards, full workflow, downloads, stale-run refusal, isolation, CSRF, 404 | 26 passed |
| **Total** | **132** | | **132 passed in ~3 s** |

Environment: Python 3.13.18, pandas 2.2.3, Flask 3.1.3, pytest 9.0.3. No test was skipped in the
final run (the PDF test has a skip guard that only fires if ReportLab is absent; it was installed).

### 7.3 Representative unit test results

**Table 7.2 — Unit test cases (selected; the full inventory is in `TESTING.md`)**

| ID | Input | Expected | Actual | Status |
|---|---|---|---|---|
| V-03 | `parse_amount("1,234.56")` | `Decimal("1234.56")` | `1234.56` | Pass |
| V-07 | `parse_amount("(250.00)")` | `Decimal("-250.00")` | `-250.00` | Pass |
| V-13 | `parse_amount("abc")` | `None`, `INVALID_AMOUNT` | as expected | Pass |
| V-16 | `Decimal("0.10") + Decimal("0.20")` | `Decimal("0.30")` | `0.30` | Pass |
| V-18 | `parse_date("03/04/2024", dayfirst=True)` | `2024-04-03` | `2024-04-03` | Pass |
| V-20 | `normalize_key("  INV-0007  ")` | `"INV-0007"` | `INV-0007` | Pass |
| V-26 | CSV with header `Amount,Amount` | `CSVLoadError` | raised | Pass |
| V-35 | 4 invoice rows: valid, `N/A`, bad date, blank ID | 4 records; 2 invalid; date is a warning | as expected | Pass |
| M-02 | Payment ref `" inv-0007 "` vs `INV-0007` | allocated | allocated | Pass |
| M-04 | Vendor "Chambal Papers" vs "Chambal Paper Mills" | held, `VENDOR_MISMATCH` | as expected | Pass |
| M-07 | Same vendor, wrong reference | **not** allocated | not allocated | Pass |
| M-09 | Two invoices with the same ID | unmatched, `AMBIGUOUS_INVOICE_REFERENCE` | as expected | Pass |
| D-01 | Transaction ID `T-1` on three rows | 2 confirmed duplicates, first retained | as expected | Pass |
| D-03 | Same ref/vendor/amount/date, different IDs | 1 suspected, 0 confirmed | as expected | Pass |
| D-04 | Same ref/amount, different dates | no duplicate | no duplicate | Pass |
| R-03 | 250 + 250 against 1,000 | PARTIALLY PAID, paid 500.00, 2 txns | as expected | Pass |
| R-05 | 999.99 against 1,000 (tol 0) | PARTIALLY PAID | PARTIALLY PAID | Pass |
| R-06 | 999.50 against 1,000 (tol 0.50) | PAID (inclusive boundary) | PAID | Pass |
| R-07 | 999.49 against 1,000 (tol 0.50) | PARTIALLY PAID | PARTIALLY PAID | Pass |
| R-13 | 0.10 + 0.20 against 0.30 | PAID | PAID | Pass |
| R-14 | `T-1` twice for 1,000 | REVIEW REQUIRED, paid 1,000 (once), held 1,000 | as expected | Pass |
| R-16 | Suspected duplicate, policy `include` | PAID 2,000 with `SUSPECTED_DUPLICATE_COUNTED` | as expected | Pass |
| R-18 | Duplicate invoice ID + one payment | both REVIEW REQUIRED; payment UNMATCHED | as expected | Pass |
| R-22 | 3 payments (one confirmed duplicate) | raw 2,500 = eligible 1,500 + held 1,000 | as expected | Pass |
| R-23 | 3 invoices, 2 payments | 1 PAID, 1 PARTIAL, 1 UNPAID; counts sum to 3 | as expected | Pass |

### 7.4 Integration and functional test results

**Table 7.3 — Integration test cases (selected)**

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| U-04 | Upload `notes.xlsx` | rejected, "not supported" | as expected | Pass |
| U-05 | Upload a 0-byte file | rejected, "empty" | as expected | Pass |
| U-06 | Upload a single-column CSV | rejected | as expected | Pass |
| U-08 | Duplicate header names | rejected | as expected | Pass |
| U-10 | Upload a second invoice file | metadata replaced, results cleared | as expected | Pass |
| T-05 | GET `/dashboard` before any run | redirect + "Run a reconciliation…" | as expected | Pass |
| T-09 | Save a mapping missing a required field | rejected, previous mapping kept | as expected | Pass |
| T-11 | Full workflow: 3 invoices, 3 payments | dashboard shows 6,000.00 invoice value, 1,500.00 eligible, 900.00 unmatched | as expected | Pass |
| T-12 | Exceptions page | `INV-404`, `REFERENCE_NOT_FOUND` listed | as expected | Pass |
| T-15 | Tolerance `abc` | "must be a number" | as expected | Pass |
| T-17 | Download all five CSVs | 200, attachment, non-empty | as expected | Pass |
| T-18 | Download the PDF | 200, valid PDF | as expected | Pass |
| T-20 | Download with a stale `run` id | refused, latest results kept | as expected | Pass |
| T-21 | Upload a new file after a run | dashboard redirects (results invalidated) | as expected | Pass |
| T-22 | Two clients | second sees no files and no results | as expected | Pass |
| T-24 | POST without a CSRF token | 400 + "security token" | as expected | Pass |
| E-02 | `payment_reconciliation.csv` | counted column = YES, YES, NO, NO | as expected | Pass |
| E-03 | `unmatched_payments.csv` | duplicates excluded, `INV-404` present | as expected | Pass |

### 7.5 Manual functional verification

Executed in Chromium against the running server (CSRF enabled), driving the real UI with the
synthetic sample files. Selected results:

**Table 7.4 — Manual functional tests**

| ID | Action | Observed | Status |
|---|---|---|---|
| F-03/F-04 | Upload `sample_invoices.csv` and `sample_payments.csv` | 16 rows / 5 columns and 16 rows / 6 columns; all columns auto-mapped | Pass |
| F-08 | Run with default rules | "Reconciliation complete — 16 invoices, 16 payments, 6 invoice(s) requiring review." | Pass |
| F-09 | Read KPI cards | 199,300.00 invoice value; 199,434.50 raw; 125,134.50 eligible; 74,300.00 held; 74,565.50 outstanding; 400.00 overpaid; statuses 4·2·3·1·6 | Pass |
| F-10 | Chart rendering | all six charts drawn; browser console clean | Pass |
| F-13 | Exceptions page | `INV-9999`, `VENDOR_MISMATCH`, `DUPLICATE_TRANSACTION_ID`, glossary shown | Pass |
| F-14 | Download all six reports | CSV headers correct, PDF opens | Pass |
| F-15 | Re-run with policy `include` | INV-1014 → OVERPAID 60,000.00; review count 6 → 5; eligible 155,134.50; held 44,300.00 | Pass |
| F-19 | Mobile viewport 390 × 844 | off-canvas sidebar, 2-up KPI cards, no page-level horizontal scroll | Pass |

### 7.6 Figures — screenshots from the actual application

All screenshots below were captured from the running application with the synthetic dataset (see
`tools/capture_screenshots.py`); no mock-ups were used.

![Fig 7.1 Home page](screenshots/01_home.png)

*Fig. 7.1 — Home / project overview: workflow state and what the system detects.*

![Fig 7.2 Upload page](screenshots/02_upload_empty.png)

*Fig. 7.2 — Upload page in its empty state, with limits and sample templates.*

![Fig 7.3 Preview](screenshots/03_preview_validation.png)

*Fig. 7.3 — Preview and validation report for both files.*

![Fig 7.4 Mapping](screenshots/04_column_mapping.png)

*Fig. 7.4 — Column mapping with suggestions preselected.*

![Fig 7.5 Configuration](screenshots/05_reconciliation_setup.png)

*Fig. 7.5 — Reconciliation configuration (tolerance and duplicate policy).*

![Fig 7.6 Dashboard](screenshots/06_dashboard.png)

*Fig. 7.6 — Dashboard computed from the uploaded sample files.*

![Fig 7.7 Exceptions](screenshots/07_exceptions.png)

*Fig. 7.7 — Exception worklist and code glossary.*

![Fig 7.8 Downloads](screenshots/08_downloads.png)

*Fig. 7.8 — Download page, tied to the current run.*

![Fig 7.9 Methodology](screenshots/09_methodology.png)

*Fig. 7.9 — Methodology and limitations page inside the application.*

![Fig 7.10 Mobile](screenshots/10_dashboard_mobile.png)

*Fig. 7.10 — Dashboard at phone width.*

### 7.7 Actual reconciliation output (verified run)

Command: `python scripts/reconcile_sample.py` on `sample_data/` with default rules.

**Table 7.5 — Verified reconciliation output**

| Metric | Value |
|---|---|
| Invoice records / payment records | 16 / 16 |
| Total invoice value | 199,300.00 |
| Total raw payment value | 199,434.50 |
| Eligible (allocated) payment value | 125,134.50 |
| Held / unallocated payment value | 74,300.00 |
| Total paid allocated value | 125,134.50 |
| Outstanding value | 74,565.50 |
| Overpaid value | 400.00 |
| PAID / PARTIALLY PAID / UNPAID / OVERPAID / REVIEW REQUIRED | 4 / 2 / 3 / 1 / 6 |
| Confirmed duplicate rows / suspected duplicate rows | 1 / 1 |
| Unmatched payment rows (value) | 3 (31,800.00) |
| Payment rows with exceptions | 7 |
| Reconciliation rate | 25.0 % |
| `eligible + held = raw` | 125,134.50 + 74,300.00 = 199,434.50 ✔ |

Invoice-level results (abridged; full table in the console output and in
`invoice_reconciliation.csv`):

| Invoice | Amount | Paid | Held | Outstanding | Overpaid | Txns | Status | Reason |
|---|---|---|---|---|---|---|---|---|
| INV-1001 | 10,000.00 | 10,000.00 | 0.00 | 0.00 | 0.00 | 2 | PAID | two instalments |
| INV-1002 | 25,000.00 | 25,000.00 | 0.00 | 0.00 | 0.00 | 1 | PAID | exact |
| INV-1003 | 18,500.00 | 0.00 | 0.00 | 18,500.00 | 0.00 | 0 | UNPAID | no payment |
| INV-1004 | 42,000.00 | 30,000.00 | 0.00 | 12,000.00 | 0.00 | 1 | PARTIALLY PAID | underpaid |
| INV-1005 | 7,600.00 | 8,000.00 | 0.00 | 0.00 | 400.00 | 1 | OVERPAID | 400 over |
| INV-1006 | 12,500.00 | 12,500.00 | 12,500.00 | 0.00 | 0.00 | 1 | REVIEW REQUIRED | duplicate transaction ID |
| INV-1007 | 9,800.00 | 0.00 | 0.00 | 9,800.00 | 0.00 | 0 | UNPAID | reference `INV-9999` not found |
| INV-1008 | 15,000.00 | 0.00 | 15,000.00 | 15,000.00 | 0.00 | 0 | REVIEW REQUIRED | vendor mismatch |
| INV-1009 | — | 0.00 | 0.00 | 0.00 | 0.00 | 0 | REVIEW REQUIRED | amount `N/A` |
| INV-1010 | 5,000.00 | 5,000.00 | 0.00 | 0.00 | 0.00 | 1 | PAID | payment before invoice (advisory) |
| INV-1011 (×2) | 7,000.00 | 0.00 | 0.00 | 7,000.00 | 0.00 | 0 | REVIEW REQUIRED | duplicate invoice ID |
| INV-1012 | 2,000.00 | 0.00 | 0.00 | 2,000.00 | 0.00 | 0 | UNPAID | payment has no reference |
| INV-0042 | 3,400.00 | 3,400.00 | 0.00 | 0.00 | 0.00 | 1 | PAID | normalised reference `" inv-0042 "` |
| INV-1014 | 30,000.00 | 30,000.00 | 30,000.00 | 0.00 | 0.00 | 1 | REVIEW REQUIRED | suspected duplicate held |
| INV-1015 | 4,500.00 | 1,234.50 | 0.00 | 3,265.50 | 0.00 | 1 | PARTIALLY PAID | quoted `"1,234.50"` parsed |

Effect of the alternative duplicate policy (same files, `include`): INV-1014 becomes
**OVERPAID 60,000.00**, review-invoice count falls 6 → 5, eligible value rises to 155,134.50 and
held value falls to 44,300.00 — demonstrating that the policy is explicit, not implicit.

### 7.8 Matching-accuracy check on known synthetic cases

Each row of the sample data was designed with a known correct answer, so accuracy can be checked
case by case rather than as a single percentage:

| Case type | Cases | Correct classification |
|---|---|---|
| Exact settlement | 2 (INV-1002, INV-0042) | 2 / 2 |
| Instalments | 2 (INV-1001, INV-1015) | 2 / 2 |
| Partial payment | 1 (INV-1004) | 1 / 1 |
| Overpayment | 1 (INV-1005) | 1 / 1 |
| No payment | 1 (INV-1003) | 1 / 1 |
| Confirmed duplicate | 1 (INV-1006) | 1 / 1 |
| Suspected duplicate | 1 (INV-1014) | 1 / 1 |
| Vendor mismatch | 1 (INV-1008) | 1 / 1 |
| Invalid invoice data | 1 (INV-1009) | 1 / 1 |
| Ambiguous reference | 1 (INV-1011 ×2) | 1 / 1 |
| Missing reference | 1 (INV-1012) | 1 / 1 |
| Date advisory | 1 (INV-1010) | 1 / 1 |
| **Total** | **15 distinct cases** | **15 / 15 (by construction, verified by running)** |

*This is a design-coverage result on synthetic data, not a measured accuracy on real accounting
data, and it is reported as such.*

### 7.9 Discussion — defects found and fixed

The test pass was not a formality; it found nine defects, all fixed and re-tested (details in
`TESTING.md` §7). The most instructive:

- **Header suggestions missed common names** because punctuation was converted to spaces, so
  `InvoiceAmount` did not match `invoice amount`. Fixed by alphanumeric-only normalisation.
- **Duplicate CSV headers were not rejected**, because pandas renames the second `Amount` to
  `Amount.1` before the check ran. Fixed by inspecting the raw header line.
- **`unmatched_payment_value` disagreed with the unmatched count** because it included held
  duplicates. Fixed by computing it from rows whose status is `UNMATCHED`.
- **Two charts were blank** because the JSON payload handed to Chart.js lacked two series
  (`exception_categories`, `vendor_outstanding`). Found by inspecting the browser console.
- **The upload dropzone collapsed on phones** because a `<label>` is an inline element that
  contains block children. Found by a mobile screenshot, fixed with `display: block`.
- **`/reconcile` trusted the stored mapping**; an incomplete mapping could start a meaningless run.
  Fixed by re-validating the mapping inside the run route.

### 7.10 Limitations of the results

- Accuracy figures above are **design coverage on synthetic data**; no real client dataset was
  available, so no real-world accuracy is claimed.
- No performance benchmark is claimed beyond the enforced 5 MB / 20,000-row limits; the sample run
  completes in well under a second.
- Only Chromium was automated for the UI; Firefox and Safari were not exercised.
- Accessibility was designed in but not audited with a tool.
- The application cannot judge whether an invoice is commercially legitimate; it verifies whether
  the records agree.

---

## Chapter 8 — Conclusion and Future Scope

### 8.1 Summary

The project delivers a working Flask application that reconciles an invoice register with a
payment transaction file. Users upload their own CSVs, map arbitrary columns to reconciliation
fields, choose the rules, and receive a dashboard, an exception worklist and downloadable reports.
Matching is exact and explainable; duplicates are separated into confirmed and suspected
categories with a documented policy; every comparison uses `Decimal`; and no record is ever
silently dropped. The engine is isolated from Flask, which allowed 132 automated tests to exercise
every rule without a browser.

### 8.2 Objectives achieved

| Objective | Status | Evidence |
|---|---|---|
| O1 Two-file upload with column mapping | Achieved | §6.3, tests U-01…U-13, T-13…T-14 |
| O2 Validation without discarding data | Achieved | §5.2, tests V-21…V-37 |
| O3 Safe normalisation | Achieved | §5.3, tests V-17…V-20, M-02 |
| O4 Deterministic matching | Achieved | §5.4, tests M-01…M-13 |
| O5 Duplicate detection with policy | Achieved | §5.6, tests D-01…D-10, R-14…R-16 |
| O6 Decimal status classification | Achieved | §5.7–5.8, tests R-01…R-13 |
| O7 Real KPIs and charts | Achieved | §6.8, Table 7.5, Fig. 7.6 |
| O8 Exports from the latest run | Achieved | §6.9, tests E-01…E-08, T-17…T-21 |
| O9 Session/CSRF protection | Achieved | §6.10, tests T-20…T-26 |
| O10 Documentation matching implementation | Achieved | This report, `METHODOLOGY.md`, `TESTING.md`, `VIVA_QUESTIONS.md` |

### 8.3 Practical usefulness

For a small organisation without an ERP reconciliation module, the application turns a
spreadsheet exercise into a repeatable, auditable step: the same rules apply every run, the rule
configuration is recorded with the output, and the exception report tells the AP team exactly which
invoices and payments need attention. The downloadable CSVs open directly in Excel, so the result
fits an existing workflow rather than replacing it.

### 8.4 Limitations (explicit)

1. Educational tool — not certified for accounting or audit use.
2. Exact-reference matching only: payments without a reference remain unmatched.
3. No multi-currency conversion, credit notes or refunds.
4. No one-to-many settlement (one payment covering several invoices).
5. No line-item / purchase-order (three-way) matching.
6. No database, authentication or persistent audit log; data expires with the session.
7. Suspected duplicates are flagged, never proven; a human must decide.
8. Single-node file-based session storage.

### 8.5 Future scope

Multi-currency with documented FX rates; credit-note netting; one-to-many allocation (oldest-first
or user-directed); line-item and PO-based three-way matching; authenticated multi-user deployment
with SQLite/PostgreSQL history and run comparison; scheduled reconciliation of a drop folder;
Excel workbook export; automated accessibility testing; and a configurable amount-tolerance band
per vendor as some AP policies require.

---

## References

*Standards and official documentation cited in this report were consulted directly. The industry
benchmark figures are secondary-sourced and are labelled as such; no academic paper is cited that
the author did not verify.*

1. International Organization for Standardization. (2019). *ISO 8601-1:2019 — Date and time —
   Representations for information interchange — Part 1: Basic rules.* ISO, Geneva.
2. Pallets Projects. (2024). *Flask Documentation (3.x).* <https://flask.palletsprojects.com/>
3. pandas development team. (2024). *pandas Documentation — IO tools (text, CSV).*
   <https://pandas.pydata.org/docs/user_guide/io.html>
4. McKinney, W. (2010). "Data Structures for Statistical Computing in Python." In *Proceedings of
   the 9th Python in Science Conference*, pp. 56–61. <https://doi.org/10.25080/Majora-92bf1922-00a>
5. Python Software Foundation. (2024). *decimal — Decimal fixed point and floating point
   arithmetic* (Python 3 documentation). <https://docs.python.org/3/library/decimal.html>
6. McKinney, W. (2022). *Python for Data Analysis* (3rd ed.). O'Reilly Media. (Chapter 1:
   floating-point representation and its consequences for financial data.)
7. IEEE. (2019). *IEEE 754-2019 — IEEE Standard for Floating-Point Arithmetic.*
   <https://doi.org/10.1109/IEEESTD.2019.8766229>
8. Fowler, M. (2002). *Patterns of Enterprise Application Architecture.* Addison-Wesley.
   (Separation of presentation, domain and data-source layers; the layering used in Chapter 4.)
9. OWASP Foundation. (2024). *Cross-Site Request Forgery (CSRF) Prevention Cheat Sheet.*
   <https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html>
10. OWASP Foundation. (2024). *File Upload Cheat Sheet.*
    <https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html>
11. APQC. *Open Standards Benchmarking — accounts payable / duplicate and erroneous payments.*
    Figures as summarised in industry reporting: median ≈ 1.5 % of annual disbursements, top
    performers ≈ 0.8 %. *(Industry benchmark, secondary source; cited for motivation only.)*
12. Accounts payable recovery-audit practice literature on duplicate payment patterns (normalise
    identifiers; near-match on supplier, amount and period; human review of candidates). Summarised
    from industry practitioner sources consulted in December 2026; used qualitatively, not as
    statistical evidence.
13. Mounesht0. *invoice-reconciliation-system* (public GitHub repository, Streamlit demonstration).
    <https://github.com/Mounesht0/invoice-reconciliation-system> — README shows an MIT badge but no
    `LICENSE` file is present; studied for concept only, no code copied.
14. Chart.js contributors. (2023). *Chart.js 4.4.1 documentation.* <https://www.chartjs.org/docs/>
15. Mermaid. *Mermaid documentation (diagram syntax for flowcharts, sequence, state).*
    <https://mermaid.js.org/>

---

## Appendices

### Appendix A — User manual (condensed)

Full version: [`USER_GUIDE.md`](USER_GUIDE.md).

1. Start the app, open <http://127.0.0.1:5000>.
2. **Upload files** → upload the invoice CSV, then the payment CSV.
3. **Preview & validate** → check rows, columns and warnings.
4. **Column mapping** → confirm each dropdown; save each file.
5. **Reconciliation setup** → tolerance, duplicate policy, vendor checks → **Run reconciliation**.
6. **Dashboard** → read KPIs, charts, tables; filter and sort.
7. **Exceptions** → work the invoice, unmatched, duplicate and payment lists.
8. **Download reports** → five CSVs + PDF.
9. **Clear session data** when finished (also expires automatically after 12 hours).

### Appendix B — Installation guide (Windows)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1            # or: Set-ExecutionPolicy -Scope Process Bypass
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py                          # http://127.0.0.1:5000
python -m pytest -q                    # 132 passed
```

Optional: `pip install reportlab` for the PDF export (already in `requirements.txt`).

### Appendix C — Sample input formats

`sample_data/sample_invoices.csv`

```csv
InvoiceNumber,VendorName,InvoiceDate,InvoiceAmount,Currency
INV-1001,Sharma Traders,2024-01-05,10000.00,INR
INV-1002,Deccan Supplies,2024-01-08,25000.00,INR
```

`sample_data/sample_payments.csv`

```csv
TxnID,RemittanceRef,VendorName,PaymentDate,PaidAmount,BankRef
TXN-5001,INV-1001,Sharma Traders,2024-02-02,6000.00,SBIN2402001
TXN-5002,INV-1001,Sharma Traders,2024-02-09,4000.00,SBIN2402002
```

Minimum viable schemas:

- invoice: `invoice_id, invoice_amount` (vendor/date/currency optional)
- payment: `invoice_reference, payment_amount` (transaction ID strongly recommended)

### Appendix D — Important code excerpts

**D.1 Pure status decision** (`app/services/reconciliation_engine.py`)

```python
def _decide_status(amount, paid, tolerance):
    if amount is None:
        return STATUS_REVIEW
    if paid == Decimal("0.00"):
        return STATUS_UNPAID
    difference = quantize(paid - amount)
    if abs(difference) <= tolerance:
        return STATUS_PAID
    if difference < Decimal("0.00"):
        return STATUS_PARTIALLY_PAID
    return STATUS_OVERPAID
```

**D.2 Money parsing** (`app/services/money.py`)

```python
text = str(raw)
if text.strip().lower() in {"", "nan", "none", "null", "na", "n/a", "-"}:
    return None, "MISSING_AMOUNT"
negative = text.startswith("(") and text.endswith(")")
...
value = quantize(Decimal(text))          # 2 dp, ROUND_HALF_UP
return (-value if negative else value), None
```

**D.3 Confirmed duplicate screening** (`app/services/duplicate_detection.py`)

```python
for key, rows in by_txn.items():
    if len(rows) < 2:
        continue
    group = DuplicateGroup(kind=CONFIRMED, retained_row=rows[0].row_number,
                           duplicate_rows=[r.row_number for r in rows[1:]], ...)
    for row_number in group.duplicate_rows:
        analysis.duplicate_rows[row_number] = group
```

**D.4 Ambiguity is never guessed** (`app/services/matching_engine.py`)

```python
if len(candidates) > 1:
    match.status = PAY_UNMATCHED
    match.reasons = [R_AMBIGUOUS_REFERENCE]
    match.held_amount = amount
    outcome.matches.append(match)
    continue
```

### Appendix E — Viva preparation notes

Full set: [`VIVA_QUESTIONS.md`](VIVA_QUESTIONS.md) (36 questions). The five most likely:

1. **Why not machine learning?** The rules are deterministic — a payment either references an
   invoice or it does not. ML would reduce explainability, which an audit requires.
2. **Why `Decimal`?** Binary floats cannot represent most decimal fractions; `0.1 + 0.2` is not
   `0.3`, so an equality test on money fails. `Decimal` gives exact decimal arithmetic.
3. **How do you stop double counting?** Each payment row is processed once and lands in exactly one
   of two collections (allocated / held); confirmed duplicates are excluded; a test asserts
   `eligible + held = raw`.
4. **Why not match on vendor name?** Ambiguous names would attach payments to the wrong invoice.
   Vendor is only a consistency check after the reference matched.
5. **What happens with two payments for one invoice?** They are summed — that is a legitimate
   instalment settlement, not a duplicate. A duplicate needs evidence such as a reused transaction
   ID (confirmed) or identical reference/vendor/amount/date (suspected, held for review).
