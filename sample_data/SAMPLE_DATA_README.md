# Sample data - synthetic, for demonstration only

> **These files are not real financial records.** They were written by hand for this
> mini project so that every branch of the reconciliation engine can be demonstrated.
> Vendor names, invoice numbers and amounts are fictional.

## Files

| File | Rows | Columns | Purpose |
|---|---|---|---|
| `sample_invoices.csv` | 16 | `InvoiceNumber, VendorName, InvoiceDate, InvoiceAmount, Currency` | Invoice register (uploaded as the invoice file) |
| `sample_payments.csv` | 16 | `TxnID, RemittanceRef, VendorName, PaymentDate, PaidAmount, BankRef` | Payment transactions (uploaded as the payment file) |

The two files deliberately use **different header names** from each other, which is
normal for real exports and demonstrates the column-mapping step.

## What each row is designed to test

### Invoices

| Invoice | Amount | Situation it creates |
|---|---|---|
| INV-1001 | 10,000.00 | Two instalments (6,000 + 4,000) → **PAID**, 2 transactions |
| INV-1002 | 25,000.00 | One exact payment → **PAID** |
| INV-1003 | 18,500.00 | No payment at all → **UNPAID** |
| INV-1004 | 42,000.00 | One payment of 30,000 → **PARTIALLY PAID** (12,000 outstanding) |
| INV-1005 | 7,600.00 | Payment of 8,000 → **OVERPAID** (400 over) |
| INV-1006 | 12,500.00 | Transaction ID `TXN-5006` appears twice → confirmed duplicate → **REVIEW REQUIRED** |
| INV-1007 | 9,800.00 | Only payment references `INV-9999` → unmatched, invoice stays **UNPAID** |
| INV-1008 | 15,000.00 | Payment vendor "Chambal Paper Mills" vs invoice vendor "Chambal Papers" → vendor mismatch → **REVIEW REQUIRED** |
| INV-1009 | `N/A` | Invalid amount → **REVIEW REQUIRED** (invalid record) |
| INV-1010 | 5,000.00 | Payment dated 2024-01-20, before the invoice date 2024-01-25 → **PAID** with an advisory exception |
| INV-1011 | 7,000.00 (twice) | Duplicate invoice ID → both rows **REVIEW REQUIRED**, payment ambiguous |
| INV-1012 | 2,000.00 | Payment has no invoice reference → **UNPAID** + invalid payment row |
| INV-0042 | 3,400.00 | Payment references `" inv-0042 "` (lower case, padded) → **PAID** (normalisation test) |
| INV-1014 | 30,000.00 | Two payments, same reference/vendor/amount/date, different transaction IDs → suspected duplicate → **REVIEW REQUIRED** |
| INV-1015 | 4,500.00 | Payment of `"1,234.50"` (thousands separator) → **PARTIALLY PAID** |

### Payments

`TXN-5015` carries the value `"1,234.50"` in quotes so that the quoted-CSV
handling and the money parser are both exercised.

## Expected result of a default reconciliation

Running the default configuration (tolerance `0.00`, suspected duplicates held,
vendor checks on) produces:

| Metric | Value |
|---|---|
| Invoice records | 16 |
| Payment records | 16 |
| Total invoice value | 199,300.00 |
| Total raw payment value | 199,434.50 |
| Eligible (allocated) payment value | 125,134.50 |
| Held / unallocated payment value | 74,300.00 |
| Outstanding value | 74,565.50 |
| Overpaid value | 400.00 |
| PAID / PARTIALLY PAID / UNPAID / OVERPAID / REVIEW REQUIRED | 4 / 2 / 3 / 1 / 6 |
| Confirmed duplicate rows / suspected duplicate rows | 1 / 1 |
| Unmatched payment rows (value) | 3 (31,800.00) |

These figures are produced by the engine, not written into the templates. You can
verify them without a browser:

```bash
python scripts/reconcile_sample.py
```

## How to use them

1. Start the application (`python app.py`).
2. Open <http://127.0.0.1:5000/upload>.
3. Upload `sample_invoices.csv` as the invoice file and `sample_payments.csv` as the
   payment file (or download them from the "No data yet?" card on the page).
4. Accept the suggested column mapping and run the reconciliation with the default
   settings.

To demonstrate the duplicate-policy option, change *Suspected duplicates* from
**Hold for review** to **Count them, but flag** and run again: INV-1014 then becomes
OVERPAID (60,000 counted against 30,000) instead of REVIEW REQUIRED, and the totals change.
