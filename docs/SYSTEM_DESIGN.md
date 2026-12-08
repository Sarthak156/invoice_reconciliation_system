# System Design

Architecture, module responsibilities and diagrams for the Invoice Reconciliation and Payment
Audit System. The diagrams are Mermaid source, so they render on GitHub, in VS Code (Markdown
Preview Mermaid extension) or at <https://mermaid.live>.

---

## 1. Architectural style

A **layered, database-free Flask application**:

- **Presentation** — Jinja2 templates + hand-written CSS + vanilla JS (Chart.js bundled).
- **Interface/Controller** — four route blueprints; they validate input, call services, and
  render or redirect. They contain no reconciliation logic.
- **Domain/Service** — `app/services/`, pure Python plus pandas; no Flask imports, so every
  rule is unit-testable.
- **Persistence** — a per-session file workspace (`app/workspace.py`): two CSVs, one JSON state
  document and one JSON result document. No database server, no ORM.

The deliberate benefits: the engine can be tested and demonstrated from the command line, the
student can explain each layer separately in a viva, and no financial data outlives the session.

```mermaid
flowchart TB
    subgraph Client["Browser"]
        UI["Jinja2 pages<br/>CSS · vanilla JS · Chart.js"]
    end

    subgraph Flask["Flask application"]
        direction TB
        MW["before/after request<br/>session id · workspace · security headers"]
        R1["routes/main.py"]
        R2["routes/uploads.py"]
        R3["routes/reconciliation.py"]
        R4["routes/exports.py"]
    end

    subgraph Services["app/services (no Flask)"]
        direction TB
        L["csv_loader"]
        V["validation + mapping"]
        N["normalization + money"]
        D["duplicate_detection"]
        M["matching_engine"]
        E["reconciliation_engine"]
        S["summary_metrics"]
        G["report_generator"]
    end

    subgraph Store["Per-session workspace (filesystem)"]
        F1["invoice.csv"]
        F2["payment.csv"]
        F3["state.json"]
        F4["results_{run_id}.json"]
    end

    UI -->|HTTP| MW --> R1 & R2 & R3 & R4
    R2 --> L --> V --> N
    R3 --> D --> M --> E --> S
    R3 --> E
    R4 --> G
    R2 & R3 --> Store
    E --> Store
    G -->|CSV / PDF| UI
    S -->|KPI + chart JSON| UI
```

## 2. Module responsibilities

| Module | Responsibility | Depends on |
|---|---|---|
| `app/__init__.py` | App factory, CSRF, session workspace wiring, security headers, error pages, template filters | config, workspace |
| `app/config.py` | Configuration values, secret-key resolution | — |
| `app/workspace.py` | Session directory, state/result persistence, expiry cleanup | — |
| `services/money.py` | `Decimal` parsing/quantising/summing/formatting | — |
| `services/normalization.py` | Identifier, vendor, date, whitespace normalisation | — |
| `services/models.py` | Dataclasses: config, records, results, status vocabulary | money |
| `services/csv_loader.py` | Secure CSV decoding, delimiter sniffing, structural rejection | pandas |
| `services/mapping.py` | Field catalogue, required fields, suggestion and validation of mappings | — |
| `services/validation.py` | File quality report, typed record building, issue collection | pandas, money, normalization |
| `services/duplicate_detection.py` | Confirmed and suspected duplicate groups | models |
| `services/matching_engine.py` | Deterministic payment → invoice allocation with reason codes | models, duplicate_detection |
| `services/reconciliation_engine.py` | Orchestration, invoice status decisions, result assembly | all of the above |
| `services/summary_metrics.py` | KPIs, chart series, vendor/exception breakdowns | models, money |
| `services/report_generator.py` | Five CSV exports + optional ReportLab PDF | money |

### Dependency rule

`money → normalization → models → (validation, duplicate_detection) → matching_engine →
reconciliation_engine → (summary_metrics, report_generator)`. There are no cycles, and no
service module imports Flask, `request`, `session` or a template.

## 3. Route map

