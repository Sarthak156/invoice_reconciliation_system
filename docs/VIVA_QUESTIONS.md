# Viva Preparation — 36 Questions and Answers

Grouped by topic. Answers are short enough to say aloud, and each one points at the file that
implements it so you can show the code if asked.

---

## A. Problem and scope

**1. What problem does your project solve?**
Accounts payable receives invoices and, separately, records of payments. Before closing the
books someone must decide, for every invoice, whether it was paid, partly paid, unpaid or
overpaid, and must find duplicate and untraceable payments. Doing that by hand in Excel is slow
and hard to audit. My application automates that comparison and produces an auditable report.

**2. What exactly are the two inputs?**
Two CSV files uploaded by the user: an invoice register (invoice ID, amount, optionally vendor
and date) and a payment transaction file (invoice reference, amount, optionally transaction ID,
vendor, date). The application ships with no business data of its own — only synthetic sample
templates that are clearly labelled.

**3. Why is this not a machine-learning project?**
Because the rules are deterministic: a payment either references an invoice exactly or it does
not. There is no training data and no prediction target. Adding ML would make the result harder
to justify to an auditor, not better. The value is in validation, matching, aggregation and
exception reporting.

**4. What are the outputs?**
A dashboard (11 KPIs, 6 charts, filterable tables), an exception worklist, and six exports:
five CSV reports plus an optional PDF.

**5. What is out of scope?**
Multi-currency conversion, credit notes/refunds, one-payment-covers-many-invoices, line-item or
purchase-order matching, user accounts and permanent storage.

## B. Flask and application structure

**6. Why Flask and not Streamlit or Django?**
Flask gives real routes, templates and a proper front-end separation with very little
boilerplate, which suits a short deadline and is easy to explain. Streamlit (used by the
reference repository) mixes data logic into the display script and cannot separate
templates/routes/services cleanly; Django would add an ORM and admin I did not need.

**7. Walk me through the folder structure.**
`app/routes/` holds four blueprints (main, uploads, reconciliation, exports). `app/services/`
holds all reconciliation logic and imports no Flask at all. `app/templates/` holds the pages,
`app/static/` the CSS/JS/Chart.js. `app/workspace.py` handles the per-session file storage.
`tests/` has seven modules, `docs/` the documentation, `sample_data/` the synthetic templates.

**8. What is an application factory and why use one?**
`create_app()` in `app/__init__.py` builds and configures the Flask app: it loads config, sets
up CSRF, registers blueprints and error handlers. Because configuration is passed in, tests can
create an app with CSRF disabled and a temporary session folder, without touching production
settings.

**9. What is a blueprint?**
A way to group routes into a module. I use one per area, which keeps `app/routes/` readable and
lets each file stay under ~250 lines.

**10. How does the front end get its data?**
Server-side: Jinja2 renders the pages from the stored result document. For charts, the route
serialises the chart series to JSON once and embeds it in a `<script type="application/json">`
tag, which `dashboard.js` reads and hands to Chart.js. No extra AJAX endpoint is needed.

**11. Why is Chart.js bundled instead of loaded from a CDN?**
So the application works offline and inside a college lab with restricted internet. It is a
local file in `app/static/js/vendor/chart.umd.js` (MIT licence).

**12. Where do the CSS and JS live?**
`app/static/css/style.css` (hand-written design system, ~900 lines), `app/static/js/app.js`
(sidebar, dropzones, sortable tables, table search) and `app/static/js/dashboard.js` (charts).

## C. CSV handling and pandas

**13. How do you read the CSV files?**
`pandas.read_csv` on the decoded text with `dtype=str, keep_default_na=False`. Reading everything
as text means pandas cannot convert `INV-0007` to the number 7 or round a money value, and a
blank cell stays an empty string instead of `NaN`.

**14. How do you handle different column names between files?**
Users map columns through dropdowns: `mapping.py` defines logical fields with synonym lists,
suggests a mapping from the header names, and validates the submitted mapping (required fields,
no column used twice). One file's `InvoiceNumber` and another's `RemittanceRef` both map to the
logical key used for matching.

**15. What do you validate before accepting a file?**
Extension is `.csv`; not empty; not over 5 MB or 20,000 rows; at least two columns; unique header
names; a header plus at least one data row; parsable structure. Then, on the preview page:
duplicate rows, blank-cell counts, repeated values.

**16. Why reject duplicate header names?**
Because pandas silently renames the second `Amount` to `Amount.1`, which would make the mapping
ambiguous. I detect duplicates from the raw header line before pandas parses the file.

**17. How do you detect the delimiter and encoding?**
`csv.Sniffer` over the first 8 KB, limited to `,` `;` tab and `|`, with a fallback to the most
frequent delimiter in the header line. Encoding is tried in order: UTF-8 with BOM, UTF-8, CP1252,
Latin-1, and the result is shown to the user.

**18. What happens to a malformed row — say a date of `31/02/2024`?**
It is reported, not fatal. The row stays in the results: an invalid date is a warning; an
invalid or missing amount makes the row ineligible for matching and the invoice goes to REVIEW
REQUIRED. Nothing is silently dropped.

**19. Why not use pandas `merge` for matching?**
A pandas merge hides the reason a row did not match, and it cannot express the priorities I need
(duplicate screening → exact reference → uniqueness → vendor check). I build an index
`dict[reference_key → [invoice rows]]` and resolve each payment in Python, producing an explicit
status and reason code per payment, which is exactly what the exception report needs.

**20. What is the time complexity of the matching?**
Building the index is O(n) in invoices; resolving each payment is an O(1) dictionary lookup plus
O(k) for the candidate list. The run is linear in the number of rows, which is why 20,000 rows is
a safe limit.

## D. Money, rounding and tolerance