| Method | Path | Endpoint | Purpose | Guard |
|---|---|---|---|---|
| GET | `/` | `main.index` | Overview, workflow state | — |
| GET | `/about` | `main.about` | Methodology & about page | — |
| GET | `/sample/<kind>.csv` | `main.sample_file` | Download synthetic template | — |
| POST | `/session/reset` | `main.reset_session` | Delete all session data | CSRF |
| GET | `/upload` | `uploads.upload` | Upload page | — |
| POST | `/upload/<kind>` | `uploads.upload_file` | Validate + store a CSV, clear results | CSRF |
| POST | `/upload/<kind>/remove` | `uploads.remove_file` | Remove a file, clear results | CSRF |
| GET | `/preview` | `uploads.preview` | Preview + data-quality report | files |
| GET | `/mapping` | `uploads.mapping` | Mapping form for both files | both files |
| POST | `/mapping/<kind>` | `uploads.save_mapping` | Save one mapping, clear results | CSRF |
| GET | `/configure` | `reconciliation.configure` | Rule configuration | files + complete mapping |
| POST | `/reconcile` | `reconciliation.run` | Run engine, store result | CSRF + files + mapping |
| GET | `/dashboard` | `reconciliation.dashboard` | KPIs, charts, tables | current result |
| GET | `/exceptions` | `reconciliation.exceptions` | Exception worklist | current result |
| GET | `/downloads` | `exports.downloads` | Report list | current result |
| GET | `/download/<artifact>` | `exports.download` | Generate + serve one report | current result + run id |

## 4. Data flow

```mermaid
flowchart LR
    A["User uploads<br/>invoice.csv + payment.csv"] --> B["csv_loader<br/>decode · sniff · limits"]
    B --> C["validation<br/>quality report"]
    C --> D["User maps columns<br/>(mapping.py)"]
    D --> E["validation<br/>typed records + issues"]
    E --> F["duplicate_detection<br/>confirmed / suspected"]
    F --> G["matching_engine<br/>reference · vendor · ambiguity"]
    G --> H["aggregation<br/>paid · outstanding · held"]
    H --> I["status + exception codes<br/>(reconciliation_engine)"]
    I --> J["summary_metrics<br/>KPI + chart JSON"]
    I --> K["report_generator<br/>5 CSV + PDF"]
    J --> L["dashboard.html"]
    K --> M["/download/<artifact>"]
```

## 5. Use-case diagram

```mermaid
flowchart LR
    actor((Student /<br/>Auditor))
    subgraph System["Invoice Reconciliation and Payment Audit System"]
        u1(["Upload invoice CSV"])
        u2(["Upload payment CSV"])
        u3(["Replace / remove a file"])
        u4(["Preview and validate data"])
        u5(["Map CSV columns to fields"])
        u6(["Configure tolerance and policy"])
        u7(["Run reconciliation"])
        u8(["View dashboard KPIs and charts"])
        u9(["Review exceptions and duplicates"])
        u10(["Download reports"])
        u11(["Clear session data"])
        x1(["Validate file structure"]) -.->|include| u1
        x2(["Detect duplicate payments"]) -.->|include| u7
        x3(["Determine invoice status"]) -.->|include| u7
        x4(["Generate CSV/PDF"]) -.->|include| u10
        x5(["Enforce CSRF and session isolation"]) -.-> u1
    end
    actor --> u1 & u2 & u3 & u4 & u5 & u6 & u7 & u8 & u9 & u10 & u11
```

## 6. Activity diagram — run reconciliation

```mermaid
flowchart TD
    S([Start]) --> A{Both files<br/>uploaded?}
    A -- No --> A1[Redirect to upload page] --> S
    A -- Yes --> B{Mapping complete<br/>and columns present?}
    B -- No --> B1[Flash errors<br/>redirect to mapping] --> S
    B -- Yes --> C[Read configuration<br/>validate tolerance]
    C --> D{Tolerance valid?}
    D -- No --> D1[Flash error, back to setup] --> S
    D -- Yes --> E[Load both CSVs again from workspace]
    E --> F[Parse rows into typed records]
    F --> G[Detect confirmed + suspected duplicates]
    G --> H[Allocate eligible payments to invoices]
    H --> I[Aggregate paid / held / outstanding]
    I --> J[Decide status + exception codes]
    J --> K[Compute KPIs and chart series]
    K --> L[Save results_{run_id}.json<br/>delete previous result]
    L --> M[Flash summary, redirect to dashboard]
    M --> N([End])
```

## 7. Sequence diagram — upload, map, reconcile, download

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant B as Browser
    participant R as Flask route
    participant W as Workspace
    participant S as Services
    participant T as Template

    U->>B: choose invoice.csv, submit
    B->>R: POST /upload/invoice (multipart + CSRF)
    R->>R: CSRF check, extension + size check
    R->>S: load_csv(bytes)
    S-->>R: LoadedCSV (rows, columns, warnings)
    R->>W: store_upload('invoice'), clear_results()
    R->>W: save_state(meta + suggested mapping)
    R-->>B: 302 /preview
    B->>R: GET /preview
    R->>S: quality_report(frame)
    R->>T: render preview.html
    T-->>B: HTML (first 10 rows, issues)

    U->>B: confirm mappings
    B->>R: POST /mapping/invoice and /mapping/payment
    R->>S: build_mapping(form) → errors?
    R->>W: save_state(mapping), clear_results()

    U->>B: set tolerance, run
    B->>R: POST /reconcile
    R->>S: reconcile(invoices, payments, mapping, config)
    S-->>R: ReconciliationResult
    R->>W: save_results(run_id, payload)
    R-->>B: 302 /dashboard
    B->>R: GET /dashboard
    R->>W: load_results(run_id)
    R->>T: render dashboard.html (KPI + chart JSON)
    T-->>B: dashboard with Chart.js rendering

    U->>B: click invoice_reconciliation.csv
    B->>R: GET /download/invoice_reconciliation?run=<run_id>
    R->>W: load_results(run_id) — mismatch ⇒ refuse
    R->>S: build_invoice_csv(result)
    S-->>R: bytes
    R-->>B: attachment
```

## 8. Component interactions (state machine)

The session state document (`state.json`) drives which page is reachable:

```mermaid
stateDiagram-v2
    [*] --> NoFiles
    NoFiles --> OneFile: upload invoice or payment
    OneFile --> BothFiles: upload the other file
    BothFiles --> Mapped: save both mappings
    Mapped --> HasResult: POST /reconcile
    HasResult --> Mapped: change config and re-run
    HasResult --> NoFiles: clear session
    Mapped --> OneFile: remove a file
    BothFiles --> BothFiles: replace a file (results cleared)
    HasResult --> BothFiles: replace a file (results cleared)
```

Every transition that changes an input (new upload, removed file, changed mapping) calls
`workspace.clear_results()` and sets `run = None`, which is why a stale dashboard can never be
displayed.

## 9. Temporary-storage design (as implemented)

```
instance/
├── secret_key                 # generated once, chmod 600, git-ignored
└── sessions/
    └── 3f9c…b62afa4/          # 32-hex id from the signed session cookie
        ├── invoice.csv        # exact bytes uploaded by this session
        ├── payment.csv
        ├── state.json         # file metadata, mappings, config, current run id
        └── results_{run_id}.json   # one document only; replaced on every run
```

- Written by `workspace.Workspace`; every path is built from the cookie id, never from user
  input (`_SID_RE = ^[a-f0-9]{32}$`).
- `cleanup_expired()` deletes folders untouched for 12 hours, called at application start.
- `purge()` removes the whole folder when the user clicks *Clear session data*.
- Because the uploaded files sit next to the state, results can be recomputed, and there is no
  cross-request in-memory state.

## 10. UI design system

| Element | Value |
|---|---|
| Palette | navy `#0a1c31` / `#0f2540`, teal `#12b3a6`, blue `#2563eb`, page `#f2f5f9`, cards `#ffffff`, border `#e3e9f0` |
| Status colours | paid green `#12805c`, partial amber `#a15c07`, unpaid red `#b42318`, overpaid violet `#5b21b6`, review orange `#b4460a` |
| Type | system UI stack (`-apple-system`, Segoe UI, Roboto…), tabular numerals for money |
| Layout | fixed 264 px sidebar (off-canvas below 960 px), sticky topbar, max-width 1320 px content |
| Components | KPI cards, chart cards, data tables with sticky headers, dropzones, badges, alerts, empty states, code tags |
| Accessibility | skip link, visible focus rings, `aria-current` on nav, `aria-sort` on sortable headers, labelled inputs, 4.5:1 contrast for body text, reduced-motion support |
| Print | sidebar/topbar/buttons hidden, cards avoid page breaks |

## 11. Design decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| Exact-reference matching only | Explainable; cannot bind a payment to the wrong invoice | Payments without a reference stay unmatched |
| Vendor names never create matches | Misspellings must not move money between invoices | Some genuinely matchable payments need a manual fix upstream |
| Confirmed vs suspected duplicates | Different evidential weight | Two policies to explain |
| Hold suspected duplicates by default | Conservative: never overstate settlement | More REVIEW REQUIRED rows |
| `Decimal` everywhere | Correct money comparisons; testable boundaries | Slightly slower, more code |
| No database | Zero setup, privacy by default, easy to mark | No history, single node |
| Suggestions, not automatic mapping | Header names are ambiguous; the user stays in control | One extra step |
| Result JSON rather than pickled frames | Auditable, portable, easy to export | Re-reading CSVs on rerun |