**21. Why use `Decimal` instead of `float`?**
Binary floats cannot represent most decimal fractions exactly: in float `0.1 + 0.2` is
`0.30000000000000004`, so an equality test fails. `Decimal` gives exact decimal arithmetic, so a
1,000.00 invoice paid with 999.99 is decisively PARTIALLY PAID and `0.10 + 0.20` equals `0.30`
(test R-13).

**22. How do you parse amounts like `"₹4,500.00"` or `(250.00)`?**
`money.parse_amount` strips currency tokens and spaces, removes thousands separators, treats
parentheses as negative, then constructs a `Decimal` and quantises it to two decimals with
`ROUND_HALF_UP`. Unparsable text returns `None` plus an error code.

**23. Why quantise to two decimals, and which rounding mode?**
Money in the files is in minor units, so results must be comparable to the paisa/cent.
`ROUND_HALF_UP` matches commercial rounding and is applied once, at the end of each sum, to avoid
accumulated rounding error.

**24. What is the tolerance and how does it work?**
A configurable amount (`0.00` by default, up to 1,000.00). An invoice is PAID when
`|paid − amount| ≤ tolerance`. Zero means an exact match. It exists to absorb documented
rounding differences in source systems — never to hide a real gap. The boundary is inclusive and
is covered by seven tests.

**25. Could tolerance make the system accept a wrong payment?**
It only affects the PAID/OVERPAID decision for a *specific* invoice after the reference has
already matched; it never affects matching or duplicate detection. A large tolerance is possible
but visible in every export, because the configuration is stored with the run.

## E. Matching and duplicates

**26. Why do you refuse to match on vendor name?**
Vendor names are ambiguous — "Chambal Papers" and "Chambal Paper Mills" may be the same supplier,
and two suppliers can share a name fragment. If vendor matching were allowed, one payment could
be attached to the wrong invoice and the books would look settled when they are not. Vendor is
therefore only a consistency check *after* the reference matched.

**27. What happens when a reference exists twice in the invoice file?**
Both invoice rows are flagged `DUPLICATE_INVOICE_ID`, and any payment referencing that ID is left
unmatched with `AMBIGUOUS_INVOICE_REFERENCE`. The system never picks one of the duplicates.

**28. How do you detect duplicates?**
Two categories. **Confirmed**: the same transaction ID appears on more than one row (compared
after trimming spaces and ignoring case) — an ID is unique by construction, so every occurrence
after the first is excluded. **Suspected**: different rows share invoice reference, vendor,
amount and payment date but carry different transaction IDs — consistent with a double payment,
but also with two equal instalments, so the amount is held and a human is asked.

**29. Why keep the two categories separate?**
Because they carry different evidential weight. A reused transaction ID is a data-integrity fact;
an identical amount on the same day is only a suspicion. Reporting both as "fraud" would be
wrong, and reporting only one would hide risk.

**30. What is the duplicate policy and where is it applied?**
`suspected duplicates: hold (default) | include`. Confirmed duplicates are always excluded.
Under *hold*, suspected duplicates are excluded from all totals and the affected invoice becomes
REVIEW REQUIRED; under *include*, they are counted and the row keeps a visible flag. The policy is
stored with the run and appears in the exports.

**31. How do you guarantee a payment is not counted twice?**
Each payment row is processed once and lands in exactly one of two collections: allocated (counted)
or held (not counted, but reported). A test asserts
`eligible_value + held_value == raw_value` and that a confirmed duplicate invoice gets exactly one
allocation.

**32. What is the difference between "held" and "unmatched"?**
"Held" means the money exists but was deliberately not used (duplicate, vendor mismatch, invalid
row). "Unmatched" means it could not be associated with an invoice at all. A duplicate is held but
not unmatched; keeping them separate stops the two figures from overlapping.

## F. Status logic, KPIs and exports

**33. How is an invoice's status decided?**
With `paid` = sum of eligible payments and `tol` = tolerance: PAID if `|paid − amount| ≤ tol`,
PARTIALLY PAID if paid < amount − tol, OVERPAID if paid > amount − tol… more precisely paid >
amount + tol, UNPAID if nothing is allocated and nothing is held. REVIEW REQUIRED overrides all of
them whenever an exception is open — an invoice is never presented as settled while doubtful.

**34. How are the KPIs computed — are any values hard-coded?**
None. `summary_metrics.build_summary()` derives every KPI, chart series and breakdown from the
result objects of the current run; the templates only format them. The five status counts always
sum to the number of invoices.

**35. How do you stop a user downloading an old report, or another user's data?**
Each session gets a random 32-hex workspace folder derived only from its signed cookie, so paths
can never be steered by input. A new upload, a mapping change or a new run deletes the previous
result document. Every download URL carries the run id and the route refuses a mismatch.

**36. What are the project's limitations — and what would you do next?**
Limitations: exact-reference matching only, no multi-currency or credit notes, no one-to-many
settlement, no database or user accounts, and it is an educational tool rather than a certified
accounting system. Next steps: credit-note handling, one-to-many allocation, currency conversion
with documented rates, an authenticated multi-user deployment with SQLite/PostgreSQL history, and
a scheduled run that reconciles files dropped into a folder.

---

## Quick reference for the blackboard

```
paid(i)        = Σ amount of payments allocated to invoice i
outstanding(i) = max(invoice_amount − paid, 0)
overpaid(i)    = max(paid − invoice_amount, 0)
status         = REVIEW if any exception
                 UNPAID if paid = 0
                 PAID if |paid − amount| ≤ tol
                 PARTIALLY PAID if paid < amount − tol
                 OVERPAID if paid > amount + tol

match(p) = exact normalised reference → unique invoice → vendor consistent
           else UNMATCHED with a reason code (never a guess)

raw payment value = eligible + held        (verified by test)
```
